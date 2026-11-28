# -*- coding: utf-8 -*-
"""
Доставка письма шины: подтверждение по транскрипту и канал (25.09).

Случай 09:24: письмо перезапуска, поданное печатью в поднятую жирную
переписку, повисло набранным в поле, а шина пометила его доставленным
(`enter_retried {"окон": 2}` + ложный `bus.delivered`). Разбор и стенд —
docs/handoff-2026-09-25-bus-channels.md. Проверяется здесь, без живой панели:

* `Сверка` узнаёт ввод по записи транскрипта (user, queue-operation enqueue,
  attachment queued_command; tool_result — нет), читает только прирост и
  только целые строки;
* enter жмётся после эха вставки: застывший движок (вставка и enter прочлись
  бы одним куском) письмо получает, а не оставляет его в поле;
* без ожидания эха письмо в поле остаётся — и доставленным НЕ помечается
  (транскрипт не врёт, в отличие от байтового порога);
* повтор того же письма без чужого ввода — только enter, текст не двоится;
* поле перед вставкой чистится целиком (решение человека 25.09): черновик в
  три строки с курсором посредине и длинная вставка стираются, а не уезжают
  с письмом; печатает человек прямо сейчас — письмо ждёт паузы в наборе; то
  же письмо, пока идёт прошлая подача, второй раз не начинается;
* письмо, ушедшее позже окон (enter человека), помечается досверкой;
* без переписки и без транскрипта — прежний признак по байтам;
* заставка dev-каналов: Enter только на нужном пункте (кадр 2.1.282 из
  пробы), стрелка вверх, застревание, «заставки нет»; подъём ждёт решения;
* канал в панели: письмо — в ящик, долгий опрос отдаёт, запись `<channel …
  id=…>` в транскрипте — доставлено; не забрано / не подтвердилось — назад в
  очередь печатью; `_готова` канальной сессии не держит черновик;
* office_mcp: с RAZRAB_CHANNELS объявляет `claude/channel` и шлёт
  уведомление с письмом из опроса; без него — как раньше.

    C:\\ProgramData\\anaconda3\\python.exe tools/check_deliver_transcript.py

Герметично: временные каталоги и база, подставные процессы, свой HTTP на петле
127.0.0.1, office_mcp — копией во временном каталоге (свои .endpoint/.token).
"""
from __future__ import annotations

import asyncio
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

ок = сбой = 0


def проверка(имя, условие, подробность=""):
    global ок, сбой
    if условие:
        ок += 1
        print(f"  ok   {имя} {подробность}")
    else:
        сбой += 1
        print(f"  СБОЙ {имя} {подробность}")


def ждать(условие, срок: float) -> bool:
    край = time.time() + срок
    while time.time() < край:
        if условие():
            return True
        time.sleep(0.05)
    return bool(условие())


tmp = Path(tempfile.mkdtemp(prefix="доставка-"))
import store as store_mod        # noqa: E402

# Умолчание захвачено при объявлении Store.__init__: server.py заводит
# хранилище без аргументов, и живая база не должна попасться под руку.
store_mod.Store.__init__.__defaults__ = (str(tmp / "state.db"),)
import engines                   # noqa: E402
import supervisor as sup         # noqa: E402

# Сроки — короткие: проверяется порядок действий, а не выдержки.
sup.ОКНА_СВЕРКИ = (0.6, 0.6, 1.0)
sup.ENTER_WINDOWS = (0.5, 0.5, 0.8)
sup.ENTER_POLL = 0.05
sup.ЭХО_ПОТОЛОК = 4.0
sup.ЭХО_ТИШИНА = 0.2
sup.ЭХО_ПОСЛЕ = 0.8
sup.ДОСВЕРКА = 6.0
sup.ДОСВЕРКА_ШАГ = 0.2
sup.ПАУЗА_НАБОРА = 0.6
sup.ПАУЗА_НАБОРА_ПОТОЛОК = 3.0

ДОМ = tmp / "home" / ".claude"
CWD = tmp / "проект"
CWD.mkdir(parents=True)


def путь_переписки(sid: str) -> Path:
    п = ДОМ / "projects" / engines.slug_for(str(CWD)) / f"{sid}.jsonl"
    п.parent.mkdir(parents=True, exist_ok=True)
    return п


def дописать(путь: Path, запись: dict, без_конца: bool = False) -> None:
    with open(путь, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(запись, ensure_ascii=False) + ("" if без_конца else "\n"))


# ── 1. Сверка ──────────────────────────────────────────────────────────────
print("сверка по транскрипту:")
п = путь_переписки("11111111-0000-0000-0000-000000000001")
дописать(п, {"type": "user", "message": {"content": "[шина от x] старое письмо"}})
с = sup.Сверка(п, ["[шина от x] старое письмо"])
проверка("что было до вставки — не в счёт", not с.найдено())
дописать(п, {"type": "user", "message": {"content": [
    {"type": "tool_result", "content": "[шина от x] письмо"}]}})
проверка("tool_result — не ввод", not sup.Сверка(п, ["[шина от x] письмо"], с=0).найдено())
с = sup.Сверка(п, ["[шина от x] тема: тело письма"])
дописать(п, {"type": "user", "message": {"content": "[шина от x] тема:"}}, без_конца=True)
проверка("недописанная строка не читается", not с.найдено())
with open(п, "a", encoding="utf-8", newline="\n") as f:
    f.write("\n")
