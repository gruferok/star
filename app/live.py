"""
Живые сессии Claude Code и то, что внутри них происходит.

Существование сессии берётся из ~/.claude/sessions/<pid>.json — Claude Code
сам пишет туда pid, идентификатор сессии, рабочий каталог и статус. Это
точнее и дешевле обоих прежних признаков: не надо угадывать по свежести
транскрипта, жива ли сессия, и не надо сопоставлять процессы с записями —
связь уже дана.

Метрики читаются дочитыванием транскрипта: файл живой сессии дорастает до
десятков мегабайт, и перечитывать его каждые две секунды нельзя. Храним
смещение и накопленные счётчики, разбираем только дописанное.

Обход идёт в отдельном потоке, а снимок отдаётся готовым: подсчёт по
большому транскрипту занимает секунды, и делать это внутри запроса нельзя.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

# Веса вклада в счёт, снятые замерами по транскриптам этого же парка:
# чтение кеша дёшево, запись кеша дороже ввода, вывод дороже всего.
# Нужны только для перевода процентов лимита в оценку токенов.
W_CACHE_READ, W_CACHE_WRITE, W_INPUT, W_OUTPUT = 0.1, 1.25, 1.0, 5.0

try:
    import psutil
except ImportError:
    psutil = None

import cachettl
import engines

HOME = Path(os.path.expanduser("~"))

# Движки раскладывают состояние одинаково, различается только корень:
# <корень>/sessions/<pid>.json и <корень>/projects/<slug>/<sid>.jsonl.
# Список живёт в engines.py: тот же факт нужен обнаружению, чтению и
# супервизору, и второй его копии здесь быть не должно.
AGENTS = [dict(e) for e in engines.ENGINES.values()]

SESSIONS_DIR = engines.sessions_dir(engines.DEFAULT)
PROJECTS_DIR = engines.projects_dir(engines.DEFAULT)

# Первый разбор огромного транскрипта стоит секунд. Такие читаем с хвоста:
# счётчики выйдут неполными, о чём честно сообщается флагом partial.
FIRST_READ_CAP = 8_000_000
MAX_FILES = 4000            # путей запоминаем ограниченно: это счётчик, не список

# Сколько символов приходится на токен в своём счёте. Настоящий токенизатор
# сюда тащить незачем: он стоит памяти и времени на каждом обходе, а нужен не
# точный счёт, а независимый — такой, который не повторяет цифры сервера и
# ошибается предсказуемо. Четыре символа на токен — обычная оценка для смеси
# кода и английского; на русском токенов выйдет больше, и это видно по знаку
# расхождения, а не прячется в нём.
CHARS_PER_TOKEN = 4.0

# Как Claude Code называет своё состояние и как это читается на схеме.
STATUS_LABEL = {
    "busy": "работает",
    "idle": "ждёт сообщения",
    "shell": "в терминале",
    "waiting": "ждёт ответа",
}


def _pid_alive(pid: int, mark: str = "claude.exe") -> bool:
    """
    Жив ли процесс и он ли это.

    Без сверки командной строки освободившийся pid, занятый чужой программой,
    выдавался бы за работающую сессию. Метка своя у каждого движка: claude
    запускается своим exe, openclaude — скриптом через node.
    """
    if psutil is None:
        return True
    try:
        cmd = " ".join(psutil.Process(pid).cmdline() or []).lower()
        return mark.lower() in cmd
    except Exception:
        return False


slug_for = engines.slug_for


def _blocks(msg: Any) -> list:
    if isinstance(msg, dict):
        c = msg.get("content")
        return c if isinstance(c, list) else []
    return []


def _text_len(msg: Any) -> int:
    """Сколько текста в сообщении. Для своего счёта ответов: важен объём, а не
    разметка, поэтому блоки складываются как есть, а вложенное — по длине."""
    total = 0
    content = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(content, str):
        return len(content)
    for b in content if isinstance(content, list) else []:
        if isinstance(b, str):
            total += len(b)
        elif isinstance(b, dict):
            for key in ("text", "thinking"):
                if isinstance(b.get(key), str):
                    total += len(b[key])
            if b.get("type") == "tool_use":
                total += len(json.dumps(b.get("input") or {}, ensure_ascii=False))
    return total


class Counters:
    """Накопленное по одному транскрипту. Дописывается, не пересчитывается."""

    __slots__ = ("offset", "turns", "out_tokens", "ctx_tokens", "cache_read",
                 "cache_write", "cache_ttl", "cache_at", "files", "tools",
                 "last_at", "first_at", "model", "limit_hits", "partial",
                 "subagent_calls", "series", "chars", "own_in", "own_out",
                 "srv_in", "srv_out", "last_mid")

    def __init__(self) -> None:
        self.offset = 0
        # id последнего сообщения модели, чей `usage` уже учтён. Claude Code
        # пишет каждый блок ответа (мышление, текст, вызов инструмента)
        # отдельной строкой с ОДНИМ И ТЕМ ЖЕ `usage`; замерено 2026-09-23:
        # 343 строки на 151 ответ, счёт ходов и токенов выходил в 2.3 раза
        # больше настоящего. Повторы идут подряд — хватает последнего id.
        self.last_mid = ""
        self.turns = 0
        self.out_tokens = 0
        self.ctx_tokens = 0          # резидентный контекст последнего вызова
        self.cache_read = 0
        self.cache_write = 0
        # Таймер продления кэша: срок последнего ведра, которое реально
        # создалось (не любого ответа — см. `_consume`), и момент отсчёта,
        # который сдвигается каждым чтением, а не только созданием ведра.
        self.cache_ttl: int | None = None
        self.cache_at: float | None = None
        self.files: set[str] = set()
        self.tools: dict[str, int] = {}
        self.last_at = 0.0
        self.first_at = 0.0
        self.model = ""
        self.limit_hits = 0
        self.partial = False
        self.subagent_calls = 0
        # Расход по времени: (когда, условных единиц). Нужен, чтобы перевести
        # проценты лимита в токены — сам процент их не называет.
        self.series: deque = deque(maxlen=20_000)
        # Свой счёт токенов, независимый от того, что сказал сервер. Нужен для
        # сверки: цифры сервера — единственный источник, и когда единственный
        # источник врёт или молчит, заметить это нечем. Считается по объёму
        # самой переписки, поэтому ошибается предсказуемо и в одну сторону.
        self.chars = 0               # сколько символов переписки уже прочитано
        self.own_in = 0.0            # наша оценка входа: контекст × число ходов
        self.own_out = 0.0           # наша оценка ответов
        self.srv_in = 0              # то же по данным сервера
        self.srv_out = 0

    def as_dict(self) -> dict:
        return {
            "turns": self.turns,
            "out_tokens": self.out_tokens,
            "ctx_tokens": self.ctx_tokens,
            "cache_read": self.cache_read,
            "cache_write": self.cache_write,
            "files_read": len(self.files),
            "tools": dict(sorted(self.tools.items(), key=lambda kv: -kv[1])[:8]),
            "tool_calls": sum(self.tools.values()),
            "last_at": self.last_at,
            "first_at": self.first_at,
            "model": self.model,
            "limit_hits": self.limit_hits,
            "partial": self.partial,
            "subagent_calls": self.subagent_calls,
            # Таймер кэша целиком: срок и момент отсчёта — своё состояние
            # (копится по ответам, см. `_consume`), контекст и модель —
            # те же значения, что уже посчитаны выше, просто под одной
            # крышей, чтобы `cachettl.оценить` можно было вызвать одним
            # вызовом что в `projection.py`, что на странице панели.
            "cache": {
                "ttl": self.cache_ttl,
                "at": self.cache_at,
                "ctx": self.ctx_tokens,
                "model": self.model,
            },
            # Два счёта одного и того же: свой и серверный. Показываются рядом
            # и никогда не смешиваются — смысл в расхождении, а сложенные они
            # его бы и спрятали.
            "cost": {
                "own_in": round(self.own_in),
                "own_out": round(self.own_out),
                "own_total": round(self.own_in + self.own_out),
                "srv_in": self.srv_in,
                "srv_out": self.srv_out,
                "srv_total": self.srv_in + self.srv_out,
                # Во сколько раз серверный счёт больше нашего. Единица —
                # сошлись; меньше единицы — мы завысили; заметно больше —
                # повод смотреть, за что именно платят.
                "ratio": (round((self.srv_in + self.srv_out)
                                / max(1.0, self.own_in + self.own_out), 2)
                          if self.srv_in + self.srv_out else None),
                "chars": self.chars,
            },
        }


class Scanner:
    """Дочитыватель транскриптов. Один на процесс, состояние живёт в памяти."""

    def __init__(self) -> None:
        self._by_file: dict[str, Counters] = {}

    def stats(self, f: Path) -> dict:
        key = str(f)
        try:
            st = f.stat()
        except OSError:
            return Counters().as_dict()

        c = self._by_file.get(key)
        if c is None or st.st_size < c.offset:
            # Файла ещё не видели, либо его усекли — считаем заново.
            c = Counters()
            self._by_file[key] = c
            if st.st_size > FIRST_READ_CAP:
                c.offset = st.st_size - FIRST_READ_CAP
                c.partial = True

        if st.st_size > c.offset:
            with f.open("rb") as fh:
                fh.seek(c.offset)
                data = fh.read(st.st_size - c.offset)
            cut = data.rfind(b"\n")
            if cut >= 0:
                # Последняя строка может быть недописана — оставляем на потом.
                text = data[:cut].decode("utf-8", errors="replace")
                c.offset += cut + 1
                if c.partial and c.turns == 0:
                    text = text.split("\n", 1)[-1]   # первая строка обрезана
                self._consume(c, text)

        return c.as_dict()

    def _consume(self, c: Counters, text: str) -> None:
        for line in text.split("\n"):
            if not line.strip():
                continue
            # Объём переписки копится до разбора: он нужен целиком, включая
            # то, что моделью не читается. Приблизительно — и хорошо: это
            # независимая оценка, а не вторая копия учёта сервера.
            c.chars += len(line)
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(o, dict):
                continue

            ts = o.get("timestamp")
            if isinstance(ts, str):
                at = _parse_ts(ts)
                if at:
                    c.last_at = at
                    if not c.first_at:
                        c.first_at = at
            if o.get("error") == "rate_limit":
                c.limit_hits += 1

            msg = o.get("message")
            if not isinstance(msg, dict):
                continue
            if msg.get("model"):
                c.model = str(msg["model"])

            usage = msg.get("usage")
            mid = str(msg.get("id") or "")
            повтор = bool(mid) and mid == c.last_mid
            if mid:
                c.last_mid = mid
            if isinstance(usage, dict) and повтор:
                # Тот же ответ, следующий его блок: считаем только объём
                # текста в своём счёте, серверный уже учтён.
                c.own_out += _text_len(msg) / CHARS_PER_TOKEN
            elif isinstance(usage, dict):
                c.turns += 1
                c.out_tokens += int(usage.get("output_tokens") or 0)
                read = int(usage.get("cache_read_input_tokens") or 0)
                write = int(usage.get("cache_creation_input_tokens") or 0)
                inp = int(usage.get("input_tokens") or 0)
                c.cache_read += read
                c.cache_write += write
                # Резидентный контекст — это то, что модель видела на этом
                # вызове: прочитанный кеш плюс дописанный плюс свежий ввод.
                # Нули пропускаем: служебные ответы без обращения к модели
                # обнуляли показание, и живая сессия выглядела пустой.
                # Формула та же, что в `cachettl.контекст` — берём оттуда,
                # чтобы не разойтись однажды с таймером кэша, который на
                # ней же и стоит.
                ctx_now = cachettl.контекст(usage)
                if ctx_now > 0:
                    c.ctx_tokens = ctx_now
                # Таймер кэша. Срок берётся, только если ЭТОТ ответ создал
                # ведро (`cachettl.срок` вернёт None на чистом чтении) —
                # нулевой ответ не значит «кэш остыл», прежний срок ещё в
                # силе. А момент отсчёта продлевается каждым чтением (факт
                # из спецификации, раздел «Таймер кэша»), поэтому `cache_at`
                # сдвигается на каждый ответ с usage, даже без нового ведра.
                ttl = cachettl.срок(usage)
                if ttl:
                    c.cache_ttl = ttl
                # Двигаем отсчёт только по ответу, который кэша касался
                # (`ctx_now > 0`). Служебный ответ с нулевым usage кэш не
                # читал и не писал — продлевать по нему срок значит рисовать
                # человеку жизнь, которой нет; а при пустом `last_at` отсчёт
                # и вовсе уехал бы к началу эпохи.
                if ctx_now > 0 and c.last_at:
                    c.cache_at = c.last_at
                out = int(usage.get("output_tokens") or 0)
                units = (read * W_CACHE_READ + write * W_CACHE_WRITE
                         + inp * W_INPUT + out * W_OUTPUT)
                if c.last_at:
                    c.series.append((c.last_at, units, read + write + inp + out))
                # Свой счёт того же самого. Вход — весь накопленный объём
                # переписки на этом ходу: модель видит её целиком, и это ровно
                # то, за что платят на каждом вызове. Ответ — объём этого
                # сообщения. Обе цифры приблизительны и обе считаются одинаково,
                # поэтому расхождение с сервером говорит о сервере, а не о шуме.
                c.own_in += c.chars / CHARS_PER_TOKEN
                c.own_out += _text_len(msg) / CHARS_PER_TOKEN
                c.srv_in += read + write + inp
                c.srv_out += out

            for b in _blocks(msg):
                if not isinstance(b, dict) or b.get("type") != "tool_use":
                    continue
                name = str(b.get("name", "?"))
                c.tools[name] = c.tools.get(name, 0) + 1
                if name in ("Task", "Agent"):
                    c.subagent_calls += 1
                args = b.get("input")
                if isinstance(args, dict) and len(c.files) < MAX_FILES:
                    p = args.get("file_path") or args.get("notebook_path")
                    if p:
                        c.files.add(str(p))


def _parse_ts(ts: str) -> float:
    try:
        from datetime import datetime
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError):
        return 0.0


def subagents(cwd: str, sid: str, scanner: Scanner,
              projects_dir: Path = PROJECTS_DIR) -> list[dict]:
    """
    Сессии субагентов этой сессии.

    Claude Code кладёт их рядом с родительским транскриптом, в каталог
    <session-id>/subagents/. Отсюда и берём: задача — первая реплика,
    состояние — по свежести записи.
    """
    root = projects_dir / slug_for(cwd) / sid / "subagents"
    if not root.is_dir():
        return []
    out = []
    now = time.time()
    for f in sorted(root.rglob("agent-*.jsonl"))[:12]:
        try:
            st = f.stat()
        except OSError:
            continue
        age = now - st.st_mtime
        out.append({
            "id": f.stem.replace("agent-", "")[:10],
            "file": f.name,
            "task": _first_prompt(f),
            "size": st.st_size,
            "at": st.st_mtime,
            "state": "sending" if age < 5 else "thinking" if age < 30 else "idle",
            "workflow": f.parent.name if f.parent.name != "subagents" else "",
        })
    out.sort(key=lambda r: -r["at"])
    return out


_PROMPT_CACHE: dict[str, str] = {}


def _first_prompt(f: Path) -> str:
    """Задача субагента — первая реплика в его транскрипте. Читается один раз."""
    key = str(f)
    if key in _PROMPT_CACHE:
        return _PROMPT_CACHE[key]
    task = ""
    try:
        # Задача не всегда в самой первой строке: перед ней бывают вложения
        # и служебные записи. Просматриваем начало, пока не найдётся текст.
        with f.open("rb") as fh:
            for _ in range(8):
                raw = fh.readline(200_000)
                if not raw:
                    break
                try:
                    o = json.loads(raw.decode("utf-8", errors="replace"))
                except json.JSONDecodeError:
                    continue
                content = (o.get("message") or {}).get("content")
                if isinstance(content, str):
                    task = content
                elif isinstance(content, list):
                    task = " ".join(b.get("text", "") for b in content
                                    if isinstance(b, dict) and b.get("type") == "text")
                if task.strip():
                    break
    except (OSError, TypeError):
        task = ""
    task = " ".join(task.split())[:160]
    _PROMPT_CACHE[key] = task
    return task


class Index:
    """
    Снимок живых сессий, обновляемый в фоне.

    Читатели берут готовое: обход транскриптов занимает заметное время, и
    держать его внутри обработчика запроса значит подвесить весь интерфейс.
    """

    def __init__(self, period: float = 2.0) -> None:
        self.period = period
        self.scanner = Scanner()
        self._snapshot: list[dict] = []
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._started = False

    def start(self) -> None:
        if not self._started:
            self._started = True
            self._thread.start()

    def sessions(self) -> list[dict]:
        with self._lock:
            return list(self._snapshot)

    def usage_since(self, t0: float, под: Path | None = None) -> dict:
        """
        Сколько израсходовано с момента t0 по всем сессиям сразу.

        Лимит общий на аккаунт, поэтому и складываем по всем. Сессии,
        прочитанные только с хвоста, недосчитывают давнюю историю — для
        пятичасового окна это не мешает, для недельного даёт нижнюю оценку.

        `под` — только транскрипты из этого каталога. Счётчик один на оба
        движка, а лимит аккаунта Claude тратит только claude: ходы openclaude
        идут в роутер и локальные модели, и в оценке лимита им не место.
        """
        units = tokens = 0.0
        turns = 0
        partial = False
        корень = str(под).lower().rstrip("/\\") + os.sep if под else ""
        for путь, c in list(self.scanner._by_file.items()):
            if корень and not путь.lower().startswith(корень):
                continue
            partial = partial or c.partial
            for at, u, t in reversed(c.series):
                if at < t0:
                    break
                units += u
                tokens += t
                turns += 1
        return {"units": round(units), "tokens": round(tokens),
                "turns": turns, "partial": partial}

    def by_cwd(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for s in self.sessions():
            out.setdefault(s["cwd"].lower(), []).append(s)
        return out

    def _loop(self) -> None:
        while True:
            try:
                snap = self._collect()
                with self._lock:
                    self._snapshot = snap
            except Exception:
                pass  # фоновый обход не имеет права уронить сервер
            time.sleep(self.period)

    def _collect(self) -> list[dict]:
        out = []
        for agent in AGENTS:
            sess_dir = agent["home"] / "sessions"
            proj_dir = agent["home"] / "projects"
            if not sess_dir.is_dir():
                continue
            for f in sess_dir.glob("*.json"):
                try:
                    d = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                pid, sid, cwd = d.get("pid"), d.get("sessionId"), d.get("cwd")
                if not (pid and sid and cwd):
                    continue
                if not _pid_alive(int(pid), agent["mark"]):
                    continue      # запись осталась от упавшей сессии

                tr = proj_dir / slug_for(cwd) / f"{sid}.jsonl"
                stats = self.scanner.stats(tr) if tr.is_file() else Counters().as_dict()
                status = str(d.get("status") or "idle")
                out.append({
                    "pid": int(pid),
                    "sid": sid,
                    "cwd": cwd,
                    "agent": agent["name"],
                    # Тем же именем, что и везде: интерфейсу нужно знать,
                    # чем эту сессию возобновлять, а «agent» в офисе уже
                    # занято под штат.
                    "engine": agent["name"],
                    "name": d.get("name") or sid[:8],
                    "kind": d.get("kind") or "interactive",
                    "status": status,
                    "status_label": STATUS_LABEL.get(status, status),
                    "started": (d.get("startedAt") or 0) / 1000.0,
                    "updated": (d.get("updatedAt") or 0) / 1000.0,
                    "version": d.get("version") or "",
                    "stats": stats,
                    "subagents": subagents(cwd, sid, self.scanner, proj_dir),
                })
        out.sort(key=lambda s: -s["started"])
        return out


index = Index()
