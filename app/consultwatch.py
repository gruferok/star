"""
Пригляд за консультантом: жив ли он и подъём, когда лежит.

Зачем отдельный процесс и отдельный сторож. Консультант слушает сеть
(`0.0.0.0:8932`) — панель этого не делает намеренно: она отдаёт наружу живой
tty. Держать в одном процессе то, что закрыто на петлю, и то, что открыто в
квартиру, значит однажды перепутать, и слить их нельзя ни при каком удобстве.
Отсюда второй процесс — и вопрос «кто его поднимает».

Поднимает панель, потому что человек к консультанту приходит с телефона, а не
из терминала: если тот лёг, поднять его будет некому и незачем — телефон о
существовании процессов не знает вовсе. Поднятый процесс отсоединён теми же
флагами, что и балансировщик: он переживает перезапуск панели, как пережил бы
его запущенный руками. Обратное — «панель упала, консультация оборвалась» —
было бы худшим из возможных поведений.

Снимать умеем любой, кто отвечает на нашем порту, а не только свой: pid
берётся из `/health`, и консультант, переживший перезапуск панели, для новой
панели «чужой» ровно в той мере, в какой чужим был бы её собственный ребёнок
до перезапуска. Это не роутер: там за портом чужая программа человека, здесь —
наша, и отличать «мой экземпляр» от «не мой» не за что.

Подъём — не по первому же молчанию, а после трёх промахов подряд. Найдено на
живом 2026-09-08: при перезапуске панели под нагрузкой подъёма восьми сессий
разом опрос `/health` не успел получить ответ ОДИН раз — консультант просто
не ответил за `TIMEOUT`, а не лежал, — и наблюдатель поднял второй
`consult/server.py` поверх первого. Тот успел открыть базу и пометить чужие
«running»-ответы первого экземпляра прерванными, и только потом упал на
занятом порту. Единичный пропуск под нагрузкой — не то же самое, что падение,
а три промаха подряд (на умолчаниях — то же время, что и сама выдержка
`COOLDOWN`) всё ещё ловят настоящую смерть процесса без задержки, которую
человек заметил бы как проблему. Вторая, независимая линия обороны от того же
случая — `consult/server._порт_свободен`: она не даёт второму экземпляру
тронуть базу, даже если наблюдатель всё-таки поднимет его.
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).parent.parent
DEFAULT_PORT = 8932
DEFAULT_URL = f"http://127.0.0.1:{DEFAULT_PORT}"

# Как часто спрашивать «жив?». Реже, чем у роутера (2.5 с): роутер стоит на
# пути каждого запроса сессий openclaude, а консультант — страница, которую
# открывают руками, и лишняя секунда простоя там ничего не стоит.
PERIOD = 10.0

# Сколько ждать между попытками подъёма. Консультант встаёт секунды (FastAPI,
# база, чтение экспертов с диска); без выдержки цикл ломился бы запускать
# второй экземпляр поверх поднимающегося первого, и оба уткнулись бы в
# занятый порт.
COOLDOWN = 30.0

TIMEOUT = 2.0

# Сколько промахов подряд терпим, прежде чем поднимать второй экземпляр.
# Один пропущенный опрос под нагрузкой (см. докстринг модуля) — это ещё не
# падение; три подряд, на умолчаниях PERIOD, — это уже те же 30 с, что и
# COOLDOWN, то есть не медленнее прежнего поведения при настоящей смерти
# процесса.
ПРОМАХОВ_ДО_ПОДЪЁМА = 3

# Консультант живёт своей жизнью и не должен умирать вместе с панелью.
# На не-Windows этих флагов нет, и это не ошибка.
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0) | \
           getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def _по_умолчанию() -> list[str]:
    """
    Чем поднимать консультанта, если в настройках не сказано иначе.

    Тем же интерпретатором, что и панель: у него уже стоят fastapi, uvicorn и
    httpx, а голое `python` на этой машине — заглушка магазина. `pythonw`
    вместо `python` затем, что окно консоли отсоединённому процессу не нужно
    и висело бы на рабочем столе до перезагрузки.
    """
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        оконный = exe.with_name("pythonw.exe")
        if оконный.exists():
            exe = оконный
    return [str(exe), str(ROOT / "consult" / "server.py")]


class Watch:
    """
    Фоновый опрос консультанта.

    Из снимка состояния его дёргать нельзя: снимок собирается в цикле событий,
    по которому идут все терминалы панели, и поход в сеть остановил бы их все.
    Поэтому опрос живёт в своём потоке, а наружу отдаётся последнее известное.
    """

    def __init__(self, url: str = DEFAULT_URL, command: list[str] | None = None,
                 cwd: str = "", log: str = "", autostart: bool = True,
                 period: float = PERIOD, cooldown: float = COOLDOWN):
        self.url = url.rstrip("/")
        # Пустой список означает «бери умолчание», а не «поднимать нечем»:
        # чем поднимать — знает код, а не человек, и требовать этого от
        # config.json значило бы поломать подъём при переезде на другой
        # интерпретатор.
        self.command = list(command or _по_умолчанию())
        self.cwd = cwd or str(ROOT)
        self.log = log
        self.autostart = autostart
        self.period = period
        self.cooldown = cooldown
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen | None = None
        self._alive = False
        self._pid: int | None = None
        self._last_seen: float | None = None    # когда отвечал в последний раз
        self._last_try = 0.0                    # когда пытались поднять
        self._misses = 0                        # промахов подряд с последнего успеха
        self._note = "консультант ещё не опрошен"

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # --- опрос -------------------------------------------------------------

    def _health(self) -> tuple[bool, int | None]:
        """
        Один вопрос «жив?». Молчание — обычное состояние, а не ошибка.

        `/health` намеренно без токена: иначе панель не смогла бы спросить о
        живости процесс, который сам этот токен ещё не создал.
        """
        try:
            r = httpx.get(self.url + "/health", timeout=TIMEOUT)
            if r.status_code != 200:
                return False, None
            data = r.json()
        except Exception:      # сеть, разбор, что угодно — всё значит «молчит»
            return False, None
        if not isinstance(data, dict) or not data.get("ok", True):
            return False, None
        try:
            pid = int(data.get("pid") or 0) or None
        except (TypeError, ValueError):
            pid = None
        return True, pid

    def _tick(self) -> None:
        """
        Один шаг цикла: спросить и, если надо и можно, поднять.

        Поднимаем не по первому же молчанию, а после `ПРОМАХОВ_ДО_ПОДЪЁМА`
        подряд (см. докстринг модуля — живой случай 2026-09-08 с пропущенным
        под нагрузкой опросом). Любой успешный ответ обнуляет счётчик: три
        промаха считаются именно ПОДРЯД, и одна живая секунда между ними —
        это уже не то же самое молчание, что было до неё.

        Вынесен из `_loop` отдельным методом ради проверок: цикл бесконечен и
        спит, а шаг — обычный вызов, за которым видно, поднялось что-нибудь
        или нет.
        """
        alive, pid = self._health()
        now = time.time()
        if alive:
            self._last_seen = now
            self._misses = 0
        else:
            self._misses += 1
            if (self.autostart and self._misses >= ПРОМАХОВ_ДО_ПОДЪЁМА
                    and self.can_launch()
                    and now - self._last_try >= self.cooldown):
                self.launch("сам")
        with self._lock:
            self._alive = alive
            self._pid = pid

    def _loop(self) -> None:
        while True:
            try:
                self._tick()
            except Exception as exc:   # опрос не имеет права уронить панель
                with self._lock:
                    self._alive = False
                    self._note = f"опрос сорвался: {exc}"
            time.sleep(self.period)

    # --- подъём ------------------------------------------------------------

    def can_launch(self) -> bool:
        """
        Есть ли чем поднимать.

        Существование скрипта проверяется отдельно от каталога: пока
        `consult\\server.py` не написан, автоподъём каждые полминуты заводил бы
        отсоединённый pythonw, который тут же умирает, — и так до скончания
        века, молча, потому что процесс отсоединён и его смерть некому увидеть.
        """
        if not self.command or not Path(self.cwd or ".").is_dir():
            return False
        return all(Path(a).exists() for a in self.command[1:]
                   if a.lower().endswith(".py"))

    def launch(self, why: str = "вручную") -> dict:
        """
        Поднять консультанта отсоединённым процессом.

        Второго экземпляра не будет: порт занят, и он откажется стартовать
        сам. Поэтому подъём безопасен даже при ошибке в опросе — худшее, что
        случится, это строчка в журнале.
        """
        if not self.can_launch():
            return {"ok": False, "error": "поднимать нечем: нет команды или скрипта"}
        now = time.time()
        if now - self._last_try < self.cooldown:
            осталось = round(self.cooldown - (now - self._last_try))
            return {"ok": False,
                    "error": f"попытка была только что, ждём {осталось} с"}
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

    def restart(self, why: str = "по кнопке") -> dict:
        """
        Снять и поднять заново — одним действием.

        Двумя нельзя: между «снять» и «поднять» цикл опроса застаёт
        консультанта лежащим и поднимает его сам, а нажатие «поднять» после
        этого утыкается в занятый порт и выглядит как отказ на пустом месте.

        Pid берётся из `/health`, а не из своего Popen: консультант переживает
        перезапуск панели, и после него собственного ребёнка у панели нет
        вовсе, а перезапускать надо по-прежнему. Снимается всё дерево: под
        консультантом живут процессы движка, и осиротевший `claude -p` держал
        бы файлы и лимит.

        Цена нажатия: ответы, которые пишутся прямо сейчас, оборвутся, а их
        чаты при старте пометятся прерванными.
        """
        alive, pid = self._health()
        if alive and pid:
            try:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)],
                               capture_output=True, timeout=20)
            except (OSError, subprocess.SubprocessError) as exc:
                return {"ok": False, "error": f"не удалось снять: {exc}"}
            # Дождаться, пока порт освободится: taskkill возвращается раньше,
            # чем система закрывает слушающий сокет, и запуск впритык выглядел
            # бы как «перезапуск не сработал».
            for _ in range(20):
                if not self._health()[0]:
                    break
                time.sleep(0.25)
        # Выдержка своё отслужила: порт свободен, и ждать полминуты, которые
        # она стережёт, здесь незачем — человек нажал кнопку сейчас.
        self._last_try = 0.0
        res = self.launch(why)
        if res.get("ok"):
            self._note = (f"перезапущен {time.strftime('%H:%M:%S')} ({why}), "
                          f"pid {res['pid']}")
            res["killed"] = pid
        return res

    def snapshot(self) -> dict:
        """Последнее известное о консультанте. Без сети: зовут из цикла событий."""
        with self._lock:
            return {"alive": self._alive, "pid": self._pid, "url": self.url,
                    "note": self._note, "last_seen": self._last_seen,
                    "autostart": self.autostart,
                    "can_launch": self.can_launch(),
                    "промахов": self._misses}