дописать(п, {"type": "user", "message": {"content": [
    {"type": "text", "text": "[шина от x] тема:\n  тело   письма"}]}})
проверка("user с блоками text, пробелы сведены", с.найдено())
с = sup.Сверка(п, ["письмо в очередь"])
дописать(п, {"type": "queue-operation", "operation": "enqueue", "content": "письмо в очередь"})
проверка("queue-operation enqueue", с.найдено())
с = sup.Сверка(п, ["влито в ход"])
дописать(п, {"type": "attachment", "attachment": {"type": "queued_command",
                                                  "prompt": "влито в ход"}})
проверка("attachment queued_command", с.найдено())
с = sup.Сверка(п, ["удалено"])
дописать(п, {"type": "queue-operation", "operation": "remove", "content": "удалено"})
дописать(п, {"type": "assistant", "message": {"content": [{"type": "text", "text": "удалено"}]}})
проверка("remove и ответ модели — не ввод", not с.найдено())
с = sup.Сверка(п, ['<channel source="office"', 'id="486"'])
дописать(п, {"type": "user", "isMeta": True, "origin": {"kind": "channel", "server": "office"},
             "message": {"content": '<channel source="office" from="x" id="486">\nтело\n</channel>'}})
проверка("письмо канала — по источнику и номеру", с.найдено())
нет = sup.Сверка(tmp / "нет.jsonl", ["что-то"])
проверка("нет файла — не найдено и отмечено", not нет.найдено() and not нет.был)


# ── 2. подставной движок ───────────────────────────────────────────────────
class Хранилище:
    def __init__(self):
        self.события: list[tuple[str, str, dict]] = []

    def event(self, source, kind, payload=None, sid=None):
        self.события.append((source, kind, payload or {}))

    def виды(self):
        return [к for _, к, _ in self.события]


class Движок:
    """
    Claude Code в той мере, в какой он нужен доставке: многострочное поле с
    курсором (Alt+Enter — перевод строки, ← — курсор влево; Ctrl+K — до конца
    строки, Delete — знак под курсором, Ctrl+U — до начала строки, Backspace —
    знак перед курсором: так их понимает 2.1.282, проверено на стенде);
    вставка в скобках ложится в поле (с эхом), enter отправляет поле — запись
    в транскрипт и перерисовка. Кусок, где за вставкой идут enter'ы, движок
    читает как одну вставку — enter'ы в нём не отправляют (так застой и
    оставил письмо в поле). Застывший движок копит ввод и после застоя читает
    его одним куском.
    """

    def __init__(self, путь: Path | None, писать: bool = True):
        self.путь = путь
        self.писать = писать
        self.поле = ""
        self.курсор = 0
        self.замёрз = False
        self.труба: list[str] = []
        self.принимать = True
        self.жив = True
        self.sess = None
        self.ввод: list[str] = []
        self.отправлено: list[str] = []
        self.замок = threading.Lock()

    def isalive(self):
        return self.жив

    def _вывод(self, n: int) -> None:
        self.sess.bytes_out += n
        self.sess.last_out = time.time()

    def write(self, data: str) -> None:
        self.ввод.append(data)
        with self.замок:
            if self.замёрз:
                self.труба.append(data)
                return
        self._прочесть(data)

    def _вставить(self, т: str) -> None:
        self.поле = self.поле[:self.курсор] + т + self.поле[self.курсор:]
        self.курсор += len(т)

    def _прочесть(self, кусок: str) -> None:
        i = 0
        while i < len(кусок):
            if кусок.startswith(sup.PASTE_START, i):
                нач = i + len(sup.PASTE_START)
                self._вставить(кусок[нач:кусок.find(sup.PASTE_END, нач)])
                self._вывод(120)      # эхо: поле перерисовано со вставкой
                return                # хвост куска съеден вместе со вставкой
            if кусок.startswith("\x1b[3~", i):
                self.поле = self.поле[:self.курсор] + self.поле[self.курсор + 1:]
                i += 4
                continue
            if кусок.startswith("\x1b[D", i):
                self.курсор = max(0, self.курсор - 1)
                i += 3
                continue
            if кусок.startswith("\x1b\r", i):
                self._вставить("\n")
                i += 2
                continue
            з = кусок[i]
            i += 1
            if з == "\x0b":
                кон = self.поле.find("\n", self.курсор)
                кон = len(self.поле) if кон < 0 else кон
                self.поле = self.поле[:self.курсор] + self.поле[кон:]
            elif з == "\x15":
                нач = self.поле.rfind("\n", 0, self.курсор) + 1
                self.поле = self.поле[:нач] + self.поле[self.курсор:]
                self.курсор = нач
            elif з == "\x7f":
                if self.курсор:
                    self.поле = self.поле[:self.курсор - 1] + self.поле[self.курсор:]
                    self.курсор -= 1
            elif з == "\r":
                if self.поле and self.принимать:
                    self.отправлено.append(self.поле)
                    if self.писать and self.путь is not None:
                        дописать(self.путь, {"type": "user", "message": {"content": self.поле}})
                    self.поле, self.курсор = "", 0
                    self._вывод(600)
            elif з >= " ":
                self._вставить(з)

    def разморозить(self) -> None:
        with self.замок:
            self.замёрз = False
            кусок, self.труба = "".join(self.труба), []
        self._вывод(1500)             # перерисовка после застоя
        if кусок:
            self._прочесть(кусок)


