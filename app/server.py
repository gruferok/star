"""
Локальный сервер control plane: HTTP-API, WebSocket-мост к терминалам, приём телеметрии.

Безопасность здесь не «на потом»: WebSocket отдаёт наружу живой tty, то есть
любой, кто до него дотянулся, выполняет код с правами пользователя. Поэтому
сервер слушает только петлю и требует токен, который печатается при запуске.

В v1 коллектор телеметрии живёт внутри этого процесса (эндпоинт /collect).
Вынести его в отдельный процесс можно не трогая остальное — контракт проходит
через хранилище, а не через вызовы.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import json
import re
import secrets
import shutil
import socket
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import accept
import arena
import browser
import consultwatch
import delegate
import engines
import jobspec
import live
import logrot
import nodejobs
import nodelisten
import nodes
import orchestrator
import packer as packer_mod
import removal
import revive
import router
import scheduler as scheduler_mod
import uplink
import usage
import rules
import alarms
import facts
# Имя `bus` ниже занято экземпляром шины, поэтому функцию сведения адреса
# берём по имени: модуль под этим именем уже не достать.
from bus import Bus, свести as свести_адрес, мои as мои_письма, сменена as сменена_ли
import discovery
from discovery import discover
from reader import (drop_memory_file, read_knowledge, read_memory_file,
                    read_transcript)
from store import Store
import limits as limits_mod
from supervisor import SETTLE_FRESH, SHELL, Supervisor

# Панель живёт без консоли, а вывод уходит в файл (`tools/autostart.py`). В таком
# запуске Python берёт кодировку печати не у родителя, открывшего файл, а из
# кодовой страницы системы — cp1251. Русский в неё ложится, значки вроде «🌐» —
# нет, и печать такого значка роняет UnicodeEncodeError прямо там, где печатали.
# Этим мост к браузеру умирал на первом же приветствии: исключение вылетало из
# `on_message` и обрывало приём сокета, а журнал распух до сотен мегабайт из
# одних трассировок. Кодировку задаём здесь, а не в запускающем: так она верна
# при любом способе запуска.
for _поток in (sys.stdout, sys.stderr):
    try:
        _поток.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass          # pythonw без перенаправления: потоков нет вовсе

STATIC = Path(__file__).parent / "static"
CONFIG = Path(__file__).parent.parent / "config.json"

TOKEN_FILE = Path(__file__).parent.parent / ".token"
# Адрес пишется на диск: его читают и statusline, и MCP. Иначе порт пришлось бы
# держать в трёх местах и однажды разойтись — что и случилось с 8765, где уже
# сидел чужой сервер на 0.0.0.0 и перехватывал часть запросов.
ENDPOINT_FILE = Path(__file__).parent.parent / ".endpoint"
# Чем заняты оболочки. Файлом, а не в базе: снимок переписывается целиком раз в
# двадцать секунд, читается один раз при запуске, и его открывают глазами, когда
# после перезапуска вернулось не то.
SHELLS = Path(__file__).parent.parent / "shells.json"
# Журнал панели. Открывает и передаёт его запускающий; отсюда его можно только
# подрезать по размеру — переименовать открытый файл Windows не даст.
PANEL_LOG = Path(__file__).parent.parent / "panel.stdout.log"
SHELLS_EVERY = 20.0
# Сколько ждать перед тем, как подать вернувшейся оболочке её команду: пока она
# печатает приглашение, набранное в этот миг теряется в нём наполовину.
SHELL_WAKE = 2.5
# Порт нарочно нетипичный: 8765 и 8787 уже заняты другими проектами на этой
# машине, а чужой сервер на 0.0.0.0 перехватывал часть запросов молча.
DEFAULT_PORT = 8931


def load_token(fresh: bool = False) -> str:
    """
    Токен переживает перезапуск сервера.

    Новый токен на каждый старт выглядел безопаснее, но на деле ломал работу:
    открытая вкладка после перезапуска продолжала показывать последний снимок,
    а все запросы из неё получали 401 — и это выглядело как «файлы не
    открываются», а не как «доступ отозван». Файл лежит рядом с базой и виден
    только владельцу профиля, как и всё остальное состояние.
    """
    if not fresh and TOKEN_FILE.exists():
        saved = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if len(saved) >= 24:
            return saved
    token = secrets.token_urlsafe(24)
    TOKEN_FILE.write_text(token, encoding="utf-8")
    return token


TOKEN = load_token()
store = Store()

# Мост к расширению браузера. Живёт всё время работы приложения: расширение
# подключается и отваливается когда угодно, а состояние держим мы.
browser_bridge = browser.Bridge(log=lambda mark, text: print(f"{mark} {text}"))
# Ссылка на петлю пинга держится намеренно: задачу, на которую никто не
# ссылается, сборщик мусора вправе унести, и пинги прекратились бы молча — а
# это ровно та беда, от которой они здесь и стоят.
_ping_task: asyncio.Task | None = None
# Труба к телефону — по той же причине со ссылкой.
_uplink_task: asyncio.Task | None = None
supervisor = Supervisor(store)
bus = Bus(store)
# Правила пробуждения: условие живёт здесь, а не у того, кого будят. Ему
# «взглянуть» значит проснуться и заплатить целым ходом за взгляд, а здесь
# условие не стоит ничего, пока не сработало.
правила = rules.Правила(store)
будильники = alarms.Будильники(правила)

# Факты о папках и расход по проектам считает отдельный процесс-обходчик
# (`app/facts.py`); панель читает готовое из `.cache/facts/`.
факты = facts.Кэш()
_известные_пути: set[str] = set()
_список_обходчику: list[str] = []
app = FastAPI(title="control plane", docs_url=None, redoc_url=None)


def адресат(addr: str) -> tuple[str, bool]:
    """
    Свести адрес письма к настоящему и сказать, известен ли он вообще.

    Адресов у сессии два — короткий и идентификатор переписки, — а пишут ещё и
    третьим: именем, которым сессия названа в панели. Имени шина не знала, и
    письмо на имя ложилось в очередь навсегда: очередь разбирают по двум
    адресам сессии, среди которых имени нет. Ответ отправки при этом был
    неотличим от «адресат жив, но занят».

    Имя приводим к идентификатору переписки, а не к короткому адресу: короткий
    не переживает перезапуска, а очередь может ждать дольше. Приводим только
    если имя одно на весь парк — угадывать за двух одинаковых нельзя.

    Возвращает (адрес, известен ли).
    """
    return свести_адрес(addr, _живые(), _парк())


def _живые() -> dict[str, str]:
    """Короткий адрес → переписка, только живые управляемые сессии."""
    # Копией, а не по живому словарю: сессии заводятся и умирают в других
    # потоках, и обход на живом словаре падает ровно тогда, когда парк шевелится.
    return {sid: (s.claude_sid or "") for sid, s in dict(supervisor.sessions).items()
            if s.proc.isalive()}


def _надолго(короткий: str) -> str:
    """
    Адрес, под которым письмо ляжет в базу: переписка вместо короткого.

    Короткий адрес не переживает перезапуска панели, а письмо может ждать
    дольше, чем живёт процесс (аудит 25.09, ошибка 3: письмо #167 осиротело на
    коротком). Переписки нет у оболочки и у только что поднятой сессии — им
    остаётся короткий, и его переведёт `bus.в_переписки()`, когда переписка
    будет записана.
    """
    с = supervisor.sessions.get(короткий)
    return (с.claude_sid or короткий) if с is not None else короткий


ПАРК_ПОМНИТ = 30 * 86400        # месяц: дольше сессию не воскрешают


def _парк() -> list[dict]:
    """
    Все сессии, которых панель знает, — живые и спящие.

    Спящие нужны затем, что письмо спящему проекту осмысленно и должно ждать
    его подъёма. Пока парк состоял из одних живых, такой адрес был неотличим
    от опечатки, и приходилось выбирать между «терять письма» и «плодить
    сирот».
    """
    порог = time.time() - ПАРК_ПОМНИТ
    парк = [{**s, "live": True, "at": s.get("updated") or s.get("started") or 0}
            for s in live.index.sessions()]
    знакомые = {s["sid"] for s in парк}
    for s in store.sessions():
        переписка = s.get("claude_sid") or ""
        if not переписка or переписка in знакомые:
            continue
        if (s.get("created_at") or 0) < порог:
            continue
        знакомые.add(переписка)
        парк.append({"sid": переписка, "name": "", "cwd": s.get("cwd") or "",
                     "live": False, "at": s.get("created_at") or 0})
    return парк


def _очередь_с_адресами() -> list[dict]:
    """
    Витрина недоставленных — с отметкой, есть ли у письма адресат вообще.

    Без отметки безнадёжное письмо выглядит как ждущее: и то и другое просто
    «лежит N часов». Разница же полная — ждущее приедет при первом подъёме
    адресата, а письмо на адрес, который никуда не сводится, не приедет
    никогда. Наступали на это дважды за час 3 сентября.
    """
    живые = _живые()
    парк = _парк()
    строки = bus.undelivered()
    for м in строки:
        адрес = str(м.get("to_addr") or "")
        м["известен"] = свести_адрес(адрес, живые, парк)[1]
        # Когда письмо снимется само и кем сменён адресат. Без этого очередь
        # показывала бы только «лежит N часов», и отправитель не успел бы
        # переслать письмо сменившей переписке до того, как оно уйдёт по сроку.
        новая = сменена_ли(адрес, живые, парк)
        м["истекает"] = _истекает(м, новая)
        if новая:
            м["сменена"] = {"переписка": новая.get("sid"), "имя": новая.get("name") or ""}
    return строки


def deliver_message(from_addr: str, to_addr: str, body: str,
                    subject: str = "", queue_only: bool = False) -> dict:
    """
    Отправка по шине с немедленной доставкой, если адресат управляем.

    Правило доставки живёт здесь одно на всех: им пользуется и обычная
    отправка, и возврат результата делегированной задачи. Две копии этого
    правила разошлись бы ровно в тот момент, когда одна из них понадобится.

    `queue_only` — положить в очередь и НЕ доставлять, даже если адресат жив.
    Нужно затем, что письмо самому себе «на потом» иначе не оставить вовсе:
    живой сессии всё доставляется сразу, а перед перезапуском панели живы все.
    Такое письмо кладётся на тот адрес, который назвали, без приведения к
    короткому: короткий адрес не переживает перезапуска, а переписка переживает.
    Короткий адрес управляемой сессии, наоборот, сразу переводится в её
    переписку, если она известна, — ровно по той же причине.

    В базу адресат ложится перепиской (`_надолго`), а не коротким адресом, и
    отправитель — тоже, если это управляемая сессия: по переписке рисуются
    провода на карте (`graph.js` ищет концы по ней), и на неё же получатель
    ответит, когда короткого адреса отправителя уже не будет.
    """
    from_addr = _надолго(str(from_addr or ""))
    if queue_only:
        mid = bus.send(from_addr, _надолго(to_addr), body, subject)
        out = {"id": mid, "delivered": False, "queued": True,
               "note": "положено в очередь, доставится при следующем подъёме адресата"}
        # Отказа здесь быть не может — в этом и смысл ручного откладывания:
        # письмо оставляют сессии, которой ещё нет. Но сказать, что адресата
        # пока не видно, надо: иначе опечатка в таком письме неотличима от
        # намеренного «оставлю на будущее».
        if not адресат(to_addr)[1]:
            out["известен"] = False
            out["note"] = ("положено в очередь, но адресата сейчас нет ни среди "
                           "живых, ни среди известных панели: письмо дождётся, "
                           "только если такая сессия появится")
        return out
    # Адрес приводим к управляемому: снаружи пишут по идентификатору переписки
    # или по имени из панели, а живость сессии знает только короткий адрес.
    короткий, известен = адресат(to_addr)
    if not известен:
        # В базу не пишем вовсе. Раньше письмо на выдуманный адрес ложилось в
        # очередь вместе с честным «адресата нет» — и оставалось там навсегда,
        # потому что разобрать его некому по определению. Витрина
        # недоставленного заполнялась бы опечатками, и настоящее застрявшее
        # письмо в ней утонуло бы. Спящий адресат к этому отношения не имеет:
        # он в парке есть, письмо ему ложится и ждёт подъёма.
        return {"id": None, "delivered": False, "queued": False, "известен": False,
                "note": "адресат не найден ни среди живых сессий, ни среди "
                        "известных панели: письмо НЕ отправлено. Адресом годятся "
                        "короткий идентификатор, идентификатор переписки, имя "
                        "сессии или имя проекта."}
    куда = _надолго(короткий)
    mid = bus.send(from_addr, куда, body, subject)
    if supervisor.alive(короткий):
        head = f"[шина от {from_addr}]" + (f" {subject}" if subject else "")
        # Доставленным письмо считается после записи в сессию, а не после
        # вызова: send_command лишь заводит поток. Если запись не удалась,
        # строка останется в очереди и уедет при следующем разборе — это и
        # есть разница между «пережили перезапуск» и «думаем, что пережили».
        _в_пути[mid] = time.time()
        supervisor.send_command(короткий, f"{head}: {body}",
                                done=lambda: _доставлено(mid))
        return {"id": mid, "delivered": True, "to": куда}
    return {"id": mid, "delivered": False, "queued": True, "to": куда}


# --- жизнь письма в очереди ------------------------------------------------
#
# Очередь разбиралась только при подъёме сессии (`supervisor.on_ready`). Письмо,
# которое не дошло до ЖИВОЙ сессии (enter не подтвердился, сессия ещё
# поднималась), ждало следующего подъёма — то есть перезапуска панели, а до
# него могли пройти сутки. Теперь очередь разбирается и кругом (`_watch_bus`),
# но только у готовых сессий: см. `_готова`.

# Срок годности обычного письма — неделя. Столько же длится недельное окно
# лимита: сессия, которую не подняли за целое окно, для этого письма уже не
# поднимется, а его контекст (планы, пути, «продолжай с того места») устарел.
# Замеры: #167 пролежало 518 ч и не понадобилось никому; «делегирование done»
# лежало двое суток, и заметил его человек. Меньше недели — рискованно: письмо
# «себе на после перезапуска» и письмо в спящий проект законно ждут днями.
BUS_LETTER_TTL = 7 * 86400.0
# Письмо переписке, которую в её проекте сменила более новая живая, — сутки
# от того, что позже: письма или появления сменившей. Сутки — чтобы вернуться
# к старой переписке «завтра» было можно, но не держать письмо неделями.
BUS_SUPERSEDED_TTL = 24 * 3600.0
# Кто пишет письма, которые ЖДУТ подъёма, — у них срока нет: будильник с
# `поднять` и письмо перезапуска панели (`tools/restart_panel.py`) и есть
# «разбуди, когда встанешь». У писем правил свой срок, три часа
# (RULE_LETTER_TTL): они про «сейчас».
BUS_WAITS = ("будильник", "перезапуск")
BUS_EVERY = 15.0
# Сколько считать письмо «в пути»: send_command держит замок и ждёт приёма
# до ENTER_WINDOWS (11 с) плюс пауза перед enter, а писем в очереди на сессию
# может быть несколько. Раньше этого срока тот же текст второй раз не подаём.
В_ПУТИ = 90.0
# Готовность без отчёта движка: столько же ждёт подъём (`supervisor.spawn`,
# cap=180). Openclaude без хуков не отчитывается вовсе — не ждать же его вечно.
ГОТОВ_БЕЗ_ОТЧЁТА = 180.0
# Сколько после последнего ввода не трогать сессию: человек мог набирать
# в её терминале, и письмо, вклеенное посреди его строки, ушло бы вместе с ней.
ТИШИНА_ВВОДА = 20.0

# Письма, поданные в сессию и ещё не подтверждённые: id → когда подали.
_в_пути: dict[int, float] = {}
# Проверка «не подано ли уже» и отметка «подано» — одним шагом: разбор при
# подъёме и разбор кругом идут в разных потоках и видят одну и ту же очередь.
_в_пути_замок = threading.Lock()


def _доставлено(mid: int) -> None:
    bus.mark_delivered([mid])
    _в_пути.pop(mid, None)


def _истекает(м: dict, новая: dict | None) -> float | None:
    """Когда письмо снимется по сроку; None — не снимется (ждёт подъёма)."""
    кто = str(м.get("from_addr") or "")
    if кто in BUS_WAITS:
        return None
    at = float(м.get("at") or 0)
    if кто == "правила":
        return at + RULE_LETTER_TTL
    срок = at + BUS_LETTER_TTL
    if новая:
        срок = min(срок, max(at, float(новая.get("started") or новая.get("at") or 0))
                   + BUS_SUPERSEDED_TTL)
    return срок


def _прополоть_очередь(сейчас: float | None = None) -> list[dict]:
    """
    Снять письма, которым больше некого ждать: по сроку годности и сменённым.

    Не молча: каждое снятое уходит в журнал событий целиком, с телом, — его
    можно найти и прочитать, и прошлое снятие 25.09 пришлось сохранять руками
    (docs/bus-dropped-2026-09-25.json). Письма правил здесь не трогаются: их
    снимает свой круг (`_снять_устаревшие_письма_правил`), будильники и письма
    перезапуска — не снимаются вовсе.
    """
    сейчас = time.time() if сейчас is None else сейчас
    очередь = bus.очередь()
    if not очередь:
        return []
    живые, парк = _живые(), _парк()
    снятые = []
    for м in очередь:
        кто = str(м.get("from_addr") or "")
        if кто in BUS_WAITS or кто == "правила":
            continue
        новая = сменена_ли(str(м.get("to_addr") or ""), живые, парк)
        срок = _истекает(м, новая)
        if срок is None or сейчас < срок:
            continue
        if новая and срок < float(м["at"]) + BUS_LETTER_TTL:
            причина = (f"адресата сменила в проекте более новая живая переписка "
                       f"{новая.get('sid')} ({новая.get('name') or '—'}), а письмо "
                       f"пролежало после этого больше {BUS_SUPERSEDED_TTL / 3600:g} ч")
        else:
            причина = f"пролежало дольше срока годности ({BUS_LETTER_TTL / 86400:g} сут)"
        снято = bus.снять(м["id"])
        if снято is None:
            continue              # успело уехать — снимать нечего
        _в_пути.pop(м["id"], None)
        store.event("bus", "снято по сроку", {
            "письмо": снято, "причина": причина,
            "сменена": ({"переписка": новая.get("sid"), "имя": новая.get("name") or ""}
                        if новая else None)})
        снятые.append({"id": м["id"], "причина": причина})
    return снятые


def _статусы_движков() -> dict[str, str]:
    """Переписка → состояние по реестру движка (busy, idle, waiting, shell)."""
    return {s.get("sid"): str(s.get("status") or "") for s in live.index.sessions()}


def _готова(sess, статусы: dict[str, str], сейчас: float | None = None) -> bool:
    """
    Можно ли подать письмо этой сессии кругом, не дожидаясь её подъёма.

    Подъём у сессии один, а письмо, не дошедшее до неё живой, иначе ждало бы
    следующего. Но подавать в любой миг нельзя, и каждое условие здесь — от
    своей беды:

    * движок отчитался (хук или строка состояния) — иначе интерфейса ещё нет
      и текст уедет вместе с баннером (замер 2026-09-03, см. `_ready`);
      без отчёта — не раньше ГОТОВ_БЕЗ_ОТЧЁТА от запуска, как и подъём;
    * вывод молчит (`activity` = idle) — подтверждение enter меряется
      приростом вывода, и у печатающей сессии оно соврало бы «принят»;
    * по реестру движка сессия не работает, не ждёт ответа на вопрос и не
      сидит в оболочке — в открытый диалог вставка выбрала бы пункт меню;
    * ввода не было ТИШИНА_ВВОДА — в терминале мог набирать человек.
    """
    сейчас = time.time() if сейчас is None else сейчас
    if not sess.proc.isalive():
        return False
    if sess.engine != SHELL and not sess.hook_at and сейчас - sess.started_at < ГОТОВ_БЕЗ_ОТЧЁТА:
        return False
    if sess.last_in and сейчас - sess.last_in < ТИШИНА_ВВОДА:
        return False
    if supervisor.activity(sess.id).get("state") != "idle":
        return False
    if статусы.get(sess.claude_sid or "") in ("busy", "waiting", "shell"):
        return False
    return True


def _разобрать(sess, строки: list[dict], живые: dict[str, str], парк: list[dict],
               кругом: bool = False) -> list[int]:
    """Подать сессии её письма из очереди. Возвращает, какие поданы."""
    rows = мои_письма(sess.id, строки, живые, парк)
    if not rows:
        return []
    сейчас = time.time()
    sent: list[int] = []
    for m in sorted(rows, key=lambda r: r["at"]):
        if m["id"] in sent:
            continue
        with _в_пути_замок:
            прошлая = _в_пути.get(m["id"])
            if прошлая is not None and сейчас - прошлая < В_ПУТИ:
                continue          # уже подано и ещё ждёт подтверждения
            _в_пути[m["id"]] = time.time()
        head = f"[шина от {m['from_addr']}]" + (f" {m['subject']}" if m["subject"] else "")
        # Отметка о доставке — в обратном вызове, по факту записи в сессию.
        # Не дошло — строка останется в очереди и уедет следующим разбором.
        # Пауза перед enter здесь больше обычной: при подъёме движок ещё
        # доводит себя до ума, а кругом — не убудет.
        #
        # Поле ввода чистим при подъёме всегда (там человека нет), а кругом —
        # только если это письмо уже подавали: прошлая попытка могла оставить
        # его набранным. Иначе Ctrl+U стёр бы строку, которую набирал человек.
        supervisor.send_command(sess.id, f"{head} (из очереди): {m['body']}",
                                done=lambda mid=m["id"]: _доставлено(mid),
                                settle=SETTLE_FRESH,
                                clear_first=(not кругом) or прошлая is not None)
        sent.append(m["id"])
        # По одному письму за раз с паузой: движок принимает ввод построчно,
        # и слипшиеся сообщения он прочитает как одно.
        time.sleep(0.4)
    if sent:
        store.event("bus", "drained", {"count": len(sent), "кругом": кругом,
                                       "addrs": sorted({m["to_addr"] for m in rows})}, sess.id)
    return sent


def _круг_шины() -> dict:
    """
    Один круг очереди: перевести короткие адреса, снять просроченное, подать
    письма готовым сессиям.
    """
    итог = {"переведено": bus.в_переписки(), "снято": len(_прополоть_очередь())}
    # Память о поданных не должна расти вечно: письмо могли снять руками.
    порог = time.time() - 86400
    for mid in [k for k, t in list(_в_пути.items()) if t < порог]:
        _в_пути.pop(mid, None)
    строки = bus.очередь()
    if not строки:
        return итог
    живые, парк, статусы = _живые(), _парк(), _статусы_движков()
    поданы = 0
    for sess in list(dict(supervisor.sessions).values()):
        if _готова(sess, статусы):
            поданы += len(_разобрать(sess, строки, живые, парк, кругом=True))
    итог["подано"] = поданы
    return итог


async def _watch_bus() -> None:
    """Мерно разбирать очередь шины (см. «жизнь письма в очереди» выше)."""
    while True:
        await asyncio.sleep(BUS_EVERY)
        try:
            await asyncio.to_thread(_круг_шины)
        except Exception as exc:      # шина не должна ронять панель
            store.event("bus", "круг сорвался", {"error": str(exc)})


def drain_queue(sess) -> None:
    """
    Разобрать очередь писем, пришедших сессии, пока она не работала.

    Раньше очередь не разбирал никто: письмо мёртвому адресату ложилось в
    таблицу и оставалось там навсегда. Отправителя об этом честно
    предупреждали, но предупреждение — не доставка, и оркестрация без неё не
    работает.

    Адресов у сессии несколько: свой, идентификатор переписки, имя, проект,
    устаревшее имя. Короткий живёт, пока жив процесс; длинный переживает
    перезапуски; имя и проект — то, чем её зовут вслух. Поэтому очередь
    спрашивается тем же сведением, что и отправка: перечислять адреса здесь
    заново значит однажды разойтись с отправкой и оставить письмо сиротой при
    живом адресате.

    Зовётся и тогда, когда сессия назвала переписку (`_discover_sid` →
    `_ready`): письма, положенные на её короткий адрес до этого, переезжают
    на переписку сразу, а не только кругом. Иначе перезапуск панели в эти
    секунды оставил бы их на адресе, которого больше нет.
    """
    if sess.claude_sid:
        bus.readdress(sess.id, sess.claude_sid)
    _разобрать(sess, bus.очередь(), _живые(), _парк())


supervisor.on_ready = drain_queue
# Предел одновременных задач ставится на старте: здесь настройки ещё не
# читаны (load_config объявлен ниже), а заводить второй читатель конфига ради
# одного числа — значит завести и второе место, где оно разойдётся.
delegator = delegate.Delegator(store, deliver=deliver_message)
# Опрос балансировщика заводится здесь, а адрес получает при старте: config
# читается функцией ниже, которой на этот момент ещё нет.
router_watch = router.Watch()
# Пригляд за консультантом — по той же причине и тем же порядком. Он живёт
# отдельным процессом намеренно: слушает сеть, а панель слушает только петлю,
# и сливать их нельзя (подробности в consultwatch).
consult_watch = consultwatch.Watch()


def load_config() -> dict:
    """
    Корни для обхода и то, с чем запускать сессии.

    Аргументы запуска вынесены в файл, а не зашиты: режим разрешений — это
    решение пользователя, и приложение не вправе тихо запускать сессию не так,
    как он запускает её сам. Умолчание взято с того, как сессии запускаются
    на этой машине руками; без него сессия встаёт в manual и ждёт
    подтверждений, которых из веб-терминала никто не даст.
    """
    default = {
        "roots": [str(Path(__file__).parent.parent.parent)],
        "claude_args": ["--dangerously-skip-permissions"],
        # Движки, которыми можно поднимать сессии. Плагины, MCP и настройки
        # каждый берёт из своего корня сам — приложению достаточно знать,
        # чем запускать и с какими ключами.
        # env — добавка к окружению движка, по умолчанию пустая. Пустая
        # намеренно: к какому провайдеру ходить, движок знает сам из своего
        # профиля, и выбирает его человек. Прописать адрес сюда значит молча
        # переопределить этот выбор — сессия из приложения пошла бы не туда,
        # куда та же сессия из терминала.
        #
        # Заполнять только если движок иначе не стартует. Такой случай был:
        # openclaude проверяет адрес провайдера с ключом ДО того, как
        # прочитает профиль, и с адресом 0.0.0.0 (движок считает его
        # нелокальным) отказывался стартовать вовсе.
        "launchers": {
            "claude": {"command": "claude",
                       "args": ["--dangerously-skip-permissions"],
                       "env": {}},
            "openclaude": {"command": "openclaude",
                           "args": ["--dangerously-skip-permissions"],
                           "env": {}},
        },
        # Оркестратор — такой же офис, просто стоящий в середине карты.
        # Отдельный каталог даёт ему всё то же, что и остальным: свои сессии,
        # знания, задачи, память и штат.
        "orchestrator": str(Path(__file__).parent.parent / "orchestrator"),
        # Балансировщик ключей, на котором работает openclaude. Настройки его
        # приложение не трогает — их роутер перечитывает сам. А вот поднять
        # его, когда он лежит, приложение умеет: без роутера сессии
        # openclaude просто не работают, и ждать человека тут нечего.
        "ultraapi": {
            "url": router.DEFAULT_URL,
            "cwd": r"C:\ULTRAAPI",
            "command": ["python", "API.py"],
            "autostart": True,
            # Свой файл, а не router.log: тот роутер ведёт сам, и сливать
            # два потока в один значит испортить оба.
            "log": r"C:\ULTRAAPI\router.stdout.log",
        },
        # Консультант: отдельная страница для личных консультаций в сети.
        # Отдельный процесс, потому что слушает он `0.0.0.0`, а панель — только
        # петлю, и это решение не про удобство. Панель его поднимает, когда он
        # не отвечает: приходят к нему с телефона, а телефон о процессах не
        # знает вовсе, и поднять было бы некому.
        #
        # `command` здесь — чем консультант зовёт ДВИЖОК, а не чем поднимать
        # его самого: сервер поднимается тем же интерпретатором, что и панель
        # (consultwatch._по_умолчанию), и держать этот путь в настройках
        # значило бы сломать подъём при переезде на другой Python.
        "consult": {
            "root": r"C:\WORKS\consult",
            "port": consultwatch.DEFAULT_PORT,
            "autostart": True,
            "parallel": 4,
            "command": ["claude"],
            "log": str(Path(__file__).parent.parent / "consult.stdout.log"),
        },
    }
    if CONFIG.exists():
        try:
            return {**default, **json.loads(CONFIG.read_text(encoding="utf-8"))}
        except (OSError, json.JSONDecodeError):
            pass
    CONFIG.write_text(json.dumps(default, ensure_ascii=False, indent=2), encoding="utf-8")
    return default


# Реестр узлов живёт при модуле, как хранилище: маршруты и снимок зовут его
# напрямую, а слушатель поднимается в старте — ему нужен цикл событий.
# Стоит здесь, а не сразу за `store`: адреса и реле берутся из настроек, а
# `load_config` объявлен ниже хранилища.
def _nodes_cfg() -> dict:
    return load_config().get("nodes") or {}


def _nodes_urls(ncfg: dict) -> list[str]:
    """
    Адреса, которые попадут в связку узла.

    Заданные в настройках — как есть. Пустые складываем сами: петля плюс все
    адреса локальной сети этого ПК. Петля первой: узел на этой же машине не
    должен ходить через сетевую карту, которая может быть и выключена.
    """
    urls = [u for u in (ncfg.get("urls") or []) if isinstance(u, str) and u]
    if urls:
        return urls
    _, _, port = str(ncfg.get("listen") or "0.0.0.0:8935").rpartition(":")
    port = port or "8935"
    # Тот же отбор адресов, что в tools/nodes_install.py (lan_ips): правишь
    # здесь — правь и там. Дублирование принято сознательно: установщик
    # должен работать без импорта панели. 192.168.56.* — host-only адаптер
    # VirtualBox, из локальной сети он недостижим.
    lan = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if (ip.startswith("192.168.") or ip.startswith("10.")) and not ip.startswith("192.168.56."):
                lan.add(ip)
    except OSError:
        pass
    return [f"ws://127.0.0.1:{port}/ws/node"] + [f"ws://{ip}:{port}/ws/node" for ip in sorted(lan)]


nodes_reg = nodes.Registry(store, root=Path(__file__).parent.parent / "nodes",
                           urls=_nodes_urls(_nodes_cfg()),
                           relay=load_config().get("uplink") or {},
                           log=lambda s: print(f"⛁ {s}", flush=True))
_nodes_listener: nodelisten.Listener | None = None
# Ссылка на задачу слушателя держится нарочно, как у трубы: задачу без ссылок
# сборщик мусора вправе унести, и порт узлов закрылся бы молча.
_nodes_task: asyncio.Task | None = None

NODES_ROOT = Path(__file__).parent.parent / "nodes"


def _nodes_cfg_full() -> dict:
    """Раздел nodes плюс корни парка: пустой fs_roots значит «корни проектов»."""
    cfg = load_config()
    n = dict(cfg.get("nodes") or {})
    n["_roots_fallback"] = [r for r in (cfg.get("roots") or []) if isinstance(r, str)]
    return n


def _job_done_notice(row: dict) -> None:
    """
    Итог задачи: событие для страницы (announce читает смену статуса из
    снимка) и письмо владельцу по шине — так агент узнаёт без опроса, как
    узнаёт итог делегирования.
    """
    spec = row.get("spec") or {}
    name = spec.get("name") or row["id"][:8]
    node = store.node(row.get("node_id") or "") or {}
    out_dir = NODES_ROOT / "jobs" / row["id"] / "out"
    size = sum(p.stat().st_size for p in out_dir.rglob("*") if p.is_file()) if out_dir.exists() else 0
    store.event("узлы", "job.done", {"id": row["id"], "name": name, "node": node.get("name"),
                                     "status": row["status"], "outcome": row.get("outcome"), "wall_s": row.get("wall_s")})
    owner = row.get("owner") or {}
    if not owner.get("session"):
        return
    head = (f"задача «{name}» завершена: {row.get('outcome') or row['status']}, {int(row.get('wall_s') or 0)} с, "
            f"артефакты {size >> 20} МБ")
    tail = "\n".join(jobs_flow.log_text(row["id"], 8192).splitlines()[-30:])
    body = f"{head}\nid {row['id']}" + (f"\nпричина: {row['error']}" if row.get("error") else "") + \
           (f"\nхвост лога:\n{tail}" if tail else "")
    try:
        deliver_message(f"узел/{node.get('name') or '?'}", owner["session"], body, f"задача {row['status']}")
    except Exception as exc:  # доставка не имеет права уронить учёт задачи
        print(f"⛁ письмо о задаче {row['id'][:8]} не ушло: {exc}", flush=True)


packer = packer_mod.Packer(NODES_ROOT, store, _nodes_cfg, log=lambda s: print(f"⛁ {s}", flush=True))
jobs_flow = nodejobs.JobFlow(store, nodes_reg, NODES_ROOT, _nodes_cfg_full, log=lambda s: print(f"⛁ {s}", flush=True))
nodes_reg.jobs = jobs_flow
job_scheduler = scheduler_mod.Scheduler(store, nodes_reg, jobs_flow, packer, _nodes_cfg,
                                        log=lambda s: print(f"⛁ {s}", flush=True))
jobs_flow.on_terminal = job_scheduler.on_terminal
jobs_flow.on_done = _job_done_notice
_scheduler_task: asyncio.Task | None = None


def limits_view() -> dict:
    """
    Лимиты в процентах и в оценке токенов.

    Проценты приходят из statusline — больше их взять неоткуда, ни один файл
    их не хранит. Сами лимиты Anthropic в токенах не объявляет, поэтому размер
    окна оценивается обратным счётом: сколько израсходовано за текущее окно по
    транскриптам, делим на долю процента. Это оценка, и она подписана как
    оценка — но она отвечает на вопрос «сколько ещё можно», а процент не
    отвечает.
    """
    m = store.latest_limits()
    if not m:
        return {}
    out = {"at": m.get("at"), "ctx_pct": m.get("ctx_pct"),
           "ctx_size": m.get("ctx_size"), "cost_usd": m.get("cost_usd"),
           # Сколько секунд назад приходил последний отчёт вообще. Нужно
           # затем, что движок шлёт строку состояния, когда рисует, а не по
           # часам: у молчащей сессии число застывает и продолжает выглядеть
           # свежим. Замерено — паузы доходят до пятидесяти минут.
           "свежесть": m.get("свежесть")}
    now = time.time()
    # Третье ведро — понедельный расход по моделям Fable. Приходит не из
    # строки состояния (её контракт про него не знает), а от поллера `/usage`;
    # форма наружу ровно та же, что у первых двух: {pct, reset, left_sec}.
    for key, span in (("5h", 5 * 3600), ("7d", 7 * 86400), ("fable", 7 * 86400)):
        pct = m.get(f"limit_{key}_pct")
        reset = m.get(f"limit_{key}_reset")
        if pct is None:
            continue
        row = {"pct": pct, "reset": reset,
               "left_sec": max(0, (reset or 0) - now) if reset else None}
        # Оценки остатка в токенах у помодельного ведра быть не может:
        # `live.index.usage_since` суммирует расход ВСЕХ моделей, и деление
        # его на процент одной модели дало бы уверенно неверное число.
        # Лучше не показать оценку, чем показать выдуманную.
        if key != "fable" and reset and pct > 3:
            used = live.index.usage_since(
                reset - span, под=engines.projects_dir(engines.DEFAULT))
            budget = used["tokens"] / (pct / 100.0)
            row.update({
                "used_tokens": used["tokens"],
                "budget_tokens": round(budget),
                "left_tokens": round(budget - used["tokens"]),
                "turns": used["turns"],
                "estimate_partial": used["partial"],
            })
        out[key] = row
    return out


def router_brief() -> dict:
    """
    Что показывать наверху про балансировщик: какая модель отвечает сейчас.

    Наверх едет только текущая модель и её остаток. Полный разбор по ключам
    живёт на своей странице — в статус-баре важен один вопрос: на чём сейчас
    работает openclaude и надолго ли этого хватит.
    """
    snap = router_watch.snapshot()
    if not snap.get("ok"):
        return {"ok": False, "error": snap.get("error", "")}
    return {"ok": True, "text": snap.get("text") or {},
            "tts": snap.get("tts") or {}, "totals": snap.get("totals") or {}}


def consult_brief() -> dict:
    """
    Что показывать про консультанта: разрешён ли ему Fable и жив ли он.

    Три поля, а не весь снимок наблюдателя: в строке лимитов рисуется галочка
    и, при беде, её состояние — а разбор «почему лежит» живёт в
    `/api/consult/health`, куда ходят по нажатию, а не тридцать раз в минуту.

    Адрес отдаётся петлевой: страница панели открыта на этой же машине, а
    сетевой адрес консультанта живёт у него самого (`/api/link` с QR) —
    выдавать вторую правду об одном адресе значит однажды их развести.
    """
    snap = consult_watch.snapshot()
    return {
        "fable": bool(store.get_setting("consult.fable", False)),
        "alive": bool(snap.get("alive")),
        "url": consult_watch.url,
    }


def build_state() -> dict:
    """
    Один снимок всего, что показывает интерфейс.

    Собирается заново на каждый вызов: обнаружение читает только метаданные
    файлов, поэтому дешевле держать состояние вычисляемым, чем синхронизировать
    его копию и ловить рассинхрон.
    """
    cfg = load_config()
    prefs = store.project_prefs()
    by_cwd = live.index.by_cwd()
    metrics = store.latest_metrics()
    ctx_window = (store.latest_limits() or {}).get("ctx_size") or 0
    projects = []
    orc = str(Path(cfg["orchestrator"]).resolve())
    for info in discover(cfg["roots"], extra=[orc]):
        d = info.as_dict()
        p = prefs.get(info.path.lower(), {})
        d["favorite"] = bool(p.get("favorite", 0))
        d["hidden"] = bool(p.get("hidden", 0))
        d["forgotten"] = bool(p.get("forgotten", 0))
        d["rank"] = p.get("rank", 0)
        d["tags"] = p.get("tags", "")
        d["grp"] = p.get("grp") or ""
        d["is_orchestrator"] = info.path.lower() == orc.lower()
        # Заданная вручную позиция побеждает автоматическую раскладку.
        d["px"] = p.get("px")
        d["py"] = p.get("py")
        # Сессии со своими метриками и субагентами — из фонового обхода.
        # Признак «жив» остаётся булевым: его читают и список, и граф, и тесты.
        d["sessions"] = by_cwd.get(info.path.lower(), [])
        roles = d.get("roles") or {}
        for i, s in enumerate(d["sessions"]):
            # Роль сессии объявляет офис (roles.json). Пока не объявлена,
            # старшая живая сессия считается мейном — это верно почти всегда
            # и лучше, чем безымянные одинаковые ячейки.
            s["role"] = (roles.get(s["sid"]) or roles.get(s["sid"][:8])
                         or roles.get(s["name"]) or ("мейн" if i == len(d["sessions"]) - 1 else ""))
            for a in s.get("subagents") or []:
                a["role"] = roles.get(a["id"]) or roles.get(a["file"]) or ""
            # Размер окна знает только statusline; из транскрипта видно лишь
            # сколько токенов в нём лежит. Считаем долю, когда окно известно.
            own = metrics.get(s["sid"]) or {}
            s["ctx_size"] = own.get("ctx_size") or ctx_window
            s["ctx_pct"] = own.get("ctx_pct") or (
                round(s["stats"]["ctx_tokens"] / s["ctx_size"] * 100, 1)
                if s["ctx_size"] else None)
        d["live"] = bool(d["sessions"]) or bool(d["procs"]) or info.live_sessions > 0
        # Факты и расход — малые сводки из кэша обходчика (только чтение).
        d.update(факты.для_карты(info.path))
        projects.append(d)

    # Только незакрытые.
    #
    # Раньше сюда шла вся таблица — каждая сессия, когда-либо заведённая на
    # этой машине. Читателя у закрытых нет ни одного: и панель, и граф, и
    # проекция для телефона отбирают из этого списка `alive`, а закрытая
    # сессия им по определению не бывает. Зато цена росла с каждым днём —
    # снимок собирается раз в две секунды и целиком уезжает всем смотрящим.
    # Замерено на живой базе: 525 записей, из них незакрытых два десятка;
    # снимок 370 КБ, сборка 0.34 с. Тридцать раз в минуту, вечно, и с каждой
    # заведённой сессией немного дороже. Отсюда же и `MemoryError` в журнале
    # провода состояния.
    #
    # Прошлое от этого не теряется: оно в таблице, и его показывает архив
    # офиса, а не снимок.
    sessions = store.sessions(include_exited=False)
    for s in sessions:
        s["alive"] = supervisor.alive(s["id"])
        s["metrics"] = metrics.get(s["claude_sid"] or "") or metrics.get(s["id"])
        s["activity"] = supervisor.activity(s["id"])
        # Все процессы сессии, а не только pty: по ним интерфейс узнаёт свою
        # сессию среди найденных обходом. У openclaude pty и движок — разные
        # процессы, и по одному pid она в парке не узнавалась.
        s["pids"] = supervisor.family(s["id"]) if s["alive"] else []

    managed = {}
    for s in sessions:
        if s["alive"]:
            managed[s["cwd"].lower()] = managed.get(s["cwd"].lower(), 0) + 1
    for d in projects:
        d["managed_sessions"] = managed.get(d["path"].lower(), 0)

    # Обходчику — список проектов: работающие первыми, их цифры нужнее свежими.
    # Пишем, только когда список изменился.
    global _список_обходчику
    _известные_пути.update(p["path"].lower() for p in projects)
    список = [p["path"] for p in sorted(projects, key=lambda p: (not p.get("live"),
                                                                -(p.get("last_activity") or 0)))]
    if список != _список_обходчику:
        _список_обходчику = список
        try:
            facts._записать(facts.КЭШ / "проекты.json", список)
        except OSError:
            pass

    # Чем кончился последний ход каждой живой сессии — по хукам движка
    # (Stop, Notification, PreCompact, SessionEnd; пересылает их
    # tools/hook_forward.py). Карта сможет показать «ждёт человека» и
    # «сжимается», не гадая по тишине вывода.
    хуки = store.последние_хуки([s.get("sid") for p in projects
                                 for s in p.get("sessions") or []]
                                + [s.get("claude_sid") for s in sessions])
    for p in projects:
        for s in p.get("sessions") or []:
            s["хук"] = хуки.get(s.get("sid"))
    for s in sessions:
        s["хук"] = хуки.get(s.get("claude_sid") or "")

    return {
        "projects": projects,
        "sessions": sessions,
        # Ключа `events` (25 последних событий журнала) больше нет: его не
        # читал никто — ни страница, ни телефон, ни проекция, ни MCP (сверено
        # 25.09), — а с пересылкой хуков он состоял бы из одних хуков и ехал
        # в каждом снимке раз в две секунды.
        "bus": bus.links(),
        # Что лежит недоставленным. Раньше снимок показывал только связи —
        # кто с кем говорил, — и письмо, не дошедшее ни до кого, не было видно
        # нигде вообще.
        "bus_pending": _очередь_с_адресами(),
        "groups": store.groups(),
        # Делегированные задачи: их немного и они в памяти, поэтому едут
        # целиком — интерфейс раскладывает их по офисам сам.
        "delegated": delegator.listing(),
        "limits": limits_view(),
        # Второй лимит парка, никак не связанный с лимитом аккаунта: на чём
        # сейчас работает openclaude и сколько там осталось. Из фонового
        # опроса, поэтому снимок от него не замедляется.
        "router": router_brief(),
        # Консультант: включён ли ему Fable и отвечает ли он сам. Едет в
        # снимке, а не отдельным запросом, ровно потому, что рисуется в одной
        # строке с полосами лимитов — второй круг опроса ради одной галочки
        # означал бы, что она отстаёт от соседей на своё же время.
        "consult": consult_brief(),
        # Чем запустится новая сессия — показываем до запуска, а не после.
        "spawn_args": cfg.get("claude_args") or [],
        # К каждому набору запуска добавлен его движок: интерфейсу нужно знать
        # не только чем запускать, но и в чьём корне потом искать сессию.
        # Строки среди наборов пропускаем: настройки правит человек, и
        # пояснение рядом с описываемым — обычное дело в этом файле. Раньше
        # такая строка роняла весь снимок состояния.
        "launchers": {
            name: {**entry, "engine": launcher_engine(name, entry)}
            for name, entry in (cfg.get("launchers") or {}).items()
            if isinstance(entry, dict)
        },
        # Узлы парка: устройства, связанные с панелью, с последним состоянием
        # и очком. В снимке, а не отдельным запросом: карта рисует их рядом с
        # офисами, и отставать от них на свой круг опроса им незачем.
        "nodes": nodes_reg.snapshot(),
        "jobs": jobs_flow.listing(limit=100),
        "at": time.time(),
    }


def require_token(token: str = Query(default="")) -> None:
    if not secrets.compare_digest(token, TOKEN):
        raise HTTPException(status_code=401, detail="bad token")


class SpawnRequest(BaseModel):
    # Пустые допустимы: оболочку открывают одной кнопкой, и каталог тогда
    # выбирает сервер — первый корень парка.
    project: str = ""
    cwd: str = ""
    # Размер терминала того, кто поднимает. Не прислан — сессия встаёт в
    # 40×120, и это умолчание в базу как размер смотрящего не пишется.
    rows: int | None = None
    cols: int | None = None
    args: list[str] | None = None      # None — взять из config.json
    launcher: str = "claude"           # имя набора запуска из config.json
    extra: list[str] = []              # добавка к ключам движка (--resume и т.п.)
    model: str = ""                    # закрепить модель на всю сессию
    create: bool = False               # завести каталог, если его ещё нет


def launcher_engine(name: str, cfg_entry: dict) -> str:
    """
    Каким движком считать этот набор запуска.

    Обычно имя набора и есть имя движка. Но набор можно завести и свой —
    например «claude на опусе», — и тогда движок объявляется явно, иначе
    сессия писала бы транскрипт в один корень, а искали бы её в другом.

    Оболочка (powershell, cmd) движком не считается вовсе: у неё нет ни
    корня, ни транскрипта, и сводить её к claude нельзя.
    """
    declared = cfg_entry.get("engine") or name
    return SHELL if declared == SHELL else engines.resolve(declared)


class CommandRequest(BaseModel):
    text: str


@app.middleware("http")
async def no_cache(request, call_next):
    """
    Страницу и статику браузер держать у себя не должен.

    Правка graph.js не доезжала до открытого окна: браузер отдавал старый
    модуль из кеша, и починка выглядела как «не починилось». На петле
    перечитать файл стоит нисколько, а расхождение кода с экраном — дорого.
    """
    resp = await call_next(request)
    if request.url.path in ("/", "/ultraapi") or request.url.path.startswith("/static"):
        resp.headers["Cache-Control"] = "no-store, must-revalidate"
    return resp


def page(name: str) -> HTMLResponse:
    """Отдать страницу, проставив версию модуля и метку сборки."""
    html = (STATIC / name).read_text(encoding="utf-8")
    stamp = int(max(f.stat().st_mtime for f in STATIC.glob("*")))
    # Версия в адресе модуля: даже если браузер решит кешировать, новый
    # адрес он всё равно запросит заново.
    html = html.replace("./static/graph.js", f"./static/graph.js?v={stamp}")
    html = html.replace("./static/facts-ui.js", f"./static/facts-ui.js?v={stamp}")
    html = html.replace("__BUILD__", time.strftime("%H:%M", time.localtime(stamp)))
    return HTMLResponse(html, headers={"Cache-Control": "no-store, must-revalidate"})


@app.get("/")
async def index() -> HTMLResponse:
    return page("index.html")


@app.get("/ultraapi")
async def ultraapi_page() -> HTMLResponse:
    """
    Отдельная страница балансировщика.

    Отдельная, а не ячейка на карте: у роутера свой ритм — ключи выгорают и
    возвращаются минутами и часами, — и смотреть на него нужно подряд, а не
    в промежутке между офисами. Токен страница берёт из адреса, как и карта.
    """
    return page("ultraapi.html")


class PrefRequest(BaseModel):
    path: str
    favorite: bool | None = None
    hidden: bool | None = None
    rank: int | None = None
    tags: str | None = None
    px: float | None = None
    py: float | None = None
    # Группа офиса. Её здесь не было, и это молча ломало всю затею с группами:
    # pydantic выбрасывает незаявленные поля без единого слова, запрос отвечал
    # «ok», группа заводилась в своей таблице — и оставалась пустой навсегда.
    # Пустая строка не то же самое, что отсутствие: это «вернуть в парк».
    grp: str | None = None


@app.post("/api/projects/reset-layout", dependencies=[Depends(require_token)])
async def reset_layout() -> JSONResponse:
    store.clear_positions()
    return JSONResponse({"ok": True})


@app.get("/api/state", dependencies=[Depends(require_token)])
async def state() -> JSONResponse:
    return JSONResponse(build_state())


# --- лёгкие ответы для MCP --------------------------------------------------
#
# `office_self` и сведение имени проекта в MCP тянули полный снимок
# `/api/state`: 260–275 КБ и 0,4–0,8 с на сборку (обход проектов, транскриптов,
# процессов), с таймаутом 15 с на стороне MCP. Им из этого нужна малая часть.
# Маршруты ниже собирают только её — из того, что панель и так держит готовым:
# обход сессий (`live.index`), сводку лимитов, таблицу правил, реестр движков.


def _своя_сессия(кто: str) -> tuple[object | None, dict | None]:
    """Управляемая сессия и её запись в обходе — по короткому, переписке или имени."""
    кто = (кто or "").strip()
    упр = supervisor.sessions.get(кто)
    if упр is not None and not упр.proc.isalive():
        упр = None                # мёртвая под этим адресом — уже не «я»
    if упр is None:
        упр = next((s for s in dict(supervisor.sessions).values()
                    if s.claude_sid == кто and s.proc.isalive()), None)
    обход = live.index.sessions()
    переписка = (упр.claude_sid if упр is not None else "") or кто
    живая = next((s for s in обход if s.get("sid") == переписка), None)
    if живая is None:
        живая = next((s for s in обход
                      if (s.get("name") or "").strip().lower() == кто.lower()), None)
    if упр is None and живая is not None:
        упр = next((s for s in dict(supervisor.sessions).values()
                    if s.claude_sid == живая.get("sid") and s.proc.isalive()), None)
    return упр, живая


def _лимиты_со_скоростью(сейчас: float) -> dict:
    """
    Лимиты со скоростью расхода и прогнозом к сбросу.

    Скорость и прогноз — те же, что у правил `прогноз-5ч`/`прогноз-7д`
    (`rules.Правила.скорость`, наклон по ряду за 20 минут): две разные цифры
    прогноза в письме правила и в `office_self` читались бы как два разных
    будущего.
    """
    лимиты = limits_view()
    out: dict = {}
    for ключ, поле in (("5h", "limit_5h_pct"), ("7d", "limit_7d_pct"),
                       ("fable", "limit_fable_pct")):
        в = лимиты.get(ключ)
        if not в or в.get("pct") is None:
            continue
        pct, осталось = float(в["pct"]), в.get("left_sec")
        строка = {"pct": pct, "reset": в.get("reset"), "left_sec": осталось}
        for к in ("left_tokens", "budget_tokens"):
            if в.get(к) is not None:
                строка[к] = в[к]
        скорость = правила.скорость(поле)
        строка["скорость"] = скорость           # пункты процента в минуту
        if осталось:
            строка["прогноз"] = round(pct + скорость * (осталось / 60.0), 1)
            if скорость > 0 and pct < 100:
                до_сотни = (100.0 - pct) / скорость * 60.0
                if до_сотни < осталось:
                    # Кончится раньше, чем сбросится: когда именно.
                    строка["кончится"] = round(сейчас + до_сотни)
        out[ключ] = строка
    if лимиты.get("свежесть") is not None:
        out["свежесть"] = лимиты["свежесть"]
    return out


def _я(кто: str) -> dict:
    сейчас = time.time()
    упр, живая = _своя_сессия(кто)
    if упр is None and живая is None:
        raise HTTPException(status_code=404, detail=f"сессия {кто} не найдена среди живых")
    переписка = (живая or {}).get("sid") or (getattr(упр, "claude_sid", "") or "")
    короткий = getattr(упр, "id", "") if упр is not None else ""
    cwd = (живая or {}).get("cwd") or getattr(упр, "cwd", "") or ""
    статы = (живая or {}).get("stats") or {}
    # Размер окна знает только строка состояния — берём последний отчёт этой
    # сессии, а без него общий (как `build_state`).
    окно, доля = None, None
    if переписка:
        with store._conn() as c:
            r = c.execute("SELECT ctx_pct, ctx_size FROM metrics WHERE session_id=?"
                          " ORDER BY at DESC LIMIT 1", (переписка,)).fetchone()
        if r is not None:
            окно, доля = r["ctx_size"], r["ctx_pct"]
    лимиты = _лимиты_со_скоростью(сейчас)
    окно = окно or (store.latest_limits() or {}).get("ctx_size")
    токенов = статы.get("ctx_tokens")
    if доля is None and окно and токенов:
        доля = round(токенов / окно * 100, 1)
    адреса = {a for a in (короткий, переписка, (живая or {}).get("name")) if a}
    свои = [п for п in правила.список() if п.get("кому") in адреса and п.get("включено")]
    будильники_ = []
    for п in свои:
        if п["вид"] not in alarms.ВИДЫ:
            continue
        н = п.get("настройки") or {}
        будильники_.append({"id": п["id"], "вид": п["вид"], "срок": н.get("срок"),
                            "записка": н.get("текст") or "",
                            "поднять": bool(н.get("поднять")), "новая": н.get("новая") or ""})
    почта = []
    if короткий:
        почта = мои_письма(короткий, bus.очередь(), _живые(), _парк())
    else:
        почта = [м for м in bus.очередь() if м.get("to_addr") in адреса]
    свои_делегаты = [{"id": j["id"], "status": j["status"], "elapsed": j["elapsed"],
                      "engine": j["engine"], "model": j["model"]}
                     for j in delegator.listing()
                     if j.get("parent") in адреса and j.get("status") in ("queued", "running")]
    return {
        "я": {"адрес": короткий, "переписка": переписка,
              "имя": (живая or {}).get("name") or "",
              "проект": Path(cwd).name if cwd else "", "путь": cwd,
              "движок": (живая or {}).get("engine") or getattr(упр, "engine", "") or "",
              "состояние": (живая or {}).get("status_label") or "",
              "управляемая": упр is not None},
        "контекст": {"токенов": токенов, "окно": окно, "доля окна %": доля},
        "кэш": alarms.таймер_кэша(живая, сейчас) if живая else None,
        "лимиты": лимиты,
        "будильники": будильники_,
        "правила": [{"id": п["id"], "вид": п["вид"]} for п in свои
                    if п["вид"] not in alarms.ВИДЫ],
        "почта": {"ждут": len(почта),
                  "старшее, с": round(сейчас - min(м["at"] for м in почта)) if почта else None},
        "делегаты": свои_делегаты,
        # Последнее событие хука движка (Stop, Notification, PreCompact,
        # SessionEnd) — то же, что в снимке у сессии.
        "хук": store.последние_хуки([переписка]).get(переписка) if переписка else None,
        "at": сейчас,
    }


@app.get("/api/self", dependencies=[Depends(require_token)])
async def self_view(session: str = "") -> JSONResponse:
    """
    Кто я и что со мной — для `office_self`, без полного снимка.

    `session` — короткий адрес (`RAZRAB_SESSION`), переписка или имя сессии.
    """
    if not session.strip():
        raise HTTPException(status_code=400,
                            detail="нужен session: короткий адрес, переписка или имя")
    return JSONResponse(await asyncio.to_thread(_я, session))


def _метка_офиса(путь: str) -> dict:
    """Имя и группа офиса из space.json — только они, без штата и задач."""
    try:
        sp = json.loads((Path(путь) / discovery.OFFICE_DIR / "space.json")
                        .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(sp, dict):
        return {}
    return {"label": str(sp.get("label") or "")[:40], "group": str(sp.get("group") or "")[:40]}


def _парк_коротко(q: str = "", только_живые: bool = False) -> dict:
    """
    Проекты и их живые сессии — без обхода транскриптов, процессов и git.

    Проекты — те же источники, что у `discover`: корни, реестры движков, офис
    оркестратора и каталоги живых сессий. Сессии — из готового обхода, с
    коротким адресом, если сессия управляемая. `q` — имя, метка, slug или путь:
    сначала точное совпадение (без регистра), если его нет — вхождение.
    """
    cfg = load_config()
    пути: dict[str, str] = {}
    for p in (discovery.scan_roots(cfg.get("roots") or [])
              + discovery.registry_paths()):
        пути.setdefault(p.lower(), p)
    orc = cfg.get("orchestrator")
    if orc and Path(orc).is_dir():
        p = str(Path(orc).resolve())
        пути.setdefault(p.lower(), p)
    обход = live.index.sessions()
    for s in обход:
        if s.get("cwd"):
            пути.setdefault(str(s["cwd"]).lower(), str(s["cwd"]))
    упр = {s.claude_sid: s for s in dict(supervisor.sessions).values()
           if s.proc.isalive() and s.claude_sid}
    по_месту: dict[str, list[dict]] = {}
    for s in обход:
        с = упр.get(s.get("sid"))
        по_месту.setdefault(str(s.get("cwd") or "").lower(), []).append({
            "адрес": с.id if с is not None else "", "переписка": s.get("sid"),
            "имя": s.get("name") or "", "движок": s.get("engine") or "",
            "состояние": s.get("status_label") or ""})
    # Управляемые без переписки (оболочки, только что поднятые) обход не видит.
    for с in dict(supervisor.sessions).values():
        if с.proc.isalive() and not с.claude_sid:
            ключ = str(с.cwd or "").lower()
            пути.setdefault(ключ, с.cwd)
            по_месту.setdefault(ключ, []).append({
                "адрес": с.id, "переписка": "", "имя": "", "движок": с.engine,
                "состояние": "оболочка" if с.engine == SHELL else "поднимается"})
    проекты = []
    for ключ, путь in пути.items():
        проекты.append({"path": путь, "name": Path(путь).name or путь,
                        "slug": engines.slug_for(путь), **_метка_офиса(путь),
                        "sessions": по_месту.get(ключ, [])})
    if только_живые:
        проекты = [p for p in проекты if p["sessions"]]
    q = (q or "").strip().lower()
    if q:
        поля = ("name", "label", "slug", "path")
        точно = [p for p in проекты if any(str(p.get(k) or "").lower() == q for k in поля)]
        проекты = точно or [p for p in проекты
                            if any(q in str(p.get(k) or "").lower() for k in поля)]
    проекты.sort(key=lambda p: (not p["sessions"], p["name"].lower()))
    return {"projects": проекты, "at": time.time()}


@app.get("/api/park", dependencies=[Depends(require_token)])
async def park_view(q: str = "", live_only: int = 0) -> JSONResponse:
    """
    Проекты и живые сессии — для сведения имени проекта и адреса в MCP.

    `q` — отобрать по имени, метке офиса, slug или пути; `live_only=1` —
    только проекты с живыми сессиями.
    """
    return JSONResponse(await asyncio.to_thread(_парк_коротко, q, bool(live_only)))


@app.get("/api/ultraapi/health", dependencies=[Depends(require_token)])
async def ultraapi_health() -> JSONResponse:
    """
    Срез балансировщика: что включено, по чему осталась квота, сколько RPM.

    Отдаётся последний ответ фонового опроса, а не свежий запрос: поход в
    сеть из обработчика встал бы в тот же цикл событий, по которому идут все
    терминалы. Опрос идёт чаще, чем страница перерисовывается.
    """
    return JSONResponse(router_watch.snapshot())


@app.post("/api/ultraapi/start", dependencies=[Depends(require_token)])
async def ultraapi_start() -> JSONResponse:
    """
    Поднять роутер руками.

    Обычно он поднимается сам, как только перестаёт отвечать. Кнопка нужна
    для случая, когда автоподъём выключен или когда попытка только что была
    и цикл ждёт — человеку виднее, что роутер уже пора звать снова.
    """
    res = await asyncio.to_thread(router_watch.launch, "по кнопке")
    store.event("router", "launch", res)
    return JSONResponse(res)


@app.post("/api/ultraapi/stop", dependencies=[Depends(require_token)])
async def ultraapi_stop() -> JSONResponse:
    """Снять роутер — только если его поднимало приложение. Чужой не трогаем."""
    res = await asyncio.to_thread(router_watch.stop)
    store.event("router", "stop", res)
    return JSONResponse(res)


@app.post("/api/ultraapi/restart", dependencies=[Depends(require_token)])
async def ultraapi_restart() -> JSONResponse:
    """
    Перезапустить роутер: снять и поднять заново.

    Отдельной кнопкой, потому что двумя нажатиями это не делается — между
    ними роутер поднимает сам цикл опроса (подробности в router.Watch.restart).

    Настройки роутера кнопка не заменяет: их он перечитывает сам, за полминуты.
    Она нужна ровно для правок его кода — API.py подхватывается только новым
    процессом. Снятие идёт в отдельном потоке: kill и ожидание порта занимают
    секунды, а цикл событий здесь общий со всеми терминалами.
    """
    res = await asyncio.to_thread(router_watch.restart, "по кнопке")
    store.event("router", "restart", res)
    return JSONResponse(res)


class CtxRequest(BaseModel):
    model: str
    num_ctx: int = 0                   # 0 — снять переопределение


@app.post("/api/ultraapi/ctx", dependencies=[Depends(require_token)])
async def ultraapi_ctx(req: CtxRequest) -> JSONResponse:
    """
    Задать локальной модели размер контекста.

    Единственное место, где приложение правит настройки роутера, и правит оно
    ровно одно поле. Причина: контекст здесь не настройка, а рабочий
    инструмент — от него зависит, останется ли модель в видеопамяти, и
    подбирают его перебором, глядя на цену рядом. Гонять человека в файл ради
    числа, которое он меняет по десять раз за вечер, — плохая сделка.

    Роутер перечитывает настройки сам, поэтому применять ничего не нужно:
    новое число доедет к следующему обходу, за полминуты.
    """
    snap = router_watch.snapshot()
    if not snap.get("ok"):
        raise HTTPException(status_code=409, detail="роутер не отвечает")
    known = {m["model"] for m in snap.get("models") or [] if m.get("local")}
    if req.model not in known:
        raise HTTPException(status_code=400,
                            detail=f"нет такой локальной модели: {req.model}")
    ctx = max(0, min(int(req.num_ctx or 0), 1_000_000))
    path = Path(snap.get("config_path") or "")
    if not path.is_file():
        raise HTTPException(status_code=409,
                            detail=f"настройки роутера не найдены: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        oll = raw.setdefault("ollama", {})
        by = oll.setdefault("num_ctx_by_model", {})
        if ctx:
            by[req.model] = ctx
        else:
            by.pop(req.model, None)
        # Пишем через временный файл: роутер читает эти настройки каждые
        # полминуты и не должен застать их наполовину записанными.
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(path)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500,
                            detail=f"не удалось записать настройки: {exc}") from exc
    # Просим роутер перечитать настройки сразу. Сам он это делает раз в
    # полминуты, и в подборе контекста такое ожидание неотличимо от «не
    # сработало». Старый роутер такого запроса не знает — это не беда, просто
    # применится позже.
    applied = await asyncio.to_thread(router_watch.reload)
    store.event("router", "num_ctx",
                {"model": req.model, "num_ctx": ctx, "applied": applied})
    return JSONResponse({"ok": True, "model": req.model, "num_ctx": ctx,
                         "applied": applied,
                         "note": "применено" if applied
                                 else "роутер перечитает настройки в течение полуминуты"})


class KvRequest(BaseModel):
    model: str
    kv: str = "f16"                    # f16 — снять переопределение


KV_TYPES = ("f16", "q8_0", "q4_0")


@app.post("/api/ultraapi/kv", dependencies=[Depends(require_token)])
async def ultraapi_kv(req: KvRequest) -> JSONResponse:
    """
    Задать локальной модели тип KV-кэша.

    Второе и последнее поле настроек роутера, которое правит приложение, и по
    той же причине, что и контекст: это не настройка, а ручка подбора.
    Квантованный кэш вдвое меньше — модель берёт вдвое больший контекст, не
    покидая видеопамяти, — но точность на длинном разговоре может просесть, и
    ответить на «стоит ли» может только проба под свою задачу.

    Ollama задаёт тип кэша на весь сервер разом, поэтому роутер держит под
    каждый тип свой сервер и ведёт модель на нужный; приложению об этом знать
    не нужно — оно пишет одно слово в kv_cache_by_model.
    """
    kv = (req.kv or "f16").lower()
    if kv not in KV_TYPES:
        raise HTTPException(status_code=400,
                            detail=f"тип кэша один из {', '.join(KV_TYPES)}, а не {req.kv}")
    snap = router_watch.snapshot()
    if not snap.get("ok"):
        raise HTTPException(status_code=409, detail="роутер не отвечает")
    known = {m["model"] for m in snap.get("models") or [] if m.get("local")}
    if req.model not in known:
        raise HTTPException(status_code=400,
                            detail=f"нет такой локальной модели: {req.model}")
    path = Path(snap.get("config_path") or "")
    if not path.is_file():
        raise HTTPException(status_code=409,
                            detail=f"настройки роутера не найдены: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        oll = raw.setdefault("ollama", {})
        by = oll.setdefault("kv_cache_by_model", {})
        if kv != "f16":
            by[req.model] = kv
        else:
            by.pop(req.model, None)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(path)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500,
                            detail=f"не удалось записать настройки: {exc}") from exc
    applied = await asyncio.to_thread(router_watch.reload)
    store.event("router", "kv_cache",
                {"model": req.model, "kv": kv, "applied": applied})
    return JSONResponse({"ok": True, "model": req.model, "kv": kv,
                         "applied": applied,
                         "note": "применено" if applied
                                 else "роутер перечитает настройки в течение полуминуты"})


class FableRequest(BaseModel):
    on: bool


@app.get("/api/consult/fable", dependencies=[Depends(require_token)])
async def consult_fable() -> JSONResponse:
    """
    Разрешён ли консультанту Fable.

    Хранится в базе панели, а спрашивает отсюда сам консультант, раз в
    полминуты. Почему так, а не настройкой у него: Fable — это лимит
    подписки, общий на всю машину, и решение «тратить его на консультации»
    человек принимает там же, где видит полосы расхода. Две галочки в двух
    местах разошлись бы в первый же вечер.
    """
    return JSONResponse({"on": bool(store.get_setting("consult.fable", False))})


@app.post("/api/consult/fable", dependencies=[Depends(require_token)])
async def consult_fable_set(req: FableRequest) -> JSONResponse:
    """
    Включить или выключить Fable в консультациях.

    Ответ — то же, что отдаёт GET: страница ставит галочку по ответу, а не по
    своему нажатию. Иначе отказ записи выглядел бы как успех до следующего
    снимка состояния.
    """
    store.set_setting("consult.fable", bool(req.on))
    store.event("consult", "fable", {"on": bool(req.on)})
    return JSONResponse({"on": bool(store.get_setting("consult.fable", False))})


@app.get("/api/consult/health", dependencies=[Depends(require_token)])
async def consult_health() -> JSONResponse:
    """
    Жив ли консультант. Последний ответ фонового опроса, а не свежий запрос:
    поход в сеть из обработчика встал бы в тот же цикл событий, по которому
    идут все терминалы.
    """
    return JSONResponse(consult_watch.snapshot())


@app.post("/api/consult/restart", dependencies=[Depends(require_token)])
async def consult_restart() -> JSONResponse:
    """
    Перезапустить консультанта: снять по pid из его же `/health` и поднять.

    Отдельной кнопкой, а не двумя нажатиями: между «снять» и «поднять» цикл
    опроса застаёт его лежащим и поднимает сам (подробности в
    `consultwatch.Watch.restart`). В отдельном потоке — снятие и ожидание
    порта занимают секунды, а цикл событий здесь общий со всеми терминалами.
    """
    res = await asyncio.to_thread(consult_watch.restart, "по кнопке")
    store.event("consult", "restart", res)
    return JSONResponse(res)


@app.post("/api/panel/restart", dependencies=[Depends(require_token)])
async def panel_restart(delay: int = Query(default=5, ge=0, le=600)) -> JSONResponse:
    """
    Перезапустить саму панель.

    Единственная ручка, которая обязана пережить собственное исполнение:
    панель владеет сессиями, оболочками и роутером, и кладут её вместе со
    всем деревом. Поэтому работу делает не она, а отдельный процесс, который
    заводит служба WMI — в дереве панели его нет, и `taskkill /T` до него не
    дотягивается. Подробности и доказательство — в `tools/restart_panel.py`
    и `tools/check_panel_restart.py`.

    Ответ уходит до того, как что-либо начнёт умирать: задержка по умолчанию
    в пять секунд нужна ровно на это, а заодно даёт панели дописать снимок
    оболочек. Дальше окно ждёт возвращения порта само.
    """
    sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
    import restart_panel                                          # noqa: PLC0415

    res = await asyncio.to_thread(restart_panel.отсоединить, delay)
    res = {**res, "delay": delay,
           "log": str(Path(__file__).parent.parent / "panel.restart.log")}
    store.event("panel", "restart", res)
    return JSONResponse(res)


@app.post("/api/projects/pref", dependencies=[Depends(require_token)])
async def set_pref(req: PrefRequest) -> JSONResponse:
    fields = {k: v for k, v in req.model_dump().items()
              if k != "path" and v is not None}
    if "favorite" in fields:
        fields["favorite"] = int(fields["favorite"])
    if "hidden" in fields:
        fields["hidden"] = int(fields["hidden"])
    store.set_pref(req.path, **fields)
    return JSONResponse({"ok": True})


class BusMessage(BaseModel):
    from_addr: str
    # Один адрес или несколько. Список — не эфир: у каждого письма по-прежнему
    # есть свой адресат, просто их несколько и написаны они одним вызовом.
    # Нужно затем, что «письма всем поднимаемым» иначе пишутся циклом руками в
    # тот единственный момент, когда лишние ходы дороже всего.
    to_addr: str | list[str]
    body: str
    subject: str = ""
    # Положить в очередь, не доставляя живому. Письмо «себе на после
    # перезапуска» иначе не оставить: живой сессии всё приходит немедленно.
    queue_only: bool = False


class RuleRequest(BaseModel):
    кому: str = ""
    вид: str
    настройки: dict = {}
    не_чаще: float = 1800.0


def _проект(path: str) -> str:
    """Путь проекта, только из известных панели: ручки читают диск."""
    if path.lower() not in _известные_пути:
        raise HTTPException(status_code=404, detail="нет такого проекта на карте")
    return path


@app.get("/api/facts", dependencies=[Depends(require_token)])
async def facts_one(path: str) -> JSONResponse:
    """Всё для окон «факты» и «расход» одного проекта."""
    path = _проект(path)
    р = факты.расход(path)
    return JSONResponse({
        "папка": facts.сводка_папки(факты.папка(path), (р or {}).get("касания")),
        "расход": facts.сводка_расхода(р),
        "горячие": facts.горячие((р or {}).get("касания")),
        "готово": {"папка": факты.папка(path) is not None, "расход": р is not None},
    })


@app.get("/api/facts/tree", dependencies=[Depends(require_token)])
async def facts_tree(path: str, dir: str = "") -> JSONResponse:
    path = _проект(path)
    try:
        return JSONResponse(await asyncio.to_thread(
            facts.дерево, path, dir, факты.папка(path),
            (факты.расход(path) or {}).get("касания")))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/facts/activity", dependencies=[Depends(require_token)])
async def facts_activity(path: str, step: str = "day", start: float = 0.0,
                         end: float = 0.0) -> JSONResponse:
    path = _проект(path)
    end = end or time.time() + 60
    return JSONResponse({"шаг": step, "ряд": facts.ряд(факты.расход(path), step, start, end)})


@app.get("/api/rules", dependencies=[Depends(require_token)])
async def rules_list(кому: str = "") -> JSONResponse:
    return JSONResponse({"правила": правила.список(кому), "виды": list(rules.ВИДЫ),
                         "будильники": list(alarms.ВИДЫ)})


def _процесс_старт(pid: int) -> float | None:
    """Время запуска процесса или None, если его нет (для будильника `процесс`)."""
    if live.psutil is None:
        return None
    try:
        # Сначала — жив ли по коду выхода. Завершившийся процесс Windows держит
        # как объект, пока у кого-то открыт его дескриптор (у родителя — до
        # сборки мусора), и время запуска у такого читается: будильник ждал бы
        # процесс, которого уже нет. Замерено 25.09 на проверке под нагрузкой.
        if not live.psutil.pid_exists(int(pid)):
            return None
        return live.psutil.Process(int(pid)).create_time()
    except (live.psutil.Error, ValueError, OSError):
        return None


def _переписка(адрес: str, строго: bool = True) -> str:
    """
    Короткий адрес живой сессии — в идентификатор её переписки.

    Будильник может ждать часы и дни, а короткий адрес не переживает
    перезапуска панели; переписка переживает, и письмо на неё дойдёт и до
    сессии, поднятой заново. То же с правилом (п. 16 аудита 25.09: правило
    ложилось на короткий адрес как есть и после перезапуска писало в никуда)
    и с родителем делегата.

    Имя сессии и имя проекта сводятся тем же, чем шина (`адресат`), — но
    только к управляемой сессии или к известной переписке; незнакомое слово
    остаётся как есть, решать о нём — тому, кто шлёт письмо.

    `строго` — отказать, если переписка ещё не названа. Будильнику и правилу
    отказ честнее: на коротком адресе они оглохнут после перезапуска. Родителю
    делегата — нет: задача короче жизни панели, и отказ сорвал бы поручение.
    """
    адрес = str(адрес or "").strip()
    с = supervisor.sessions.get(адрес)
    if с is None and адрес:
        сведён, известен = адресат(адрес)
        if not известен:
            return адрес
        с = supervisor.sessions.get(сведён)
        if с is None:
            return сведён         # переписка спящей или неуправляемой сессии
    if с is None:
        return адрес
    if not с.claude_sid:
        if с.engine == SHELL or not строго:
            # У оболочки переписки нет и не будет — её адрес и есть короткий.
            return с.id
        # Только что поднятая сессия ещё не назвала переписку. Короткий адрес
        # не переживёт перезапуска, а обход сессий его не знает вовсе —
        # будильник на него сработал бы «сессии нет». Честнее отказать.
        raise ValueError(f"сессия {адрес} ещё не назвала свою переписку — "
                         f"повтори через несколько секунд")
    return с.claude_sid


def _делегат_задача(jid: str) -> dict | None:
    """Делегированная задача по номеру — для будильника `делегат`."""
    job = delegator.jobs.get(str(jid))
    return job.as_dict() if job is not None else None


# Делегированные задачи знает только панель: модуль будильников получает
# способ спросить о них так же, как о процессе и задаче узла.
будильники.делегат = _делегат_задача


@app.post("/api/rules", dependencies=[Depends(require_token)])
async def rules_add(req: RuleRequest) -> JSONResponse:
    try:
        if req.вид in alarms.ВИДЫ:
            настройки = dict(req.настройки or {})
            if req.вид in (alarms.СЕССИЯ, alarms.ОСТЫВАНИЕ) and настройки.get("сессия"):
                настройки["сессия"] = _переписка(str(настройки["сессия"]))
            настройки = alarms.подготовить(
                req.вид, настройки, limits_view(), time.time(),
                _процесс_старт, store.job, делегат=_делегат_задача)
            кому = _переписка(req.кому)
            id_ = будильники.завести(кому, req.вид, настройки)
            срок = настройки.get("срок")
            return JSONResponse({"ok": True, "id": id_, "кому": кому,
                                 "срок": срок, "настройки": настройки})
        # Правило — так же, как будильник: адресат перепиской (п. 16 аудита
        # 25.09). Страховка к клиенту: `office_rule` теперь переводит адрес
        # сам, но в /api/rules ходят и руками.
        кому = _переписка(req.кому)
        id_ = правила.завести(кому, req.вид, req.настройки, req.не_чаще)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"ok": True, "id": id_, "кому": кому})


@app.delete("/api/rules/{id_}", dependencies=[Depends(require_token)])
async def rules_del(id_: int) -> JSONResponse:
    return JSONResponse({"ok": правила.убрать(id_)})


@app.post("/api/bus/send", dependencies=[Depends(require_token)])
async def bus_send(req: BusMessage) -> JSONResponse:
    """
    Отправить сообщение конкретной сессии.

    Адресат обязателен: широковещания на шине нет намеренно, иначе каждый
    участник вынужден читать весь эфир, а чтение стоит резидентного контекста.
    Если получатель — живая управляемая сессия, письмо тут же печатается
    в неё, без всякого опроса с её стороны.
    """
    адреса = req.to_addr if isinstance(req.to_addr, list) else [req.to_addr]
    адреса = [a for a in (str(x).strip() for x in адреса) if a]
    if not адреса:
        raise HTTPException(status_code=400, detail="нужен хотя бы один адресат")
    try:
        ответы = [deliver_message(req.from_addr, a, req.body, req.subject,
                                  req.queue_only) for a in адреса]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if len(ответы) == 1:
        return JSONResponse(ответы[0])
    return JSONResponse({"веер": ответы,
                         "доставлено": sum(1 for о in ответы if о.get("delivered")),
                         "в очереди": sum(1 for о in ответы if not о.get("delivered"))})


@app.delete("/api/bus/{id_}", dependencies=[Depends(require_token)])
async def bus_drop(id_: int, by: str = "") -> JSONResponse:
    """
    Снять недоставленное письмо из очереди.

    Раньше снять было нечем, хотя `office_state` это советовал (аудит 25.09,
    ошибка 3): письма снимали запросом к базе руками. Доставленное не снимается
    — это история. Снятое уходит в журнал событий целиком, с телом.
    """
    снято = bus.снять(id_)
    if снято is None:
        было = bus.взять(id_)
        raise HTTPException(status_code=409 if было else 404,
                            detail=("письмо уже доставлено — история не снимается"
                                    if было else "нет такого письма"))
    _в_пути.pop(id_, None)
    store.event("bus", "снято", {"письмо": снято, "кем": by or ""})
    return JSONResponse({"ok": True, "id": id_,
                         "письмо": {k: снято[k] for k in ("from_addr", "to_addr",
                                                           "subject", "at")}})


class ForwardRequest(BaseModel):
    to_addr: str
    by: str = ""            # кто пересылает — для строки «переслано» и журнала
    queue_only: bool = False


@app.post("/api/bus/{id_}/forward", dependencies=[Depends(require_token)])
async def bus_forward(id_: int, req: ForwardRequest) -> JSONResponse:
    """
    Переслать недоставленное письмо другому адресату.

    Это решение отправителя (или человека), а не панели: письмо сменённой
    переписке панель новой сама не отдаёт — у той нет контекста, и ход ей
    стоит резидентного окна (см. `bus.сменена`). Отправитель остаётся прежним,
    в теме — пометка о пересылке, чтобы получатель знал, что письмо писали не
    ему. Старое снимается только если новое положено: иначе пересылка на
    опечатку потеряла бы письмо совсем.
    """
    было = bus.взять(id_)
    if было is None:
        raise HTTPException(status_code=404, detail="нет такого письма")
    if было.get("delivered") is not None:
        raise HTTPException(status_code=409, detail="письмо уже доставлено")
    кто = req.by.strip()
    тема = (f"{было.get('subject') or ''} "
            f"(переслано{' ' + кто if кто else ''}, было для {было['to_addr']})").strip()
    try:
        ответ = deliver_message(было["from_addr"], req.to_addr, было["body"], тема,
                                req.queue_only)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if ответ.get("id") is None:
        return JSONResponse({**ответ, "переслано": False, "id_было": id_}, status_code=404)
    снято = bus.снять(id_)
    _в_пути.pop(id_, None)
    store.event("bus", "переслано", {"было": id_, "стало": ответ["id"],
                                     "кому": req.to_addr, "кем": кто,
                                     "снято старое": снято is not None})
    return JSONResponse({**ответ, "переслано": True, "id_было": id_})


class GroupRequest(BaseModel):
    name: str
    # None и пустая строка значат разное: перетаскивание узла шлёт одни
    # координаты и цвета не касается, а «без цвета» в палитре — это именно
    # приказ цвет снять.
    color: str | None = None
    rank: int | None = None
    hx: float | None = None
    hy: float | None = None


@app.post("/api/groups", dependencies=[Depends(require_token)])
async def upsert_group(req: GroupRequest) -> JSONResponse:
    try:
        store.set_group(req.name, req.color, req.rank, req.hx, req.hy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"ok": True, "groups": store.groups()})


class Placement(BaseModel):
    path: str
    px: float
    py: float


class HubPlacement(BaseModel):
    name: str
    hx: float
    hy: float


class LayoutRequest(BaseModel):
    offices: list[Placement] = []
    groups: list[HubPlacement] = []


@app.post("/api/projects/layout", dependencies=[Depends(require_token)])
async def save_layout(req: LayoutRequest) -> JSONResponse:
    """
    Сохранить разложенное автосортировкой — целиком, а не по ячейке.

    Отдельная точка, а не цикл по обычной записи настроек: ответ на неё идёт
    больше секунды, и сотня офисов складывалась бы минуту, дёргая карту на
    каждом шаге.
    """
    n = store.set_positions([(o.path, o.px, o.py) for o in req.offices])
    for g in req.groups:
        store.set_group(g.name, hx=g.hx, hy=g.hy)
    store.event("ui", "autosort", {"offices": n, "groups": len(req.groups)})
    return JSONResponse({"ok": True, "offices": n, "groups": len(req.groups)})


class RenameRequest(BaseModel):
    name: str
    to: str


@app.post("/api/groups/rename", dependencies=[Depends(require_token)])
async def rename_group(req: RenameRequest) -> JSONResponse:
    """
    Переименование — отдельная точка, а не запись имени поверх.

    Имя здесь — не подпись, а ключ: по нему офис привязан к группе. Заведение
    новой и перенос всех офисов руками дали бы тот же итог только на словах —
    на деле в промежутке офисы оказались бы в парке, а положение узла и цвет
    потерялись бы вовсе.
    """
    try:
        store.rename_group(req.name, req.to)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"ok": True, "groups": store.groups()})


@app.delete("/api/groups/{name}", dependencies=[Depends(require_token)])
async def delete_group(name: str) -> JSONResponse:
    """Группа исчезает, проекты возвращаются в общий парк — данные не теряются."""
    store.drop_group(name)
    return JSONResponse({"ok": True, "groups": store.groups()})


class PathRequest(BaseModel):
    path: str
    confirm: bool = False


@app.post("/api/projects/forget", dependencies=[Depends(require_token)])
async def forget_project(req: PathRequest) -> JSONResponse:
    """Убрать ячейку с карты, не трогая ни одного файла."""
    store.forget(req.path)
    return JSONResponse({"ok": True, "kept_on_disk": True})


@app.post("/api/projects/purge", dependencies=[Depends(require_token)])
async def purge_project(req: PathRequest) -> JSONResponse:
    """
    Стереть данные ячейки.

    Без confirm возвращает только план: что и сколько будет удалено. Так
    подтверждают не слово «удалить», а конкретный список.
    """
    plan = removal.targets(req.path)
    if not req.confirm:
        return JSONResponse({"confirm_required": True, "targets": plan,
                             "bytes": sum(t["bytes"] for t in plan)})
    res = removal.purge(req.path, store)
    store.event("supervisor", "purged", {"path": req.path, **res})
    return JSONResponse({"ok": True, **res})


class SessionDropRequest(BaseModel):
    path: str
    sid: str
    engine: str = engines.DEFAULT
    confirm: bool = False


@app.post("/api/sessions/drop", dependencies=[Depends(require_token)])
async def drop_session_data(req: SessionDropRequest) -> JSONResponse:
    """Стереть разовую сессию, оставив остальную историю проекта."""
    if not req.confirm:
        raise HTTPException(status_code=400, detail="нужно подтверждение")
    try:
        res = removal.drop_session(req.path, req.sid, req.engine)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    store.event("supervisor", "session_dropped",
                {"path": req.path, "sid": req.sid, "engine": req.engine, **res})
    return JSONResponse({"ok": True, **res})


@app.get("/api/office/memory", dependencies=[Depends(require_token)])
async def office_memory(path: str, file: str,
                        engine: str = engines.DEFAULT) -> JSONResponse:
    """Содержимое одной записи постоянной памяти каталога."""
    try:
        return JSONResponse(read_memory_file(path, file, engine))
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class MemoryDropRequest(BaseModel):
    path: str
    file: str
    engine: str = engines.DEFAULT
    confirm: bool = False


@app.post("/api/office/memory/drop", dependencies=[Depends(require_token)])
async def office_memory_drop(req: MemoryDropRequest) -> JSONResponse:
    """
    Убрать запись памяти.

    Память общая на весь каталог и подтягивается в каждую сессию, поэтому её
    объём — постоянная надбавка к контексту. Чистка тут не роскошь.
    """
    if not req.confirm:
        raise HTTPException(status_code=400, detail="нужно подтверждение")
    try:
        res = drop_memory_file(req.path, req.file, req.engine)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    store.event("supervisor", "memory_dropped", {"path": req.path, **res})
    return JSONResponse({"ok": True, **res})


@app.get("/api/office/knowledge", dependencies=[Depends(require_token)])
async def office_knowledge(path: str, file: str) -> JSONResponse:
    """Содержимое раздела хранилища. Оглавление приходит в снимке состояния."""
    try:
        return JSONResponse(read_knowledge(path, file))
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/office/transcript", dependencies=[Depends(require_token)])
async def office_transcript(path: str, id: str, limit: int = 80,
                            agent: str = "",
                            engine: str = engines.DEFAULT) -> JSONResponse:
    """
    Переписка сессии на чтение.

    Единственный способ увидеть, что происходит в сессии, запущенной мимо
    супервизора: tty у неё чужой, а транскрипт общий.
    """
    try:
        return JSONResponse(read_transcript(path, id, limit, agent, engine))
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/bus", dependencies=[Depends(require_token)])
async def bus_traffic() -> JSONResponse:
    return JSONResponse({"messages": bus.traffic(), "links": bus.links()})


@app.post("/api/sessions", dependencies=[Depends(require_token)])
async def spawn_session(req: SpawnRequest) -> JSONResponse:
    cfg = load_config()
    launchers = cfg.get("launchers") or {}
    eng = launchers.get(req.launcher)
    if eng is None:
        raise HTTPException(status_code=400,
                            detail=f"нет такого движка: {req.launcher}")
    args = req.args if req.args is not None else list(eng.get("args") or [])
    engine = launcher_engine(req.launcher, eng)
    # Пустой каталог — не ошибка, а «реши сам»: оболочку открывают кнопкой в
    # один клик, и требовать от неё выбранный проект значит превращать один
    # клик в три. Берём первый корень парка.
    cwd = req.cwd or (cfg.get("roots") or [str(Path.home())])[0]
    if req.create:
        # Сессию заводят по месту, которого ещё нет: расширение поднимает
        # разговор о странице в `C:\WORKS\browser\<домен>`, и такой папки при
        # первом заходе на сайт быть не может. Без этого человеку приходилось
        # заводить её руками — то есть уходить из браузера ровно в тот миг,
        # когда у него возникла задача.
        #
        # Заводим только внутри объявленных корней парка. Иначе опечатка в
        # пути молча создавала бы каталоги где угодно на диске, а промах по
        # каталогу перестал бы быть заметен вовсе.
        цель = Path(cwd).resolve()
        корни = [Path(r).resolve() for r in (cfg.get("roots") or [])]
        if not any(цель == к or к in цель.parents for к in корни):
            raise HTTPException(
                status_code=400,
                detail=f"каталог не внутри корней парка: {цель}")
        try:
            цель.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise HTTPException(status_code=400,
                                detail=f"не завёлся каталог: {exc}") from exc
    # Закрепление модели — то же самое, что у делегата, и по той же причине:
    # ни флагом, ни переменной модель не задать, профиль перекрывает всё.
    # Здесь оно нужно затем, что иначе живая сессия идёт по приоритету и
    # роутер меняет модель под ней на ходу, ломая историю разговора.
    pin_argv, pin_env = delegate.pin(engine, req.model)
    args = args + pin_argv + list(req.extra or [])
    try:
        sess = supervisor.spawn(req.project or Path(cwd).name, cwd,
                                req.rows, req.cols, args,
                                eng.get("command") or req.launcher, engine,
                                {**(eng.get("env") or {}), **pin_env},
                                launcher=req.launcher)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"id": sess.id, "project": sess.project, "cwd": sess.cwd,
                         "launcher": req.launcher, "engine": engine,
                         "model": req.model})


class AdoptRequest(BaseModel):
    path: str
    sid: str
    pid: int
    confirm: bool = False


@app.post("/api/sessions/adopt", dependencies=[Depends(require_token)])
async def adopt_session(req: AdoptRequest) -> JSONResponse:
    """
    Перенять чужую сессию: закрыть её процесс и поднять ту же переписку под
    супервизором через --resume.

    Подключиться к чужому tty нельзя — он принадлежит другому процессу, и
    Windows не отдаёт его наружу. Но состояние сессии лежит не в терминале,
    а в транскрипте, поэтому переписку можно продолжить в своём процессе без
    потери контекста. Старый процесс закрывается обязательно: два процесса,
    дописывающих один транскрипт, испортили бы его.
    """
    if not req.confirm:
        raise HTTPException(status_code=400, detail="нужно подтверждение")

    rows = [s for s in live.index.sessions()
            if s["pid"] == req.pid and s["sid"] == req.sid]
    if not rows:
        raise HTTPException(status_code=404, detail="нет такой живой сессии")
    if live.psutil is None:
        raise HTTPException(status_code=501, detail="нет psutil: закрыть процесс нечем")

    # Перенимать надо тем же движком, каким сессию завели: идентификатор
    # переписки принадлежит его корню, и чужой движок про него не знает.
    engine = engines.resolve(rows[0].get("engine"))

    try:
        proc = live.psutil.Process(req.pid)
        proc.terminate()
        proc.wait(timeout=12)
    except live.psutil.TimeoutExpired:
        raise HTTPException(status_code=409,
                            detail="процесс не закрылся: закрой его сам и повтори")
    except Exception as exc:
        raise HTTPException(status_code=409, detail=f"не удалось закрыть: {exc}") from exc

    cfg = load_config()
    launcher = (cfg.get("launchers") or {}).get(engine) or {}
    args = list(launcher.get("args") or cfg.get("claude_args") or [])
    args += ["--resume", req.sid]
    # Переписка могла жить под панелью раньше — тогда её размер известен.
    rows, cols = _размер_для(claude_sid=req.sid)
    try:
        sess = supervisor.spawn(Path(req.path).name, req.path, rows, cols,
                                extra_args=args,
                                command=launcher.get("command") or engine,
                                engine=engine, env_extra=launcher.get("env"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.event("supervisor", "adopted",
                {"path": req.path, "sid": req.sid, "old_pid": req.pid,
                 "engine": engine}, sess.id)
    return JSONResponse({"ok": True, "id": sess.id, "resumed": req.sid,
                         "engine": engine})


class DelegateRequest(BaseModel):
    """
    Отдать муторную задачу отдельному процессу движка.

    parent — адрес сессии, которой приедет результат: обычно та, что задачу и
    заказала. Без него задача просто выполнится, а лог останется на диске.
    """
    project: str = ""
    cwd: str
    launcher: str = "openclaude"
    task: str
    model: str = ""
    parent: str = ""
    timeout: float = delegate.DEFAULT_TIMEOUT
    allow_web: bool = False


@app.post("/api/delegate", dependencies=[Depends(require_token)])
async def delegate_task(req: DelegateRequest) -> JSONResponse:
    cfg = load_config()
    launchers = cfg.get("launchers") or {}
    eng = launchers.get(req.launcher)
    if eng is None:
        raise HTTPException(status_code=400,
                            detail=f"нет такого движка: {req.launcher}")
    dcfg = cfg.get("delegate") or {}
    try:
        job = delegator.start(
            project=req.project or Path(req.cwd).name,
            cwd=req.cwd,
            command=eng.get("command") or req.launcher,
            engine=launcher_engine(req.launcher, eng),
            task=req.task, model=req.model,
            # Родитель — перепиской, как адресат правила: задача может идти
            # дольше, чем проживёт короткий адрес, а итог ему шлёт шина.
            # Нестрого: родитель, ещё не назвавший переписку, остаётся на
            # коротком — отказать ему в поручении было бы хуже.
            parent=_переписка(req.parent, строго=False) if req.parent else "",
            timeout=req.timeout, allow_web=req.allow_web,
            # Окружение набора запуска — то же, что и у сессии в терминале:
            # движок не должен вести себя по-разному оттого, дали ему tty
            # или нет. Сверху ложится общее для делегирования, если объявлено.
            env_extra={**(eng.get("env") or {}),
                       **(dcfg.get("env") or {})},
            # Какие MCP давать (`--strict-mcp-config`): по умолчанию никаких.
            mcp=dcfg.get("mcp"), mcp_web=dcfg.get("mcp_web"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(job.as_dict())


@app.get("/api/delegate", dependencies=[Depends(require_token)])
async def delegate_list(cwd: str = "") -> JSONResponse:
    return JSONResponse({"jobs": delegator.listing(cwd)})


@app.get("/api/delegate/{jid}/log", dependencies=[Depends(require_token)])
async def delegate_log(jid: str, limit: int = 40_000) -> JSONResponse:
    if jid not in delegator.jobs:
        raise HTTPException(status_code=404, detail="нет такой задачи")
    job = delegator.jobs[jid]
    return JSONResponse({**job.as_dict(),
                         "text": delegator.tail(jid, max(200, min(limit, 400_000)))})


@app.delete("/api/delegate/{jid}", dependencies=[Depends(require_token)])
async def delegate_cancel(jid: str) -> JSONResponse:
    return JSONResponse({"ok": delegator.cancel(jid)})


class RevealRequest(BaseModel):
    path: str


@app.post("/api/reveal", dependencies=[Depends(require_token)])
async def reveal(req: RevealRequest) -> JSONResponse:
    """
    Показать файл в проводнике.

    Затем, что путь, напечатанный в терминале, — это чаще всего приглашение
    посмотреть. В Warp такие пути подсвечены и открываются щелчком, и без этого
    их приходится выделять и копировать руками. Панель теперь умеет так же.

    Открывает каталог с выделенным файлом, а для каталога — сам каталог.
    Прав это не добавляет: у кого есть токен, тот и так может поднять сессию с
    любой командой. Оболочки здесь нет, поэтому подставить в путь ещё одну
    команду нельзя — аргументы уходят списком.
    """
    цель = Path(req.path.strip().strip('"'))
    if not цель.is_absolute():
        raise HTTPException(status_code=400, detail=f"путь не полный: {цель}")
    if not цель.exists():
        raise HTTPException(status_code=404, detail=f"нет такого пути: {цель}")

    # explorer возвращает ненулевой код и при успехе — код не проверяем.
    if цель.is_dir():
        subprocess.Popen(["explorer", str(цель)])
    else:
        subprocess.Popen(["explorer", f"/select,{цель}"])
    return JSONResponse({"ok": True, "path": str(цель)})


class DropRequest(BaseModel):
    name: str
    data: str                          # base64, как пришло из браузера


@app.post("/api/sessions/{sid}/drop", dependencies=[Depends(require_token)])
async def drop_file(sid: str, req: DropRequest) -> JSONResponse:
    """
    Сохранить брошенное в терминал и вернуть путь.

    Нужно потому, что браузер не отдаёт настоящий путь файла: из соображений
    безопасности он даёт только имя и содержимое. Настоящий путь приходит
    лишь тогда, когда система кладёт его в перетаскивание отдельной строкой —
    и тогда сохранять ничего не надо. Здесь остальные случаи: картинка из
    буфера обмена, файл из архива, что угодно без пути.

    Кладём рядом с проектом, а не в общий временный каталог: путь потом
    уезжает в сессию, и он должен быть понятен человеку, который её читает.
    """
    sess = supervisor.sessions.get(sid)
    if sess is None:
        raise HTTPException(status_code=404, detail="нет такой сессии")
    name = Path(req.name or "file").name or "file"
    # Имя приходит из браузера: чистим до того, что точно не выведет наружу.
    name = re.sub(r"[^\w.\- ()\[\]]", "_", name, flags=re.UNICODE)[:120]
    try:
        blob = base64.b64decode(req.data or "", validate=False)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"не разобрано: {exc}") from exc
    if len(blob) > 64 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="больше 64 МБ")
    folder = Path(sess.cwd) / ".claude" / "office" / "dropped"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if target.exists():
        stem, suffix = target.stem, target.suffix
        target = folder / f"{stem}-{int(time.time())}{suffix}"
    try:
        target.write_bytes(blob)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"не записано: {exc}") from exc
    store.event("supervisor", "dropped",
                {"name": name, "bytes": len(blob), "path": str(target)}, sid)
    return JSONResponse({"ok": True, "path": str(target), "bytes": len(blob)})


@app.post("/api/sessions/{sid}/command", dependencies=[Depends(require_token)])
async def send_command(sid: str, req: CommandRequest) -> JSONResponse:
    """
    Сырой ввод в живую сессию: то, чего не может шина.

    Письмо по шине приезжает с подписью отправителя перед телом, и слэш-команда
    в нём — просто текст. Убрать подпись нельзя: письмо без отправителя это уже
    не письмо. Поэтому ввод живёт отдельной ручкой, и зовётся он вводом.

    Адрес принимаем любой из двух — короткий или идентификатор переписки:
    снаружи сессию знают по второму, а живость её знает только первый. Ровно то
    же делает шина, и расходиться им незачем.
    """
    адрес = supervisor.resolve(sid)
    if not supervisor.alive(адрес):
        raise HTTPException(status_code=409, detail="сессия не жива")
    if not (req.text or "").strip():
        raise HTTPException(status_code=400, detail="пустой ввод")
    supervisor.send_command(адрес, req.text)
    return JSONResponse({"ok": True, "sid": адрес})


@app.delete("/api/sessions/{sid}", dependencies=[Depends(require_token)])
async def kill_session(sid: str) -> JSONResponse:
    # В рабочем потоке: taskkill и ожидание выхода перед снятием хоста ConPTY
    # занимают секунды, и цикл событий со всеми терминалами стоял бы их все.
    return JSONResponse({"ok": await asyncio.to_thread(supervisor.kill, sid)})


@app.post("/collect", dependencies=[Depends(require_token)])
async def collect(payload: dict) -> JSONResponse:
    """
    Приём от хуков и statusline.

    Состояние берём отсюда, а не из разбора экрана: интерфейс Claude Code
    меняется, а эти поля — часть документированного контракта.
    """
    source = payload.get("source", "hook")
    claude_sid = payload.get("session_id")

    # Сессия сообщает о себе сама: свой управляемый адрес она унесла в
    # окружении при запуске (RAZRAB_SESSION), а идентификатор переписки берёт
    # у движка. Расходятся они после `/clear`: тот заводит новую переписку, о
    # чём панель узнать больше неоткуда — и после перезапуска возобновляла ту,
    # что была до него. Здесь и переучиваемся.
    свой = payload.get("razrab_session") or ""
    сессия = supervisor.sessions.get(свой) if свой else None
    # Адрес в окружении наследует всякий потомок сессии — и не всякий из них
    # она сама. Прислан pid движка, а он не из семьи этой сессии — адрес чужой
    # (унаследован процессом, заведённым мимо неё), и верить ему нельзя: он
    # переучил бы сессию на чужую переписку.
    чей_pid = payload.get("claude_pid")
    if сессия is not None and чей_pid:
        try:
            свой_ли = int(чей_pid) in supervisor.family(свой)
        except (TypeError, ValueError):
            свой_ли = False
        if not свой_ли:
            сессия = None
    # Отчёт движка — признак того, что у него поднялся интерфейс и он читает
    # ввод. Отмечаем ВСЕГДА, даже когда идентификатор переписки не прислали:
    # по этой отметке решается, можно ли уже подавать письма из очереди.
    if сессия is not None:
        сессия.hook_at = time.time()
    # Переучиваемся только по строке состояния и по SessionStart. Хуки идут
    # из фона и с опозданием (с 25.09 их пересылает tools/hook_forward.py): Stop
    # или Notification прежней переписки, пришедший после `/clear`, вернул бы
    # привязку назад. Строка состояния же рисуется текущей перепиской.
    переучиться = (source == "statusline"
                   or payload.get("hook_event_name") == "SessionStart")
    if сессия is not None and claude_sid and переучиться:
        if сессия.claude_sid != claude_sid:
            было = сессия.claude_sid
            сессия.claude_sid = claude_sid
            store.bind_claude_sid(свой, claude_sid)
            # Письма, положенные на прежний адрес, переезжают за ним. Иначе
            # они висят на адресе, которого больше нет ни у кого: сессия жива,
            # переписка у неё новая, а очередь ждёт старую.
            перевешено = bus.readdress(было or "", claude_sid)
            store.event("supervisor", "rebound_session",
                        {"было": было, "стало": claude_sid,
                         "писем перевешено": перевешено}, свой)

    if source == "statusline":
        ctx = payload.get("context_window") or {}
        limits = payload.get("rate_limits") or {}
        # Чей замер. Строка состояния называет движок сама; не назвала — берём
        # у управляемой сессии, а без неё считаем claude, как до 25.09.
        движок = str(payload.get("engine") or getattr(сессия, "engine", "") or "claude")
        if движок != engines.DEFAULT:
            # Лимиты аккаунта — Claude. У openclaude их нет, а если движок и
            # пришлёт что-то под тем же именем, это будут лимиты его
            # провайдера, и полоса аккаунта соврала бы.
            limits = {}
        store.metric(
            claude_sid or "unknown",
            ctx_pct=ctx.get("used_percentage"),
            ctx_size=ctx.get("context_window_size"),
            limit_5h_pct=(limits.get("five_hour") or {}).get("used_percentage"),
            limit_5h_reset=(limits.get("five_hour") or {}).get("resets_at"),
            limit_7d_pct=(limits.get("seven_day") or {}).get("used_percentage"),
            limit_7d_reset=(limits.get("seven_day") or {}).get("resets_at"),
            cost_usd=(payload.get("cost") or {}).get("total_cost_usd"),
            model=(payload.get("model") or {}).get("id"),
            engine=движок,
        )
    else:
        store.event(source, payload.get("hook_event_name", "unknown"),
                    payload, claude_sid)
    return JSONResponse({"ok": True})


@app.websocket("/ws/state")
async def state_stream(ws: WebSocket, token: str = Query(default="")) -> None:
    """
    Живой снимок для интерфейса.

    Объявлен ДО /ws/{sid}: маршруты матчатся по порядку, и терминальный
    шаблон иначе перехватывает этот путь как сессию с именем "state".

    Толкаем сами вместо опроса с клиента: снимок собирается из метаданных
    файлов, и лишний круг «запрос-ответ» каждые две секунды при двадцати
    проектах даёт холостой трафик и дёргает диск чаще, чем нужно.
    """
    if not secrets.compare_digest(token, TOKEN):
        await ws.close(code=4401)
        return
    await ws.accept()
    промахов = 0

    def промахнулись(exc: BaseException) -> None:
        """Пропущенный снимок: посчитать и, если это уже не случайность,
        сказать. Молчать нельзя — замерший интерфейс и «всё тихо» выглядят
        одинаково, а причина у них разная."""
        nonlocal промахов
        промахов += 1
        if промахов in (1, 5) or промахов % 50 == 0:
            print(f"⚠ снимок состояния не собрался ({type(exc).__name__}: {exc}); "
                  f"подряд таких {промахов}, провод жив", flush=True)

    try:
        while True:
            # Снимок собирается и кодируется в памяти целиком — четверть
            # мегабайта JSON, — и на машине, у которой кончился предел
            # коммита, `send_json` падает с MemoryError. Замерено 28 августа
            # 2026: чужой процесс выел коммит, панель осталась жива, а этот
            # провод умер на первом же снимке — интерфейс замер, и со стороны
            # это выглядело как упавшая сессия. Пропустить один снимок ничего
            # не стоит: следующий придёт через две секунды.
            #
            # Сбор и отправка разделены нарочно: у них разные беды. Сбор
            # читает диск и опрашивает процессы — его OSError значит «системе
            # сейчас плохо», и жить дальше можно. Отправка работает с сокетом:
            # её OSError значит «клиента больше нет», и такую надо отдать
            # наружу, иначе цикл останется крутиться на мёртвом проводе
            # навсегда. У отправки ловим только MemoryError — это про размер
            # снимка, а не про сокет.
            try:
                снимок = build_state()
            except (MemoryError, OSError) as exc:
                промахнулись(exc)
                # Пауза здесь своя: `continue` пропустил бы ту, что в конце
                # круга, и провод крутился бы вхолостую — как раз когда
                # машине и без того тяжело.
                await asyncio.sleep(8.0 if промахов > 3 else 2.0)
                continue
            try:
                await ws.send_json(снимок)
                промахов = 0
            except MemoryError as exc:
                промахнулись(exc)
            # Передышка, когда не выходит подряд: беда с памятью за две
            # секунды не проходит, а частые попытки её только усугубляют.
            await asyncio.sleep(8.0 if промахов > 3 else 2.0)
    except (WebSocketDisconnect, RuntimeError):
        pass


@app.websocket("/ws/ext/browser")
async def browser_ext(ws: WebSocket, token: str = Query(default="")) -> None:
    """
    Провод к расширению браузера.

    Объявлен ДО /ws/{sid} по той же причине, что и /ws/state: маршруты
    матчатся по порядку, и терминальный шаблон иначе принял бы этот путь за
    сессию с именем "ext".

    Токен тот же, что у панели: точка даёт доступ к страницам, которые открыты
    в браузере человека, и отдельного пароля для этого не нужно — нужен тот же.
    """
    if not secrets.compare_digest(token, TOKEN):
        await ws.close(code=4401)
        return
    await ws.accept()
    # Прежние провода не закрываем: копий расширения может быть несколько, и
    # они больше не вытесняют друг друга. Мёртвый провод той же копии закроет
    # сам мост, когда придёт `hello` с её меткой.
    browser_bridge.attach(ws)
    открыт = time.time()
    try:
        while True:
            await browser_bridge.on_message(await ws.receive_text(), ws)
    except (WebSocketDisconnect, RuntimeError) as exc:
        # Код закрытия — единственное, что говорит, кто именно оборвал провод.
        # Без него «расширение переподключается каждые две секунды» упирается в
        # догадки: со стороны сервера видно только, что оно подключилось снова.
        # Пишем лишь про короткие: длинные обрываются потому, что браузер
        # закрыли, и это не беда.
        прожил = time.time() - открыт
        if прожил < 10:
            код = getattr(exc, "code", "?")
            print(f"🔌 провод расширения оборван через {прожил:.1f} с, код {код}")
    finally:
        browser_bridge.detach(ws)


@app.get("/api/browser", dependencies=[Depends(require_token)])
async def browser_state() -> JSONResponse:
    return JSONResponse(browser_bridge.status())


class BrowserCmd(BaseModel):
    cmd: str
    args: dict = {}
    timeout: float = 120.0
    # Метка копии расширения (`who` из её приветствия, см. GET /api/browser):
    # команда идёт только ей. Пусто — перебор копий, как раньше.
    who: str = ""


@app.post("/api/browser/cmd", dependencies=[Depends(require_token)])
async def browser_cmd(req: BrowserCmd) -> JSONResponse:
    """
    Отдать команду расширению. Этим ходит MCP-сервер и страница настроек.

    Отказ отдаётся кодом 503 с причиной: «расширение не на связи» и «страница
    не отвечает» — разные беды, и лечатся они по-разному.
    """
    try:
        result = await browser_bridge.call(req.cmd, req.args, req.timeout, who=req.who)
    except browser.BrowserError as exc:
        return JSONResponse({"error": exc.reason, "detail": exc.detail},
                            status_code=503)
    return JSONResponse({"ok": True, "result": result})


class ArenaImage(BaseModel):
    prompt: str
    # Куда положить. `audio` — путь к звуку: картинка ляжет рядом и с тем же
    # именем, каким её и ищет сборщик видео. `dest` — если место выбирают сами.
    audio: str = ""
    dest: str = ""
    model: str = "muse-image"
    tab: str = arena.TAB
    wait: float = arena.ЖДАТЬ


@app.get("/api/arena/state", dependencies=[Depends(require_token)])
async def arena_state(tab: str = Query(default=arena.TAB)) -> JSONResponse:
    """Что во вкладке Arena. Отдельной точкой, потому что спрашивают её
    отдельно — когда рисование отказало и нужна причина."""
    try:
        return JSONResponse(await arena.осмотреть(browser_bridge, tab))
    except arena.ArenaError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except browser.BrowserError as exc:
        raise HTTPException(status_code=503,
                            detail=f"браузер: {exc.reason} {exc.detail}") from None


@app.post("/api/arena/image", dependencies=[Depends(require_token)])
async def arena_image(req: ArenaImage) -> JSONResponse:
    """
    Нарисовать картинку в открытой вкладке Arena и положить её на диск.

    Точка нужна и людям, и скриптам, и моделям: MCP-сервер — тонкий клиент
    поверх неё, а сборщик видео зовёт её напрямую. Одна дверь на всех, чтобы
    правило «куда класть файл» не разошлось между ними.
    """
    if req.audio:
        звук = Path(req.audio)
        if not звук.is_file():
            raise HTTPException(status_code=400, detail=f"нет такого звука: {звук}")
        куда = arena.рядом_со_звуком(звук)
    elif req.dest:
        куда = Path(req.dest)
    else:
        raise HTTPException(status_code=400,
                            detail="куда класть картинку: задайте audio или dest")

    try:
        url = await arena.нарисовать(browser_bridge, req.prompt, req.model,
                                     req.tab, req.wait)
        путь = await arena.забрать(browser_bridge, url, куда)
    except arena.ArenaError as exc:
        # 409, а не 500: это не поломка панели, а состояние чужой страницы —
        # её и надо смотреть, а причина написана словами.
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except browser.BrowserError as exc:
        raise HTTPException(status_code=503,
                            detail=f"браузер: {exc.reason} {exc.detail}") from None
    return JSONResponse({"ok": True, "path": str(путь),
                         "bytes": путь.stat().st_size, "source": url})


@app.get("/api/uplink/qr", dependencies=[Depends(require_token)])
async def uplink_qr(raw: int = 0) -> Response:
    """
    Связка телефона одним снимком камерой.

    Токен панели сюда не кладём: телефон ходит через реле, и панельный токен
    подставляет агент у себя. Утечка этой картинки стоит доступа к реле, но не
    к машине напрямую.

    `qrcode` берётся здесь, а не наверху: связывают телефон раз в жизни, а
    зависимость наверху делала бы её условием запуска всей панели.
    """
    import io

    import qrcode
    import qrcode.image.svg

    cfg = load_config().get("uplink") or {}
    link = {"url": cfg.get("url", ""), "token": cfg.get("phone_token", ""),
            "key": cfg.get("key", ""), "fp": cfg.get("fingerprint", "")}
    if raw:
        return JSONResponse(link)
    buf = io.BytesIO()
    qrcode.make(json.dumps(link, ensure_ascii=False),
                image_factory=qrcode.image.svg.SvgImage).save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


# --- узлы парка -------------------------------------------------------------
#
# Узлы заводятся здесь, а не на устройстве: ключ и токены выдаёт панель, и
# связка (JSON или QR) — единственный путь передать их узлу. Всё остальное
# узел рассказывает о себе сам при подключении (см. nodes.Registry).

class NodeCreate(BaseModel):
    name: str


class NodePatch(BaseModel):
    name: str | None = None
    grp: str | None = None
    px: float | None = None
    py: float | None = None
    note: str | None = None
    disabled: bool | None = None


@app.get("/api/nodes", dependencies=[Depends(require_token)])
async def nodes_list() -> JSONResponse:
    return JSONResponse({"nodes": nodes_reg.snapshot()})


@app.post("/api/nodes", dependencies=[Depends(require_token)])
async def nodes_create(req: NodeCreate) -> JSONResponse:
    name = req.name.strip()
    if not name:
        raise HTTPException(400, "имя узла пустое")
    if store.node_by_name(name):
        raise HTTPException(409, f"узел «{name}» уже есть")
    node = store.node_create(name)
    return JSONResponse({"node": node, "enroll": nodes_reg.enroll_text(node)})


@app.get("/api/nodes/{nid}/enroll", dependencies=[Depends(require_token)])
async def nodes_enroll(nid: str, raw: int = 0):
    """
    Связка узла: JSON по `raw=1`, иначе QR тем же `qrcode`, что и у телефона.

    `qrcode` и `io` берутся здесь, как в `/api/uplink/qr`: связывают узел раз,
    а зависимость наверху делала бы её условием запуска всей панели.
    """
    node = store.node(nid)
    if not node:
        raise HTTPException(404, "нет такого узла")
    text = nodes_reg.enroll_text(node)
    if raw:
        return JSONResponse(json.loads(text))
    import io

    import qrcode
    import qrcode.image.svg

    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=6)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


@app.patch("/api/nodes/{nid}", dependencies=[Depends(require_token)])
async def nodes_patch(nid: str, req: NodePatch) -> JSONResponse:
    if not store.node(nid):
        raise HTTPException(404, "нет такого узла")
    fields = {k: v for k, v in req.model_dump().items() if v is not None and k != "disabled"}
    if req.disabled is not None:
        # Выключенный узел не пускают на слушатель; включённый обратно
        # становится offline, пока сам не постучится.
        fields["status"] = "disabled" if req.disabled else "offline"
    if "name" in fields:
        fields["name"] = fields["name"].strip()
        if not fields["name"]:
            raise HTTPException(400, "имя узла пустое")
        other = store.node_by_name(fields["name"])
        if other and other["id"] != nid:
            raise HTTPException(409, "имя занято")
    store.node_update(nid, **fields)
    if req.disabled:
        # Выключение действует сейчас, а не при следующем подключении: живую
        # связь рвём, иначе первое же сердцебиение вернуло бы узлу online.
        await nodes_reg.kick(nid, 4000, b"disabled")
    return JSONResponse({"ok": True})


@app.delete("/api/nodes/{nid}", dependencies=[Depends(require_token)])
async def nodes_delete(nid: str) -> JSONResponse:
    # Живому узлу говорим, что его забыли: иначе он будет стучаться с
    # ключом, которого панель больше не знает, и получать 4401 молча.
    await nodes_reg.kick(nid, 4000, b"forgotten")
    for j in store.jobs_active_by_node().get(nid, []):
        store.job_update(j["id"], status="cancelled", outcome="cancelled", finished_at=time.time(), error="узел забыт")
        store.job_event(j["id"], "cancelled", {"why": "узел забыт"})
        if jobs_flow.on_done is not None:
            # Иначе владелец не узнаёт об исходе иначе, чем открыв панель:
            # у отмены задачи узел не был на связи, чтобы прислать job.done,
            # и обычный путь уведомления (_finish) здесь просто не пройдёт.
            try:
                jobs_flow.on_done(store.job(j["id"]))
            except Exception as exc:
                print(f"⛁ on_done задачи {j['id'][:8]} при удалении узла: {exc}", flush=True)
    store.node_delete(nid)
    return JSONResponse({"ok": True})


@app.post("/api/nodes/{nid}/bench", dependencies=[Depends(require_token)])
async def nodes_bench(nid: str, req: dict | None = None) -> JSONResponse:
    kind = (req or {}).get("kind") or "native"
    if kind == "canary":
        node = store.node(nid)
        if not node:
            raise HTTPException(404, "нет такого узла")
        row = await job_scheduler.canary(node)
        return JSONResponse({"sent": True, "job": row["id"]})
    return JSONResponse({"sent": await nodes_reg.request_bench(nid, kind)})


@app.get("/api/nodes/{nid}/bench", dependencies=[Depends(require_token)])
async def nodes_bench_history(nid: str) -> JSONResponse:
    return JSONResponse({"bench": store.node_bench_history(nid)})


# --- задачи узлов и наборы ----------------------------------------------


def require_bearer(request: Request, token: str = Query(default="")) -> None:
    """Токен панели в заголовке Authorization: Bearer — так зовёт очередь fast; ?token= тоже годится."""
    auth = request.headers.get("authorization", "")
    t = auth[7:].strip() if auth.lower().startswith("bearer ") else token
    if not secrets.compare_digest(t, TOKEN):
        raise HTTPException(status_code=401, detail="bad token")


class JobCreate(BaseModel):
    spec: dict
    owner: dict | None = None
    project: str | None = None   # каталог проекта сессии — умолчание снимка


def _presets() -> dict:
    return (_nodes_cfg().get("presets") or {})


@app.post("/api/jobs", dependencies=[Depends(require_token)])
async def jobs_create(req: JobCreate) -> JSONResponse:
    try:
        spec = jobspec.normalize(req.spec, _presets(), req.project)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    row = store.job_create(spec, req.owner or {})
    store.job_event(row["id"], "created", {"owner": req.owner or {}})
    job_scheduler.wake()
    return JSONResponse({"id": row["id"], "status": row["status"], "spec": spec})


@app.get("/api/jobs", dependencies=[Depends(require_token)])
async def jobs_list(node: str = "", status: str = "", owner: str = "", limit: int = 100) -> JSONResponse:
    rows = jobs_flow.listing(limit=max(1, min(limit, 500)))
    if node:
        rows = [r for r in rows if r["node"].lower() == node.lower() or r["node_id"] == node]
    if status:
        rows = [r for r in rows if r["status"] == status]
    if owner:
        rows = [r for r in rows if (r["owner"] or {}).get("session") == owner]
    return JSONResponse({"jobs": rows})


def _job_or_404(jid: str) -> dict:
    j = store.job(jid)
    if not j:
        raise HTTPException(404, "нет такой задачи")
    return j


@app.get("/api/jobs/{jid}", dependencies=[Depends(require_token)])
async def jobs_get(jid: str) -> JSONResponse:
    j = _job_or_404(jid)
    names = {n["id"]: n["name"] for n in store.nodes()}
    view = jobs_flow._view(j, names)
    view["spec"] = j["spec"]
    view["events"] = store.job_events(jid)
    view["artifacts"] = sorted(str(p.relative_to(NODES_ROOT / "jobs" / jid / "out")).replace("\\", "/")
                               for p in (NODES_ROOT / "jobs" / jid / "out").rglob("*") if p.is_file()) \
        if (NODES_ROOT / "jobs" / jid / "out").exists() else []
    return JSONResponse(view)


@app.get("/api/jobs/{jid}/log", dependencies=[Depends(require_token)])
async def jobs_log(jid: str, tail: int = 200) -> JSONResponse:
    _job_or_404(jid)
    lines = jobs_flow.log_text(jid).splitlines()
    return JSONResponse({"text": "\n".join(lines[-max(1, min(tail, 5000)):]), "lines": len(lines)})


@app.get("/api/jobs/{jid}/artifacts", dependencies=[Depends(require_token)])
async def jobs_artifacts(jid: str):
    _job_or_404(jid)
    out = NODES_ROOT / "jobs" / jid / "out"
    if not out.exists():
        raise HTTPException(404, "артефактов нет")
    import tarfile

    # На диск, а не в BytesIO: артефакты — до artifacts.max_mb (по умолчанию
    # 512 МБ), и держать это целиком в памяти на каждый параллельный запрос
    # скачивания значило бы отдавать гигабайты ОЗУ панели ради одной ручки.
    tmp_path = NODES_ROOT / "jobs" / jid / f".artifacts-{secrets.token_hex(8)}.tar.gz"

    def pack() -> None:
        with tarfile.open(tmp_path, mode="w:gz") as tar:
            tar.add(out, arcname=".")
    try:
        await asyncio.to_thread(pack)
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)  # недописанный архив не должен пережить ошибку
        raise HTTPException(500, f"архив артефактов не собрался: {exc}") from exc
    # Файл убирается фоновой задачей ответа — после того, как отдан целиком.
    return FileResponse(tmp_path, media_type="application/gzip", filename=f"{jid[:8]}-out.tar.gz",
                        background=BackgroundTask(lambda: tmp_path.unlink(missing_ok=True)))


@app.delete("/api/jobs/{jid}", dependencies=[Depends(require_token)])
async def jobs_delete(jid: str) -> JSONResponse:
    _job_or_404(jid)
    return JSONResponse({"ok": await jobs_flow.cancel(jid)})


@app.post("/api/jobs/{jid}/pause", dependencies=[Depends(require_token)])
async def jobs_pause(jid: str) -> JSONResponse:
    _job_or_404(jid)
    return JSONResponse({"ok": await jobs_flow.pause(jid, True)})


@app.post("/api/jobs/{jid}/resume", dependencies=[Depends(require_token)])
async def jobs_resume(jid: str) -> JSONResponse:
    _job_or_404(jid)
    return JSONResponse({"ok": await jobs_flow.pause(jid, False)})


@app.websocket("/ws/jobs/{jid}")
async def jobs_ws(ws: WebSocket, jid: str, token: str = Query(default="")) -> None:
    """Лог задачи для вкладки дока: накопленное, затем живая досылка; ввод не читается."""
    if not secrets.compare_digest(token, TOKEN):
        await ws.close(code=4401)
        return
    j = store.job(jid)
    if not j:
        await ws.close(code=4404)
        return
    await ws.accept()
    # Порядок здесь — не стиль, а гарантия против задвоения хвоста: watch()
    # заводит свежую пустую очередь и регистрирует её ДО чтения head, и
    # между этими двумя строками нет ни одного await — значит, цикл событий
    # не может провернуть между ними чужую задачу узла (`_append_log`
    # пишет файл, а после — в очередь), и строка, попавшая в head, не может
    # ОДНОВРЕМЕННО лежать в q. Если log_text() когда-нибудь станет
    # асинхронным (например, уйдёт в to_thread), это условие сломается —
    # тогда здесь нужна будет явная сверка хвоста head с первыми элементами
    # q перед стартом цикла.
    q = jobs_flow.watch(jid)
    try:
        head = jobs_flow.log_text(jid)
        if head:
            await ws.send_text(head)
        if j["status"] in store.TERMINAL_JOB:
            await ws.send_text(f"\r\n\x1b[90m// задача {j['status']}"
                               + (f": {j.get('outcome')}" if j.get("outcome") else "") + "\x1b[0m\r\n")
            return
        while True:
            item = await q.get()
            if item is None:
                j = store.job(jid) or {}
                await ws.send_text(f"\r\n\x1b[90m// задача {j.get('status')}\x1b[0m\r\n")
                return
            await ws.send_text(item)
    except Exception:
        pass
    finally:
        jobs_flow.unwatch(jid, q)
        with contextlib.suppress(Exception):
            await ws.close()


class BundleCreate(BaseModel):
    pack: str | dict          # имя пресета или объявление среды
    target: str = "win-amd64"
    wait: bool = False        # ждать сборку (минуты) — для проверок и nodes_pack


@app.post("/api/bundles", dependencies=[Depends(require_token)])
async def bundles_create(req: BundleCreate) -> JSONResponse:
    try:
        decl = jobspec.normalize({"pack": req.pack, "run": {"cmd": ["python"]}, "workspace": {"mode": "none"}}, _presets())["pack"]
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if decl["kind"] != "python":
        raise HTTPException(400, "собираются только объявления среды python")
    if not packer.supports(req.target):
        raise HTTPException(400, f"цель {req.target} — не в этой фазе")
    if req.wait:
        try:
            b = await asyncio.to_thread(packer.ensure, decl, req.target)
        except Exception as exc:
            raise HTTPException(500, f"набор не собрался: {exc}") from exc
        return JSONResponse({"state": "ready", "hash": b["hash"], "size": b["size"]})
    b = packer.find(decl, req.target)
    if b:
        return JSONResponse({"state": "ready", "hash": b["hash"], "size": b["size"]})
    packer.ensure_async(decl, req.target)
    return JSONResponse(packer.status(decl, req.target))


@app.get("/api/bundles", dependencies=[Depends(require_token)])
async def bundles_list() -> JSONResponse:
    return JSONResponse({"bundles": [{"hash": b["hash"], "size": b["size"], "created_at": b["created_at"],
                                      "last_used": b["last_used"], **{k: (b["manifest"] or {}).get(k)
                                                                        for k in ("target", "kind", "python", "packages", "decl_key")}}
                                     for b in store.bundles()]})


@app.post("/api/nodes/{name}/mcp", dependencies=[Depends(require_bearer)])
async def nodes_mcp(name: str, request: Request) -> JSONResponse:
    """
    Фасад для очереди fast: JSON-RPC tools/call exec_shell в форме
    queue_runner._remote_exec_shell, ответ — {returncode, stdout, stderr}
    в content[0].text, как отвечал сервер на rimma. Очередь получает потолки
    и вежливость, не зная о них.
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    rid = body.get("id") if isinstance(body, dict) else None

    def err(code: int, msg: str) -> JSONResponse:
        return JSONResponse({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}})
    if not isinstance(body, dict) or body.get("method") != "tools/call":
        return err(-32601, "фасад узла принимает только tools/call")
    params = body.get("params") or {}
    if params.get("name") != "exec_shell":
        return err(-32602, "фасад узла знает только exec_shell")
    args = params.get("arguments") or {}
    command = str(args.get("command") or "").strip()
    if not command:
        return err(-32602, "command пуст")
    node = store.node_by_name(name) or store.node(name)
    if not node:
        return err(-32004, f"узла «{name}» в панели нет")
    timeout_raw = args.get("timeout")
    if timeout_raw is None:
        timeout_raw = args.get("timeout_seconds")
    if timeout_raw is None:
        timeout = 3600
    else:
        try:
            timeout = int(timeout_raw)
        except (TypeError, ValueError):
            # Мусор в таймауте — отказ JSON-RPC агенту, а не 500 панели:
            # int() без защиты роняло бы весь маршрут исключением наружу.
            return err(-32602, f"timeout: не число ({timeout_raw!r})")
    cwd = args.get("cwd") or args.get("working_dir") or "."
    pol = node.get("policy") or {}
    raw = {"name": f"fast: {command[:60]}", "pack": "shell", "run": {"cmd": command, "cwd": str(cwd)},
           "workspace": {"mode": "none"}, "network": {"mode": "full"},
           "limits": {"cpu_percent": int(pol.get("cpu_cap_percent") or 50), "mem_mb": max(256, int(pol.get("mem_cap_mb") or 4096)),
                      "timeout_s": min(max(timeout, 1), 86400)},
           "politeness": {"preemptible": False}, "artifacts": {"globs": []}, "placement": {"node": node["name"]}}
    spec = jobspec.normalize(raw, _presets())
    row = store.job_create(spec, {"facade": "fast", "node": node["name"]})
    store.job_event(row["id"], "created", {"facade": "fast"})
    job_scheduler.wake()
    # +20, а не +30: очередь fast ждёт ответ фасада timeout+30 с
    # (queue_runner._remote_exec_shell), и при равных сроках её urlopen
    # истекал бы в ту же секунду, когда фасад отвечает «не завершилась»
    # — она видела бы сетевой таймаут вместо причины.
    edge = time.time() + timeout + 20
    j = row
    while time.time() < edge:
        await asyncio.sleep(0.5)
        j = store.job(row["id"]) or j
        if j["status"] in store.TERMINAL_JOB:
            break
        if j["status"] == "queued" and time.time() - row["created_at"] > 120:
            # Узла нет две минуты — очереди честнее сказать это сейчас, чем
            # держать её слот до таймаута команды.
            await jobs_flow.cancel(row["id"])
            return err(-32000, f"узел «{node['name']}» не принял задачу: {j.get('error') or 'не на связи'}")
    else:
        await jobs_flow.cancel(row["id"])
        if j["status"] == "queued":
            # Таймаут команды короче двухминутного порога «узла нет» выше:
            # дедлайн настиг задачу, которая ещё ни разу не запускалась, и
            # «не завершилась» тут звучало бы так, будто она хоть немного
            # поработала.
            return err(-32000, f"узел «{node['name']}» не принял задачу: {j.get('error') or 'не на связи'}")
        return err(-32000, f"задача {row['id'][:8]} не завершилась за {timeout} с")
    out, errtxt = jobs_flow.out_err(row["id"])
    rc = j.get("rc")
    if rc is None:
        rc = 0 if j["status"] == "done" else -1
    if j["status"] not in ("done", "failed"):
        errtxt += f"\n[uzel] задача {j['status']}: {j.get('error') or j.get('outcome') or ''}"
    result = {"returncode": int(rc), "stdout": out, "stderr": errtxt, "job": row["id"]}
    return JSONResponse({"jsonrpc": "2.0", "id": rid,
                         "result": {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}})


