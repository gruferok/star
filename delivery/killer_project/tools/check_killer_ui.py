# -*- coding: utf-8 -*-
"""
KILLER, этап «кнопки и настройки» (docs/killer.md): ручки, проверка значений,
журнал, стоп-кран, строка статуса, отдача окна /killer.

* GET /api/killer/modes — четыре режима с умолчаниями §4.3 спецификации
  (резерв 15, потолок 4, Opus, Fable выкл, у queen «за 2 ч», недельный
  триггер 24 ч; у роутера 3 ч / 30 % / резерв 20 %), схема полей, группы;
* POST /api/killer/modes/{mode} — вкл/выкл, частичная правка настроек,
  доступ по имени/пути/метке с приведением к пути, группы без регистра;
  ошибки: чужой ключ, вне диапазона, не тот тип, незнакомый/неоднозначный
  проект, незнакомая группа, незнакомый режим, пустой запрос; пропавший из
  парка, но уже записанный проект остаётся с предупреждением;
* каждое изменение — событие `killer` в журнале панели с причиной «человек»,
  запрос без изменений события не пишет;
* POST /api/killer/stop — все режимы выключены, настройки и доступ целы;
* GET /api/killer/status — состояние, «движок — сухой прогон», лимиты 5ч/7д;
* раскрытие доступа: группы в момент решения, исключения сильнее, пусто —
  никуда; таблица заводится заново на базе без неё (откат и обратно);
* подключение в server.py — одна вставка до монтирования статики; кнопки на
  полосе index.html и окно killer.html на месте; node --check для JS.

    python tools/check_killer_ui.py

Живой панели не требует: своё приложение FastAPI, база во временном каталоге.
"""
from __future__ import annotations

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

import killer  # noqa: E402
from store import Store  # noqa: E402

ок = сбой = 0


def проверка(имя, условие, подробность=""):
    global ок, сбой
    if условие:
        ок += 1
        print(f"  ok   {имя} {подробность}")
    else:
        сбой += 1
        print(f"  СБОЙ {имя} {подробность}")


TOKEN = "t0k"
tmp = Path(tempfile.mkdtemp(prefix="killer-"))
store = Store(tmp / "state.db")

A = str(tmp / "alpha")
B = str(tmp / "beta")
APP1 = str(tmp / "one" / "app")
APP2 = str(tmp / "two" / "app")
ПАРК = [
    {"path": A, "name": "alpha", "label": "Альфа"},
    {"path": B, "name": "beta", "label": ""},
    {"path": APP1, "name": "app", "label": ""},
    {"path": APP2, "name": "app", "label": ""},
]
store.set_group("Наука", color="#38bdf8")
store.set_pref(B, grp="Наука")
store.set_pref(APP1, grp="Наука")


def require_token(token: str = Query(default="")) -> None:
    if token != TOKEN:
        raise HTTPException(status_code=401, detail="bad token")


def page(name: str) -> HTMLResponse:
    return HTMLResponse((ROOT / "app" / "static" / name).read_text(encoding="utf-8"))


app = FastAPI()
killer.подключить(app, store=store, require_token=require_token, page=page,
                  парк=lambda: ПАРК)
c = TestClient(app)


def get(p):
    return c.get(p, params={"token": TOKEN})


def post(p, body=None):
    return c.post(p, params={"token": TOKEN}, json=body)


def события():
    return [e for e in store.recent_events(200) if e["source"] == "killer"]


print("== токен и умолчания")
проверка("без токена 401", c.get("/api/killer/modes").status_code == 401)
проверка("стоп без токена 401", c.post("/api/killer/stop").status_code == 401)
r = get("/api/killer/modes")
d = r.json()
проверка("GET modes 200", r.status_code == 200)
проверка("четыре режима по порядку", d["order"] == ["killer", "queen", "all", "router"])
k, qn, al, ro = (d["modes"][m] for m in d["order"])
проверка("все выключены", not any(d["modes"][m]["enabled"] for m in d["order"]))
проверка("состояние «выкл»", all(d["modes"][m]["state"] == "выкл" for m in d["order"]))
проверка("умолчания killer", k["settings"] == {"reserve_week_pct": 15, "max_sessions": 4,
                                              "model": "opus", "fable": False}, k["settings"])