def надзор():
    S = sup.Supervisor.__new__(sup.Supervisor)
    S.store = Хранилище()
    S.sessions = {}
    S._lock = threading.Lock()
    S._send_lock = threading.Lock()
    S._spawn_lock = threading.Lock()
    S.on_ready = None
    S.каналы = None
    return S


def сессия(S, sid: str, переписка: str | None, писать: bool = True):
    путь = путь_переписки(переписка) if переписка else None
    if путь is not None and писать:
        дописать(путь, {"type": "summary", "summary": "переписка стенда"})
    д = Движок(путь, писать)
    s = sup.Session(id=sid, project="проект", cwd=str(CWD), proc=д, loop=None,
                    engine="claude", config_dir=str(ДОМ))
    s.claude_sid = переписка
    s.last_out = time.time() - 30
    s._recent = deque(maxlen=40)
    д.sess = s
    S.sessions[sid] = s
    return s, д


def подать(S, sid, текст, **kw):
    итог = {"done": 0, "unconfirmed": 0}
    готово = threading.Event()

    def done():
        итог["done"] += 1
        готово.set()

    def unconfirmed():
        итог["unconfirmed"] += 1
        готово.set()

    S.send_command(sid, текст, done=done, unconfirmed=unconfirmed,
                   settle=kw.pop("settle", 0.05), **kw)
    return итог, готово


ПИСЬМО = "[шина от перезапуск] перезапуск панели (из очереди): Панель перезапущена. Метка "

print("обычная доставка:")
S = надзор()
s, д = сессия(S, "s1", "22222222-0000-0000-0000-000000000001")
итог, готово = подать(S, "s1", ПИСЬМО + "1")
проверка("доставлено по транскрипту", готово.wait(8) and итог["done"] == 1, str(итог))
проверка("вставка и один enter", [x for x in д.ввод if x == "\r"] == ["\r"]
         and д.отправлено == [ПИСЬМО + "1"], str(д.ввод))
проверка("без повторов enter", "enter_retried" not in S.store.виды())

print("застой движка после отчёта (случай 09:24):")
S = надзор()
s, д = сессия(S, "s2", "22222222-0000-0000-0000-000000000002")
д.замёрз = True
t0 = time.time()
threading.Timer(1.5, д.разморозить).start()
итог, готово = подать(S, "s2", ПИСЬМО + "2", settle=0.3)
проверка("письмо ушло после застоя", готово.wait(10) and итог["done"] == 1, str(итог))
проверка("отправлено ровно одно письмо, поле пусто",
         д.отправлено == [ПИСЬМО + "2"] and д.поле == "", f"{д.отправлено} поле={д.поле!r}")
проверка("enter ждал эха вставки", "paste_waited" in S.store.виды(), str(S.store.виды()))

def не_дошло(S) -> bool:
    return any(к == "enter_unconfirmed" and п.get("по") == "транскрипт"
               for _, к, п in S.store.события)


print("застой без ожидания эха — письмо в поле, доставленным НЕ помечено:")
S = надзор()
было_потолок = sup.ЭХО_ПОТОЛОК
sup.ЭХО_ПОТОЛОК = 0.0            # прежнее поведение: enter сразу за вставкой
s, д = сессия(S, "s3", "22222222-0000-0000-0000-000000000003")
д.замёрз = True
# Застой длиннее всех enter'ов двух первых окон: как в 09:24, вставка и все
# enter'ы прочтутся одним куском.
threading.Timer(sum(sup.ОКНА_СВЕРКИ[:2]) + 0.4, д.разморозить).start()
итог, готово = подать(S, "s3", ПИСЬМО + "3")
ждать(lambda: не_дошло(S), 10)
sup.ЭХО_ПОТОЛОК = было_потолок
проверка("перерисовка после застоя есть, а доставки нет",
         итог == {"done": 0, "unconfirmed": 0} and д.поле == ПИСЬМО + "3",
         f"{итог} поле={д.поле[-12:]!r}")
проверка("в журнале enter_unconfirmed по транскрипту", не_дошло(S))
проверка("по транскрипту «не дошло» — знание: `unconfirmed` не зван, повторит круг",
         итог["unconfirmed"] == 0)
проверка("запомнено недосланное", s.недослано is not None and s.недослано[0] == ПИСЬМО + "3")

print("повтор того же письма — только enter:")
n = len(д.ввод)
итог2, готово2 = подать(S, "s3", ПИСЬМО + "3", clear_first=True)
проверка("доставлено вторым заходом", готово2.wait(8) and итог2["done"] == 1, str(итог2))
проверка("второй раз не набрано и не чищено",
         not any(sup.PASTE_START in x or x == sup.ОЧИСТКА_ПОЛЯ for x in д.ввод[n:]),
         str(д.ввод[n:]))