@app.websocket("/ws/{sid}")
async def terminal(ws: WebSocket, sid: str, token: str = Query(default="")) -> None:
    if not secrets.compare_digest(token, TOKEN):
        await ws.close(code=4401)
        return
    sess = supervisor.sessions.get(sid)
    if sess is None:
        await ws.close(code=4404)
        return

    await ws.accept()
    queue: asyncio.Queue = asyncio.Queue(maxsize=2048)
    # Снимок ленты и подписка — одним шагом, до первого await: кусок попадает
    # в ленту и в очереди смотрящих тоже одним шагом цикла, и так новый
    # смотрящий получает каждый кусок ровно один раз (Session.подключить).
    # Снимок — список, а не ленивый перебор: насос дописывает ленту, пока
    # кадры уходят, а перебор живой очереди на этом падал (D4).
    лента = sess.подключить(queue)

    async def to_client() -> None:
        while True:
            chunk = await queue.get()
            if chunk is None:
                await ws.close()
                return
            await ws.send_text(chunk)

    pump: asyncio.Task | None = None
    first_size = True
    try:
        # Новый клиент получает накопленный вывод, иначе открывает пустой
        # экран. Кусками, а не одним сообщением: у смотрящего с той стороны
        # трубы предел на размер кадра свой, и кадр крупнее предела не
        # усекается, а рвёт подключение целиком. Отправка при этом падает уже
        # здесь — поэтому она внутри try, иначе очередь оставалась бы у сессии
        # навсегда, и супервизор до скончания века складывал бы в неё вывод.
        # Первым кадром едут и режимы терминала на срезе ленты (D5).
        for кусок in лента:
            await ws.send_text(кусок)
        лента = None          # ленту держит сессия; копии на всё подключение незачем

        pump = asyncio.create_task(to_client())
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if msg.get("t") == "in":
                # Набор с клавиатуры — самое явное действие, какое бывает:
                # окно переходит к тому, кто печатает.
                supervisor.touch(sid, queue)
                supervisor.write(sid, msg.get("d", ""))
            elif msg.get("t") == "touch":
                # Переход на вкладку сессии, открытие её на телефоне, отправка
                # письма из поля ввода. Последнее иначе не видно: текст письма
                # идёт по HTTP мимо этого сокета.
                supervisor.touch(sid, queue)
            elif msg.get("t") == "resize":
                # Размер запоминается за этим подключением, а не выставляется
                # окну напрямую: окно одно на всех смотрящих, и решает
                # супервизор, чей размер победит.
                supervisor.resize(sid, int(msg.get("rows", 40)),
                                  int(msg.get("cols", 120)), viewer=queue)
                # Первый размер от этого смотрящего значит, что он только что
                # получил ленту и разобрал её. Живой кадр в ней мог свернуться
                # по чужой ширине — просим движок перерисовать его заново.
                if first_size:
                    first_size = False
                    supervisor.repaint(sid)
    except WebSocketDisconnect:
        pass
    except RuntimeError as exc:
        # Starlette бросает RuntimeError и на обычном уходе клиента («Cannot
        # call send once a close message has been sent», «WebSocket is not
        # connected»), поэтому это не авария. Но им же был и «deque mutated
        # during iteration» (D4), который этот except глотал молча и рвал
        # подключение без единого следа. Пишем причину одной строкой.
        print(f"⚠ терминал {sid}: {exc}", flush=True)
    finally:
        if pump is not None:
            pump.cancel()
        sess.subscribers.discard(queue)
        supervisor.unwatch(sid, queue)