проверка("умолчания queen", qn["settings"]["start"] == "before_reset"
         and qn["settings"]["start_hours"] == 2 and qn["settings"]["weekly_trigger"] is True
         and qn["settings"]["weekly_hours"] == 24, qn["settings"])
проверка("умолчания all", al["settings"]["weekly_hours"] == 24
         and al["settings"]["reserve_week_pct"] == 15)
проверка("умолчания router", ro["settings"] == {
    "model": "gemini-3.1-flash-lite", "before_reset_hours": 3, "unspent_pct": 30,
    "reserve_day_pct": 20}, ro["settings"])
проверка("доступ пуст = никуда", k["access"] == {"projects": [], "groups": [], "exclude": []}
         and k["access_empty"])
проверка("схема отдана", set(d["schema"]) == set(d["order"])
         and d["schema"]["queen"]["start"]["kind"] == "enum")
проверка("группы с членами", d["groups"] and d["groups"][0]["name"] == "Наука"
         and len(d["groups"][0]["members"]) == 2, d["groups"])
проверка("движок — сухой прогон, не «подключён»", d["engine"] is False and "сухой прогон" in d["движок"])
проверка("GET не пишет журнал", not события())

print("== вкл/выкл и журнал")
r = post("/api/killer/modes/killer", {"enabled": True})
проверка("включить 200", r.status_code == 200, r.text[:200])
проверка("взведён", r.json()["mode"]["state"] == "взведён")
проверка("предупреждение о пустом доступе",
         any("доступ пуст" in x for x in r.json()["предупреждения"]))
е = события()
проверка("событие «включён» от человека", е and е[0]["kind"] == "включён"
         and е[0]["payload"]["причина"] == "человек" and е[0]["payload"]["кто"] == "человек"
         and е[0]["payload"]["изменения"]["enabled"] == [False, True], е[:1])
n = len(события())
r = post("/api/killer/modes/killer", {"enabled": True})
проверка("повтор без изменений", r.status_code == 200 and r.json()["changed"] is False)
проверка("повтор журнал не пишет", len(события()) == n)
r = post("/api/killer/modes/queen", {"settings": {"start": "any", "max_sessions": 2}})
проверка("частичная правка", r.status_code == 200
         and r.json()["mode"]["settings"]["start"] == "any"
         and r.json()["mode"]["settings"]["max_sessions"] == 2
         and r.json()["mode"]["settings"]["reserve_week_pct"] == 15)
проверка("событие «настройки»", события()[0]["kind"] == "настройки"
         and события()[0]["payload"]["изменения"]["settings"]["start"] == ["before_reset", "any"])
r = post("/api/killer/modes/queen", {"settings": {"fable": True}})
проверка("вторая правка не сбросила первую", r.json()["mode"]["settings"]["start"] == "any"
         and r.json()["mode"]["settings"]["fable"] is True)
проверка("queen по-прежнему выкл", r.json()["mode"]["enabled"] is False)