проверка("текст не задвоился", д.отправлено == [ПИСЬМО + "3"], str(д.отправлено))
проверка("событие enter_only", "enter_only" in S.store.виды())
проверка("досверка прошлой попытки не отметила второй раз", итог["done"] == 0
         and not ждать(lambda: итог["done"] > 0, 1.0))

print("чужой ввод между попытками — поле начисто, полная подача:")
S = надзор()
s, д = сессия(S, "s4", "22222222-0000-0000-0000-000000000004")
д.принимать = False
итог, готово = подать(S, "s4", ПИСЬМО + "4")
ждать(lambda: не_дошло(S), 8)
S.write("s4", "x")               # человек дописал букву к письму в поле
д.принимать = True
t0 = time.time()
итог2, готово2 = подать(S, "s4", ПИСЬМО + "4")
проверка("стёрто и набрано заново, ушло одно письмо без чужой буквы",
         готово2.wait(8) and итог2["done"] == 1 and д.отправлено == [ПИСЬМО + "4"],
         str(д.отправлено))
проверка("стёртый черновик отмечен в журнале", "draft_discarded" in S.store.виды())

print("черновик человека стирается целиком, а не уезжает с письмом:")
S = надзор()
s, д = сессия(S, "s10", "22222222-0000-0000-0000-000000000010")
for кусок in ("первая строка черновика", "\x1b\r", "вторая", "\x1b\r", "третья",
              "\x1b[D", "\x1b[D", "\x1b[D"):
    S.write("s10", кусок)
проверка("черновик в три строки, курсор посредине",
         д.поле.count("\n") == 2 and д.курсор < len(д.поле), repr(д.поле))
t0 = time.time()
итог, готово = подать(S, "s10", ПИСЬМО + "10")
проверка("ушло одно письмо, без черновика", готово.wait(8) and д.отправлено == [ПИСЬМО + "10"],
         str(д.отправлено))
вставлено = next((i for i, x in enumerate(д.ввод) if sup.PASTE_START in x), None)
проверка("очистка — перед вставкой", вставлено is not None
         and д.ввод[вставлено - 1] == sup.ОЧИСТКА_ПОЛЯ)
длинный = "\n".join(f"строка вставки {i:02d}" for i in range(sup.ОЧИСТКА_СТРОК - 5))
S.write("s10", sup.PASTE_START + длинный + sup.PASTE_END)
итог, готово = подать(S, "s10", ПИСЬМО + "10б")
проверка(f"вставка в {sup.ОЧИСТКА_СТРОК - 5} строк — тоже стёрта",
         готово.wait(8) and д.отправлено[-1] == ПИСЬМО + "10б", repr(д.отправлено[-1][:40]))

print("человек печатает прямо сейчас — пауза в наборе:")
S = надзор()
s, д = сессия(S, "s11", "22222222-0000-0000-0000-000000000011")
S.write("s11", "а")
t0 = time.time()
итог, готово = подать(S, "s11", ПИСЬМО + "11")
готово.wait(8)
вставка_в = next(i for i, x in enumerate(д.ввод) if x == sup.ОЧИСТКА_ПОЛЯ)
проверка("очистка не раньше паузы в наборе", итог["done"] == 1
         and time.time() - t0 >= sup.ПАУЗА_НАБОРА - 0.05, f"{time.time() - t0:.2f} с")

print("то же письмо, пока идёт прошлая подача, — не начинается:")
S = надзор()
s, д = сессия(S, "s12", "22222222-0000-0000-0000-000000000012")
д.замёрз = True
threading.Timer(1.0, д.разморозить).start()
итог, готово = подать(S, "s12", ПИСЬМО + "12")
итог2, _ = подать(S, "s12", ПИСЬМО + "12")
готово.wait(8)
проверка("вторая подача пропущена", "command_skipped" in S.store.виды())
проверка("ушло одно письмо", д.отправлено == [ПИСЬМО + "12"]
         and sum(1 for x in д.ввод if sup.PASTE_START in x) == 1, str(д.отправлено))

print("письмо ушло позже окон — досверка:")
S = надзор()
s, д = сессия(S, "s5", "22222222-0000-0000-0000-000000000005")
д.принимать = False
итог, готово = подать(S, "s5", ПИСЬМО + "5")
ждать(lambda: не_дошло(S), 8)
проверка("сперва не подтверждено", итог == {"done": 0, "unconfirmed": 0}, str(итог))
д.принимать = True
д.write("\r")                    # Enter человека
проверка("досверка пометила доставленным", ждать(lambda: итог["done"] == 1, 4), str(итог))
проверка("событие delivered_late", "delivered_late" in S.store.виды())
проверка("недосланное забыто", s.недослано is None)

print("ушло enter'ом человека перед новой попыткой — второй раз не подаётся:")
S = надзор()
s, д = сессия(S, "s13", "22222222-0000-0000-0000-000000000013")
sup.ДОСВЕРКА_ШАГ = 5.0           # досверка не успеет заметить сама
д.принимать = False
итог, готово = подать(S, "s13", ПИСЬМО + "13")
ждать(lambda: не_дошло(S), 8)
д.принимать = True
д.write("\r")                    # Enter человека
итог2, готово2 = подать(S, "s13", ПИСЬМО + "13")
проверка("новая попытка увидела запись и отметила доставленным",
         готово2.wait(4) and итог2["done"] == 1 and д.отправлено == [ПИСЬМО + "13"],
         f"{итог2} {д.отправлено}")