def _размер_для(запись: dict | None = None, claude_sid: str = "",
                любой: bool = False) -> tuple[int | None, int | None]:
    """
    В каком размере поднимать сессию заново: последний, который выставлял ей
    смотрящий, — по её прежней записи, иначе по переписке; `любой` — иначе
    размер самой свежей сессии вообще (для новой сессии будильника переписки
    нет, а окно у человека одно и то же). Ничего не известно — (None, None):
    супервизор возьмёт 40×120 и не запишет его за смотрящего.

    Нужно затем, что все такие подъёмы стартовали в 40×120, а смотрящий
    приходит со своими 46×181 или 40×52: первый кадр движка и голова ленты
    рисовались по чужой ширине, и новый смотрящий получал их свёрнутыми (D3).
    """
    размер = None
    if запись and запись.get("win_rows") and запись.get("win_cols"):
        размер = (int(запись["win_rows"]), int(запись["win_cols"]))
    try:
        if размер is None and claude_sid:
            размер = store.last_size(claude_sid)
        if размер is None and любой:
            размер = store.last_size()
    except Exception:
        размер = None            # подсказка, а не условие подъёма
    # Размер пришёл из базы, а базу могли и поправить руками: вздорный не берём.
    if размер and 5 <= размер[0] <= 500 and 20 <= размер[1] <= 1000:
        return размер
    return None, None