print("== проверка значений")
for тело, что in (
        ({"settings": {"reserve_week_pct": 150}}, "резерв 150"),
        ({"settings": {"reserve_week_pct": -1}}, "резерв -1"),
        ({"settings": {"max_sessions": "4"}}, "потолок строкой"),
        ({"settings": {"max_sessions": 2.5}}, "потолок дробный"),
        ({"settings": {"max_sessions": True}}, "потолок булев"),
        ({"settings": {"model": "gpt-5"}}, "чужая модель"),
        ({"settings": {"fable": "yes"}}, "Fable строкой"),
        ({"settings": {"reserve": 10}}, "чужой ключ"),
        ({"settings": {"start_hours": 2}}, "ключ другого режима"),
        ({"settings": []}, "settings не объект"),
        ({"access": {"projects": ["нет-такого"]}}, "незнакомый проект"),
        ({"access": {"projects": ["app"]}}, "неоднозначное имя"),
        ({"access": {"groups": ["Нет-группы"]}}, "незнакомая группа"),
        ({"access": {"projects": "alpha"}}, "список строкой"),
        ({"access": {"people": []}}, "чужое поле доступа"),
        ({}, "пустой запрос")):
    r = post("/api/killer/modes/killer", тело)
    проверка(f"400: {что}", r.status_code in (400, 422), f"{r.status_code} {r.text[:120]}")
r = post("/api/killer/modes/router", {"settings": {"model": "gemini 3; drop"}})
проверка("400: имя модели роутера с пробелом", r.status_code == 400)
r = post("/api/killer/modes/router", {"settings": {"model": "qwen3:8b", "unspent_pct": 40}})
проверка("модель роутера своя", r.status_code == 200
         and r.json()["mode"]["settings"]["model"] == "qwen3:8b")
r = post("/api/killer/modes/killer", {"enabled": "true"})
проверка("enabled строкой — 422", r.status_code == 422, str(r.status_code))
r = post("/api/killer/modes/nope", {"enabled": True})
проверка("незнакомый режим 404", r.status_code == 404)
проверка("ошибки не писали журнал", all(e["payload"].get("mode") != "killer"
                                        or e["kind"] == "включён" for e in события()))

print("== доступ")
r = post("/api/killer/modes/all", {"access": {
    "projects": ["Альфа", APP2.upper(), "alpha"], "groups": ["наука"], "exclude": [B]}})
проверка("доступ 200", r.status_code == 200, r.text[:200])
а = r.json()["mode"]["access"]
проверка("метка и путь → пути, без дублей", а["projects"] == [A, APP2], а["projects"])
проверка("группа без регистра → как в базе", а["groups"] == ["Наука"])
проверка("исключение путём", а["exclude"] == [B])
проверка("событие о доступе", "access" in события()[0]["payload"]["изменения"])
члены = {"Наука": [B, APP1]}
проверка("раскрытие: группа + проекты − исключения",
         sorted(killer.раскрыть_доступ(а, члены)) == sorted([A, APP2, APP1]))
проверка("раскрытие: пусто — никуда",
         killer.раскрыть_доступ({}, члены) == [])
проверка("раскрытие: группа, пополненная позже",
         APP2 in killer.раскрыть_доступ({"groups": ["Наука"]}, {"Наука": [B, APP2]}))
# Проект пропал из парка: записанное остаётся с предупреждением, новое — нет.
ПАРК[:] = [p for p in ПАРК if p["path"] != A]
r = post("/api/killer/modes/all", {"access": {"projects": [A, APP2]}})
проверка("пропавший записанный — остаётся", r.status_code == 200
         and r.json()["mode"]["access"]["projects"] == [A, APP2]
         and any("нет в парке" in x for x in r.json()["предупреждения"]), r.text[:200])
r = post("/api/killer/modes/killer", {"access": {"projects": [A]}})
проверка("пропавший новый — 400", r.status_code == 400)
r = post("/api/killer/modes/all", {"settings": {"max_sessions": 3}})
проверка("правка настроек не трогает доступ", r.status_code == 200
         and r.json()["mode"]["access"]["exclude"] == [B])

print("== статус и лимиты")
сейчас = time.time()
store.metric("s1", limit_5h_pct=42.0, limit_5h_reset=сейчас + 3600,
             limit_7d_pct=61.0, limit_7d_reset=сейчас + 3 * 86400)
post("/api/killer/modes/router", {"enabled": True})
r = get("/api/killer/status")
s = r.json()
проверка("status 200", r.status_code == 200)
проверка("взведены killer и router", s["armed"] == ["killer", "router"], s["armed"])
проверка("состояние в статусе", s["modes"]["killer"]["state"] == "взведён"
         and s["modes"]["queen"]["state"] == "выкл")