sup.ДОСВЕРКА_ШАГ = 0.2

print("без переписки и без транскрипта — по байтам:")
S = надзор()
s, д = сессия(S, "s6", None)
итог, готово = подать(S, "s6", ПИСЬМО + "6")
проверка("нет переписки — доставлено по байтам", готово.wait(8) and итог["done"] == 1)
s6, д6 = сессия(S, "s6б", None)
д6.принимать = False
итог, готово = подать(S, "s6б", ПИСЬМО + "6б")
проверка("по байтам не подтвердилось — «под вопросом» (`unconfirmed`)",
         готово.wait(8) and итог == {"done": 0, "unconfirmed": 1}, str(итог))
s, д = сессия(S, "s7", "22222222-0000-0000-0000-000000000007", писать=False)
итог, готово = подать(S, "s7", ПИСЬМО + "7")
проверка("транскрипта нет и не появился — по байтам", готово.wait(8) and итог["done"] == 1,
         str(итог))
проверка("и об этом событие enter_by_bytes", "enter_by_bytes" in S.store.виды())

print("занятая сессия (вывод без перерыва):")
S = надзор()
s, д = сессия(S, "s8", "22222222-0000-0000-0000-000000000008")
стоп = threading.Event()


def счётчик():
    while not стоп.is_set():
        s.bytes_out += 40
        s.last_out = time.time()
        time.sleep(0.05)


threading.Thread(target=счётчик, daemon=True).start()
t0 = time.time()
итог, готово = подать(S, "s8", ПИСЬМО + "8")
готово.wait(8)
стоп.set()
вставка_в = next(i for i, x in enumerate(д.ввод) if sup.PASTE_START in x)
проверка("enter не ждал тишины дольше ЭХО_ПОСЛЕ", итог["done"] == 1
         and time.time() - t0 < 4, f"{time.time() - t0:.1f} с")

print("сырой ввод (не письмо) — по байтам, транскрипт не нужен:")
S = надзор()
s, д = сессия(S, "s9", "22222222-0000-0000-0000-000000000009")
S.send_command("s9", "/cost", settle=0.05)
проверка("отправлено", ждать(lambda: д.отправлено == ["/cost"], 5))
time.sleep(0.8)
проверка("лишних enter нет", д.ввод.count("\r") == 1, str(д.ввод))

# ── 3. заставка dev-каналов ────────────────────────────────────────────────
print("заставка каналов:")
КАДР = json.loads((ROOT / "tools" / "fixtures" / "channels" / "dialog-2.1.282.json")
                  .read_text(encoding="utf-8"))["frame"]
проверка("кадр узнаётся", sup.ЗАСТАВКА_ТЕКСТ in sup.текст_экрана(КАДР))
КАДР_ВЫХОД = (КАДР.replace("\x1b[94m❯\x1b[m 1. ", "  1. ")
              .replace("    2. Exit", "  \x1b[94m❯\x1b[m 2. Exit"))


class Экран:
    """Процесс, у которого экран — хвост заставки сессии."""

    def __init__(self, на_стрелку: str | None = None):
        self.ввод: list[str] = []
        self.жив = True
        self.sess = None
        self.на_стрелку = на_стрелку

    def isalive(self):
        return self.жив

    def write(self, data):
        self.ввод.append(data)
        if data == "\x1b[A" and self.на_стрелку is not None:
            self.sess._хвост_заставки = (self.sess._хвост_заставки or "") + self.на_стрелку


def смотреть(кадр: str | None, на_стрелку: str | None = None):
    S = надзор()
    э = Экран(на_стрелку)
    s = sup.Session(id="k", project="п", cwd=str(CWD), proc=э, loop=None, engine="claude")
    э.sess = s
    s.канал = sup.КАНАЛ_ЖДЁМ_ЗАСТАВКУ
    s._хвост_заставки = "\x1b[2J" + (кадр or "")
    поток = threading.Thread(target=S._заставка, args=(s,), daemon=True)
    поток.start()
    return S, s, э, поток


S, s, э, поток = смотреть(КАДР)
проверка("курсор на пункте — Enter", ждать(lambda: э.ввод == ["\r"], 3), str(э.ввод))
s._хвост_заставки += "\x1b[H REPL ❯ Try"
s.hook_at = time.time()
поток.join(3)
проверка("после отчёта — канал ждёт", s.канал == sup.КАНАЛ_ЖДЁТ, s.канал)
проверка("хвост больше не копится", s._хвост_заставки is None)

S, s, э, поток = смотреть(КАДР_ВЫХОД, на_стрелку=КАДР)
проверка("курсор на «Exit» — стрелка вверх, потом Enter",
         ждать(lambda: э.ввод == ["\x1b[A", "\r"], 4), str(э.ввод))
s.hook_at = time.time()
поток.join(3)

S, s, э, поток = смотреть(КАДР_ВЫХОД)       # курсор не двигается
проверка("курсор не встаёт — Enter не жат, заставка человеку",
         ждать(lambda: "channels_dialog_stuck" in S.store.виды(), 6)
         and "\r" not in э.ввод and э.ввод.count("\x1b[A") == sup.ЗАСТАВКА_СТРЕЛОК,
         str(э.ввод))