def restore_sessions() -> list[dict]:
    """
    Поднять заново то, что было живо до перезапуска.

    Супервизор владеет ConPTY и не переживает собственный перезапуск: все
    управляемые сессии умирают вместе с ним. Для инструмента, который правят
    каждый день, это был главный налог — перезапуск переставал быть мелочью и
    становился событием.

    Контекст при этом никуда не девается, он в транскрипте. Поэтому сессия
    поднимается той же командой с `--resume` и тем же идентификатором
    переписки: тот же разговор, новый процесс.

    Чего делать нельзя: восстанавливать вслепую. Оболочку возобновлять нечем —
    у неё нет переписки; сессию без идентификатора тоже; а поднимать десяток
    разом значит устроить лавину на пустом месте. Отсюда потолок и запись в
    журнал.
    """
    cfg = load_config()
    limit = int(cfg.get("restore_limit", 4))
    живые = store.sessions(include_exited=False)
    rows = [s for s in живые if s.get("engine") != SHELL]
    # Прежние записи об оболочках устарели: те процессы умерли вместе с
    # супервизором. Без этого они оставались бы «работающими» вечно — в парке
    # копились сессии-призраки, которых нет ни в одном окне.
    for s in живые:
        if s.get("engine") == SHELL:
            store.session_ended(s["id"], None)
    launchers = cfg.get("launchers") or {}
    if not cfg.get("restore_sessions", True) or limit <= 0:
        for s in rows:
            store.session_ended(s["id"], None)
        return restore_shells(cfg, launchers)
    # Свежие первыми: если упёрлись в потолок, вернуть надо то, над чем
    # работали только что.
    rows.sort(key=lambda s: s.get("created_at") or 0, reverse=True)
    seen: set[str] = set()
    out: list[dict] = []
    for s in rows:
        # Прежняя запись устарела в любом случае: тот процесс уже мёртв.
        store.session_ended(s["id"], None)
        sid = s.get("claude_sid")
        eng = s.get("engine") or engines.DEFAULT
        entry = next((v for k, v in launchers.items()
                      if isinstance(v, dict) and launcher_engine(k, v) == eng), None)
        if (not sid or sid in seen or len(out) >= limit
                or entry is None or not Path(s["cwd"]).is_dir()):
            continue
        seen.add(sid)
        rows, cols = _размер_для(s, sid)
        try:
            fresh = supervisor.spawn(
                s["project"], s["cwd"], rows, cols,
                extra_args=list(entry.get("args") or []) + ["--resume", sid],
                command=entry.get("command") or eng, engine=eng,
                env_extra=entry.get("env"))
        except (ValueError, OSError) as exc:
            store.event("supervisor", "restore_failed",
                        {"sid": sid, "cwd": s["cwd"], "error": str(exc)})
            continue
        out.append({"id": fresh.id, "claude_sid": sid, "cwd": s["cwd"], "engine": eng})
    if out:
        store.event("supervisor", "restored", {"sessions": out})
    out += restore_shells(cfg, launchers)
    return out


