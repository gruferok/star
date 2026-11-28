"""
Состояние балансировщика ключей, на котором работает openclaude.

Зачем это здесь. openclaude ходит не в Anthropic, а в локальный роутер
(C:\\ULTRAAPI\\API.py), который раздаёт запросы по free-tier ключам Google.
Значит у парка есть второй лимит, никак не связанный с лимитом аккаунта:
когда ключи выгорают, сессии openclaude начинают падать в 429 — и по проценту
пятичасового окна этого не видно вовсе.

Настройки роутера приложение не трогает: перезагрузку конфигурации он делает
сам, раз в тридцать секунд, и лезть туда значило бы спорить с ним за один
файл. А вот поднять его, когда он не отвечает, приложение умеет и делает
само — без роутера сессии openclaude не работают вовсе, и ждать человека тут
нечего. Поднятый процесс отсоединён: он переживает перезапуск приложения,
как пережил бы его роутер, запущенный руками.

Снять можно только тот роутер, который поднимали отсюда. Чужой процесс
приложению не принадлежит, и убивать его оно не вправе.

Ходим через сервер, а не из браузера напрямую: роутер слушает 0.0.0.0 и
токена не спрашивает, поэтому пускать в него страницу — значит раздать
доступ к нему всем, кто дотянулся до вкладки. Ключи роутер отдаёт уже
замаскированными, и снимать маску мы не пытаемся.
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import gpu

DEFAULT_URL = "http://127.0.0.1:7005"
TIMEOUT = 4.0

# Сколько ждать между попытками поднять роутер. Он встаёт секунды, а цикл
# опроса ходит каждые две с половиной — без задержки попытки наслаивались бы.
LAUNCH_COOLDOWN = 25.0

# Роутер отсоединяется от приложения: он живёт своей жизнью и не должен
# умирать вместе с ним. На не-Windows флага нет, и это не ошибка.
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0) | \
           getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

# Что за бэкенд перед нами. Роутер называет семейство сам — полем family в
# /health, — и это единственный надёжный источник: по имени модели озвучку от
# распознавания не отличить, а следующая модель может называться как угодно.
# Разбор по имени остался запасным путём: роутер обновляют отдельно от панели,
# и до его перезапуска поля family в ответе ещё нет.
KIND_TEXT, KIND_TTS, KIND_AGENT = "текст", "озвучка", "агент"
KIND_STT, KIND_EMBED, KIND_LOCAL = "распознавание", "векторы", "локальные"
KIND_REMOTE = "внешние"

# Порядок категорий на странице. Задан явно, а не выведен из данных: сверху то,
# на чём живут сессии, внизу то, что зовут руками и изредка.
KIND_ORDER = [KIND_TEXT, KIND_TTS, KIND_STT, KIND_EMBED, KIND_AGENT, KIND_LOCAL,
              KIND_REMOTE]

# Во сколько токенов обходится один запрос настоящей сессии openclaude:
# системный промпт плюс описания инструментов. Замерено по логу роутера —
# около 22 тысяч. Модель, которая столько за раз не берёт, для сессии
# непригодна, каким бы щедрым ни был её суточный лимит.
SESSION_TOKENS = 24_000


def _get(url: str, path: str) -> dict:
    req = urllib.request.Request(url.rstrip("/") + path,
                                 headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def _kind(b: dict, text_models: set[str]) -> str:
    family = (b.get("family") or "").strip()
    if family:
        return family
    model = b.get("model", "")
    if model in text_models:
        return KIND_TEXT
    return KIND_TTS if "tts" in model.lower() else KIND_AGENT


def secs_until_reset() -> float:
    """
    Сколько до сброса суточных квот.

    Google сбрасывает их в полночь по тихоокеанскому времени. Ключ, выбравший
    суточный лимит, освободится именно тогда — а не через минуту, как при
    упоре в RPM. Разницу между «подожди минуту» и «подожди до утра» человек
    обязан видеть, поэтому она и считается отдельно.
    """
    try:
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:
        now = datetime.now(timezone(timedelta(hours=-8)))
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0,
                                                 microsecond=0)
    return (midnight - now).total_seconds()


def snapshot(url: str = DEFAULT_URL) -> dict:
    """
    Один срез роутера: модели, ключи, остатки.

    Недоступный роутер — обычное состояние, а не ошибка приложения: его
    запускает и останавливает человек. Поэтому недоступность возвращается
    как факт со своим текстом, и страница показывает именно это, а не пустоту.
    """
    try:
        health = _get(url, "/health")
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "url": url, "at": time.time(),
                "error": f"роутер не отвечает: {exc}"}

    text_models: set[str] = set()
    settings: dict = {}
    try:
        cfg = _get(url, "/config")
        text_models = {b.get("model") for b in cfg.get("google_backends") or []}
        settings = cfg.get("settings") or {}
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
        pass    # без /config останется только разбивка по имени модели

    reset_in = secs_until_reset()
    models = []
    for b in health.get("google_backends") or []:
        keys = b.get("keys") or []
        stats = b.get("stats") or {}
        free = [k for k in keys if k.get("status") == "ok"]
        # Ключ, выбравший суточную квоту, ждёт до полуночи по тихоокеанскому,
        # а не «пока остынет». Роутер срока не называет — считаем его сами.
        spent = [k for k in keys if k.get("status") == "spent"]
        for k in spent:
            k["free_in"] = reset_in
        # Когда освободится хоть один ключ. Ноль означает «прямо сейчас»,
        # None — что свободных нет и ни один не назвал срока.
        waits = [k.get("free_in") or 0.0 for k in keys]
        rpd_limit = sum(k.get("rpd_limit") or 0 for k in keys)
        models.append({
            "model": b.get("model", "?"),
            "kind": _kind(b, text_models),
            # Работает минутами и опрашивается по id, а не отвечает сразу.
            # Показывать это важно: на такой модели ожидание в четверть часа —
            # норма, а не признак того, что что-то зависло.
            "background": bool(b.get("background")),
            "priority": b.get("priority", 0),
            "enabled": bool(b.get("enabled")),
            "cooldown": b.get("model_cooldown_sec") or 0.0,
            "ok": stats.get("ok", 0),
            "err_429": stats.get("err_429", 0),
            "err_5xx": stats.get("err_5xx", 0),
            "err_403": stats.get("err_403", 0),
            "keys_total": len(keys),
            "keys_free": len(free),
            "keys_spent": len(spent),
            "max_input": b.get("max_input_tokens") or 0,
            # Потянет ли модель настоящую сессию. Один запрос openclaude — это
            # системный промпт плюс описания инструментов, замерено ~22 тысячи
            # токенов. У gemma предел 16 тысяч (её минутный лимит токенов), и
            # при огромной суточной квоте она такую сессию не берёт вовсе.
            "fits_session": (b.get("max_input_tokens") or 0) >= SESSION_TOKENS,
            # Суммарный запас запросов в минуту: столько сейчас можно сделать,
            # не упершись в RPM. Процент лимита такого не говорит.
            "rpm_used": sum(k.get("rpm_used") or 0 for k in keys),
            "rpm_limit": sum(k.get("rpm_limit") or 0 for k in keys),
            # Суточный запас. На free tier это главный лимит: у flash-моделей
            # двадцать запросов в сутки на ключ, и выбрать их можно за минуту,
            # ни разу не задев минутный. Ноль в пределе — «сколько, не знаем».
            "rpd_used": sum(k.get("rpd_used") or 0 for k in keys),
            "rpd_limit": rpd_limit,
            "rpd_left": (max(0, rpd_limit - sum(k.get("rpd_used") or 0 for k in keys))
                         if rpd_limit else None),
            "free_in": min(waits) if waits else None,
            "keys": keys,
        })

    # Локальные модели Ollama. Роутер узнаёт их список у самой Ollama, поэтому
    # здесь ничего не объявляется: что установлено, то и появится.
    #
    # Они устроены иначе, чем модели за ключами: квот нет вовсе, ждать нечего,
    # и «свободных ключей» у них тоже нет. Чтобы общий интерфейс не пришлось
    # раздваивать, поля заполняются так, будто ключ один и он свободен, а
    # отличие несёт признак local — по нему и подписи, и подсчёты решают, что
    # с ними делать.
    oll = health.get("ollama") or {}
    for m in (oll.get("models") or []):
        # Роутер отдаёт список объектами; строки остались от прежней версии,
        # и ронять из-за них снимок не за что.
        name = m["name"] if isinstance(m, dict) else str(m)
        # num_ctx_used — то, с чем модель работает на самом деле: в роутере
        # контекст можно задать руками, и тогда её собственный num_ctx уже не
        # важен. Показывать надо действующее число, иначе оно разойдётся с тем,
        # что уходит в запрос.
        ctx = (int(m.get("num_ctx_used") or m.get("num_ctx") or 0)
               if isinstance(m, dict) else 0)
        models.append({
            "model": name,
            # Своя категория, а не «текст»: у локальной модели нет ни ключей,
            # ни квот, и в общем списке с ними она читается как модель, у
            # которой всё кончилось. Роутер сам на них не уходит — их зовут
            # руками, и в подсчёт парка они по-прежнему не входят.
            "kind": KIND_LOCAL,
            "local": True,
            # Ниже всех по приоритету: роутер сам на них не уходит, их
            # выбирают руками.
            "priority": 999,
            "enabled": True,
            "cooldown": 0.0,
            "ok": 0, "err_429": 0, "err_5xx": 0, "err_403": 0,
            "keys_total": 1,
            # Всегда «свободна»: занятость локальной модели — это очередь на
            # секунды, а не выгоревшая квота. Пропади она на это время из
            # списка выбора, человек решил бы, что её больше нет.
            "keys_free": 1,
            "keys_spent": 0,
            "busy": bool(oll.get("busy")),
            # Предел входа у локальной модели задаётся её же настройкой
            # num_ctx, и он бывает мал: у здешних моделей 16 384 и 4 096 при
            # запросе сессии около 22 000. Причём Ollama не отказывает, а молча
            # обрезает начало разговора — это хуже отказа, потому что заметно
            # не сразу. Поэтому правило то же, что и для gemma.
            "max_input": ctx,
            "fits_session": ctx >= SESSION_TOKENS,
            # Задан ли контекст руками в настройках роутера. Видно в подписи:
            # число, выставленное человеком, и число из самой модели — разные
            # вещи, и путать их не стоит.
            "ctx_set": bool(isinstance(m, dict) and m.get("override")),
            "rpm_used": 0, "rpm_limit": 0,
            "rpd_used": 0, "rpd_limit": 0, "rpd_left": None,
            "free_in": 0.0,
            "keys": [],
            # Тип KV-кэша, с которым роутер поведёт эту модель. Старый роутер
            # поля не отдаёт — тогда f16, как оно и есть без настройки.
            "kv_cache": (str(m.get("kv_cache") or "f16") if isinstance(m, dict) else "f16"),
            # Под какие типы кэша у модели есть замеры: кнопка без замеров
            # должна выглядеть иначе, чем кнопка с известной ценой.
            "kv_known": gpu.known_kv(name),
            # Цена контекста: сколько слоёв уедет в оперативную память, во
            # сколько раз это замедлит модель и сколько памяти займёт. Ollama
            # об этом молчит — она просто становится медленной. Замеры свои у
            # каждого типа кэша: квантованный вдвое меньше, и предел другой.
            "gpu": gpu.estimate(name, ctx,
                                (str(m.get("kv_cache") or "f16") if isinstance(m, dict) else "f16")),
        })

    # Модели чужих серверов (remote_backends роутера, с 2026-09-24). Как и
    # локальные, они без ключей и квот, и роутер сам на них не уходит — их
    # называют по имени. Зато у них есть дорога (прокси, через который только и
    # можно идти) и очередь на сервере, и именно это надо видеть: отказ такого
    # сервера — это его окно работы или замеры, а не выгоревшая квота.
    # Счётчики ok/errors роутер ведёт на сервер, а не на модель.
    for s in health.get("remote") or []:
        if not isinstance(s, dict) or not s.get("enabled", True):
            continue
        for name, ctx in (s.get("models") or {}).items():
            ctx = int(ctx or 0)
            models.append({
                "model": name,
                "kind": KIND_REMOTE,
                "remote": True,
                "server": s.get("name", ""),
                "proxy": s.get("proxy", ""),
                "road_error": s.get("road_error", ""),
                "note": s.get("note", ""),
                "priority": 998,
                "enabled": True,
                "cooldown": 0.0,
                "ok": s.get("ok", 0), "err_429": 0, "err_5xx": 0, "err_403": 0,
                "errors": s.get("errors", 0),
                "last_error": s.get("last_error", ""),
                "last_error_at": s.get("last_error_at"),
                "last_ok_at": s.get("last_ok_at"),
                "keys_total": 1, "keys_free": 1, "keys_spent": 0,
                "busy": bool(s.get("busy")),
                "max_input": ctx,
                "fits_session": ctx >= SESSION_TOKENS,
                "max_output": s.get("max_output_tokens") or 0,
                "rpm_used": 0, "rpm_limit": 0,
                "rpd_used": 0, "rpd_limit": 0, "rpd_left": None,
                "free_in": 0.0,
                "keys": [],
            })

    # Порядок как у роутера: внутри категории — сверху то, что он пробует
    # первым. Сами категории идут в заданном порядке, а не в том, в каком
    # пришли: список читают глазами, и он не должен перетасовываться от того,
    # что у какой-то модели сменился приоритет.
    def _cat(m: dict) -> int:
        return KIND_ORDER.index(m["kind"]) if m["kind"] in KIND_ORDER else len(KIND_ORDER)
    models.sort(key=lambda m: (_cat(m), m["priority"], m["model"]))
    # Сводка — только про модели за ключами: у локальных нет ни квоты, ни
    # ключей, и их нули в сумме означали бы «лимит есть, просто нулевой».
    live = [m for m in models
            if m["kind"] == KIND_TEXT and m["enabled"] and not m.get("local")]
    for m in models:
        m["current"] = False
    cur_text = pick(models, KIND_TEXT)
    cur_tts = pick(models, KIND_TTS)
    for m in (cur_text, cur_tts):
        if m:
            m["current"] = True
    return {
        "ok": True,
        "url": url,
        "at": time.time(),
        "requests_served": health.get("requests_served", 0),
        "config_path": health.get("config_path", ""),
        "ollama": health.get("ollama") or {},
        "settings": settings,
        "models": models,
        # Кто ответит на следующий запрос. Это и есть настоящий текущий
        # лимит: проценты аккаунта про роутер не знают ничего.
        "text": brief(cur_text),
        "tts": brief(cur_tts),
        "reset_in": reset_in,
        # Сводка по текстовым моделям: именно на них живёт openclaude.
        "totals": {
            "models_enabled": len(live),
            "models_usable": len([m for m in live if m["keys_free"]]),
            "keys_free": sum(m["keys_free"] for m in live),
            "keys_total": sum(m["keys_total"] for m in live),
            "rpm_used": sum(m["rpm_used"] for m in live),
            "rpm_limit": sum(m["rpm_limit"] for m in live),
            # Главная цифра парка: сколько запросов к openclaude ещё можно
            # сделать сегодня, сложив всё, что известно по всем моделям.
            "rpd_used": sum(m["rpd_used"] for m in live),
            "rpd_limit": sum(m["rpd_limit"] for m in live),
            "rpd_left": sum(m["rpd_left"] or 0 for m in live),
            # Модели без объявленного суточного предела: их остаток неизвестен,
            # и складывать его с известным нельзя — иначе сумма соврёт.
            "rpd_unknown": len([m for m in live if not m["rpd_limit"]]),
            "burned": len([m for m in live if not m["keys_free"]]),
        },
    }


def pick(models: list[dict], kind: str) -> dict | None:
    """
    Модель, которая ответит на следующий запрос этого рода.

    Правило то же, каким живёт сам роутер: перебор по приоритету сверху вниз,
    берётся первая включённая, не остывающая и со свободным ключом. Когда
    квота верхней кончается, она просто перестаёт подходить, и текущей
    становится следующая — ровно это и должно быть видно наверху.

    Если свободных нет ни у кого, возвращается та, что освободится раньше
    прочих: пустое место сказало бы «моделей нет», хотя они есть и ждут.
    """
    # Локальные сюда не идут: роутер сам на них не переключается, их называют
    # прямо. Иначе в статус-баре «отвечает сейчас» показывало бы модель, к
    # которой ни один запрос не пойдёт.
    rows = [m for m in models
            if m["kind"] == kind and m["enabled"]
            and not m.get("local") and not m.get("remote")]
    if not rows:
        return None
    rows.sort(key=lambda m: (m["priority"], m["model"]))
    for m in rows:
        if m["keys_free"] and not m["cooldown"]:
            return m
    return min(rows, key=lambda m: (m["free_in"] if m["free_in"] is not None
                                    else float("inf")))


def brief(m: dict | None) -> dict:
    """Короткая выжимка для статус-бара: что за модель и сколько у неё осталось."""
    if m is None:
        return {"model": "", "ready": False}
    return {
        "model": m["model"],
        "kind": m["kind"],
        "priority": m["priority"],
        # ready — «на ней прямо сейчас можно работать», а не «она существует».
        "ready": bool(m["keys_free"]) and not m["cooldown"],
        "keys_free": m["keys_free"],
        "keys_total": m["keys_total"],
        "keys_spent": m["keys_spent"],
        "rpm_used": m["rpm_used"],
        "rpm_limit": m["rpm_limit"],
        "rpd_used": m["rpd_used"],
        "rpd_limit": m["rpd_limit"],
        "rpd_left": m["rpd_left"],
        "free_in": m["free_in"],
        "err_429": m["err_429"],
    }


class Watch:
    """
    Фоновый опрос роутера.

    Из снимка состояния роутер дёргать нельзя: снимок собирается в цикле
    событий, по которому идут все терминалы, а поход в сеть его останавливает.
    Поэтому опрос живёт в своём потоке, а наружу отдаётся последний известный
    ответ — точно так же, как это сделано для обхода живых сессий.
    """

    def __init__(self, url: str = DEFAULT_URL, period: float = 2.5,
                 command: list[str] | None = None, cwd: str = "",
                 autostart: bool = True, log: str = ""):
        self.url = url
        self.period = period
        # Чем поднимать роутер, если он лежит. В настройках, а не в коде:
        # на другой машине его может не быть вовсе.
        self.command = list(command or [])
        self.cwd = cwd
        self.autostart = autostart
        self.log = log
        self._lock = threading.Lock()
        self._snap: dict = {"ok": False, "url": url, "at": 0.0,
                            "error": "роутер ещё не опрошен"}
        self._thread: threading.Thread | None = None
        self._proc = None
        self._last_try = 0.0
        self._note = ""       # чем кончилась последняя попытка подъёма

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # --- подъём ------------------------------------------------------------

    def can_launch(self) -> bool:
        return bool(self.command) and Path(self.cwd or ".").is_dir()

    def launch(self, why: str = "вручную") -> dict:
        """
        Поднять роутер.

        Процесс отсоединяется намеренно: роутер живёт своей жизнью и не должен
        умирать вместе с приложением, как умирают управляемые сессии. Человек
        запускает его так же — из своего терминала, и переживший перезапуск
        роутер ничем от такого не отличается.

        Второй экземпляр завести нельзя: порт занят, и он сам откажется.
        Поэтому подъём делается только когда роутер не отвечает.
        """
        if not self.can_launch():
            return {"ok": False, "error": "в настройках не сказано, чем поднимать"}
        now = time.time()
        # Роутер поднимается секунды. Без задержки цикл опроса ломился бы
        # запускать его снова каждые две с половиной секунды, пока он встаёт.
        if now - self._last_try < LAUNCH_COOLDOWN:
            left = round(LAUNCH_COOLDOWN - (now - self._last_try))
            return {"ok": False, "error": f"попытка была только что, ждём {left} с"}
        self._last_try = now

        try:
            out = open(self.log, "ab") if self.log else subprocess.DEVNULL
        except OSError:
            out = subprocess.DEVNULL
        try:
            self._proc = subprocess.Popen(
                self.command, cwd=self.cwd or None,
                stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                creationflags=DETACHED,
            )
        except OSError as exc:
            self._note = f"не удалось запустить: {exc}"
            return {"ok": False, "error": self._note}
        finally:
            if out is not subprocess.DEVNULL:
                try:
                    out.close()
                except Exception:
                    pass
        self._note = (f"поднят {time.strftime('%H:%M:%S')} ({why}), "
                      f"pid {self._proc.pid}")
        return {"ok": True, "pid": self._proc.pid, "why": why}

    def stop(self) -> dict:
        """Снять роутер, если его поднимали отсюда. Чужой процесс не трогаем."""
        if self._proc is None or self._proc.poll() is not None:
            return {"ok": False, "error": "этот роутер поднимали не отсюда"}
        try:
            self._proc.kill()
            self._proc.wait(timeout=10)
        except Exception as exc:
            return {"ok": False, "error": f"не удалось снять: {exc}"}
        self._note = "снят вручную"
        return {"ok": True}

    def restart(self, why: str = "по кнопке") -> dict:
        """
        Снять и поднять заново — одним действием, а не двумя нажатиями.

        Двумя нельзя: между «снять» и «поднять» цикл опроса успевает застать
        роутер лежащим и поднимает его сам. Человек жмёт «поднять» уже по
        живому, получает отказ по занятому порту и видит вместо перезапуска
        невнятную ошибку.

        Нужен ради правок КОДА роутера. Настройки он перечитывает сам, раз в
        config_reload_interval, и ради них перезапуск не нужен вовсе; а вот
        API.py подхватывается только новым процессом.

        Цена нажатия: запросы, идущие через роутер прямо сейчас, оборвутся.
        Сами сессии переживут — упадёт только текущий шаг.
        """
        if not self.can_launch():
            return {"ok": False, "error": "в настройках не сказано, чем поднимать"}
        if self._proc is None or self._proc.poll() is not None:
            return {"ok": False,
                    "error": "этот роутер поднимали не отсюда — снять его нечем"}

        # Занять выдержку ДО снятия: пока она держится, самоподъём из цикла
        # опроса откажет сам собой. Иначе он успеет поднять роутер раньше нас,
        # и наш собственный запуск уткнётся в занятый порт.
        self._last_try = time.time()

        res = self.stop()
        if not res.get("ok"):
            return res

        # Дождаться, пока порт действительно освободится. kill возвращается
        # раньше, чем система закрывает слушающий сокет, и запуск впритык
        # выглядел как «перезапуск не сработал».
        for _ in range(20):
            try:
                if not snapshot(self.url).get("ok"):
                    break
            except Exception:
                break
            time.sleep(0.25)

        # Выдержка своё отслужила: порт свободен, и ждать 25 секунд, которые
        # она стережёт, здесь незачем.
        self._last_try = 0.0
        out = self.launch(why)
        if out.get("ok"):
            self._note = (f"перезапущен {time.strftime('%H:%M:%S')} ({why}), "
                          f"pid {out['pid']}")
        return out

    def _loop(self) -> None:
        while True:
            try:
                snap = snapshot(self.url)
            except Exception as exc:      # опрос не имеет права уронить сервер
                snap = {"ok": False, "url": self.url, "at": time.time(),
                        "error": f"опрос сорвался: {exc}"}
            if not snap.get("ok") and self.autostart and self.can_launch():
                res = self.launch("сам, роутер не отвечал")
                if res.get("ok"):
                    # Дать ему встать, иначе следующий опрос застанет пустоту
                    # и попытка будет выглядеть неудачной.
                    time.sleep(4.0)
            snap["managed"] = self._proc is not None and self._proc.poll() is None
            snap["can_launch"] = self.can_launch()
            snap["autostart"] = self.autostart
            snap["note"] = self._note
            with self._lock:
                self._snap = snap
            time.sleep(self.period)

    def snapshot(self) -> dict:
        with self._lock:
            return self._snap

    def reload(self) -> bool:
        """
        Попросить роутер перечитать настройки прямо сейчас.

        Сам он делает это раз в полминуты. Обычно всё равно, но контекст
        локальной модели подбирают перебором — поставил число и смотришь, что
        стало со скоростью, — и полминуты ожидания там неотличимы от «не
        сработало». Заодно обновляем свой снимок, чтобы страница показала
        новое число сразу, а не через такт опроса.

        Роутер постарше такого запроса не знает; это не ошибка — настройка
        применится позже сама.
        """
        try:
            req = urllib.request.Request(self.url.rstrip("/") + "/reload",
                                         data=b"", method="POST")
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                ok = bool(json.loads(r.read().decode("utf-8")).get("ok"))
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
            return False
        if ok:
            try:
                snap = snapshot(self.url)
                snap["managed"] = self._proc is not None and self._proc.poll() is None
                snap["can_launch"] = self.can_launch()
                snap["autostart"] = self.autostart
                snap["note"] = self._note
                with self._lock:
                    self._snap = snap
            except Exception:
                pass          # снимок обновится своим чередом
        return ok