проверка("пока застряла — не печатать", s.канал == sup.КАНАЛ_ЗАСТАВКА)
s.hook_at = time.time()                     # человек ответил
поток.join(3)
проверка("человек ответил — канал ждёт", s.канал == sup.КАНАЛ_ЖДЁТ, s.канал)

S, s, э, поток = смотреть(КАДР + "\x1b[H\x1b[K ▐▛███▜▌ Claude Code ❯ Try \"write\"")
time.sleep(1.0)
проверка("заставка уже отвечена человеком — ни одной клавиши", э.ввод == [], str(э.ввод))
s.hook_at = time.time()
поток.join(3)
проверка("…и канал ждёт", s.канал == sup.КАНАЛ_ЖДЁТ, s.канал)

S, s, э, поток = смотреть(None)
s._хвост_заставки += "\x1b[H ▐▛███▜▌ Claude Code ❯ Try"
s.hook_at = time.time()
поток.join(3)
проверка("заставки не было, движок отчитался — канала нет",
         s.канал == sup.КАНАЛ_НЕТ and "channels_off" in S.store.виды() and э.ввод == [])

было_ждём = sup.ЗАСТАВКА_ЖДЁМ
sup.ЗАСТАВКА_ЖДЁМ = 0.5
S, s, э, поток = смотреть(None)
проверка("ни заставки, ни отчёта — канала нет по сроку",
         ждать(lambda: s.канал == sup.КАНАЛ_НЕТ, 3))
sup.ЗАСТАВКА_ЖДЁМ = было_ждём
э.жив = False
поток.join(2)

print("подъём ждёт решения заставки:")
S = надзор()
позвали = []
S.on_ready = lambda sess: позвали.append(time.time())
э = Экран()
s = sup.Session(id="r", project="п", cwd=str(CWD), proc=э, loop=None, engine="claude")
s.канал = sup.КАНАЛ_ЗАСТАВКА
s.hook_at = time.time()
s.last_out = time.time() - 10
S._ready(s, quiet=0.1, cap=10.0, hook=True)
time.sleep(1.0)
проверка("заставка на экране — письма не подаются", not позвали)
s.канал = sup.КАНАЛ_ЖДЁТ
проверка("решилась — подаются", ждать(lambda: len(позвали) == 1, 2))

print("печать в заставку не идёт:")
S = надзор()
s, д = сессия(S, "z1", "22222222-0000-0000-0000-00000000000a")
s.канал = sup.КАНАЛ_ЗАСТАВКА
итог, готово = подать(S, "z1", ПИСЬМО + "z")
time.sleep(0.5)
проверка("ни клавиши, ни отметки", д.ввод == [] and итог == {"done": 0, "unconfirmed": 0}
         and "command_held" in S.store.виды(), str(д.ввод))

print("ключ каналов в аргументах:")
К, С = sup.КАНАЛ_КЛЮЧ, sup.КАНАЛ_СЕРВЕР
проверка("перед первым ключом",
         sup.с_каналами(["--dangerously-skip-permissions", "--resume", "x"])
         == [К, С, "--dangerously-skip-permissions", "--resume", "x"])
проверка("одни позиционные — после них", sup.с_каналами(["запрос"]) == ["запрос", К, С])
проверка("пусто — только ключ", sup.с_каналами([]) == [К, С])
проверка("ключ уже есть — не трогаем",
         sup.с_каналами(["--x", К, "server:probe"]) == ["--x", К, "server:probe"])

# ── 4. канал в панели ──────────────────────────────────────────────────────
print("канал в панели:")
import server                    # noqa: E402

проверка("панель на временной базе", server.store.path.startswith(str(tmp)))
напечатано: list[dict] = []


def send_command(sid, text, done=None, settle=None, clear_first=False, unconfirmed=None):
    напечатано.append({"sid": sid, "text": text})
    if done is not None:
        done()


server.supervisor.send_command = send_command
server.live.index.sessions = lambda: []
server.КАНАЛ_ЗАБОР = 1.0
server.КАНАЛ_ПОДТВЕРЖДЕНИЕ = 1.0
тело = lambda r: json.loads(r.body.decode("utf-8"))  # noqa: E731


class Процесс:
    def __init__(self):
        self.жив = True

    def isalive(self):
        return self.жив

    def write(self, data):
        pass


def канальная(sid: str, переписка: str):
    s = sup.Session(id=sid, project="проект", cwd=str(CWD), proc=Процесс(), loop=None,
                    engine="claude", config_dir=str(ДОМ))
    s.claude_sid = переписка
    s.started_at = time.time() - 600
    s.hook_at = time.time() - 300
    s.last_out = time.time() - 60
    s.last_in = time.time() - 120
    s._recent = deque(maxlen=40)
    s.канал = sup.КАНАЛ_ЖДЁТ
    server.supervisor.sessions[sid] = s
    server.store.session_started(sid, "проект", str(CWD), "managed", 1, "claude")
    server.store.bind_claude_sid(sid, переписка)
    путь = путь_переписки(переписка)
    дописать(путь, {"type": "summary", "summary": "канальная"})
    return s, путь


