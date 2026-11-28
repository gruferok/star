"""
Обнаружение проектов и того, что в них происходит прямо сейчас.

Три независимых источника, которые дополняют друг друга:
  * каталоги под настроенными корнями — то, что есть на диске;
  * реестры движков (~/.claude.json, ~/.openclaude.json) — где уже работали;
  * mtime транскриптов — то, что живо сию секунду.

Третий источник и есть ответ на «видеть в реальном времени, что работает»:
он ловит и сессии, запущенные мимо control plane, руками в терминале.
Ничего не запускает и не читает содержимое транскриптов — только метаданные,
поэтому вызывать можно хоть каждую секунду. Одно исключение — признак «был
ход модели» у свежих записей журнала (`turns.py`, см. `session_journal`):
читается с бюджетом на снимок и помнится по размеру файла.

Все три источника обходят движки одинаково: корни берутся из engines.py, и
никакой слой здесь не знает про ~/.claude отдельно. Пока знал — openclaude
писал транскрипты и память мимо приложения, и его сессий как будто не было.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

try:
    import psutil
except ImportError:                     # без него остаётся только транскрипт
    psutil = None

import engines
import turns
from archive import summary as archive_summary
from engines import slug_for  # правило слага живёт в одном месте на всё приложение

HOME = Path(os.path.expanduser("~"))
# Оставлено для тех мест, где движок ещё не выбран: умолчание — claude.
PROJECTS_DIR = engines.projects_dir(engines.DEFAULT)

# Сколько секунд без записи в транскрипт считаем «ещё говорит».
# Это про активность, а не про существование: существование определяется
# по процессу (running_sessions), и сессия, ждущая ответа пользователя,
# остаётся живой сколь угодно долго.
LIVE_WINDOW = 120.0

# Каталоги, которые почти наверняка не проекты. Не прячем насовсем —
# пользователь всё равно может скрыть или добавить в избранное вручную.
NOISE = {"hf_cache", "node_modules", "__pycache__", ".git", "venv", ".venv"}


def git_branch(path: Path) -> str | None:
    head = path / ".git" / "HEAD"
    try:
        text = head.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    if text.startswith("ref:"):
        return text.rsplit("/", 1)[-1]
    return text[:8] or None


OFFICE_DIR = ".claude/office"


def read_office(path: str) -> dict:
    """
    То, что модель объявляет о себе сама.

    Файлы, а не MCP-тулы: тул сидел бы в контексте каждой сессии, а весь
    проект строится вокруг того, что резидентный контекст и есть счёт.
    Модель правит эти файлы обычной записью, и ничего не платит за это.

    tasks.json — конкретные глобальные задачи проекта, не план работ.
    space.json — как проект показывать: имя, цвет, группа, заметка.
    """
    base = Path(path) / OFFICE_DIR
    out: dict = {"tasks": [], "space": {}, "staff": [], "knowledge": [],
                 "roles": {}, "cells": []}

    # Роли сессий: чем эта сессия занята в проекте — мейн, разведка, ревью.
    # Ключ — начало идентификатора сессии или имя субагента: сессии живут
    # дольше одного запуска, а имена Claude Code выдаёт сам.
    try:
        raw = json.loads((base / "roles.json").read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            out["roles"] = {str(k)[:64]: str(v)[:32] for k, v in list(raw.items())[:64]}
    except (OSError, json.JSONDecodeError, TypeError):
        pass

    # Штат и обязанности: кто в проекте есть и за что отвечает.
    try:
        raw = json.loads((base / "staff.json").read_text(encoding="utf-8"))
        if isinstance(raw, list):
            out["staff"] = [
                {"name": str(s.get("name", ""))[:32],
                 "role": str(s.get("role", ""))[:64],
                 "agent": str(s.get("agent", ""))[:32]}
                for s in raw[:12] if isinstance(s, dict)
            ]
    except (OSError, json.JSONDecodeError, TypeError):
        pass

    # Оглавление хранилища: заголовки разделов, чтобы найти нужное,
    # не вытаскивая содержимое в контекст.
    kdir = base / "knowledge"
    if kdir.is_dir():
        for f in sorted(kdir.glob("*.md"))[:40]:
            try:
                first = f.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
            except OSError:
                continue
            out["knowledge"].append({
                "file": f.name,
                "title": first.lstrip("# ").strip()[:80] or f.stem,
                "size": f.stat().st_size,
            })

    try:
        raw = json.loads((base / "tasks.json").read_text(encoding="utf-8"))
        if isinstance(raw, list):
            # Держим ровно то, что рисуется, и режем длину: карта не место
            # для полотен, а доверять длине строки из файла нельзя.
            out["tasks"] = [
                {
                    "title": str(t.get("title", ""))[:120],
                    "status": str(t.get("status", "open"))[:20],
                    "weight": max(0, min(5, int(t.get("weight", 1) or 1))),
                }
                for t in raw[:40] if isinstance(t, dict)
            ]
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass

    try:
        sp = json.loads((base / "space.json").read_text(encoding="utf-8"))
        if isinstance(sp, dict):
            out["space"] = {
                "label": str(sp.get("label", ""))[:40],
                "group": str(sp.get("group", ""))[:40],
                "accent": str(sp.get("accent", ""))[:16],
                "note": str(sp.get("note", ""))[:200],
                # Вид ячейки задаёт сама модель. Значения проверяются здесь,
                # а не в рисовальщике: чужой файл не должен приводить к
                # неизвестному состоянию интерфейса.
                "shape": (str(sp.get("shape", "hex"))
                          if sp.get("shape") in ("hex", "round", "square") else "hex"),
            }
            out["cells"] = _read_cells(sp.get("cells"))
    except (OSError, json.JSONDecodeError, TypeError):
        pass

    # «Поставленные задачи» человека (KILLER §4.2, app/assigned.py): для
    # ячейки карты — числа и первые строки пунктов, а не файл целиком.
    try:
        import assigned
        out["assigned"] = assigned.сводка_проекта(path)
    except Exception:
        out["assigned"] = None

    return out


BLOCK_KINDS = ("rows", "list", "gauge", "text")


def _read_cells(raw: object) -> list:
    """
    Свои ячейки офиса: модель дописывает к сросту то, что считает нужным.

    Содержимое объявляется, а не программируется: набор блоков ограничен, и
    любое поле обрезается по длине. Так модель распоряжается своим
    пространством, но не может ни сломать раскладку, ни выполнить код.
    """
    if not isinstance(raw, list):
        return []
    cells = []
    for item in raw[:6]:
        if not isinstance(item, dict):
            continue
        blocks = []
        for b in (item.get("blocks") or [])[:6]:
            if not isinstance(b, dict) or b.get("type") not in BLOCK_KINDS:
                continue
            kind = b["type"]
            out_b: dict = {"type": kind, "label": str(b.get("label", ""))[:40]}
            if kind == "rows":
                out_b["rows"] = [[str(r[0])[:24], str(r[1])[:24]]
                                 for r in (b.get("rows") or [])[:6]
                                 if isinstance(r, (list, tuple)) and len(r) >= 2]
            elif kind == "list":
                out_b["items"] = [str(i)[:60] for i in (b.get("items") or [])[:6]]
            elif kind == "gauge":
                try:
                    out_b["value"] = max(0.0, min(100.0, float(b.get("value", 0))))
                except (TypeError, ValueError):
                    out_b["value"] = 0.0
            else:
                out_b["text"] = str(b.get("text", ""))[:280]
            blocks.append(out_b)
        at = item.get("at")
        cells.append({
            "id": str(item.get("id", ""))[:32] or f"cell{len(cells)}",
            "title": str(item.get("title", ""))[:32],
            "kicker": str(item.get("kicker", "своя ячейка"))[:32],
            "color": str(item.get("color", ""))[:16],
            "at": [int(at[0]), int(at[1])] if (isinstance(at, (list, tuple))
                  and len(at) == 2 and all(isinstance(v, (int, float)) for v in at)) else None,
            "blocks": blocks,
        })
    return cells


@dataclass
class ProjectInfo:
    path: str
    name: str
    sources: set[str] = field(default_factory=set)
    branch: str | None = None
    sessions_total: int = 0
    live_sessions: int = 0
    last_activity: float | None = None
    tasks: list = field(default_factory=list)
    space: dict = field(default_factory=dict)
    archive: dict = field(default_factory=dict)
    staff: list = field(default_factory=list)
    knowledge: list = field(default_factory=list)
    journal: list = field(default_factory=list)
    procs: list = field(default_factory=list)
    roles: dict = field(default_factory=dict)
    cells: list = field(default_factory=list)
    memory: dict = field(default_factory=dict)
    assigned: dict | None = None

    @property
    def live(self) -> bool:
        # Процесс — главное; свежий транскрипт оставлен запасным признаком
        # на случай, когда процессы недоступны (нет psutil, сессия в WSL).
        return bool(self.procs) or self.live_sessions > 0

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "name": self.name,
            "sources": sorted(self.sources),
            "branch": self.branch,
            "sessions_total": self.sessions_total,
            "live_sessions": self.live_sessions,
            "last_activity": self.last_activity,
            "live": self.live,
            "tasks": self.tasks,
            "space": self.space,
            "archive": self.archive,
            "staff": self.staff,
            "knowledge": self.knowledge,
            "journal": self.journal,
            "procs": self.procs,
            "roles": self.roles,
            "cells": self.cells,
            "memory": self.memory,
            "assigned": self.assigned,
        }


MEM_TYPE = re.compile(r"^\s*type:\s*(\w+)", re.MULTILINE)
MEM_DESC = re.compile(r"^\s*description:\s*(.+)$", re.MULTILINE)


def read_memory(path: str) -> dict:
    """
    Постоянная память проекта — та, что живёт рядом с транскриптами и
    подтягивается в каждую сессию этого каталога.

    Она общая на всю директорию и переживает и compact, и clear, поэтому её
    состояние стоит видеть отдельно: разрастание памяти — это постоянная
    надбавка к резидентному контексту каждой сессии, то есть к счёту.
    Читаем только заголовки: содержимое достаётся по требованию.

    Память у каждого движка своя: сессия openclaude не видит записей claude и
    наоборот. Поэтому записи сводятся в один список, но каждая помнит движок —
    иначе удаление стёрло бы не тот файл, а счётчик показывал бы сумму двух
    надбавок как одну.

    Обход — `os.scandir`, и читается только голова файла. Эта функция идёт
    на каждый проект на каждый снимок состояния; на живой машине это 366
    файлов памяти раз в две секунды. `glob` + `stat` на каждый — лишний
    вызов на файл (см. `transcript_index`), а `read_text` целиком ради
    первых 1200 знаков — лишние полтора мегабайта с диска за проход.
    """
    out = {"count": 0, "bytes": 0, "index_bytes": 0, "index_lines": 0,
           "types": {}, "last_at": None, "files": []}
    for eng, _root in engines.roots():
        d = engines.projects_dir(eng) / slug_for(path) / "memory"
        try:
            with os.scandir(d) as листинг:
                # По имени, как прежний `sorted(glob)`: при равном времени
                # порядок записей остаётся тем же, что и был.
                файлы = sorted(
                    (f for f in листинг
                     if f.name.lower().endswith(".md") and f.is_file()),
                    key=lambda f: f.name)
        except OSError:
            # Каталога памяти нет — обычное дело, у большинства проектов её
            # нет вовсе. Прежний `is_dir()` давал тот же пропуск.
            continue
        for f in файлы:
            try:
                st = f.stat()
                with open(f.path, encoding="utf-8", errors="replace") as h:
                    head = h.read(1200)
            except OSError:
                continue
            if f.name.upper() == "MEMORY.MD":
                out["index_bytes"] += st.st_size
                out["index_lines"] += sum(
                    1 for ln in head.splitlines() if ln.strip().startswith("-"))
                continue
            kind = (MEM_TYPE.search(head) or [None, "прочее"])[1]
            desc = (MEM_DESC.search(head) or [None, ""])[1].strip()
            out["files"].append({
                "file": f.name, "type": kind, "size": st.st_size, "at": st.st_mtime,
                "title": desc[:120] or f.name[:-len(".md")], "engine": eng,
            })
            out["count"] += 1
            out["bytes"] += st.st_size
            out["types"][kind] = out["types"].get(kind, 0) + 1
            out["last_at"] = max(out["last_at"] or 0, st.st_mtime)
    out["files"].sort(key=lambda r: -r["at"])
    return out


def transcript_index() -> dict[str, list[dict]]:
    """
    Один проход по корням всех движков: слаг -> записи транскриптов.

    Проход именно один. Раньше корень обходился целиком ради счётчиков
    активности, а потом журнал каждого проекта заново глобал свой каталог —
    то есть те же файлы опрашивались дважды. С двумя движками это стало
    заметно на холодном старте, где кеш каталогов ещё пуст.

    Читаются только метаданные, содержимое — по требованию: журнал не должен
    сам стать тем, чего мы избегаем.

    Обход — `os.scandir`, а не `glob` + `stat`. На Windows размер и время
    файла приходят вместе с листингом каталога, и `entry.stat()` их отдаёт
    без второго обращения к диску; `Path.stat()` на каждый файл — это
    отдельный вызов на каждый из тысяч транскриптов. Замерено 2026-09-20 на
    3 700 транскриптах: 206 мс против 14 мс за проход, а проход идёт на
    каждый снимок состояния — раз в две секунды.
    """
    now = time.time()
    out: dict[str, list[dict]] = {}
    for eng, _root in engines.roots():
        root = engines.projects_dir(eng)
        if not root.is_dir():
            continue
        with os.scandir(root) as каталоги:
            for entry in каталоги:
                if not entry.is_dir():
                    continue
                rows = out.setdefault(entry.name, [])
                with os.scandir(entry.path) as файлы:
                    for f in файлы:
                        if not f.name.endswith(".jsonl") or not f.is_file():
                            continue
                        try:
                            st = f.stat()
                        except OSError:
                            continue
                        stem = f.name[:-len(".jsonl")]
                        rows.append({
                            "id": stem[:8],
                            "full_id": stem,
                            "engine": eng,
                            "size": st.st_size,
                            "at": st.st_mtime,
                            "live": (now - st.st_mtime) <= LIVE_WINDOW,
                        })
    for rows in out.values():
        rows.sort(key=lambda r: -r["at"])
    return out


def session_journal(path: str, limit: int = 60,
                    index: dict[str, list[dict]] | None = None,
                    budget: list[int] | None = None) -> list[dict]:
    """
    Журнал сессий проекта: и живые, и давно закрытые.

    Транскрипт остаётся на диске после compact и clear, поэтому из него можно
    достать содержимое любой прошлой сессии — включая сессии субагентов.

    Записи обоих движков лежат в одном списке, и каждая помнит, чья она.
    Без этого поднять сессию openclaude было нечем: кнопка звала claude,
    а тот про чужой идентификатор ничего не знает и падает.

    `turn` — был ли в переписке ход модели (`turns.py`): у свежих записей
    `True`/`False`, у старших и не дочитанных за этот снимок — `None`. Это
    единственное место модуля, где читается содержимое транскриптов, и
    читается оно с бюджетом `budget` (байт на весь снимок, общий на все
    проекты) и с памятью по размеру файла: повторный снимок файлы, где ответ
    уже есть, не открывает.
    """
    idx = transcript_index() if index is None else index
    slug = slug_for(path)
    rows = idx.get(slug, [])[:limit]
    turns.пометить({eng: str(engines.projects_dir(eng)) for eng in engines.NAMES},
                   slug, rows, budget)
    return rows


# Сколько раз подряд не вышло взять у системы перечень процессов. Модуль этот
# — чистые данные, и печатать ему вообще-то не положено; исключение сделано
# ровно на один случай. Молчаливое вырождение здесь неотличимо от «сессий нет»:
# карта пустеет, а причина — временная нехватка ресурсов у системы, и без
# строчки в журнале искать её будут в разборе транскриптов.
_обходов_мимо = [0]


def _обход_не_вышел(exc: BaseException) -> None:
    _обходов_мимо[0] += 1
    if _обходов_мимо[0] == 1 or _обходов_мимо[0] % 50 == 0:
        print(f"⚠ не взять перечень процессов ({exc}); снимок пойдёт без живых "
              f"процессов, всего таких раз: {_обходов_мимо[0]}", flush=True)


def running_sessions() -> dict[str, list[dict]]:
    """
    Живые процессы движков, разложенные по рабочим каталогам.

    Это единственный точный ответ на вопрос «сессия есть». Транскрипт отвечает
    только на «когда она в последний раз что-то сказала», и сессия, ждущая
    ответа пользователя, по нему неотличима от закрытой. Из-за этого пять
    работавших сессий показывались мёртвыми, а приложение предлагало поднять
    вторую поверх работающей.

    Опознание идёт по всей командной строке, а не по имени файла в её начале:
    openclaude запускается как `node ...\\@gitlawb\\openclaude\\bin\\openclaude`,
    и проверка «первый аргумент оканчивается на claude.exe» его не видела.

    Из цепочки процессов остаётся только последний. openclaude поднимается
    через два-три звена (шим npm, затем node с увеличенной кучей), и все они
    несут «openclaude» в командной строке — без этого отсева одна сессия
    показывалась на карте тремя. Проверено: оставшиеся pid в точности
    совпадают с теми, что движок записал себе в sessions/<pid>.json.
    """
    out: dict[str, list[dict]] = {}
    if psutil is None:
        return out
    found = []
    # ppid здесь намеренно не запрашивается: в списке атрибутов он стоит
    # три секунды на первом обходе — psutil берёт его отдельным вызовом на
    # каждый из четырёхсот с лишним процессов. Нужен же он у одиннадцати,
    # поэтому спрашивается точечно, уже после отбора.
    #
    # Внешний `try` — не перестраховка. Сам перечень процессов у Windows тоже
    # бывает не взять: 28 августа 2026 машина упёрлась в предел коммита (его
    # выел чужой процесс), и `psutil.process_iter` упал ещё до первого витка
    # цикла с «WinError 8, недостаточно ресурсов памяти». Отказ поднялся через
    # `discover` в `build_state` и обрушил весь снимок состояния — то есть
    # панель и телефон разом ослепли из-за одной временной беды системы.
    # Сессии в снимке есть и помимо процессов (транскрипты, супервизор), и
    # неполный снимок несравнимо лучше отсутствующего.
    try:
        перечень = list(psutil.process_iter(["pid", "cmdline", "create_time"]))
    except (psutil.Error, OSError) as exc:
        _обход_не_вышел(exc)
        return out
    for p in перечень:
        try:
            cmd = p.info["cmdline"] or []
            if not cmd:
                continue
            eng = engines.detect(" ".join(cmd).lower())
            if eng is None:
                continue
            cwd = p.cwd()
            ppid = p.ppid()
        except (psutil.Error, OSError, TypeError):
            continue  # процесс умер между перечислением и опросом, либо чужой
        found.append((p.info, ppid, eng, str(Path(cwd))))

    parents = {ppid for _, ppid, _, _ in found}
    for info, _ppid, eng, real in found:
        if info["pid"] in parents:
            continue          # это звено цепочки, сессия живёт ниже
        out.setdefault(real.lower(), []).append({
            "pid": info["pid"],
            "started": info["create_time"],
            "args": (info["cmdline"] or [])[1:],
            "engine": eng,
            "cwd": real,          # с исходным регистром: ключ приведён к нижнему
        })
    for rows in out.values():
        rows.sort(key=lambda r: -r["started"])
    return out


def transcript_activity(index: dict[str, list[dict]] | None = None
                        ) -> dict[str, tuple[int, int, float]]:
    """
    slug -> (всего сессий, живых сейчас, время последней записи).

    Слаг у движков одинаковый, поэтому счётчики одного проекта складываются:
    для карты «сколько всего работало в этом каталоге» — это одно число,
    независимо от того, чем именно сессию поднимали.
    """
    idx = transcript_index() if index is None else index
    out: dict[str, tuple[int, int, float]] = {}
    for slug, rows in idx.items():
        if not rows:
            continue
        out[slug] = (len(rows),
                     sum(1 for r in rows if r["live"]),
                     max(r["at"] for r in rows))
    return out


def registry_paths() -> list[str]:
    """Проекты, которые движки уже видели. Битые и несуществующие отсеиваем."""
    paths = []
    for eng in engines.ENGINES.values():
        try:
            data = json.loads(eng["registry"].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for raw in (data.get("projects") or {}):
            try:
                p = Path(raw)
                if p.is_dir():
                    paths.append(str(p.resolve()))
            except OSError:
                continue
    return paths


def scan_roots(roots: list[str]) -> list[str]:
    found = []
    for root in roots:
        rp = Path(root)
        if not rp.is_dir():
            continue
        for child in rp.iterdir():
            try:
                if child.is_dir() and child.name not in NOISE and not child.name.startswith("."):
                    found.append(str(child.resolve()))
            except OSError:
                continue
    return found


def discover(roots: list[str], extra: list[str] | None = None) -> list[ProjectInfo]:
    """
    Свести источники в один список. Ключ — нормализованный путь.

    extra — каталоги, которые обязаны попасть в парк независимо от корней и
    реестра: сейчас это офис оркестратора, лежащий внутри самого приложения.
    """
    merged: dict[str, ProjectInfo] = {}

    def touch(path: str, source: str) -> ProjectInfo:
        key = path.lower()
        info = merged.get(key)
        if info is None:
            info = ProjectInfo(path=path, name=Path(path).name or path)
            merged[key] = info
        info.sources.add(source)
        return info

    for p in scan_roots(roots):
        touch(p, "scan")
    for p in registry_paths():
        touch(p, "registry")
    for p in extra or []:
        if Path(p).is_dir():
            touch(str(Path(p).resolve()), "config")

    # Корни движков обходятся ровно один раз на снимок: и счётчики
    # активности, и журналы всех проектов берутся из этого прохода.
    index = transcript_index()
    activity = transcript_activity(index)
    procs = running_sessions()
    # Бюджет чтения на признак «был ход модели» — один на весь снимок.
    budget = [turns.БЮДЖЕТ]
    # Процесс мог работать в каталоге, которого нет ни в корнях, ни в реестре.
    # Терять живую сессию из-за этого нельзя — добавляем её проект.
    for key, rows in procs.items():
        if key not in merged:
            touch(rows[0]["cwd"], "process")

    for info in merged.values():
        info.procs = procs.get(info.path.lower(), [])
        stats = activity.get(slug_for(info.path))
        if stats:
            info.sessions_total, info.live_sessions, info.last_activity = stats
        info.branch = git_branch(Path(info.path))
        office = read_office(info.path)
        info.tasks = office["tasks"]
        info.space = office["space"]
        info.staff = office["staff"]
        info.knowledge = office["knowledge"]
        info.roles = office["roles"]
        info.cells = office["cells"]
        info.assigned = office.get("assigned")
        info.archive = archive_summary(info.path)
        info.journal = session_journal(info.path, index=index, budget=budget)
        info.memory = read_memory(info.path)

    return sorted(
        merged.values(),
        key=lambda i: (not i.live, -(i.last_activity or 0), i.name.lower()),
    )