проверка("движок — сухой прогон (этап B), engine false", s["engine"] is False
         and s["движок"] == killer.ДВИЖОК and s["engine_mode"] == "сухо")
проверка("счёт доступа", s["modes"]["all"]["access"] == {"projects": 2, "groups": 1, "exclude": 1},
         s["modes"]["all"]["access"])
проверка("лимит 5ч", s["limits"].get("5h", {}).get("pct") == 42.0
         and 3480 <= s["limits"]["5h"]["left_sec"] <= 3720, s["limits"])  # срок округляется до минуты
проверка("лимит 7д", s["limits"].get("7d", {}).get("pct") == 61.0)

print("== стоп-кран")
r = post("/api/killer/stop")
проверка("stop 200", r.status_code == 200)
проверка("сняты взведённые", sorted(r.json()["stopped"]) == ["killer", "router"])
проверка("всё выключено", not any(m["enabled"] for m in r.json()["modes"].values()))
проверка("настройки целы", r.json()["modes"]["queen"]["settings"]["start"] == "any"
         and r.json()["modes"]["router"]["settings"]["model"] == "qwen3:8b")
проверка("доступ цел", r.json()["modes"]["all"]["access"]["projects"] == [A, APP2])
е = события()[0]
проверка("событие стоп-крана", е["kind"] == "стоп-кран" and е["payload"]["причина"] == "человек"
         and sorted(е["payload"]["сняты"]) == ["killer", "router"])

print("== база: откат и обратно")
with sqlite3.connect(tmp / "state.db") as con:
    con.execute("DROP TABLE killer_modes")
Store(tmp / "state.db")
with sqlite3.connect(tmp / "state.db") as con:
    есть = con.execute("SELECT name FROM sqlite_master WHERE name='killer_modes'").fetchone()
проверка("таблица заводится заново", есть is not None)
with sqlite3.connect(tmp / "state.db") as con:
    con.execute("UPDATE killer_modes SET settings='{битое' WHERE 1")
    # Со списком столбцов — как пишет и старая панель: с этапа B у таблицы
    # есть armed_at, и позиционная вставка пяти значений больше не годится.
    con.execute("INSERT OR REPLACE INTO killer_modes (mode, enabled, settings, access, updated_at)"
                " VALUES ('queen', 1, '{битое', '[]', 0)")
r = get("/api/killer/modes")
проверка("битая строка — умолчания, не падение", r.status_code == 200
         and r.json()["modes"]["queen"]["settings"]["start"] == "before_reset"
         and r.json()["modes"]["queen"]["access"]["projects"] == [])

print("== окно и полоса")
r = c.get("/killer", params={"token": TOKEN})
проверка("/killer отдаёт окно", r.status_code == 200 and "/static/killer.js" in r.text
         and "← на карту" in r.text)
srv = (ROOT / "app" / "server.py").read_text(encoding="utf-8")
i_kl, i_mount = srv.find("killer.подключить("), srv.find('app.mount("/static"')
проверка("server.py: подключение до статики", 0 < i_kl < i_mount)
idx = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
проверка("полоса: три режима, роутер, стоп, шестерёнка",
         all(f'data-mode="{m}"' in idx for m in killer.РЕЖИМЫ)
         and 'id="kl-stop"' in idx and 'id="kl-gear"' in idx
         and "/static/killer-bar.js" in idx)
node = shutil.which("node")
if node:
    for js in ("killer.js", "killer-bar.js"):
        p = subprocess.run([node, "--check", str(ROOT / "app" / "static" / js)],
                           capture_output=True, text=True)
        проверка(f"node --check {js}", p.returncode == 0, p.stderr[:200])
else:
    print("  --   node не найден: разбор JS пропущен")

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nитог: ok {ок}, сбоев {сбой}")
sys.exit(1 if сбой else 0)