к, кп = канальная("kkkk00000001", "33333333-0000-0000-0000-000000000001")
о = server.deliver_message("человек", к.id, "тело письма", "тема")
проверка("письмо ушло каналом, не печатью", о.get("канал") and not напечатано, str(о))
проверка("лежит в ящике", [з["id"] for з in server._ящики.get(к.id, [])] == [о["id"]])
проверка("в пути — не снимается", server._в_пути_сейчас(о["id"]))
ответ = тело(asyncio.run(server.bus_wait(к.id, timeout=1)))
проверка("долгий опрос отдаёт письмо",
         [л["id"] for л in ответ["letters"]] == [о["id"]]
         and ответ["letters"][0]["text"] == "[шина от человек] тема: тело письма",
         str(ответ))
дописать(кп, {"type": "queue-operation", "operation": "enqueue",
              "content": f'<channel source="office" from="человек" id="{о["id"]}" '
                         f'subject="тема">\n[шина от человек] тема: тело письма\n</channel>'})
проверка("запись канала в транскрипте — доставлено",
         ждать(lambda: server.bus.взять(о["id"])["delivered"] is not None, 3))
проверка("канал подтверждён", к.канал == sup.КАНАЛ_ЕСТЬ, к.канал)

о2 = server.deliver_message("человек", к.id, "второе", "")
проверка("не забрано — назад в очередь, канал снят",
         ждать(lambda: к.канал == sup.КАНАЛ_НЕТ, 3)
         and server.bus.взять(о2["id"])["delivered"] is None
         and not server._в_пути_сейчас(о2["id"]))
проверка("и ящик пуст", not server._ящики.get(к.id))
server._круг_шины()
проверка("круг подал его печатью", any("второе" in п["text"] and "(из очереди)" in п["text"]
                                       for п in напечатано), str(напечатано))
проверка("опрос у сессии без канала — стоп",
         тело(asyncio.run(server.bus_wait(к.id, timeout=1))).get("стоп") is True)

к.канал = sup.КАНАЛ_ЖДЁТ
напечатано.clear()
о3 = server.deliver_message("человек", к.id, "третье", "")
тело(asyncio.run(server.bus_wait(к.id, timeout=1)))
проверка("забрано, но в транскрипте нет — назад в очередь",
         ждать(lambda: к.канал == sup.КАНАЛ_НЕТ, 4)
         and server.bus.взять(о3["id"])["delivered"] is None and not напечатано)
server._круг_шины()
проверка("…и уходит кругом печатью", any("третье" in п["text"] for п in напечатано))

print("готовность канальной:")
к2, _ = канальная("kkkk00000002", "33333333-0000-0000-0000-000000000002")
к2.last_in = time.time() - 2
проверка("набор прямо сейчас канальной не держит", server._готова(к2, {}))
к2.канал = sup.КАНАЛ_НЕТ
проверка("а печатной — держит паузу в наборе", not server._готова(к2, {}))
к2.last_in = time.time() - 10
к2.draft_at = time.time() - 10
проверка("черновик человека печатную больше не держит (решение 25.09)",
         server._готова(к2, {}))
к2.канал = sup.КАНАЛ_ЗАСТАВКА
к2.draft_at = 0.0
к2.last_in = time.time() - 120
проверка("заставка на экране — не готова", not server._готова(к2, {}))
напечатано.clear()
о4 = server.deliver_message("человек", к2.id, "в заставку", "")
проверка("прямое письмо в заставку — в очередь, не печатью",
         о4.get("queued") and not напечатано and not server._ящики.get(к2.id), str(о4))

print("доставка посреди хода (человек 25.09 ~12:17: «письма виснут»):")
х, хп = канальная("hhhh00000001", "33333333-0000-0000-0000-000000000011")
х.канал = ""                     # обычная печатная сессия
х.last_out = time.time()         # модель в ходе: вывод без перерыва
х._recent.extend((time.time(), 400) for _ in range(5))
переп = х.claude_sid
проверка("занятая claude с транскриптом — готова, вывод не мешает",
         server._готова(х, {переп: "busy"}))
проверка("открыт диалог или вопрос (waiting) — не готова", not server._готова(х, {переп: "waiting"}))
проверка("в оболочке (shell) — не готова", not server._готова(х, {переп: "shell"}))
х.engine = "openclaude"
проверка("openclaude занятая — как раньше, ждёт конца хода", not server._готова(х, {переп: "busy"}))
х.engine = "claude"
х.claude_sid = None
проверка("без переписки (сверять не по чему) — ждёт конца хода",
         not server._готова(х, {"": "busy"}))
х.claude_sid = переп
напечатано.clear()
ОБХОД_ДП = [{"sid": переп, "status": "busy"}]
server.live.index.sessions = lambda: list(ОБХОД_ДП)
о = server.deliver_message("человек", х.id, "посреди хода", "")
проверка("прямое письмо занятой — сразу в ввод", о.get("delivered") is True
         and any("посреди хода" in п["text"] for п in напечатано), str(о))
ОБХОД_ДП[0]["status"] = "waiting"
напечатано.clear()
о = server.deliver_message("человек", х.id, "в диалог нельзя", "")
проверка("прямое письмо в открытый диалог — в очередь, не печатью",
         о.get("queued") and not напечатано and "диалог" in (о.get("note") or ""), str(о))