def shell_launcher(launchers: dict, exe: str) -> tuple[str, dict | None]:
    """
    Пусковой, опознанный по имени процесса оболочки.

    Нужен для сессий, заведённых до того, как пусковой начали запоминать. Без
    него первый же перезапуск после обновления потерял бы всё, что работает
    прямо сейчас, — то есть подвёл бы ровно там, где обещал помочь.
    """
    файл = Path(exe or "").name.lower()
    if not файл:
        return "", None
    for k, v in launchers.items():
        if not isinstance(v, dict) or launcher_engine(k, v) != SHELL:
            continue
        if Path(str(v.get("command") or k)).name.lower() == файл:
            return k, v
    return "", None


def restore_shells(cfg: dict, launchers: dict) -> list[dict]:
    """
    Вернуть оболочки вместе с тем, что в них работало.

    Возобновлять оболочку нечем — у неё нет переписки, — и потому её здесь
    когда-то не возвращали вовсе. Но человек держит в ней не разговор, а
    занятие: воркер, наблюдатель, долгий скрипт. Уносить их при каждом
    перезапуске значит платить за перезапуск ровно ту цену, ради избавления от
    которой возобновление и написано.

    Что именно возвращается, объявлено в `revive`: не состояние процесса — его
    снять нельзя, — а команда, которой он был запущен, и каталог, где это
    делалось. Скрипт начнётся заново.

    Поэтому повтор команды отключаем настройкой `restore_shell_run`: одноразовая
    команда, уже сделавшая своё дело, второго раза не ждёт. Сама оболочка при
    этом поднимется всё равно — она безобидна, и место работы вернуть надо в
    любом случае.
    """
    if not cfg.get("restore_shells", True):
        return []
    повторять = bool(cfg.get("restore_shell_run", True))
    out: list[dict] = []
    # Записи оболочек — за размером окна. Читаем разом: оболочек немного, а
    # запрос на каждую был бы тем же обходом таблицы, только много раз.
    try:
        прежние = {s["id"]: s for s in store.sessions() if s.get("engine") == SHELL}
    except Exception:
        прежние = {}
    for строка in revive.прочитать(SHELLS):
        имя = строка.get("launcher") or ""
        entry = launchers.get(имя)
        if entry is None:
            имя, entry = shell_launcher(launchers, строка.get("shell") or "")
        if entry is None or launcher_engine(имя, entry) != SHELL:
            continue
        приказ, где = revive.занятие(строка)
        # Заводим оболочку сразу там, где шла работа: так не приходится знать,
        # чем в этой оболочке меняют каталог — у powershell и cmd это разное.
        cwd = где if повторять and где and Path(где).is_dir() else строка.get("cwd") or ""
        if not cwd or not Path(cwd).is_dir():
            continue
        # Переписки у оболочки нет, а запись панели о ней есть: снимок хранит
        # её короткий адрес, по нему и размер.
        rows, cols = _размер_для(прежние.get(строка.get("id") or ""))
        try:
            свежая = supervisor.spawn(
                строка.get("project") or Path(cwd).name, cwd, rows, cols,
                extra_args=list(entry.get("args") or []),
                command=entry.get("command") or имя, engine=SHELL,
                env_extra=entry.get("env"), launcher=имя)
        except (ValueError, OSError) as exc:
            store.event("supervisor", "shell_restore_failed",
                        {"cwd": cwd, "error": str(exc)})
            continue
        if повторять and приказ:
            # Погодя: оболочка ещё печатает приглашение, и команда, поданная в
            # этот миг, теряется в нём наполовину.
            asyncio.get_event_loop().call_later(
                SHELL_WAKE, supervisor.send_command, свежая.id, приказ)
        out.append({"id": свежая.id, "cwd": cwd, "engine": SHELL,
                    "resumed": приказ if повторять else ""})
    if out:
        store.event("supervisor", "shells_restored", {"shells": out})
    return out


