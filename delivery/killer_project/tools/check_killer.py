# -*- coding: utf-8 -*-
"""
KILLER, этап B (docs/killer.md): петля решений в сухом прогоне, лестница,
план окна, доступ режимов, журнал — на синтетических рядах, как check_limits
и check_alarms.

* формулы §5: k по ряду Δ7д/Δ5ч (новое окно с нуля, дыры, досрочный сброс,
  мало ряда → умолчание), W, B, цель KILLER и QUEEN/ВСЯ, v_нужн с T−50,
  резерв недели не пересекается (сетка значений);
* режимы и триггеры: QUEEN за 2 ч (и «без ограничения»), недельный за 24 ч
  (R = 0, формула ВСЯ), KILLER до сброса своего окна (armed_at), окно не
  открыто, нет данных;
* доступ: группы раскрываются в момент решения, исключения сильнее, пусто —
  никуда; порядок раздачи по лестнице (§4.1);
* петля: поднять / потолок / не чаще 3 мин / не поднимать / держать / цель
  достигнута / T−50 / T−15, журнал без повторов, резерв по просроченному
  плану и возврат управления, пункты плана вне доступа и лестницы —
  пропуск с журналом, стоп-кран при мёртвом мозге и 100 %;
* инварианты §9.1: 1 (письма протокола — только выжимщикам), 2 (потолок и
  доступ), 3 (стоп-кран), 4 (резерв недели), 5 (пустой доступ), 6
  («добавить» в assigned.md не трогает чужих байтов);
* ручки: GET/PUT /api/ladder, POST/GET /api/killer/plan, GET
  /api/killer/journal, строка статуса, armed_at, долив схемы на старой базе;
  петля заводится на старте;
* office_mcp подменой транспорта: office_set ladder/plan, office_state
  killer=true и строка killer, office_task where=поставленные action=добавить;
* окно /killer: разделы лестницы, плана и журнала, node --check.

    C:\\ProgramData\\anaconda3\\python.exe tools/check_killer.py

Живой панели не требует: своё приложение FastAPI, база и проекты во
временном каталоге; сессий не поднимает, писем не шлёт.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from fastapi import FastAPI, HTTPException, Query  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import assigned  # noqa: E402
import killer  # noqa: E402
import killer_engine as ke  # noqa: E402
import limits as limits_mod  # noqa: E402
from store import Store  # noqa: E402

ок = сбой = 0


def проверка(имя, условие, подробность=""):
    global ок, сбой
    if условие:
        ок += 1
        print(f"  ok   {имя}")
    else:
        сбой += 1
        print(f"  СБОЙ {имя} {str(подробность)[:500]}")


ЧАС = 3600.0
T0 = 1_790_000_000.0
tmp = Path(tempfile.mkdtemp(prefix="killer-b-"))


# ── 1. k по ряду Δ7д/Δ5ч ─────────────────────────────────────────────────────
print("== 1. доля недели k")


def окна(n: int, старт5: float = 5.0, рост5: float = 60.0, рост7: float = 8.0,
         база7: float = 10.0) -> list[tuple]:
    """n окон подряд: 13 показаний поллера через 5 мин, 5ч от старт5 до старт5+рост5."""
    ряд, t, r7 = [], T0, T0 + 6 * 86400
    for w in range(n):
        r5 = t + 5 * ЧАС
        for i in range(13):
            ряд.append((t, старт5 + рост5 * i / 12, r5, база7 + рост7 * (w + i / 12), r7))
            t += 300
        t += 300
    return ряд


д = ke.доля_недели(окна(3))
# Окно: 5 % → 65 %; у второго и третьего первое показание (5 %) — прирост от
# нуля (новый срок), у самого первого пары нет: 60 + 65 + 65. Неделя +8 за окно.
проверка("k = Σ Δ7д / Σ Δ5ч, новое окно — прирост от нуля",
         д["по_ряду"] and д["d5"] == 190.0 and д["d7"] == 24.0 and abs(д["k"] - round(24 / 190, 4)) < 1e-9, д)
ряд = окна(3)
дыра = [(a + (4 * ЧАС if i >= 20 else 0), *rest) for i, (a, *rest) in enumerate(ряд)]
д2 = ke.доля_недели(дыра)
проверка("пара через дыру > 1 ч не в счёт", д2["d5"] < 190.0 and д2["по_ряду"], д2)
сброс = окна(3)
сброс.insert(10, (сброс[9][0] + 1, 0.0, сброс[9][2], сброс[9][3], сброс[9][4]))
д3 = ke.доля_недели(сброс)
проверка("досрочный сброс (спад при том же сроке) — не расход, отрицательного прироста нет",
         д3["d5"] >= 190.0 and д3["d7"] == 24.0, д3)
д4 = ke.доля_недели(окна(1, рост5=20, старт5=0))
проверка("ряда меньше 30 п.п. окна — умолчание 0,134, «не по ряду»",
         д4["k"] == ke.K_УМОЛЧАНИЕ and not д4["по_ряду"], д4)
д5 = ke.доля_недели(окна(2, рост7=200))
проверка("k зажата сверху 0,5", д5["k"] == 0.5, д5)
проверка("пустой ряд и пропуски None — умолчание",
         ke.доля_недели([(T0, None, None, None, None)])["k"] == ke.K_УМОЛЧАНИЕ)

# ── 2. W ──────────────────────────────────────────────────────────────────────
print("== 2. W — окон до недельного сброса")
проверка("W: 12 ч после конца окна → 1 + 3", ke.окон_до_недели(T0, T0 + 2 * ЧАС, T0 + 14 * ЧАС) == 4)
проверка("W: неделя сбрасывается внутри окна → 1", ke.окон_до_недели(T0, T0 + 2 * ЧАС, T0 + ЧАС) == 1)
проверка("W: окно не открыто → по времени до недели", ke.окон_до_недели(T0, T0 - 60, T0 + 11 * ЧАС) == 3)
проверка("W: срока недели нет → 1", ke.окон_до_недели(T0, T0 + ЧАС, None) == 1)

# ── 3. темп §5 ────────────────────────────────────────────────────────────────
print("== 3. темп и цель")
т = ke.темп("killer", 40, 180, 50, 15, 0.134, 10, 0.1)
проверка("KILLER: B = 100 − R − P7, цель = min(100, p5 + B/k)",
         т["B"] == 35 and т["цель"] == 100.0 and abs(т["v_нужн"] - 60 / 130) < 1e-3, т)
т = ke.темп("all", 40, 180, 50, 15, 0.134, 10, 0.1)
проверка("ВСЯ/QUEEN: цель = p5 + B/(k·W)", abs(т["цель"] - (40 + 35 / 1.34)) < 0.06
         and abs(т["v_нужн"] - (35 / 1.34) / 130) < 1e-3, т)
т = ke.темп("all", 40, 30, 50, 15, 0.134, 10, 0.1)
проверка("t − 50 ≤ 1 → знаменатель 1 (цель не раньше T−50)", abs(т["v_нужн"] - (т["цель"] - 40)) < 0.06, т)
т = ke.темп("all", 40, 180, 90, 15, 0.134, 10, 0.1)
проверка("бюджет недели исчерпан (P7 ≥ 100 − R) → цель = p5, v_нужн = 0",
         т["B"] == 0 and т["цель"] == 40 and т["v_нужн"] == 0, т)
т = ke.темп("all", 40, 180, 90, 0, 0.134, 2, 0.1)
проверка("R = 0 (недельный триггер) → бюджет — остаток недели", т["B"] == 10 and т["цель"] > 40, т)
т = ke.темп("all", 30, 170, 40, 15, 0.134, 10, 0.3)
проверка("прогноз и «успеет к T−50»", т["прогноз"] == min(100, 30 + 0.3 * 170) and т["успеет"], т)
плохо = []
for формула in ("killer", "all"):
    for p5 in range(0, 101, 10):
        for p7 in range(0, 101, 5):
            for R in (0, 15, 30):
                for W in (1, 3, 25):
                    for k in (0.05, 0.134, 0.3):
                        x = ke.темп(формула, p5, 200, p7, R, k, W, 0)
                        if k * (x["цель"] - p5) > max(0.0, 100 - R - p7) + 0.02:
                            плохо.append((формула, p5, p7, R, W, k, x["цель"]))
проверка("инвариант 4: k·(цель − p5) ≤ B — резерв недели не пересекается (сетка 3366)", not плохо, плохо[:3])

# ── 4. когда режим работает ───────────────────────────────────────────────────
print("== 4. режимы и триггеры")
ЛИМ = {"5h": {"pct": 30.0, "reset": T0 + 3 * ЧАС}, "7d": {"pct": 40.0, "reset": T0 + 5 * 86400}}


def вид(mode: str, enabled: bool = True, armed_at=None, updated_at=None, **настр) -> dict:
    н = killer.умолчания(mode)
    н.update(настр)
    return {"enabled": enabled, "settings": н, "armed_at": armed_at,
            "updated_at": updated_at if updated_at is not None else T0 - 60}


к = ke.когда("queen", вид("queen"), ЛИМ, T0)
проверка("QUEEN за 3 ч до сброса — ждёт старта (T−2 ч)", not к["активен"] and к["состояние"] == "ждёт старта"
         and abs(к["старт"] - (T0 + ЧАС)) < 1, к)
к = ke.когда("queen", вид("queen"), ЛИМ, T0 + ЧАС + 60)
проверка("QUEEN за 1 ч 59 мин — работает", к["активен"] and к["формула"] == "queen" and к["R"] == 15, к)
к = ke.когда("queen", вид("queen", start="any"), ЛИМ, T0)
проверка("QUEEN «без ограничения» — всё окно", к["активен"])
неделя = {"5h": ЛИМ["5h"], "7d": {"pct": 70.0, "reset": T0 + 20 * ЧАС}}
к = ke.когда("queen", вид("queen"), неделя, T0)
проверка("недельный триггер за 24 ч: QUEEN работает сразу, формула ВСЯ, R = 0",
         к["активен"] and к["недельный"] and к["R"] == 0 and к["формула"] == "all", к)
к = ke.когда("queen", вид("queen", weekly_trigger=False), неделя, T0)
проверка("недельный триггер выключен — QUEEN ждёт своего старта", not к["активен"] and not к["недельный"])
к = ke.когда("all", вид("all", weekly_hours=10), неделя, T0)
проверка("ВСЯ: недельный за 10 ч при 20 ч до сброса — ещё нет, R = 15", к["активен"] and not к["недельный"]
         and к["R"] == 15, к)
к = ke.когда("killer", вид("killer", armed_at=T0 - ЧАС), ЛИМ, T0)
проверка("KILLER нажат в этом окне — работает", к["активен"] and к["формула"] == "killer")
к = ke.когда("killer", вид("killer", armed_at=T0 - 3 * ЧАС), ЛИМ, T0)
проверка("KILLER нажат в прошлом окне — «окно кончилось», сделал бы: выключить",
         not к["активен"] and к.get("выключить") and "выключить" in к["причина"], к)
к = ke.когда("killer", вид("killer", armed_at=None, updated_at=T0 - ЧАС), ЛИМ, T0)
проверка("KILLER без armed_at (строка старой панели) — по updated_at", к["активен"])
закрыто = {"5h": {"pct": 100.0, "reset": T0 - 600}, "7d": ЛИМ["7d"]}
к = ke.когда("killer", вид("killer", armed_at=T0 - 300), закрыто, T0)
проверка("окно не открыто, KILLER нажат после сброса — ждёт окна", not к["активен"] and к["состояние"] == "ждёт окна", к)
к = ke.когда("all", вид("all"), закрыто, T0)
проверка("окно не открыто — ВСЯ не работает", not к["активен"] and к["состояние"] == "ждёт окна")
проверка("выключен — выкл", ke.когда("all", вид("all", enabled=False), ЛИМ, T0)["состояние"] == "выкл")
проверка("нет 7д — нет данных", ke.когда("all", вид("all"), {"5h": ЛИМ["5h"]}, T0)["состояние"] == "нет данных")

# ── 5. доступ, лестница, план ─────────────────────────────────────────────────
print("== 5. доступ, порядок раздачи, план")
члены = {"Наука": ["C:/p/b", "C:/p/c"]}
доступ = killer.раскрыть_доступ({"projects": ["C:/p/a"], "groups": ["наука"], "exclude": ["C:/p/c"]}, члены)
проверка("доступ: группы без регистра, исключения сильнее", sorted(доступ) == ["C:/p/a", "C:/p/b"], доступ)
члены["Наука"].append("C:/p/d")
проверка("группа раскрывается в момент решения: новый член сам в доступе",
         "C:/p/d" in killer.раскрыть_доступ({"groups": ["Наука"]}, члены))
проверка("пустой доступ — никуда", killer.раскрыть_доступ({}, члены) == [])


def строка(путь, rank, **над):
    return {"project_path": путь, "rank": rank, "weight": 1.0, "mission": f"миссия {путь[-1]}",
            "recipe": "", "inexhaustible": False, "killer_ok": True, "max_sessions": 1, **над}


A, B, C, D, E, F = (f"C:/p/{x}" for x in "abcdef")
лестница = [строка(A, 10), строка(B, 20, inexhaustible=True), строка(C, 30), строка(D, 5, killer_ok=False),
            строка(E, 1), строка(F, 10, weight=3.0)]
очередь = ke.очередь_проектов(лестница, [A, B, C, D, F], {C.lower(): {"свободных_авто": 2}})
проверка("порядок §4.1: [авто] выше всех, потом rank (при равном — больший вес), неисчерпаемый последним; "
         "killer_ok=нет и вне доступа — вне раздачи",
         [с["project_path"] for с in очередь] == [C, F, A, B], [с["project_path"] for с in очередь])
очередь2 = ke.очередь_проектов(лестница, [B], {B.lower(): {"свободных_авто": 1}})
проверка("неисчерпаемый со свободными [авто] — в первой группе", очередь2[0]["группа"] == 0)
проверка("проект в доступе без строки лестницы — вне раздачи",
         ke.очередь_проектов(лестница, ["C:/p/zzz"], {}) == [])
r5 = T0 + 3 * ЧАС
п_след = {"id": 3, "mode": "all", "valid_until": T0 + 2 * ЧАС, "window_reset": r5 + 5 * ЧАС, "body": {}}
п_тек = {"id": 2, "mode": "all", "valid_until": T0 + 1800, "window_reset": r5, "body": {}}
п_q = {"id": 1, "mode": "queen", "valid_until": T0 + ЧАС, "window_reset": None, "body": {}}
проверка("план следующего окна не действует до сброса — берётся план текущего",
         (ke.действующий_план([п_след, п_тек, п_q], "all", r5, T0) or {}).get("id") == 2)
проверка("новейший просрочен — плана нет (старые не воскресают)",
         ke.действующий_план([{**п_тек, "id": 5, "valid_until": T0 - 1}, п_тек], "all", r5, T0) is None)
проверка("план прошлого окна — не действует",
         ke.действующий_план([{**п_тек, "window_reset": r5 - 5 * ЧАС}], "all", r5, T0) is None)
проверка("чужой режим не в счёт; без window_reset — действует",
         (ke.действующий_план([п_q], "queen", r5, T0) or {}).get("id") == 1
         and ke.действующий_план([п_q], "all", r5, T0) is None)
план = {"id": 7, "body": {"items": [{"project": A, "sessions": 5, "task": "x"}, {"project": E, "sessions": 1},
                                    {"project": "C:/p/zzz", "sessions": 1}, {"project": D, "sessions": 1}]}}
годные, пропуски = ke.пункты_плана(план, [A, D, "C:/p/zzz"], лестница)
проверка("пункты плана: вне доступа, вне лестницы, killer_ok=нет — пропуск с причиной; сессий не больше потолка строки",
         [п["project"] for п in годные] == [A] and годные[0]["sessions"] == 1
         and dict(пропуски) == {E: "вне доступа режима", "C:/p/zzz": "вне лестницы",
                                D: "в лестнице killer_ok = нет"}, (годные, пропуски))

# ── 6. петля ──────────────────────────────────────────────────────────────────
print("== 6. петля: решения и журнал")
ЖУРНАЛ: list[dict] = []


def вход(**над) -> dict:
    d = {"сейчас": T0, "движок": "сухо", "лимиты": json.loads(json.dumps(ЛИМ)), "v": 0.05,
         "k": {"k": 0.134, "по_ряду": True},
         "режимы": {"killer": вид("killer", enabled=False), "queen": вид("queen", enabled=False),
                    "all": вид("all")},
         "доступ": {"killer": [A, B, C], "queen": [A, B, C], "all": [A, B, C]},
         "лестница": [строка(A, 10), строка(B, 20, inexhaustible=True), строка(C, 30, max_sessions=2)],
         "поставленные": {C.lower(): {"свободных_авто": 2}}, "планы": [], "выжимщики": [], "s1": None}
    d.update(над)
    return d


def записи(с: int = 0) -> list[dict]:
    return ЖУРНАЛ[с:]


п = ke.Петля(ЖУРНАЛ.append)
и = п.шаг(вход())
W = ke.окон_до_недели(T0, T0 + 3 * ЧАС, T0 + 5 * 86400)
цель = 30 + 45 / (0.134 * W)
проверка("числа: W, цель ВСЯ, v_нужн", и["числа"]["W"] == W and abs(и["числа"]["цель"] - цель) < 0.06
         and abs(и["числа"]["v_нужн"] - (цель - 30) / 130) < 1e-3, и["числа"])
проверка("v < 0,9·v_нужн → сделал бы: поднять — в проект со свободными [авто] (резерв)",
         и["действие"] == "сделал бы: поднять выжимщика в c" and и["куда"]["откуда"] == "резерв"
         and и["актор"] == "панель-резерв" and и["резерв"], и)
действия = [з["action"] for з in ЖУРНАЛ]
проверка("журнал: режим проснулся, «оркестратор молчит — резерв», «разбудить оркестратор», решение",
         "ВСЯ: работает" in действия and "оркестратор молчит — работаю по резерву" in действия
         and "сделал бы: разбудить оркестратор" in действия and и["действие"] in действия, действия)
проверка("у записи решения — причина и цифры на момент решения (SPEC C1)",
         all(з["reason"] for з in ЖУРНАЛ) and ЖУРНАЛ[-1]["numbers"].get("цель") and "v_нужн" in ЖУРНАЛ[-1]["numbers"])
проверка("s1 не откалиброван — «по одному», N нет", "по одному" in и["причина"] and и["числа"]["N"] is None)
проверка("строка статуса: сухо, режим, цель, темп, выжимщики, мозг",
         и["строка"].startswith("сухо · ВСЯ: цель") and "выжимщиков 0/4" in и["строка"]
         and "оркестратор молчит — резерв" in и["строка"], и["строка"])
n = len(ЖУРНАЛ)
п.шаг(вход(сейчас=T0 + 45))
проверка("то же решение через 45 с — в журнал не пишется", len(ЖУРНАЛ) == n, записи(n))
п.шаг(вход(сейчас=T0 + ke.ПОВТОР + 1))
проверка("через 10 мин — пишется снова", len(ЖУРНАЛ) == n + 1, записи(n))
n = len(ЖУРНАЛ)
и = п.шаг(вход(сейчас=T0 + 700, s1=0.02))
проверка("s1 известен — оценка N ≈ ⌈(v_нужн − v_прочих)/s1⌉", и["числа"]["N"] is not None and и["числа"]["N"] >= 1
         and f"нужно ≈{и['числа']['N']}" in и["причина"], и["причина"])

# план появился: пункты вне доступа — пропуск; управление вернулось мозгу
план = {"id": 11, "mode": "all", "valid_until": T0 + 1500, "window_reset": T0 + 3 * ЧАС, "by": "оркестратор",
        "body": {"items": [{"project": "C:/p/x", "sessions": 1, "task": "чужое"},
                           {"project": B, "sessions": 1, "task": "задание B"}]}}
n = len(ЖУРНАЛ)
и = п.шаг(вход(сейчас=T0 + 720, планы=[план]))
действия = [з["action"] for з in записи(n)]
проверка("план действует: место из плана, актор — механика, мозг в строке",
         и["действие"] == "сделал бы: поднять выжимщика в b" and и["куда"]["откуда"] == "план"
         and и["актор"] == "панель-механика" and "оркестратор: план до" in и["строка"], и)
проверка("пункт вне доступа — пропущен с записью; «управление вернулось оркестратору»",
         "проект x вне доступа режима ВСЯ — пропущен" in действия
         and "управление вернулось оркестратору" in действия, действия)
n = len(ЖУРНАЛ)
п.шаг(вход(сейчас=T0 + 760, планы=[план]))
проверка("пропуск пункта пишется один раз на план", not any("пропущен" in з["action"] for з in записи(n)))
n = len(ЖУРНАЛ)
и = п.шаг(вход(сейчас=T0 + 1600, планы=[план]))
проверка("«годен до» прошёл — снова резерв с записью", и["резерв"]
         and "оркестратор молчит — работаю по резерву" in [з["action"] for з in записи(n)])
и = п.шаг(вход(сейчас=T0 + 1650, планы=[{**план, "body": {"items": [{"project": B, "sessions": 1}]},
                                        "valid_until": T0 + 5000}],
              выжимщики=[{"sid": "k1", "project": B}]))
проверка("план исполнен целиком — «некуда»", и["действие"] == "некуда", и)

# потолок, «не чаще 3 мин», «не поднимать», «держать»
четыре = [{"sid": f"k{i}", "project": C} for i in range(4)]
и = ke.Петля(lambda з: None).шаг(вход(выжимщики=четыре))
проверка("инвариант 2: потолок 4 — больше не поднимать", и["действие"] == "потолок", и)
пп = ke.Петля(lambda з: None)
пп.подъём_в = T0 - 60
проверка("прошлый подъём минуту назад — подождать (не чаще раза в 3 мин)",
         пп.шаг(вход())["действие"] == "подождать")
пп.подъём_в = T0 - 200
проверка("через 3 мин — снова можно", пп.шаг(вход())["действие"].startswith("сделал бы: поднять"))
и = ke.Петля(lambda з: None).шаг(вход(v=0.5))
проверка("v > 1,2·v_нужн и успеет к T−50 — не поднимать", и["действие"] == "не поднимать", и)
и = ke.Петля(lambda з: None).шаг(вход(v=0.105))
проверка("v ≈ v_нужн — держать", и["действие"] == "держать", и)
проверка("сухо: подъём не ставит отметку (никого не поднимали)", п.подъём_в == 0.0)

# конец окна и цель
позже = json.loads(json.dumps(ЛИМ))
позже["5h"]["reset"] = T0 + 40 * 60
и = ke.Петля(lambda з: None).шаг(вход(лимиты=позже))
проверка("T−40 (< 50 мин) — поздно поднимать", и["действие"] == "поздно поднимать", и)
позже["5h"]["reset"] = T0 + 10 * 60
и = ke.Петля(lambda з: None).шаг(вход(лимиты=позже))
проверка("T−10 без выжимщиков — конец окна, не поднимать", и["действие"] == "конец окна", и)
и = ke.Петля(lambda з: None).шаг(вход(лимиты=позже, выжимщики=[{"sid": "kkkkkkkk1", "project": C}]))
проверка("T−10 с выжимщиками — сделал бы: протокол конца окна", и["действие"].startswith("сделал бы: протокол")
         and "kkkkkkkk" in и["причина"], и)
полно = json.loads(json.dumps(ЛИМ))
полно["7d"]["pct"] = 85.0
и = ke.Петля(lambda з: None).шаг(вход(лимиты=полно))
проверка("бюджет недели исчерпан — цель достигнута, новых не поднимать", и["действие"] == "цель достигнута", и)

# инвариант 1 — выжимщики только с ролью killer (roles.json офиса)
проекты_роли = {}
for имя, роли in (("pk", {"aaaaaaaa": "killer", "bbbbbbbb": "мейн"}), ("pm", {"cccccccc": "ревью"})):
    каталог = tmp / имя / ".claude" / "office"
    каталог.mkdir(parents=True)
    (каталог / "roles.json").write_text(json.dumps(роли, ensure_ascii=False), encoding="utf-8")
    проекты_роли[имя] = str(tmp / имя)
сессии = [{"sid": "aaaaaaaa-1111", "cwd": проекты_роли["pk"], "status": "busy"},
          {"sid": "bbbbbbbb-2222", "cwd": проекты_роли["pk"], "status": "idle"},
          {"sid": "cccccccc-3333", "cwd": проекты_роли["pm"], "status": "busy"},
          {"sid": "dddddddd-4444", "cwd": str(tmp / "нет-офиса"), "status": "busy"},
          {"sid": "eeeeeeee", "name": "выжим-2", "cwd": проекты_роли["pk"], "status": "idle"}]
(tmp / "pk" / ".claude" / "office" / "roles.json").write_text(
    json.dumps({"aaaaaaaa": "killer", "bbbbbbbb": "мейн", "выжим-2": "KILLER"}), encoding="utf-8")
вж = killer.выжимщики(сессии)
проверка("выжимщики — только сессии с ролью killer (по id, началу id, имени)",
         sorted(s["sid"] for s in вж) == ["aaaaaaaa-1111", "eeeeeeee"], вж)
и = ke.Петля(lambda з: None).шаг(вход(лимиты=полно, выжимщики=вж))
проверка("инвариант 1: протокол конца окна называет только выжимщиков",
         и["действие"] == "сделал бы: протокол конца окна досрочно" and "aaaaaaaa" in и["причина"]
         and "bbbbbbbb" not in и["причина"] and "cccccccc" not in и["причина"], и["причина"])

# доступ пуст, движок выкл, режимы выкл, KILLER прошлого окна, кто ведёт, недельный
и = ke.Петля(lambda з: None).шаг(вход(доступ={"all": []}))
проверка("инвариант 5: пустой доступ — никуда, подъёма нет", и["действие"] == "доступ пуст" and и.get("куда") is None, и)
ж: list = []
и = ke.Петля(ж.append).шаг(вход(движок="выкл"))
проверка("движок выкл (config) — ни решения, ни журнала", и["действие"] == "выкл" and not ж)
и = ke.Петля(lambda з: None).шаг(вход(режимы={m: вид(m, enabled=False) for m in ke.РЕЖИМЫ}))
проверка("все режимы выключены — ничего", и["действие"] == "ничего" and "режимы выключены" in и["строка"])
ж = []
пк = ke.Петля(ж.append)
пк.шаг(вход(режимы={"killer": вид("killer", armed_at=T0 - 4 * ЧАС), "queen": вид("queen", enabled=False),
                    "all": вид("all", enabled=False)}))
пк.шаг(вход(сейчас=T0 + 50, режимы={"killer": вид("killer", armed_at=T0 - 4 * ЧАС),
                                    "queen": вид("queen", enabled=False), "all": вид("all", enabled=False)}))
проверка("KILLER прошлого окна — «сделал бы: выключить KILLER» один раз",
         [з["action"] for з in ж].count("сделал бы: выключить KILLER") == 1, [з["action"] for з in ж])
и = ke.Петля(lambda з: None).шаг(вход(режимы={"killer": вид("killer", armed_at=T0 - 60),
                                              "queen": вид("queen", enabled=False), "all": вид("all")}))
проверка("KILLER и ВСЯ вместе — ведёт тот, чья цель выше (KILLER)", и["режим"] == "killer"
         and и["числа"]["цель"] == 100.0, и["числа"])
и = ke.Петля(lambda з: None).шаг(вход(лимиты=неделя, режимы={"killer": вид("killer", enabled=False),
                                                              "queen": вид("queen"), "all": вид("all", enabled=False)}))
проверка("недельный триггер: QUEEN ведёт с R = 0, в строке «неделя, R=0»", и["режим"] == "queen"
         and и["числа"]["R"] == 0 and "(неделя, R=0)" in и["строка"], и["строка"])
и = ke.Петля(lambda з: None).шаг(вход(режимы={"killer": вид("killer", enabled=False), "queen": вид("queen"),
                                              "all": вид("all", enabled=False)}))
проверка("QUEEN до T−2 ч — ничего, строка «ждёт старта»", и["действие"] == "ничего"
         and "QUEEN ждёт старта" in и["строка"], и["строка"])

# ── 7. assigned.md: добавить, свободные [авто] ─────────────────────────────────
print("== 7. поставленные: добавить и свободные [авто]")
исх = ("# Поставленные задачи\r\n\r\n## Как работать\r\nне трогать прод\r\n\r\n## Задачи\r\n"
       "- [авто] первое (взял s1 25.09 10:00)\r\n- ручное\r\n  продолжение\r\n\r\n## Сделано\r\n- старое\r\n")
нов, итог = assigned.добавить(исх, "второе\nподробности", "оркестратор", сейчас=T0)
вставка = [с for с in нов.splitlines(True) if с not in исх.splitlines(True)]
проверка("инвариант 6: добавить вставляет только свой пункт, чужие байты и CRLF целы",
         "".join(с for с in нов.splitlines(True) if с not in вставка) == исх
         and вставка[0].startswith("- [авто] второе (поставил оркестратор ") and вставка[0].endswith("\r\n")
         and вставка[1] == "  подробности\r\n" and "№3" in итог, (вставка, итог))
пп_ = assigned.пункты(нов)
проверка("пункт встал в «Задачи» последним и он [авто]", пп_[-1]["авто"] and пп_[-1]["текст"].startswith("[авто] второе")
         and пп_[-1]["текст"].endswith("\nподробности"), пп_[-1]["текст"])
нов2, итог2 = assigned.добавить(нов, "второе", "кто-то")
проверка("тот же пункт второй раз не ставится", нов2 == нов and "уже есть" in итог2, итог2)
пусто, _ = assigned.добавить("", "с нуля", "оркестратор", сейчас=T0)
проверка("файла нет — скелет без шаблонного пустого пункта",
         пусто.startswith("# Поставленные задачи\n") and assigned.свободных_авто(пусто) == 1
         and len(assigned.пункты(пусто)) == 1, пусто)
проверка("свободных [авто]: взятые, ручные и пустой пункт шаблона не в счёт",
         assigned.свободных_авто(нов) == 1 and assigned.свободных_авто(assigned.ШАБЛОН) == 0)
for плохое in ("", "   ", "[авто]"):
    try:
        assigned.добавить(исх, плохое, "x")
        проверка(f"пустой пункт «{плохое}» — отказ", False)
    except ValueError:
        проверка(f"пустой пункт «{плохое}» — отказ", True)

# ── 8. ручки ───────────────────────────────────────────────────────────────────
print("== 8. ручки: лестница, план, журнал, статус")
TOKEN = "t0k"
store = Store(tmp / "state.db")
PA, PB, PC = str(tmp / "alpha"), str(tmp / "beta"), str(tmp / "gamma")
APP1, APP2 = str(tmp / "one" / "app"), str(tmp / "two" / "app")
for p in (PA, PB, PC, APP1, APP2):
    Path(p).mkdir(parents=True, exist_ok=True)
ПАРК = [{"path": PA, "name": "alpha", "label": "Альфа"}, {"path": PB, "name": "beta", "label": ""},
        {"path": PC, "name": "gamma", "label": ""},
        {"path": APP1, "name": "app", "label": ""}, {"path": APP2, "name": "app", "label": ""}]
store.set_group("Наука", color="#38bdf8")
store.set_pref(PB, grp="Наука")
(Path(PA) / ".claude" / "office").mkdir(parents=True)
(Path(PA) / ".claude" / "office" / "assigned.md").write_text(
    "# Поставленные задачи\n\n## Задачи\n- [авто] раз\n- [авто] два (взял z 25.09 10:00)\n- три\n",
    encoding="utf-8")


def require_token(token: str = Query(default="")) -> None:
    if token != TOKEN:
        raise HTTPException(status_code=401, detail="bad token")


def page(name: str) -> HTMLResponse:
    return HTMLResponse((ROOT / "app" / "static" / name).read_text(encoding="utf-8"))


СКОРОСТЬ = {"v": 0.01}
app = FastAPI()
р = killer.подключить(app, store=store, require_token=require_token, page=page, парк=lambda: ПАРК,
                      скорость=lambda: СКОРОСТЬ["v"])
c = TestClient(app)


def get(путь, **params):
    return c.get(путь, params={"token": TOKEN, **params})


def put(путь, тело):
    return c.put(путь, params={"token": TOKEN}, json=тело)


def post(путь, тело=None):
    return c.post(путь, params={"token": TOKEN}, json=тело)


проверка("без токена — 401", c.get("/api/ladder").status_code == 401)
проверка("лестница пуста", get("/api/ladder").json()["rows"] == [])
r = put("/api/ladder", {"rows": [{"project": "Альфа"}, {"project": PB, "rank": 5, "mission": "наука"}]})
rows = r.json().get("rows") or []
проверка("PUT: по метке и по пути; новая без rank — в конец; порядок по rank",
         r.status_code == 200 and [x["project_path"] for x in rows] == [PB, PA] and rows[1]["rank"] == 10
         and rows[0]["mission"] == "наука" and r.json()["changed"] == 2, r.text)
проверка("GET: поставленные проекта — числа и свободные [авто]",
         rows[1]["поставленные"] and rows[1]["поставленные"]["свободных_авто"] == 1
         and rows[1]["поставленные"]["авто"] == 2 and rows[0]["поставленные"] is None, rows[1].get("поставленные"))
r = put("/api/ladder", {"rows": [{"project": "alpha", "weight": 2.5}]})
а = next(x for x in r.json()["rows"] if x["project_path"] == PA)
проверка("частичная правка: только вес, остальное как было", а["weight"] == 2.5 and а["rank"] == 10
         and а["killer_ok"] is True and а["max_sessions"] == 1, а)
r = put("/api/ladder", {"rows": [{"project": "alpha", "weight": 2.5}]})
проверка("правка без изменений — changed 0", r.json()["changed"] == 0)
журнал = store.killer_log(actor="человек")
проверка("журнал: лестницу писал человек (по умолчанию), с изменениями",
         len(журнал) == 2 and журнал[0]["action"] == "лестница" and журнал[0]["numbers"]["изменения"], журнал)
r = put("/api/ladder", {"rows": [{"project": "beta", "inexhaustible": True, "max_sessions": 3}], "by": "оркестратор"})
б = next(x for x in r.json()["rows"] if x["project_path"] == PB)
проверка("by оркестратор — updated_by и актор журнала", б["updated_by"] == "оркестратор" and б["inexhaustible"]
         and store.killer_log(actor="оркестратор")[0]["action"] == "лестница")
for имя, тело in [("незнакомое поле", {"rows": [{"project": "alpha", "ранг": 1}]}),
                  ("rank строкой", {"rows": [{"project": "alpha", "rank": "4"}]}),
                  ("bool числом", {"rows": [{"project": "alpha", "killer_ok": 1}]}),
                  ("потолок 0", {"rows": [{"project": "alpha", "max_sessions": 0}]}),
                  ("миссия длиннее 2000", {"rows": [{"project": "alpha", "mission": "x" * 2001}]}),
                  ("незнакомый проект", {"rows": [{"project": "нет-такого"}]}),
                  ("неоднозначное имя", {"rows": [{"project": "app"}]}),
                  ("пустые rows", {"rows": []}),
                  ("лишнее поле тела", {"rows": [{"project": "alpha"}], "ещё": 1})]:
    r = put("/api/ladder", тело)
    проверка(f"отказ 400: {имя}", r.status_code == 400 and r.json().get("detail"), r.text)
r = put("/api/ladder", {"rows": [{"project": "gamma"}, {"project": "gamma", "delete": True}]})
проверка("delete — строка убрана", all(x["project_path"] != PC for x in r.json()["rows"]), r.text)

# план окна
r = post("/api/killer/modes/all", {"access": {"projects": ["alpha"], "groups": []}})
проверка("доступ ВСЯ — alpha", r.status_code == 200)
r = post("/api/killer/plan", {"mode": "all", "valid_min": 60, "target_pct": 80,
                              "items": [{"project": "alpha", "sessions": 2, "task": "сделать A"},
                                        {"project": "beta", "sessions": 1, "task": "B", "model": "opus"},
                                        {"project": "gamma"}]})
д = r.json()
проверка("POST план: записан, «годен до» через час, by — оркестратор по умолчанию",
         r.status_code == 200 and д["id"] and abs(д["plan"]["valid_until"] - time.time() - 3600) < 5
         and д["plan"]["by"] == "оркестратор", r.text)
проверка("предупреждения: вне доступа, вне лестницы, режим выключен",
         any("beta" in x and "вне доступа" in x for x in д["предупреждения"])
         and any("gamma" in x and "вне доступа" in x for x in д["предупреждения"])
         and any("выключен" in x for x in д["предупреждения"]), д["предупреждения"])
pid = д["id"]
for имя, тело in [("mode router", {"mode": "router", "valid_min": 10, "items": []}),
                  ("без «годен до»", {"mode": "all", "items": []}),
                  ("valid_until прошёл", {"mode": "all", "valid_until": time.time() - 5, "items": []}),
                  ("valid_until дальше суток", {"mode": "all", "valid_until": time.time() + 2 * 86400, "items": []}),
                  ("valid_min строкой", {"mode": "all", "valid_min": "60", "items": []}),
                  ("items не список", {"mode": "all", "valid_min": 10, "items": {}}),
                  ("незнакомое поле пункта", {"mode": "all", "valid_min": 10, "items": [{"project": "alpha", "x": 1}]}),
                  ("модель gpt", {"mode": "all", "valid_min": 10, "items": [{"project": "alpha", "model": "gpt"}]}),
                  ("сессий 0", {"mode": "all", "valid_min": 10, "items": [{"project": "alpha", "sessions": 0}]}),
                  ("незнакомый проект", {"mode": "all", "valid_min": 10, "items": [{"project": "нет"}]}),
                  ("незнакомое поле плана", {"mode": "all", "valid_min": 10, "items": [], "срок": 1})]:
    r = post("/api/killer/plan", тело)
    проверка(f"план — отказ 400: {имя}", r.status_code == 400, r.text)
д = get("/api/killer/plan").json()
проверка("GET план: действующий ВСЯ, доступ раскрыт (только чтение)",
         (д["действующие"]["all"] or {}).get("id") == pid and д["действующие"]["killer"] is None
         and д["доступ"]["all"] == [PA] and д["доступ"]["killer"] == [] and д["история"][0]["id"] == pid, д)
ж = get("/api/killer/journal", actor="оркестратор").json()["rows"]
проверка("журнал: план окна записан от оркестратора с цифрами",
         any(з["action"] == f"план окна №{pid}" and з["numbers"]["план"] == pid for з in ж), ж[:2])
проверка("журнал: фильтр режима", all(з["mode"] == "all" for з in get("/api/killer/journal", mode="all").json()["rows"]))
проверка("журнал: предел строк", len(get("/api/killer/journal", limit=1).json()["rows"]) == 1)

# armed_at
r = post("/api/killer/modes/killer", {"enabled": True})
a1 = store.killer_modes()["killer"]["armed_at"]
проверка("включение ставит armed_at", a1 and abs(a1 - time.time()) < 5 and r.json()["mode"]["armed_at"] == a1)
time.sleep(0.02)
post("/api/killer/modes/killer", {"settings": {"max_sessions": 2}})
проверка("правка настроек armed_at не двигает (KILLER не переносится в новое окно)",
         store.killer_modes()["killer"]["armed_at"] == a1)
post("/api/killer/modes/killer", {"enabled": False})
time.sleep(0.02)
post("/api/killer/modes/killer", {"enabled": True})
проверка("выкл → вкл — новая отметка", store.killer_modes()["killer"]["armed_at"] > a1)
проверка("журнал: включение — человек", any(з["action"] == "KILLER: включён" for з in store.killer_log(actor="человек")))

# шаг петли на временной базе и строка статуса
сейчас = time.time()
# Ряд поллера неделю назад: 3 окна (190 п.п. в счёт), неделя +8 за окно — k = 24/190.
# Пишется раньше текущего показания: сводка лимитов идёт по порядку строк.
for at, p5, r5_, p7, r7 in окна(3):
    store.metric(limits_mod.ПОЛЛЕР, at=сейчас - 7 * 86400 + (at - T0) + 3600, limit_5h_pct=p5,
                 limit_5h_reset=сейчас - 7 * 86400 + (r5_ - T0) + 3600, limit_7d_pct=p7,
                 limit_7d_reset=сейчас - 86400)
store.metric("s1", limit_5h_pct=30.0, limit_5h_reset=сейчас + 3 * ЧАС,
             limit_7d_pct=40.0, limit_7d_reset=сейчас + 5 * 86400)
вх = р.вход_движка(time.time())
проверка("вход петли: k по ряду поллера из базы, доступ раскрыт, лестница и поставленные",
         вх["k"]["по_ряду"] and abs(вх["k"]["k"] - round(24 / 190, 4)) < 1e-9 and вх["доступ"]["all"] == [PA]
         and len(вх["лестница"]) == 2 and вх["поставленные"][PA.lower()]["свободных_авто"] == 1
         and вх["v"] == 0.01 and вх["движок"] == "сухо", {к: вх[к] for к in ("k", "доступ", "поставленные", "v")})
итог = р.движок.шаг(вх)
s = get("/api/killer/status").json()
проверка("статус: строка петли, решение, engine false, engine_mode сухо",
         s["engine"] is False and s["engine_mode"] == "сухо" and s["строка"] == итог["строка"]
         and s["решение"]["действие"] == итог["действие"] and s["modes"]["killer"]["state"] == "взведён"
         and s["modes"]["killer"]["решение"]["состояние"] == "работает", s)
проверка("ведёт KILLER (выше цель), доступ killer пуст — «доступ пуст»",
         итог["режим"] == "killer" and итог["действие"] == "доступ пуст", итог.get("действие"))
post("/api/killer/modes/killer", {"enabled": False})
итог = р.движок.шаг(р.вход_движка(time.time()))
проверка("ВСЯ выключена в базе, KILLER снят — «ничего»", итог["действие"] == "ничего")
post("/api/killer/modes/all", {"enabled": True})
итог = р.движок.шаг(р.вход_движка(time.time()))
проверка("ВСЯ: план №" + str(pid) + " действует — место из плана (alpha), beta и gamma пропущены с журналом",
         итог["действие"] == "сделал бы: поднять выжимщика в alpha" and итог["куда"]["откуда"] == "план"
         and sum("пропущен" in з["action"] for з in store.killer_log(mode="all")) == 2,
         (итог["действие"], [з["action"] for з in store.killer_log(mode="all")][:6]))

# стоп-кран при мёртвом мозге и 100 %
store.metric("s2", limit_5h_pct=100.0, limit_5h_reset=сейчас + 3 * ЧАС + 60,
             limit_7d_pct=41.0, limit_7d_reset=сейчас + 5 * 86400)
with sqlite3.connect(tmp / "state.db") as con:
    con.execute("DELETE FROM killer_plan")
post("/api/killer/modes/queen", {"enabled": True, "settings": {"start": "any"}})
r = post("/api/killer/stop")
проверка("инвариант 3: стоп-кран при мёртвом мозге и 100 % — все режимы сняты",
         r.status_code == 200 and sorted(r.json()["stopped"]) == ["all", "queen"])
итог = р.движок.шаг(р.вход_движка(time.time()))
проверка("после стоп-крана петля: «ничего», журнал — стоп-кран от человека",
         итог["действие"] == "ничего" and store.killer_log(actor="человек")[0]["action"] == "стоп-кран", итог["действие"])

# долив схемы на старой базе
print("== 8б. долив схемы на базе старой панели")
старая = tmp / "old.db"
with sqlite3.connect(старая) as con:
    con.execute("CREATE TABLE killer_modes (mode TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0,"
                " settings TEXT NOT NULL DEFAULT '{}', access TEXT NOT NULL DEFAULT '{}', updated_at REAL NOT NULL)")
    con.execute("INSERT INTO killer_modes VALUES ('killer', 1, '{}', '{}', 123)")
ст = Store(старая)
with sqlite3.connect(старая) as con:
    столбцы = {r[1] for r in con.execute("PRAGMA table_info(killer_modes)")}
    таблицы = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    # старая панель пишет со списком столбцов и про armed_at не знает
    con.execute("INSERT OR REPLACE INTO killer_modes (mode, enabled, settings, access, updated_at)"
                " VALUES ('queen', 1, '{}', '{}', 5)")
проверка("armed_at долит, таблицы ladder / killer_plan / killer_log заведены",
         "armed_at" in столбцы and {"ladder", "killer_plan", "killer_log"} <= таблицы, (столбцы, таблицы))
проверка("строка старой панели читается: armed_at пуст, updated_at на месте",
         ст.killer_modes()["queen"]["armed_at"] is None and ст.killer_modes()["killer"]["updated_at"] == 123)
Store(старая)
проверка("повторный подъём — без ошибок (долив идемпотентен)", True)

# ── 9. петля заводится на старте ──────────────────────────────────────────────
print("== 9. петля на старте панели")
шаг_был = killer.ДВИЖОК_ШАГ
killer.ДВИЖОК_ШАГ = 0.05
app2 = FastAPI()
р2 = killer.подключить(app2, store=store, require_token=require_token, парк=lambda: ПАРК,
                       лимиты=lambda: {}, сессии=lambda: [], конфиг=lambda: {"killer": {"activator": "выкл"}},
                       скорость=lambda: 0.0)
with TestClient(app2) as c2:
    край = time.time() + 5
    while time.time() < край and not р2.движок.итог:
        time.sleep(0.05)
    проверка("петля движка идёт сама после старта (итог шага есть)", bool(р2.движок.итог), р2.движок.итог)
    s2 = c2.get("/api/killer/status", params={"token": TOKEN}).json()
    проверка("статус второго приложения — строка петли", bool(s2["строка"]) and s2["строка"] != "петля движка не заведена")
killer.ДВИЖОК_ШАГ = шаг_был
проверка("без лимитов и сессий петля не заводится (как у активатора)",
         get("/api/killer/status").json()["строка"] and not hasattr(р, "петля_движка"))
конф = {"killer": {"engine": "выкл"}}
проверка("config killer.engine: выкл / сухо / вкл → сухо (этапа C нет) / опечатка → сухо",
         ke.движок_режим(конф) == "выкл" and ke.движок_режим({}) == "сухо"
         and ke.движок_режим({"killer": {"engine": "вкл"}}) == "сухо"
         and ke.движок_режим({"killer": {"engine": "вкл!"}}) == "сухо")

# ── 10. office_mcp подменой транспорта ─────────────────────────────────────────
print("== 10. office_mcp: ladder, plan, killer, добавить")
MOD = ROOT / "mcp" / "office_mcp.py"
loader = importlib.machinery.SourceFileLoader("office_mcp_killer_test", str(MOD))
spec = importlib.util.spec_from_file_location("office_mcp_killer_test", str(MOD), loader=loader)
om = importlib.util.module_from_spec(spec)
spec.loader.exec_module(om)
ЗАПРОСЫ: list[dict] = []
ОТВЕТЫ: dict = {}


def call_app(path, payload=None, method="GET"):
    ЗАПРОСЫ.append({"path": path, "payload": payload, "method": method})
    route = path.split("?")[0]
    if route in ОТВЕТЫ:
        return ОТВЕТЫ[route](path, payload, method) if callable(ОТВЕТЫ[route]) else ОТВЕТЫ[route]
    raise om.ОтказПанели(404, "Not Found", '{"detail":"Not Found"}', {"detail": "Not Found"})


om.call_app = call_app
орк = tmp / "orchestrator"
орк.mkdir()
om.CONFIG_FILE = tmp / "config.json"
om.CONFIG_FILE.write_text(json.dumps({"orchestrator": str(орк)}), encoding="utf-8")
os.environ["CLAUDE_PROJECT_DIR"] = str(орк)
out = om.t_set({"ladder": {"project": "fast", "rank": 1}})
проверка("старая панель: office_set ladder — «после её перезапуска», ничего не пишет",
         "после её перезапуска" in out and ЗАПРОСЫ[-1]["method"] == "PUT", out)
ОТВЕТЫ["/api/ladder"] = lambda p, t, m: {"ok": True, "changed": 1, "rows": [{}, {}]}
ОТВЕТЫ["/api/killer/plan"] = lambda p, t, m: (
    {"ok": True, "id": 9, "plan": {"mode": t["mode"], "body": {"items": t["items"]}, "valid_until": T0},
     "предупреждения": ["x: вне доступа ВСЯ — будет пропущен"]} if m == "POST" else
    {"действующие": {"all": {"id": 9, "valid_until": T0, "by": "оркестратор",
                              "body": {"items": [{"project": "C:/p/fast", "sessions": 2, "task": "t"}]}},
                     "killer": None, "queen": None},
     "доступ": {"all": ["C:/p/fast"], "killer": [], "queen": []}})
ЗАПРОСЫ.clear()
out = om.t_set({"ladder": [{"project": "fast", "rank": 1}]})
проверка("office_set ladder → PUT /api/ladder {rows, by: оркестратор}",
         ЗАПРОСЫ[-1]["path"] == "/api/ladder" and ЗАПРОСЫ[-1]["payload"]["by"] == "оркестратор"
         and ЗАПРОСЫ[-1]["payload"]["rows"] == [{"project": "fast", "rank": 1}] and "изменено строк 1" in out, out)
out = om.t_set({"plan": {"mode": "all", "valid_min": 60, "items": [{"project": "fast", "sessions": 2}]}})
проверка("office_set plan → POST /api/killer/plan, номер и предупреждения в ответе",
         ЗАПРОСЫ[-1]["method"] == "POST" and ЗАПРОСЫ[-1]["payload"]["by"] == "оркестратор"
         and "№9" in out and "вне доступа" in out, out)
os.environ["CLAUDE_PROJECT_DIR"] = PA
os.environ["RAZRAB_SESSION"] = "1a2b3c4d-ffff"
om.t_set({"ladder": {"project": "fast"}})
проверка("не оркестратор — by «сессия 1a2b3c4d»", ЗАПРОСЫ[-1]["payload"]["by"] == "сессия 1a2b3c4d")
проверка("office_set без частей — подсказка про ladder и plan", "ladder или plan" in om.t_set({}))
ОТВЕТЫ["/api/killer/status"] = {"строка": "сухо · ВСЯ: цель 60 %", "modes": {
    "all": {"name": "ВСЯ ПОДПИСКА", "state": "взведён", "решение": {"состояние": "работает", "причина": "все окна"}}}}
ОТВЕТЫ["/api/killer/journal"] = {"rows": [{"at": T0, "actor": "панель-резерв", "mode": "all",
                                           "action": "оркестратор молчит — работаю по резерву", "reason": "нет плана"}]}
ОТВЕТЫ["/api/ladder"] = {"rows": [{"project_path": "C:/p/fast", "rank": 1, "weight": 1, "mission": "м",
                                   "inexhaustible": True, "killer_ok": True, "max_sessions": 2,
                                   "поставленные": {"свободных_авто": 3}}]}
вид_ = json.loads(om.t_state({"killer": True}))
проверка("office_state killer=true: строка, режимы с решением, лестница, план, доступ, журнал",
         вид_["строка"].startswith("сухо") and "работает" in вид_["режимы"]["all"]
         and вид_["лестница"][0]["свободных [авто]"] == 3 and вид_["планы"]["all"]["№"] == 9
         and вид_["планы"]["killer"].startswith("нет") and вид_["доступ (правит только человек)"]["killer"] == "пуст — никуда"
         and "резерв" in вид_["журнал"][0], вид_)
ОТВЕТЫ["/api/state"] = {"projects": [], "limits": {}}
состояние_ = json.loads(om.t_state({}))
проверка("office_state без аргументов — одна строка killer", состояние_.get("killer") == "сухо · ВСЯ: цель 60 %",
         состояние_)
del ОТВЕТЫ["/api/killer/status"]
проверка("старая панель: строки killer нет, office_state не падает", "killer" not in json.loads(om.t_state({})))
проверка("старая панель: killer=true — «после её перезапуска»", "после её перезапуска" in om.t_state({"killer": True}))
os.environ["CLAUDE_PROJECT_DIR"] = str(орк)
out = om.t_task({"where": "поставленные", "action": "добавить", "project": PC, "title": "разобрать логи"})
текст_ = (Path(PC) / ".claude" / "office" / "assigned.md").read_text(encoding="utf-8")
проверка("office_task поставленные добавить — пункт [авто] с пометкой оркестратора, файл заведён",
         "поставлен №1" in out and "- [авто] разобрать логи (поставил оркестратор " in текст_, (out, текст_))
out = om.t_task({"where": "поставленные", "action": "добавить", "project": PC, "title": "разобрать логи"})
проверка("повтор того же пункта — «уже есть»", "уже есть" in out, out)
os.environ.pop("RAZRAB_SESSION", None)
os.environ.pop("CLAUDE_PROJECT_DIR", None)

# ── 11. окно /killer ───────────────────────────────────────────────────────────
print("== 11. окно /killer")
html = (ROOT / "app" / "static" / "killer.html").read_text(encoding="utf-8")
js = (ROOT / "app" / "static" / "killer.js").read_text(encoding="utf-8")
проверка("разделы: строка движка, лестница, план окна, журнал с фильтрами",
         all(x in html for x in ('id="eng"', 'id="ladder-body"', 'id="plans-body"', 'id="journal-body"',
                                 'id="j-mode"', 'id="j-actor"')))
проверка("окно зовёт ручки этапа B", all(x in js for x in ("/api/ladder", "/api/killer/plan", "/api/killer/journal")))
узел = shutil.which("node")
if узел:
    for имя in ("killer.js", "killer-bar.js"):
        r = subprocess.run([узел, "--check", str(ROOT / "app" / "static" / имя)], capture_output=True, text=True)
        проверка(f"node --check {имя}", r.returncode == 0, r.stderr)
else:
    print("  (node нет — синтаксис JS не проверен)")

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nитог: ok {ок}, сбоев {сбой}")
sys.exit(1 if сбой else 0)