ОБХОД_ДП[0]["status"] = "busy"
х.last_in = time.time() - 60
server._круг_шины()
проверка("круг подаёт письмо из очереди занятой сессии",
         any("в диалог нельзя" in п["text"] for п in напечатано), str(напечатано))
server.live.index.sessions = lambda: []

print("набор запуска решает:")
server.load_config = lambda: {"launchers": {
    "claude": {"command": "claude", "engine": "claude", "channels": True},
    "опус": {"command": "claude", "engine": "claude"},
    "openclaude": {"command": "openclaude", "engine": "openclaude", "channels": True}}}
проверка("claude с ключом — да", server._каналы_для("claude", "claude"))
проверка("без имени — по команде", server._каналы_для("", "claude"))
проверка("набор без ключа — нет", not server._каналы_для("опус", "claude"))
server.load_config = lambda: {"launchers": {"claude": {"command": "claude"}}}
проверка("нет ключа в config — нет", not server._каналы_для("claude", "claude"))

# ── 5. office_mcp ──────────────────────────────────────────────────────────
print("office_mcp:")
опросы: list[str] = []


class Панель(BaseHTTPRequestHandler):
    def do_GET(self):
        опросы.append(self.path)
        if len(опросы) == 1:
            ответ = {"канал": "ждёт", "letters": [
                {"id": 7, "from": "человек", "subject": 'тема "в кавычках"\nвторая строка',
                 "text": "[шина от человек] тема: тело"}]}
        else:
            ответ = {"letters": [], "стоп": True}
        данные = json.dumps(ответ, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(данные)))
        self.end_headers()
        self.wfile.write(данные)

    def log_message(self, *a):
        pass


сервер = ThreadingHTTPServer(("127.0.0.1", 0), Панель)
threading.Thread(target=сервер.serve_forever, daemon=True).start()
корень = tmp / "офис"
(корень / "mcp").mkdir(parents=True)
shutil.copy(ROOT / "mcp" / "office_mcp.py", корень / "mcp" / "office_mcp.py")
(корень / ".endpoint").write_text(f"http://127.0.0.1:{сервер.server_address[1]}", encoding="utf-8")
(корень / ".token").write_text("проверка-токен", encoding="utf-8")


def офис(канал: bool):
    env = {k: v for k, v in os.environ.items() if not k.startswith("RAZRAB")}
    env["RAZRAB_SESSION"] = "sess0001"
    env["PYTHONIOENCODING"] = "utf-8"
    if канал:
        env["RAZRAB_CHANNELS"] = "1"
    p = subprocess.Popen([sys.executable, str(корень / "mcp" / "office_mcp.py")],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, env=env, cwd=str(корень),
                         encoding="utf-8", bufsize=1)
    строки: queue.Queue = queue.Queue()

    def читать():
        for строка in p.stdout:
            строки.put(строка)

    threading.Thread(target=читать, daemon=True).start()

    def послать(msg):
        p.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        p.stdin.flush()

    def взять(срок=10.0):
        try:
            return json.loads(строки.get(timeout=срок))
        except queue.Empty:
            return None

    return p, послать, взять


p, послать, взять = офис(True)
try:
    послать({"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {}}})
    init = взять()
    кап = ((init or {}).get("result") or {}).get("capabilities") or {}
    проверка("с RAZRAB_CHANNELS — объявлен claude/channel",
             "claude/channel" in (кап.get("experimental") or {}), str(кап))
    проверка("и инструкция про письма канала", "office_send" in (init["result"].get("instructions") or ""))
    послать({"jsonrpc": "2.0", "method": "notifications/initialized"})
    увед = взять()
    проверка("уведомление канала с письмом из опроса",
             увед is not None and увед.get("method") == "notifications/claude/channel"
             and увед["params"]["content"] == "[шина от человек] тема: тело", str(увед))
    meta = (увед or {}).get("params", {}).get("meta") or {}
    проверка("meta: id, from, subject без кавычек и переводов строки",
             meta == {"id": "7", "from": "человек", "subject": "тема 'в кавычках' вторая строка"},
             str(meta))
    проверка("опрос — своей сессии и с токеном",
             bool(опросы) and "session=sess0001" in опросы[0] and "token=" in опросы[0],
             опросы[0] if опросы else "")
    послать({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tl = взять()
    проверка("основной цикл отвечает как прежде", tl is not None and tl.get("id") == 2
             and len(tl["result"]["tools"]) > 3)
    проверка("по «стоп» опрос прекращён", ждать(lambda: len(опросы) == 2, 3)
             and not ждать(lambda: len(опросы) > 2, 1.0), str(len(опросы)))
finally:
    p.kill()

p, послать, взять = офис(False)
try:
    послать({"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {}}})
    init = взять()
    кап = ((init or {}).get("result") or {}).get("capabilities") or {}
    проверка("без RAZRAB_CHANNELS — как раньше", кап == {"tools": {}}
             and "instructions" not in init["result"], str(кап))
    опросы.clear()
    послать({"jsonrpc": "2.0", "method": "notifications/initialized"})
    time.sleep(0.8)
    проверка("и панель не опрашивается", not опросы)
finally:
    p.kill()
    сервер.shutdown()

print(f"\nитого: {ок} прошло, {сбой} провалено")
sys.exit(1 if сбой else 0)