RULES_EVERY = 60.0      # раз в минуту: у прогноза запас в часы, чаще незачем

# --- помодельное окно расхода ---------------------------------------------
#
# Строка состояния присылает только `five_hour` и `seven_day`: помодельного
# ведра в её контракте нет и не будет без новой версии CLI. Зато оно есть в
# ответе на `/usage`, а сам ответ Claude Code кэширует у себя. Команда
# `claude -p "/usage" --output-format json` стоит ноль токенов и ноль запросов
# к модели — она нужна нам не ради вывода, а ради побочного действия: свежего
# `cachedUsageUtilization` в `~/.claude.json`. Разбор — в `app/usage.py`.

# Ровно в троттл кэша: чаще звать бесполезно, ответ вернётся тот же самый, а
# каждый вызов — это процесс на четыре с лишним секунды.
USAGE_EVERY = 300.0
# Столько ждём процесс. Заведомо больше замеренных 4.4 с: команда ходит в сеть,
# и медленный ответ — это не повод бросать круг, а вот вечное ожидание — да.
USAGE_TIMEOUT = 30.0

# Под каким `session_id` ложится отчёт поллера.
#
# Поллер — не сессия, а колонка `metrics.session_id` объявлена NOT NULL, так
# что имя нужно любое. Выбрано такое, каким сессия быть НЕ МОЖЕТ: наши
# идентификаторы — `uuid4().hex[:12]` (одна шестнадцатеричная запись), у
# движка — полный uuid; ни двоеточия, ни кириллицы в них не бывает. Отсюда
# посессионные виды его и не увидят: `latest_metrics()` возвращает словарь по
# точному ключу, а `build_state` спрашивает у него только `s["sid"]`,
# `s["claude_sid"]` и `s["id"]` — совпасть не с чем, лишней ячейки на карте не
# появится.
#
# Отдельную таблицу не завёл нарочно. Всё, ради чего она была бы нужна —
# отделение показаний от эха, окна по сроку сброса, досрочный сброс и счёт
# свежести, — уже написано в `app/limits.py` над `metrics`.
# Вторая таблица потребовала бы второй копии этой логики и соединения с первой
# ради одного ответа, а расхождение двух копий мы бы заметили ровно тогда,
# когда полоска соврёт. Отчёт поллера той же природы, что и отчёт строки
# состояния: показание лимита аккаунта, просто добытое другим путём.
USAGE_SID = limits_mod.ПОЛЛЕР

# Где звать команду. `claude -p` заводит настоящую сессию: пишет запись в
# `~/.claude/sessions` и транскрипт в `~/.claude/projects/<slug по cwd>`.
# Позови мы её в каталоге панели — на карте раз в пять минут на четыре секунды
# вспыхивала бы ячейка-призрак, а её транскрипт попадал бы в оценку расхода.
# Поэтому уводим вызов во временный каталог: он вне `roots`, обнаружение туда
# не смотрит, и `by_cwd` такой cwd не с чем сопоставить.
USAGE_CWD = Path(tempfile.gettempdir()) / "razrab-usage"
# Транскрипты этих вызовов — мусор по 15 КБ штука, 288 штук в сутки. Свои же,
# в своём же каталоге, и держать их незачем.
USAGE_KEEP = 3600.0


# Правила, чей адресат спит: id → когда об этом сказано в журнале. Говорим
# один раз за сон, а не каждый круг: правило на границе истинно ежеминутно,
# и журнал заполнился бы одинаковыми строками.
_правило_спит: dict[int, float] = {}


def _письмо_правила(п: dict, данные: dict) -> dict:
    """
    Отправить сработавшее правило — со схлопыванием повторов.

    Если прошлое письмо этого же правила ещё лежит недоставленным, снимаем его
    и говорим в новом, сколько подавлено: получателю нужно последнее состояние,
    а не стопка устаревших снимков, каждый из которых он примет за свежий.

    Адресат не жив — письмо в очередь НЕ кладётся (жалоба 25.09: письма
    «прогноз» копились спящему оркестратору 3fb56ac1). Оно про «сейчас»:
    проснувшись, адресат принял бы старый прогноз за свежий, а правило и так
    скажет ему снова, как только он будет жив, — картина не запоминается
    (`rules.проверить`). Вместо письма — событие. С `поднять` в настройках
    правило будит адресата, как будильник: тогда письмо ложится в очередь и
    ждёт его готовности.
    """
    тема = f"правило: {п['вид']}"
    короткий, _ = адресат(п["кому"])
    if not supervisor.alive(короткий):
        if not (п.get("настройки") or {}).get("поднять"):
            if п["id"] not in _правило_спит:
                _правило_спит[п["id"]] = time.time()
                store.event("правила", "не положено: адресат не жив", {
                    "правило": п["id"], "вид": п["вид"], "кому": п["кому"],
                    "что": данные.get("что"), "замерено": данные.get("замерено")})
            return {"id": None, "delivered": False, "queued": False,
                    "note": "адресат не жив, письмо правила не положено"}
        try:
            _поднять_по_переписке(_переписка(п["кому"], строго=False))
        except (ValueError, OSError) as exc:
            store.event("правила", "не поднял сессию",
                        {"правило": п["id"], "кому": п["кому"], "error": str(exc)})
    _правило_спит.pop(п["id"], None)
    # Прошлое письмо могло лечь и на запись правила как есть, и на переписку
    # (так кладёт шина с 25.09) — схлопываем по обоим.
    адреса = sorted({п["кому"], _надолго(короткий)})
    метки = ",".join("?" * len(адреса))
    подавлено = 0
    with store._conn() as c:
        подавлено = c.execute(
            f"SELECT COUNT(*) FROM bus WHERE to_addr IN ({метки}) AND subject=?"
            f" AND delivered IS NULL", (*адреса, тема)).fetchone()[0]
        if подавлено:
            c.execute(f"DELETE FROM bus WHERE to_addr IN ({метки}) AND subject=?"
                      f" AND delivered IS NULL", (*адреса, тема))
    if подавлено:
        # Складываем, а не затираем: правило приносит свой счёт кругов, в
        # которые промолчало по гистерезису, и он не менее важен, чем письма,
        # снятые с очереди недоставленными.
        данные["подавлено"] = данные.get("подавлено", 0) + подавлено
    if not supervisor.alive(короткий):
        # Будили (`поднять`): поднятая сессия ещё не готова, письмо ждёт её
        # в очереди и уедет по готовности (`drain_queue`).
        return deliver_message("правила", _переписка(п["кому"], строго=False),
                               rules.письмом(данные), тема, queue_only=True)
    return deliver_message("правила", п["кому"], rules.письмом(данные), тема)


# Будильники смотрятся чаще правил: «разбуди в 14:00» с точностью до минуты —
# уже не будильник. Круг лёгкий: лимиты из сводки, сессии из готового снимка
# обхода, без `build_state`.
ALARMS_EVERY = 5.0


# Цикл событий панели. Ставится на старте: будильник поднимает сессию из
# рабочего потока, а насосу сессии нужен именно этот цикл (supervisor.spawn).
_цикл: asyncio.AbstractEventLoop | None = None


def _поднять_по_переписке(переписка: str) -> str | None:
    """
    Возобновить спящую сессию по идентификатору её переписки — для будильника
    с `поднять`. Возвращает короткий адрес поднятой или None, если поднимать
    не нужно (жива) или нечем (панель её не знает, каталога нет).

    Чужую живую (запущенную мимо панели) не трогаем: два процесса на одном
    транскрипте его испортят. Каталог и движок — из записи панели о сессии,
    команда — тот же набор запуска, что у `restore_sessions`.
    """
    if not переписка:
        return None
    for s in dict(supervisor.sessions).values():
        if s.proc.isalive() and s.claude_sid == переписка:
            return None
    if any(s.get("sid") == переписка for s in live.index.sessions()):
        return None
    запись = next((s for s in sorted(store.sessions(), key=lambda s: -(s.get("created_at") or 0))
                   if s.get("claude_sid") == переписка and s.get("engine") != SHELL), None)
    if not запись or not Path(запись.get("cwd") or "").is_dir():
        return None
    cfg = load_config()
    eng = запись.get("engine") or engines.DEFAULT
    entry = next((v for k, v in (cfg.get("launchers") or {}).items()
                  if isinstance(v, dict) and launcher_engine(k, v) == eng), None)
    if entry is None:
        return None
    rows, cols = _размер_для(запись, переписка)
    # Зовётся из рабочего потока (обход будильников идёт в `to_thread`), и
    # цикл событий панели сессии отдаём явно: своего у потока нет.
    fresh = supervisor.spawn(
        запись.get("project") or Path(запись["cwd"]).name, запись["cwd"], rows, cols,
        extra_args=list(entry.get("args") or []) + ["--resume", переписка],
        command=entry.get("command") or eng, engine=eng, env_extra=entry.get("env"),
        loop=_цикл)
    # Переписку знаем заранее: письмо, положенное на неё, поднятая сессия
    # разберёт по готовности (`drain_queue`), не дожидаясь первого отчёта.
    fresh.claude_sid = переписка
    store.bind_claude_sid(fresh.id, переписка)
    store.event("будильник", "поднял сессию", {"переписка": переписка,
                                               "cwd": запись["cwd"]}, fresh.id)
    return fresh.id


def _новая_сессия(cwd: str) -> str:
    """Поднять новую сессию claude в каталоге — для будильника с `новая`."""
    cfg = load_config()
    entry = next((v for k, v in (cfg.get("launchers") or {}).items()
                  if isinstance(v, dict) and launcher_engine(k, v) == engines.DEFAULT), None)
    if entry is None:
        raise ValueError("нет набора запуска claude")
    rows, cols = _размер_для(любой=True)
    fresh = supervisor.spawn(Path(cwd).name, cwd, rows, cols,
                             extra_args=list(entry.get("args") or []),
                             command=entry.get("command") or engines.DEFAULT,
                             engine=engines.DEFAULT, env_extra=entry.get("env"),
                             loop=_цикл)
    store.event("будильник", "новая сессия", {"cwd": cwd}, fresh.id)
    return fresh.id


def _письмо_будильника(п: dict, данные: dict) -> dict:
    новая = (п.get("настройки") or {}).get("новая")
    if новая:
        # Письмо в очередь на короткий адрес новой сессии: живой сессии письмо
        # доставили бы сразу, а движок в эту секунду ещё не поднялся. Очередь
        # разбирается по готовности (`drain_queue`).
        try:
            адрес = _новая_сессия(новая)
        except (ValueError, OSError) as exc:
            store.event("будильник", "не поднял новую", {"cwd": новая, "error": str(exc)})
            return {"id": None, "note": f"новая сессия не поднялась: {exc}"}
        return deliver_message("будильник", адрес, alarms.письмом(данные),
                               f"будильник: {п['вид']}", queue_only=True)
    if (п.get("настройки") or {}).get("поднять"):
        try:
            поднята = _поднять_по_переписке(п["кому"])
        except (ValueError, OSError) as exc:
            поднята = None
            store.event("будильник", "не поднял сессию",
                        {"переписка": п["кому"], "error": str(exc)})
        if поднята:
            # Только что поднятой сессии письмо — в очередь, а не в ввод:
            # движок в эту секунду ещё рисует баннер, и вставка ушла бы вместе
            # с ним, а подтверждение enter обмануло бы тот же баннер (сотни
            # байт вывода). Очередь разберётся по готовности (`drain_queue`).
            return deliver_message("будильник", п["кому"], alarms.письмом(данные),
                                   f"будильник: {п['вид']}", queue_only=True)
    return deliver_message("будильник", п["кому"], alarms.письмом(данные),
                    f"будильник: {п['вид']}")


async def _watch_alarms() -> None:
    """Проверять будильники раз в несколько секунд."""
    while True:
        await asyncio.sleep(ALARMS_EVERY)
        try:
            снимок = {"limits": await asyncio.to_thread(limits_view),
                      "sessions": live.index.sessions()}
            сработали = await asyncio.to_thread(
                будильники.проверить, снимок, _письмо_будильника, None,
                _процесс_старт, store.job)
            for с in сработали:
                if с.get("ошибка"):
                    store.event("будильник", "сбой", с)
                else:
                    store.event("будильник", "сработал",
                                {"будильник": с["будильник"], "вид": с["вид"],
                                 "причина": с["причина"]})
        except Exception as exc:      # будильник не должен ронять панель
            store.event("будильник", "круг сорвался", {"error": str(exc)})


# Сколько живёт недоставленное письмо правила. Оно несёт числа на момент
# замера, и спящий адресат, проснувшись через сутки, получил бы стопку
# устаревших тревог (замерено 2026-09-23: четыре письма оркестратору, одно
# из них — ложное, от бага со 100 % недели). Будильников это не касается:
# они и должны ждать подъёма.
RULE_LETTER_TTL = 3 * 3600.0


def _снять_устаревшие_письма_правил() -> int:
    with store._conn() as c:
        return c.execute("DELETE FROM bus WHERE from_addr='правила' AND delivered IS NULL"
                         " AND at < ?", (time.time() - RULE_LETTER_TTL,)).rowcount


async def _watch_rules() -> None:
    """Мерно смотреть, не сработало ли какое правило."""
    while True:
        await asyncio.sleep(RULES_EVERY)
        try:
            await asyncio.to_thread(_снять_устаревшие_письма_правил)
            снимок = await asyncio.to_thread(build_state)
            сработали = await asyncio.to_thread(
                rules.проверить, правила, снимок, _письмо_правила)
            for с in сработали:
                store.event("правила", "сработало",
                            {"правило": с.get("правило"), "вид": с.get("вид")})
        except Exception as exc:      # правило не должно ронять панель
            store.event("правила", "круг сорвался", {"error": str(exc)})


# Про несостоявшийся запуск говорим один раз за подъём панели.
_usage_молчит = {"сказано": False}


async def _спросить_usage() -> bool:
    """
    Дёрнуть `claude -p "/usage"` ради обновления кэша.

    Вывод не читаем вовсе: он нам не нужен, а вычитывать трубы значит держать
    их. Процесс запускается неблокирующе — событийный цикл в это время
    обслуживает терминалы, и четыре секунды простоя ему не по карману.
    """
    try:
        USAGE_CWD.mkdir(parents=True, exist_ok=True)
        p = await asyncio.create_subprocess_exec(
            shutil.which("claude") or "claude",
            "-p", "/usage", "--output-format", "json",
            cwd=str(USAGE_CWD),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL)
    except (OSError, ValueError, NotImplementedError) as exc:
        # Не молча: без этой строки отсутствие `claude` в PATH (или цикл без
        # поддержки процессов) выглядело бы как «полоска почему-то пустая».
        # Один раз за подъём — повторять нечего, причина не меняется.
        if not _usage_молчит["сказано"]:
            _usage_молчит["сказано"] = True
            print(f"⚠ помодельное окно недоступно: {type(exc).__name__}: {exc}",
                  flush=True)
        return False
    try:
        await asyncio.wait_for(p.wait(), USAGE_TIMEOUT)
    except asyncio.TimeoutError:
        try:
            p.kill()
        except (ProcessLookupError, OSError):
            pass
        return False
    return p.returncode == 0


def _подрезать_usage() -> None:
    """Убрать транскрипты своих же вызовов — их не читает никто."""
    try:
        каталог = (engines.projects_dir(engines.DEFAULT)
                   / engines.slug_for(str(USAGE_CWD)))
        порог = time.time() - USAGE_KEEP
        for f in каталог.glob("*.jsonl"):
            try:
                if f.stat().st_mtime < порог:
                    f.unlink()
            except OSError:
                pass          # держит другой процесс — подрежем в следующий раз
    except OSError:
        pass


async def _watch_usage() -> None:
    """
    Мерно доставать лимиты аккаунта с сервера.

    Пишем все три ведра — пятичасовое, недельное и помодельное — на каждый
    НОВЫЙ снимок кэша (другой `fetchedAtMs`). Строке состояния одной
    доверять нельзя: у молчащей сессии она каждые полминуты повторяет то,
    что сессия узнала давно, и после досрочного сброса лимита это старое
    число держалось бы до конца недели (разбор в `app/limits.py`). Снимок
    сервера — показание всегда, и `свежесть` по нему честная: это возраст
    настоящего ответа сервера, а не перерисовки экрана.

    Снимок старше двух троттлов не пишем: значит, команда не отработала, и
    число с диска — прошлое, выдавать его за свежее нельзя.
    """
    прошлое: float | None = None
    # Не в первую секунду: на подъёме панель возобновляет сессии, и лишний
    # процесс ей сейчас ни к чему.
    await asyncio.sleep(15.0)
    while True:
        try:
            разбор = await asyncio.to_thread(usage.прочитать_все)
            if usage.снято_давно(разбор, time.time()):
                # Кэша нет или он старше троттла — только тогда и зовём.
                # Свежий читаем с диска как есть: команда вернула бы то же.
                await _спросить_usage()
                разбор = await asyncio.to_thread(usage.прочитать_все)
                await asyncio.to_thread(_подрезать_usage)
            снято = (разбор or {}).get("снято")
            вёдра = (разбор or {}).get("вёдра") or {}
            if (снято is not None and снято != прошлое
                    and time.time() - снято < 2 * usage.ТРОТТЛ
                    and any(вёдра.values())):
                прошлое = снято
                поля: dict = {}
                # Ведра, про которое сервер молчит, нет вовсе, а не «0 %»:
                # список включённых моделей меняется удалённо.
                for ключ, ведро in вёдра.items():
                    if ведро and ведро.get("pct") is not None:
                        поля[f"limit_{ключ}_pct"] = ведро["pct"]
                        поля[f"limit_{ключ}_reset"] = ведро.get("reset")
                # Время — снимка сервера, а не записи: снимок отстаёт до пяти
                # минут, и со временем записи его отставание выглядело бы
                # досрочным сбросом (`app/limits.py`).
                store.metric(USAGE_SID, at=снято, **поля)
        except Exception as exc:
            # Полоска — удобство, а не работа панели. Её круг не имеет права
            # унести ни сервер, ни обход правил.
            store.event("лимиты", "круг сорвался", {"error": str(exc)})
        await asyncio.sleep(USAGE_EVERY)


_rules_task: asyncio.Task | None = None
_alarms_task: asyncio.Task | None = None
_bus_task: asyncio.Task | None = None
_shells_task: asyncio.Task | None = None
_log_task: asyncio.Task | None = None
_accept_task: asyncio.Task | None = None
_usage_task: asyncio.Task | None = None
_прополка_task: asyncio.Task | None = None
_прополка_узлов_task: asyncio.Task | None = None

# Как часто полоть замеры. Раз в час: сама прополка редкая — до двух суток она
# не трогает ничего и выходит по первому же запросу, — а чаще ходить незачем.
ПОЛОТЬ_КАЖДЫЕ = 3600.0


async def _полоть_замеры(каждые: float = ПОЛОТЬ_КАЖДЫЕ) -> None:
    """
    Мерно прореживать `metrics`: подробность за недавнее окно, дальше реже.

    Растёт эта таблица быстрее всего в базе — замер на каждую перерисовку
    строки состояния каждой сессии, около пяти мегабайт в сутки, — а читают из
    неё всегда либо последние минуты, либо максимум в окне. Правило лестницы и
    сроки описаны в `store.прополоть`.
    """
    # Не в первую минуту: на подъёме панель возобновляет сессии, и тяжёлый
    # запрос по базе ей сейчас ни к чему.
    await asyncio.sleep(120.0)
    while True:
        try:
            снято = await asyncio.to_thread(store.прополоть)
            всего = снято["минуты"] + снято["часы"] + снято["старьё"]
            if всего:
                print(f"🧹 замеров прорежено: {всего} "
                      f"(поминутно {снято['минуты']}, почасово {снято['часы']}, "
                      f"вовсе {снято['старьё']}); осталось {снято['осталось']}",
                      flush=True)
            # События хуков — рядом: их тоже шлёт каждая сессия каждым ходом,
            # а читают из них только последнее (срок — `Store.ХУКИ_ДЕРЖАТЬ`).
            хуков = await asyncio.to_thread(store.прополоть_хуки)
            if хуков:
                print(f"🧹 событий хуков старше недели снято: {хуков}", flush=True)
        except Exception as exc:
            # Прополка — уборка, а не работа панели: её отказ не имеет права
            # унести ни петлю, ни сервер.
            store.event("база", "прополка сорвалась", {"error": str(exc)})
        await asyncio.sleep(каждые)


# Прополка узлов — раз в сутки: замеров приходит по одному в неделю на узел,
# и чаще ходить незачем.
ПОЛОТЬ_УЗЛЫ_КАЖДЫЕ = 86400.0


def _полоть_узлы_раз() -> int:
    """
    Один проход прополки узлов: старые замеры (кроме последнего на узел и
    вид) и события задач старше `nodes.keep_days`. Без раздела `nodes` не
    делает ничего — узлов нет, полоть нечего. Отдельно от цикла, чтобы
    проверка могла позвать проход на временной базе.
    """
    ncfg = _nodes_cfg()
    if not ncfg:
        return 0
    n = store.nodes_prune(int(ncfg.get("keep_days") or 30))
    for jid in store.jobs_prune(int(ncfg.get("keep_days") or 30)):
        shutil.rmtree(NODES_ROOT / "jobs" / jid, ignore_errors=True)
    return n


async def _полоть_узлы(каждые: float = ПОЛОТЬ_УЗЛЫ_КАЖДЫЕ) -> None:
    # Та же выдержка на подъёме, что у прополки замеров: сначала сессии.
    await asyncio.sleep(120.0)
    while True:
        try:
            снято = await asyncio.to_thread(_полоть_узлы_раз)
            if снято:
                print(f"⛁ прополка узлов: снято {снято} записей старше nodes.keep_days", flush=True)
        except Exception as exc:
            store.event("база", "прополка узлов сорвалась", {"error": str(exc)})
        await asyncio.sleep(каждые)


async def _watch_shells() -> None:
    """Мерно записывать, чем заняты оболочки, — чтобы было что вернуть."""
    while True:
        await asyncio.sleep(SHELLS_EVERY)
        try:
            # Снимок берётся в отдельном потоке: psutil ходит к каждому процессу
            # по одному, и на полусотне сессий это заметная пауза, которую цикл
            # обслуживания не должен ждать.
            await asyncio.to_thread(
                revive.снять,
                [s for s in list(supervisor.sessions.values()) if s.engine == SHELL],
                SHELLS)
        except Exception:
            # Снимок — удобство, а не работа панели: его отказ не должен уносить
            # петлю, иначе первая же случайность выключит возобновление насовсем.
            pass


# Сколько раз цикл событий пожаловался на оборванный чужой сокет. Считаем,
# чтобы говорить об этом числом, а не пятидесятистрочной трассировкой.
_обрывов = {"сброс": 0, "приём": 0}

# Ход текущей серии по каждому виду: сколько в ней случаев, когда о ней
# сказали и когда был последний. Серия — это всплеск: обрывы приходят
# гроздьями (ушёл телефон, оборвалась труба к реле), а не поодиночке.
_серии: dict[str, dict] = {}
# Пять минут — это порог, за которым одна строка в журнале уже не мешает: у
# панели в спокойные сутки набегает полторы сотни строк всего, и добавить к ним
# двенадцать в час было бы заметно, а двенадцать в час — это уже не всплеск, а
# ровный капёж, о котором знать как раз надо.
ШУМ_МОЛЧАТЬ = 300.0              # чаще этого об одном виде обрыва не говорим
ШУМ_ТИШИНА = 900.0               # тишина дольше этой кончает серию


def _глушитель(loop: asyncio.AbstractEventLoop, context: dict) -> None:
    """
    Обрыв чужого соединения — не поломка панели, и в журнале ему не место.

    Замерено по журналу за август: из 391 трассировки 365 — ровно эти две.
    `ConnectionResetError` (WinError 10054) прилетает, когда браузер или
    телефон уходит, не закрыв сокет: asyncio закрывает свой конец, получает
    отказ на `shutdown()` и печатает «Exception in callback». `OSError`
    (WinError 64) приходит той же дорогой в приёмную. Обе — обычная жизнь
    сервера, обе неотличимы друг от друга в журнале, и обе топят в себе
    настоящие ошибки: за ними уже терялась поломка терминального сокета,
    которую нашли только поиском по имени файла.

    Глушим не молча: одна строка на серию, а не на случай. Считать до полусотни,
    как было раньше, оказалось неверной меркой: обрывы приходят гроздьями по
    несколько штук, до полусотни всплеск не доживает, и в журнале о нём не
    остаётся ничего. «Совсем тихо» и «панель не принимает соединений» выглядят
    тогда одинаково, а разница между ними — вся разница.

    Поэтому мерка теперь по времени, как у сторожа приёмной: об одном виде
    обрыва говорят не чаще раза в пять минут, что бы за эти минуты ни
    случилось. Всплеск в полсотни обрывов даёт одну строку, а не полсотни.
    Первая строка серии называет причину дословно — по ней видно, что именно
    оборвалось; дальше идёт счёт. Тишина в четверть часа считается концом
    серии: следующий обрыв начнёт новую и снова назовётся по имени.

    Всё остальное уходит обработчику по умолчанию нетронутым — глушитель,
    съедающий незнакомую ошибку, был бы хуже шума.
    """
    exc = context.get("exception")
    код = getattr(exc, "winerror", 0)
    вид = ("сброс" if isinstance(exc, ConnectionResetError) and код == 10054
           else "приём" if isinstance(exc, OSError) and код == 64 else "")
    if not вид:
        loop.default_exception_handler(context)
        return
    _обрывов[вид] += 1
    куда = "на приёме" if вид == "приём" else "на закрытии"
    сейчас = time.monotonic()
    серия = _серии.setdefault(вид, {"счёт": 0, "сказано": 0.0, "последний": 0.0})
    новая = сейчас - серия["последний"] > ШУМ_ТИШИНА
    if новая:
        серия["счёт"] = 0
    серия["счёт"] += 1
    серия["последний"] = сейчас
    # Срок молчания общий на вид, а не на серию: иначе редкий ровный капёж, где
    # каждая капля сама себе серия, дал бы по строке на каплю — ровно то, от
    # чего ушли.
    if сейчас - серия["сказано"] < ШУМ_МОЛЧАТЬ:
        return
    серия["сказано"] = сейчас
    if новая:
        print(f"⚠ соединение оборвано {куда} ({exc}); это обычный уход "
              f"клиента, панель цела — дальше об этой серии скажу числом",
              flush=True)
    else:
        print(f"⚠ оборванных соединений {куда}: {серия['счёт']} за серию, "
              f"{_обрывов[вид]} с подъёма панели", flush=True)


@app.on_event("startup")
async def _restore_on_boot() -> None:
    # Глушитель ставится первым делом: до него в журнал успевали попасть
    # обрывы ещё на возобновлении сессий.
    asyncio.get_running_loop().set_exception_handler(_глушитель)
    # Цикл — для тех, кто заводит сессии из рабочих потоков (будильники).
    global _цикл
    _цикл = asyncio.get_running_loop()

    # Письма и правила на коротких адресах — в переписки, пока ни одна сессия
    # не поднялась: короткие адреса прошлой жизни панели больше ничьи, и без
    # перевода такие письма не нашли бы адресата никогда (аудит 25.09,
    # ошибки 1 и 3). Панель помнит в `sessions`, чьим был каждый адрес.
    try:
        писем, правил_ = bus.в_переписки(), правила.в_переписки()
        if писем or правил_:
            store.event("bus", "адреса переведены в переписки",
                        {"писем": писем, "правил": правил_})
            print(f"  адресов переведено в переписки: писем {писем}, правил {правил_}",
                  flush=True)
    except Exception as exc:          # перевод — удобство, не условие подъёма
        print(f"⚠ перевод адресов в переписки не удался: {exc}", flush=True)

    # Прямо в цикле, а не в отдельном потоке: сессия запоминает цикл, в
    # котором заведена, и в чужом потоке его просто нет. Обслуживать в этот
    # момент всё равно некого — приложение ещё не слушает.
    restored = restore_sessions()
    if restored:
        print(f"  возобновлено сессий: {len(restored)}", flush=True)

    # Делегированные задачи перезапуск не переживают: их процессы жили в памяти
    # панели. Продолжить нечем — транскрипта у задачи нет, — но родитель обязан
    # узнать, что ждать больше нечего. Раньше они просто исчезали.
    delegator.parallel = max(1, int(
        (load_config().get("delegate") or {}).get("parallel", 3)))

    оборваны = delegator.подобрать_оборванные()
    if оборваны:
        print(f"  оборванных задач закрыто: {len(оборваны)}", flush=True)

    # Мерное снятие снимка оболочек. Мерное, а не на прощание: панель убивают в
    # произвольный миг — при перезагрузке машины, при правке кода, — и снимок,
    # сделанный только при остановке, отсутствовал бы ровно тогда, когда нужен.
    global _shells_task
    _shells_task = asyncio.create_task(_watch_shells())

    # Правила пробуждения. Круг дешёвый: снимок и так собирается на каждый
    # запрос интерфейса, а писем не будет вовсе, пока условие ложно.
    global _rules_task
    _rules_task = asyncio.create_task(_watch_rules())
    # Будильники: одноразовые, проверяются раз в пять секунд (`app/alarms.py`).
    global _alarms_task
    _alarms_task = asyncio.create_task(_watch_alarms())
    # Очередь шины: разбор готовым сессиям и снятие просроченного — кругом,
    # а не только при подъёме (см. «жизнь письма в очереди»).
    global _bus_task
    _bus_task = asyncio.create_task(_watch_bus())

    # Обходчик фактов и расхода — отдельный процесс с пониженным приоритетом:
    # разбор сотен мегабайт транскриптов в этом процессе держал бы GIL, нужный
    # терминалам. Он следит за нами сам и уходит, когда панели не стало.
    try:
        флаги = 0
        if os.name == "nt":
            флаги = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        facts.КЭШ.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("facts.py")),
             "--worker", "--parent", str(os.getpid())],
            cwd=str(Path(__file__).parent.parent), creationflags=флаги,
            stdin=subprocess.DEVNULL,
            stdout=open(facts.КЭШ / "обходчик.log", "a", encoding="utf-8"),
            stderr=subprocess.STDOUT)
    except OSError as exc:
        print(f"⚠ обходчик фактов не поднялся: {exc}", flush=True)

    # Помодельное окно расхода. Строка состояния его не шлёт — берём из кэша
    # ответа на `/usage`, который панель обновляет сама раз в пять минут.
    global _usage_task
    _usage_task = asyncio.create_task(_watch_usage())

    # Мерный пинг расширению браузера. Без него его служебный процесс засыпает
    # через полминуты и уносит провод; петля молчит, пока никто не подключён.
    global _ping_task
    _ping_task = asyncio.create_task(browser_bridge.ping_loop())

    # Пригляд за журналом. Своими руками панель его не откроет — вывод ей отдал
    # запускающий, — но обрезать по размеру может: за сутки шумных записей он
    # набирал 24 МБ, и настоящие сообщения в них терялись.
    global _log_task
    _log_task = asyncio.create_task(logrot.сторож(
        str(PANEL_LOG), сказать=lambda s: print(s, flush=True)))

    # Прополка замеров: подробность за двое суток, дальше реже. Без неё
    # `metrics` росла без предела — сорок тысяч строк за месяц.
    global _прополка_task
    _прополка_task = asyncio.create_task(_полоть_замеры())
    # Прополка узлов — старые замеры и события задач старше nodes.keep_days.
    global _прополка_узлов_task
    _прополка_узлов_task = asyncio.create_task(_полоть_узлы())

    # Пригляд за самой приёмной. Один сорвавшийся на приёме сокет закрывал
    # порт насовсем: панель оставалась жива и невидима, сессии шли вслепую.
    # Цепочка приёма починена в `accept.поставить()`, сторож — на случай
    # причин, которых мы не предвидели.
    global _accept_task
    _accept_task = asyncio.create_task(accept.сторож(
        сказать=lambda s: print(s, flush=True)))

    # Труба к телефону. Ключ и адрес реле лежат в config.json; без них агент не
    # поднимается и молчит — телефон дело добровольное, и заводить провод в
    # никуда значит писать в журнал отказы на пустом месте.
    global _uplink_task
    cfg = load_config().get("uplink") or {}
    if cfg.get("url") and cfg.get("key"):
        agent = uplink.Uplink(
            url=cfg["url"], token=cfg.get("token", ""),
            key=base64.b64decode(cfg["key"]), state=build_state,
            panel=f"http://127.0.0.1:{DEFAULT_PORT}", token_panel=TOKEN,
            fingerprint=cfg.get("fingerprint", ""),
            log=lambda mark, text: print(f"{mark} {text}"))
        _uplink_task = asyncio.create_task(agent.run())

    # Слушатель узлов — второй сервер в том же цикле. Без раздела nodes в
    # настройках не поднимается: парк узлов дело добровольное, как телефон.
    global _nodes_listener, _nodes_task
    ncfg = _nodes_cfg()
    if ncfg.get("listen"):
        # Порт узлов обязан отказывать мягко: панель важнее. Кривой адрес в
        # настройках («без двоеточия», не число) — строка в журнале, а не
        # сорванный старт всей панели.
        try:
            host, _, port = str(ncfg["listen"]).rpartition(":")
            port = int(port)
        except (TypeError, ValueError) as exc:
            print(f"⛁ nodes.listen = {ncfg['listen']!r} не разобрать ({exc}); "
                  f"слушатель узлов не поднят", flush=True)
        else:
            _nodes_listener = nodelisten.Listener(nodes_reg, host=host or "0.0.0.0", port=port,
                                                  log=lambda s: print(f"⛁ {s}", flush=True))
            _nodes_task = asyncio.create_task(_nodes_listener.serve())
            print(f"⛁ слушатель узлов на {host or '0.0.0.0'}:{port}", flush=True)

    # Планировщик — независимо от слушателя: /api/jobs и фасад fast (задача
    # 14) работают и без раздела nodes.listen (например, пока узлы приходят
    # только через реле), а без планировщика задачи лежали бы queued вечно,
    # ни разу не попытавшись разместиться.
    global _scheduler_task
    _scheduler_task = asyncio.create_task(job_scheduler.run())
    print("⛁ планировщик задач узлов запущен", flush=True)


@app.on_event("shutdown")
async def _stop_watchers() -> None:
    # Порт при остановке закрывают нарочно, и поднимать его обратно значит
    # мешать собственному перезапуску: следующая панель не сможет занять его.
    accept.прекратить()
    if _nodes_listener:
        await _nodes_listener.stop()
    if _scheduler_task:
        _scheduler_task.cancel()


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def main() -> None:
    global TOKEN
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--new-token", action="store_true",
                    help="отозвать прежний токен и выдать новый")
    args = ap.parse_args()
    if args.new_token:
        TOKEN = load_token(fresh=True)

    base = f"http://127.0.0.1:{args.port}"
    ENDPOINT_FILE.write_text(base, encoding="utf-8")
    url = f"{base}/?token={TOKEN}"
    print("\n  control plane запущен")
    print(f"  {url}\n")
    print("  Токен переживает перезапуск, чтобы открытая вкладка не теряла")
    print("  доступ молча. Отозвать: --new-token. Порт слушается только на")
    print("  петле; для доступа с телефона нужен туннель, а не открытый порт.\n")

    # Офис оркестратора должен существовать до первого снимка: иначе он
    # появится на карте пустым и без обязанностей.
    orchestrator.ensure(load_config()["orchestrator"], Path(__file__).parent.parent)

    # Обход сессий идёт в фоне: первый разбор большого транскрипта занимает
    # секунды, и делать его внутри запроса значит подвесить интерфейс.
    live.index.start()

    # Балансировщик опрашивается тоже в фоне и по той же причине: у него свой
    # ритм, а ждать его ответа внутри снимка состояния значит останавливать
    # цикл событий вместе со всеми терминалами. Оттуда же он и поднимается,
    # если лежит: без него сессии openclaude не работают вовсе.
    rcfg = load_config().get("ultraapi") or {}
    router_watch.url = rcfg.get("url") or router.DEFAULT_URL
    router_watch.command = list(rcfg.get("command") or [])
    router_watch.cwd = rcfg.get("cwd") or ""
    router_watch.autostart = bool(rcfg.get("autostart", True))
    router_watch.log = rcfg.get("log") or ""
    router_watch.start()

    # Консультант — оттуда же и по той же причине. Адрес складывается из
    # порта, а не берётся строкой: порт назван в настройках один раз, и
    # второе место, где он написан, однажды с ним разойдётся. Чем поднимать —
    # знает сам наблюдатель: `command` в настройках консультанта означает
    # движок, которым он зовёт Claude, а не его собственный запуск.
    ccfg = load_config().get("consult") or {}
    try:
        порт = int(ccfg.get("port") or consultwatch.DEFAULT_PORT)
    except (TypeError, ValueError):
        # Настройки правит человек, и опечатка в порту консультанта не имеет
        # права не пустить панель: без панели он останется и без сессий.
        порт = consultwatch.DEFAULT_PORT
        print(f"⚠ порт консультанта в настройках не число: {ccfg.get('port')!r}, "
              f"беру {порт}", flush=True)
    consult_watch.url = f"http://127.0.0.1:{порт}"
    consult_watch.autostart = bool(ccfg.get("autostart", True))
    consult_watch.log = ccfg.get("log") or ""
    consult_watch.start()

    # Правка приёмной цепочки asyncio — до `uvicorn.run`: цикл событий заводит
    # он сам, и заменить в нём что-либо потом уже не через что.
    accept.поставить(сказать=lambda s: print(s, flush=True))

    # host жёстко на петле: наружу отдаётся живой tty.
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
