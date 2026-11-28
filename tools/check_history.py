# -*- coding: utf-8 -*-
"""
История терминала до начала сессии (проект 4к, docs/terminal-2026-09-24.md §8).

Проверяется:

* порции транскрипта (`reader.порция_назад` / `порция_вперёд`): хвост —
  только целые строки, недописанная последняя приезжает, когда допишется;
  проход вверх по курсорам и вниз по курсорам — без дыр и повторов, стык
  `before`/`after` тоже; порция не больше 512 КБ файла и 200 строк; строка
  длиннее окна читается удвоением окна, длиннее 8 МБ — запись «пропущена»;
  реплика до 32 000 знаков, а не 4 000; служебное движка не показывается,
  команды, их вывод и сводка /compact — своими видами;
* цепочка переписок вкладки (`store.bind_claude_sid`, `цепь_переписок`):
  /clear дописывает прежнюю; подъём той же переписки новым процессом
  (перезапуск панели, будильник, перенятие) цепочку наследует; подъём
  переписки из середины чужой цепочки — её начало; запись старше колонки —
  цепочка по журналу `rebound_session`, круги пропускаются; миграция базы;
* маршрут `GET /api/sessions/{sid}/history` на временных транскриптах:
  листание через два /clear до начала первой переписки, разделители, пропуск
  переписки без файла; дописывание снизу и /clear при открытом слое; 404 у
  оболочки и неизвестной сессии, 409 у чужого курсора, 400 у отрицательного;
* `/ws/{sid}`: новому зрителю движка — только режимы (последние) и живой
  поток, перерисовка по первому resize; оболочке — лента, как прежде;
* слой (`app/static/history-ui.js`) под node: разметка строк, курсоры
  `Лента` на ответах настоящего маршрута (снятых здесь же), решения по
  колесу и клавишам; подключение в index.html и term-shell.html;
* телефон: `сХодомМодели` берёт `turn` панели первым.

    C:\\ProgramData\\anaconda3\\python.exe tools/check_history.py

Живой панели не требует: база, дом движка и транскрипты — во временном
каталоге, сессии и сокет подставные. Без node часть про слой пропускается.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import deque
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
        print(f"  ok   {имя}")
    else:
        сбой += 1
        print(f"  СБОЙ {имя} {str(подробность)[:600]}")


tmp = Path(tempfile.mkdtemp(prefix="история-"))

import store as store_mod        # noqa: E402
import reader                    # noqa: E402


def строка(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"


def ts(i: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(1_790_000_000 + i)) + ".000Z"


def запрос(i, текст):
    return строка({"type": "user", "timestamp": ts(i),
                   "message": {"role": "user", "content": текст}})


def ответ(i, текст):
    return строка({"type": "assistant", "timestamp": ts(i),
                   "message": {"role": "assistant", "content": [{"type": "text", "text": текст}]}})


def вызов(i, имя, команда):
    return строка({"type": "assistant", "timestamp": ts(i),
                   "message": {"role": "assistant", "content": [
                       {"type": "tool_use", "name": имя, "input": {"command": команда}}]}})


def результат(i, текст):
    return строка({"type": "user", "timestamp": ts(i),
                   "message": {"role": "user", "content": [
                       {"type": "tool_result", "content": текст}]}})


def служебное(i):
    return строка({"type": "system", "subtype": "turn_duration", "timestamp": ts(i)})


def переписка(путь: Path, метка: str, ходов: int, толщина: int = 0) -> None:
    """Ход — запрос, ответ, вызов, результат и служебная строка."""
    путь.parent.mkdir(parents=True, exist_ok=True)
    with путь.open("wb") as f:
        for h in range(ходов):
            f.write(запрос(h * 5, f"{метка} запрос {h}"))
            f.write(ответ(h * 5 + 1, f"{метка} ответ {h} " + "ж" * толщина))
            f.write(вызов(h * 5 + 2, "Bash", f"echo {метка}{h}"))
            f.write(результат(h * 5 + 3, f"{метка} вывод {h}\nвторая строка"))
            f.write(служебное(h * 5 + 4))


def все_строки(путь: Path) -> list[tuple]:
    """Ожидание без курсоров: весь файл целиком, строка за строкой."""
    out, off = [], 0
    for raw in путь.read_bytes().split(b"\n")[:-1]:
        try:
            obj = json.loads(raw)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            for r in reader._записи_истории(obj):
                out.append((off, r["kind"], r["text"]))
        off += len(raw) + 1
    return out


# ── порции транскрипта ──────────────────────────────────────────────────────
print("порции транскрипта:")
толстая = tmp / "толстая.jsonl"
переписка(толстая, "Т", 120, толщина=2500)          # ~5 КБ на ответ: порции упираются в 512 КБ
ждём = все_строки(толстая)
п = reader.порция_назад(толстая, None)
собрано, курсоры, окна = list(п["rows"]), [], []
while п["before"]:
    до = п["before"]
    п = reader.порция_назад(толстая, до)
    курсоры.append(п["before"])
    окна.append(до - п["before"])
    собрано[:0] = п["rows"]
проверка("вверх по курсорам — весь файл, без дыр и повторов",
         [(r["off"], r["kind"], r["text"]) for r in собрано] == ждём,
         (len(собрано), len(ждём)))
проверка("порция не больше 512 КБ файла",
         окна and max(окна) <= reader.ИСТОРИЯ_ОКНО and len(окна) >= 2, окна[:5])

тонкая = tmp / "тонкая.jsonl"
переписка(тонкая, "М", 400)
ждём = все_строки(тонкая)
п = reader.порция_назад(тонкая, None)
проверка("хвост — 200 строк слоя (целыми строками файла)",
         200 <= len(п["rows"]) <= 203 and п["end"] == тонкая.stat().st_size, len(п["rows"]))
вниз, после, шагов = [], 0, 0
while True:
    в = reader.порция_вперёд(тонкая, после)
    вниз += в["rows"]
    после = в["after"]
    шагов += 1
    if в["done"] or шагов > 100:
        break
проверка("вниз по курсорам — весь файл, без дыр и повторов",
         [(r["off"], r["kind"], r["text"]) for r in вниз] == ждём and шагов >= 5,
         (len(вниз), len(ждём), шагов))

# Стык: хвост, потом дописали — `after` хвоста подхватывает ровно дописанное.
хвост = reader.порция_назад(тонкая, None)
with тонкая.open("ab") as f:
    f.write(запрос(9000, "дописано 1"))
    f.write(ответ(9001, "дописано 2"))
    f.write(ответ(9002, "недописанная")[:-20])          # последняя строка — на полуслове
в = reader.порция_вперёд(тонкая, хвост["end"])
проверка("стык хвоста и дописывания: ровно дописанное, недописанная не показана",
         [r["text"] for r in в["rows"]] == ["дописано 1", "дописано 2"] and в["done"], в["rows"])
п2 = reader.порция_назад(тонкая, None)
проверка("хвост не берёт недописанную строку",
         п2["rows"][-1]["text"] == "дописано 2" and п2["end"] == в["after"], п2["rows"][-1:])
with тонкая.open("ab") as f:
    f.write(ответ(9002, "недописанная")[-20:])
в2 = reader.порция_вперёд(тонкая, в["after"])
проверка("дописанная до конца — приезжает следующей порцией",
         [r["text"] for r in в2["rows"]] == ["недописанная"], в2["rows"])

длинная = tmp / "длинная.jsonl"
with длинная.open("wb") as f:
    f.write(запрос(0, "до длинной"))
    f.write(ответ(1, "Д" * 800_000))                    # 1,6 МБ в UTF-8: окно удваивается
    f.write(ответ(2, "x" * (9 * 1024 * 1024)))          # длиннее 8 МБ: пропуск
    f.write(запрос(3, "после длинных"))
п = reader.порция_назад(длинная, None)
проверка("хвост до длинной строки", [r["text"] for r in п["rows"]] == ["после длинных"]
         or п["rows"][-1]["text"] == "после длинных", [r["text"][:30] for r in п["rows"]])
собрано = list(п["rows"])
while п["before"]:
    п = reader.порция_назад(длинная, п["before"])
    собрано[:0] = п["rows"]
виды = [(r["kind"], r["text"][:10]) for r in собрано]
проверка("строка длиннее 8 МБ — «пропущена», и листание идёт дальше",
         any(r["kind"] == "skip" and "9.0 МБ" in r["text"] for r in собрано)
         and собрано[0]["text"] == "до длинной", виды)
дл = next((r for r in собрано if r["text"].startswith("Д")), None)
проверка("строка 1,6 МБ прочитана удвоением окна; реплика — 32 000 знаков, не 4 000",
         дл is not None and len(дл["text"]) == reader.ИСТОРИЯ_ТЕКСТ == 32_000, len(дл["text"]) if дл else None)
в = reader.порция_вперёд(длинная, 0)
в_всё = list(в["rows"])
while not в["done"]:
    в = reader.порция_вперёд(длинная, в["after"])
    в_всё += в["rows"]
проверка("вниз через длинные строки — те же записи",
         [(r["kind"], r["off"]) for r in в_всё] == [(r["kind"], r["off"]) for r in собрано],
         ([(r["kind"], r["off"]) for r in в_всё], [(r["kind"], r["off"]) for r in собрано]))

виды_файл = tmp / "виды.jsonl"
with виды_файл.open("wb") as f:
    f.write(строка({"type": "user", "isMeta": True, "timestamp": ts(0),
                    "message": {"role": "user", "content": [{"type": "text", "text": "текст навыка"}]}}))
    f.write(запрос(1, "<command-name>/model</command-name>\n<command-message>model</command-message>\n"
                      "<command-args>opus</command-args>"))
    f.write(запрос(2, "<local-command-stdout>\x1b[2mSet model to opus\x1b[22m</local-command-stdout>"))
    f.write(запрос(3, "<local-command-caveat>Caveat: не отвечай</local-command-caveat>"))
    f.write(строка({"type": "system", "subtype": "compact_boundary", "timestamp": ts(4)}))
    f.write(строка({"type": "user", "isCompactSummary": True, "timestamp": ts(5),
                    "message": {"role": "user", "content": "This session is being continued…"}}))
    f.write(строка({"type": "attachment", "timestamp": ts(6),
                    "attachment": {"type": "queued_command", "prompt": "письмо в очереди"}}))
    f.write(строка({"type": "attachment", "timestamp": ts(7),
                    "attachment": {"type": "hook_success", "content": "шум хука"}}))
    f.write(строка({"type": "assistant", "timestamp": ts(8), "message": {"role": "assistant", "content": [
        {"type": "thinking", "thinking": "думаю"}, {"type": "text", "text": "готово"}]}}))
    f.write(запрос(9, "[Request interrupted by user]"))
    f.write("{битая строка\n".encode("utf-8"))
got = [(r["role"], r["kind"], r["text"]) for r in reader.порция_назад(виды_файл, None)["rows"]]
проверка("виды строк: служебное скрыто, команда, её вывод без цветов, /compact, очередь",
         got == [("user", "command", "/model opus"),
                 ("tool", "result", "Set model to opus"),
                 ("system", "compact", "This session is being continued…"),
                 ("user", "text", "письмо в очереди"),
                 ("assistant", "thinking", "думаю"),
                 ("assistant", "text", "готово"),
                 ("tool", "result", "прервано человеком")], got)

# ── цепочка переписок вкладки ───────────────────────────────────────────────
print("цепочка переписок:")
st = store_mod.Store(str(tmp / "цепь.db"))
st.session_started("s1", "п", "C:\\п", "managed", 1)
st.bind_claude_sid("s1", "A")
st.bind_claude_sid("s1", "B")
st.bind_claude_sid("s1", "C")
st.bind_claude_sid("s1", "C")
проверка("/clear дважды: цепочка A, B при текущей C", st.цепь_переписок("s1") == ["A", "B"],
         st.цепь_переписок("s1"))
st.session_ended("s1", None)
st.session_started("s2", "п", "C:\\п", "managed", 2)
st.bind_claude_sid("s2", "C")
проверка("подъём той же переписки (перезапуск панели) наследует цепочку",
         st.цепь_переписок("s2") == ["A", "B"], st.цепь_переписок("s2"))
st.session_started("s3", "п", "C:\\п", "managed", 3)
st.bind_claude_sid("s3", "B")
проверка("подъём переписки из середины цепочки — её начало", st.цепь_переписок("s3") == ["A"],
         st.цепь_переписок("s3"))
st.session_started("s4", "п", "C:\\п", "managed", 4)
st.bind_claude_sid("s4", "Н")
проверка("новая переписка — пустая цепочка, записана «[]»", st.цепь_переписок("s4") == []
         and st.sessions()[0]["sid_chain"] == "[]")
st.bind_claude_sid("s2", "A")
проверка("возврат к прежней (/resume): она уходит из цепочки, текущая встаёт в конец",
         st.цепь_переписок("s2") == ["B", "C"], st.цепь_переписок("s2"))

старая = tmp / "старая.db"
c = sqlite3.connect(str(старая))
c.executescript("""
CREATE TABLE sessions (id TEXT PRIMARY KEY, project TEXT NOT NULL, cwd TEXT NOT NULL,
  kind TEXT NOT NULL, status TEXT NOT NULL, claude_sid TEXT, pid INTEGER,
  created_at REAL NOT NULL, ended_at REAL, exit_code INTEGER);
CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, source TEXT NOT NULL,
  kind TEXT NOT NULL, payload TEXT NOT NULL, at REAL NOT NULL);
""")
c.execute("INSERT INTO sessions VALUES ('старая','п','C:\\п','managed','running','Y',1,1,NULL,NULL)")
for было, стало in (("W", "X"), ("X", "Y"), ("Y", "X"), ("X", "Y")):
    c.execute("INSERT INTO events (session_id, source, kind, payload, at) VALUES (?,?,?,?,?)",
              ("старая", "supervisor", "rebound_session",
               json.dumps({"было": было, "стало": стало, "писем перевешено": 0},
                          ensure_ascii=False), time.time()))
c.commit()
c.close()
st2 = store_mod.Store(str(старая))
with st2._conn() as c2:
    колонки = {r["name"] for r in c2.execute("PRAGMA table_info(sessions)")}
проверка("миграция: sid_chain долита", "sid_chain" in колонки)
проверка("запись старше колонки — цепочка по журналу, круг W→X→Y→X→Y пропущен",
         st2.цепь_переписок("старая") == ["W", "X"], st2.цепь_переписок("старая"))
st2.session_ended("старая", None)
st2.session_started("новая", "п", "C:\\п", "managed", 5)
st2.bind_claude_sid("новая", "Y")
проверка("первый подъём на новой панели: цепочка из журнала переезжает в запись",
         st2.цепь_переписок("новая") == ["W", "X"]
         and json.loads(next(s for s in st2.sessions() if s["id"] == "новая")["sid_chain"]) == ["W", "X"])

# ── маршрут и /ws: сервер на временной базе ─────────────────────────────────
store_mod.Store.__init__.__defaults__ = (str(tmp / "state.db"),)
import server                    # noqa: E402
import supervisor as sup_mod     # noqa: E402
import engines                   # noqa: E402
from fastapi import HTTPException, WebSocketDisconnect   # noqa: E402


class Процесс:
    pid = 4242

    def isalive(self):
        return True


дом = tmp / "дом"
cwd = tmp / "проект"
cwd.mkdir()
корень = дом / "projects" / engines.slug_for(str(cwd))
ids = {к: f"{к * 8}-0000-4000-8000-{к * 12}" for к in "abcdx"}
переписка(корень / f"{ids['a']}.jsonl", "A", 70, толщина=2000)
переписка(корень / f"{ids['b']}.jsonl", "B", 3)
переписка(корень / f"{ids['c']}.jsonl", "C", 90)
# ids['x'] — переписка без файла (удалили): в цепочке её быть не должно.

с = sup_mod.Session(id="hist00000001", project="проект", cwd=str(cwd), proc=Процесс(),
                    loop=None, engine="claude", config_dir=str(дом))
с._recent = deque(maxlen=40)
server.supervisor.sessions[с.id] = с
server.store.session_started(с.id, "проект", str(cwd), "managed", 4242, "claude")
for к in "axbc":
    с.claude_sid = ids[к]
    server.store.bind_claude_sid(с.id, ids[к])

оболочка = sup_mod.Session(id="shell0000001", project="проект", cwd=str(cwd), proc=Процесс(),
                           loop=None, engine="shell")
оболочка._recent = deque(maxlen=40)
server.supervisor.sessions[оболочка.id] = оболочка


def история(sid=с.id, **q):
    try:
        r = asyncio.run(server.session_history(sid, before=q.get("before"), after=q.get("after"),
                                               cs=q.get("cs", ""), limit=q.get("limit", 200)))
        return 200, json.loads(r.body)
    except HTTPException as exc:
        return exc.status_code, {"detail": exc.detail}


print("маршрут истории:")
снято: dict[str, dict] = {}          # адрес слоя → ответ (для проверки под node)


def адрес(q: dict) -> str:
    from urllib.parse import urlencode
    q = {к: з for к, з in q.items() if з is not None and з != ""}
    return f"/api/sessions/{с.id}/history" + (("?" + urlencode(q)) if q else "")


код, d = история()
снято[адрес({})] = d
проверка("хвост текущей: курсоры before и after, цепочка без переписки без файла",
         код == 200 and d["cs"] == ids["c"] and d["after"]["cs"] == ids["c"]
         and d["chain"] == [ids["a"], ids["b"], ids["c"]] and d["claude_sid"] == ids["c"], d.get("chain"))
собрано = list(d["rows"])
порций = 1
while d["before"]:
    q = {"before": d["before"]["off"], "cs": d["before"]["cs"]}
    код, d = история(**q)
    снято[адрес(q)] = d
    собрано[:0] = d["rows"]
    порций += 1
    if порций > 200:
        break
ждём = []
for к in "abc":
    путь = корень / f"{ids[к]}.jsonl"
    ждём.append(("start" if к == "a" else "clear", "", ids[к]))
    ждём += [(вид, текст, ids[к]) for _, вид, текст in все_строки(путь)]
got = [(r["kind"], r["text"], r["cs"]) for r in собрано]
проверка("вверх через два /clear до начала первой переписки: всё по порядку, без повторов",
         got == ждём, (len(got), len(ждём), [g for g in got if g[0] in ("clear", "start")]))
разделители = [(r["kind"], r.get("prev"), r["cs"]) for r in собрано if r["kind"] in ("clear", "start")]
проверка("разделители: начало A, /clear A→B, /clear B→C; время — первая строка новой",
         разделители == [("start", None, ids["a"]), ("clear", ids["a"], ids["b"]),
                         ("clear", ids["b"], ids["c"])]
         and all(r.get("at") for r in собрано if r["kind"] in ("clear", "start")), разделители)
проверка("порций несколько (A толстая — упирается в 512 КБ)", порций >= 4, порций)

# Дописывание снизу, недописанная строка и /clear при открытом слое.
хвост = снято[адрес({})]
with (корень / f"{ids['c']}.jsonl").open("ab") as f:
    f.write(запрос(5000, "C новый запрос"))
    f.write(ответ(5001, "C новый ответ")[:-7])
q = {"after": хвост["after"]["off"], "cs": хвост["after"]["cs"]}
код, d = история(**q)
снято[адрес(q)] = d
проверка("дописывание: ровно новое, недописанное ждёт",
         код == 200 and [r["text"] for r in d["rows"]] == ["C новый запрос"] and not d["more"], d["rows"])
with (корень / f"{ids['c']}.jsonl").open("ab") as f:
    f.write(ответ(5001, "C новый ответ")[-7:])
переписка(корень / f"{ids['d']}.jsonl", "D", 2)
с.claude_sid = ids["d"]
server.store.bind_claude_sid(с.id, ids["d"])
q2 = {"after": d["after"]["off"], "cs": d["after"]["cs"]}
код, d2 = история(**q2)
снято[адрес(q2)] = d2
проверка("/clear при открытом слое: хвост C, разделитель, курсор на начало D",
         код == 200 and [r["kind"] for r in d2["rows"]] == ["text", "clear"]
         and d2["after"] == {"cs": ids["d"], "off": 0} and d2["more"], d2)
q3 = {"after": 0, "cs": ids["d"]}
код, d3 = история(**q3)
снято[адрес(q3)] = d3
проверка("дальше — D с начала", код == 200 and d3["rows"][0]["text"] == "D запрос 0"
         and len(d3["rows"]) == 8 and not d3["more"], [r["text"] for r in d3["rows"]][:3])
код, _ = история(before=10, cs="чужая")
проверка("курсор из переписки не из цепочки — 409", код == 409, код)
код, _ = история(sid=оболочка.id)
проверка("оболочка — 404", код == 404, код)
код, _ = история(sid="нет-такой")
проверка("неизвестная сессия — 404", код == 404, код)
код, _ = история(before=-1)
проверка("отрицательный курсор — 400", код == 400, код)
код, d = история(limit=5)
проверка("limit соблюдается (5 строк, целыми строками файла)", код == 200 and 5 <= len(d["rows"]) <= 6,
         len(d.get("rows", [])))
свежая = sup_mod.Session(id="fresh0000001", project="проект", cwd=str(cwd), proc=Процесс(),
                         loop=None, engine="claude", config_dir=str(дом))
server.supervisor.sessions[свежая.id] = свежая
server.store.session_started(свежая.id, "проект", str(cwd), "managed", 4242, "claude")
код, d = история(sid=свежая.id)
проверка("переписки ещё нет (движок её не назвал) — пусто, без падения",
         код == 200 and d["chain"] == [] and d["rows"] == [] and d["before"] is None, d)

# ── /ws/{sid}: «только перерисовка» движку, лента оболочке ──────────────────
print("/ws/{sid}:")
вызовы = []
server.supervisor.resize = lambda sid, r, c_, viewer=None: вызовы.append(("resize", sid))
server.supervisor.repaint = lambda sid: вызовы.append(("repaint", sid))
server.supervisor.touch = lambda sid, q: вызовы.append(("touch", sid))
server.supervisor.unwatch = lambda sid, q: вызовы.append(("unwatch", sid))


class Сокет:
    def __init__(self, сценарий):
        self.сценарий = list(сценарий)
        self.отправлено: list[str] = []

    async def accept(self):
        pass

    async def send_text(self, t):
        self.отправлено.append(t)

    async def receive_text(self):
        if not self.сценарий:
            raise WebSocketDisconnect()
        шаг = self.сценарий.pop(0)
        if callable(шаг):
            return await шаг()
        return шаг

    async def close(self, code=None):
        pass


def смотреть(sess) -> Сокет:
    async def живое():
        server.supervisor._feed_fanout(sess, "ЖИВОЙ-КУСОК")
        await asyncio.sleep(0.05)
        return json.dumps({"t": "noop"})
    сокет = Сокет([json.dumps({"t": "resize", "rows": 30, "cols": 100}), живое])
    asyncio.run(server.terminal(сокет, sess.id, token=server.TOKEN))
    return сокет


for s_ in (с, оболочка):
    s_.feed("\x1b[?2004h\x1b[?1004h\x1b[?25l" + "СТАРАЯ-ЛЕНТА " * 50)
    s_.feed("ещё строка ленты\r\n")
вызовы.clear()
сокет = смотреть(с)
проверка("движку: первым кадром — последние режимы, ленты нет",
         сокет.отправлено and сокет.отправлено[0] == "\x1b[?25l\x1b[?2004h\x1b[?1004h"
         and not any("СТАРАЯ-ЛЕНТА" in t for t in сокет.отправлено), сокет.отправлено[:3])
проверка("движку: живой поток идёт, перерисовка — по первому resize",
         "ЖИВОЙ-КУСОК" in сокет.отправлено and ("repaint", с.id) in вызовы
         and not с.subscribers, (сокет.отправлено, вызовы))
с.режимы = {}
с.subscribers.clear()
сокет = смотреть(с)
проверка("движку без режимов — ни одного кадра до живого", сокет.отправлено[:1] == ["ЖИВОЙ-КУСОК"],
         сокет.отправлено[:2])
вызовы.clear()
сокет = смотреть(оболочка)
проверка("оболочке — лента, как прежде",
         any("СТАРАЯ-ЛЕНТА" in t for t in сокет.отправлено) and "ЖИВОЙ-КУСОК" in сокет.отправлено
         and ("repaint", оболочка.id) in вызовы, сокет.отправлено[:2])

# ── слой под node ───────────────────────────────────────────────────────────
print("слой истории (history-ui.js под node):")
модуль = ROOT / "app" / "static" / "history-ui.js"
узел = shutil.which("node")
if not узел:
    print("  пропуск: нет node")
else:
    копия = tmp / "history-ui.mjs"
    копия.write_text(модуль.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp / "снято.json").write_text(json.dumps(снято, ensure_ascii=False), encoding="utf-8")
    сценарий = r"""
import { readFileSync } from 'node:fs';
const H = await import(process.argv[2]);
const снято = JSON.parse(readFileSync(process.argv[3], 'utf8'));
const sid = process.argv[4];
const out = {};
const спрошено = [];
const запрос = async url => {
  спрошено.push(url);
  const d = снято[url];
  if (!d) return { ok: false, status: 404, json: async () => ({ detail: 'нет снятого ответа для ' + url }) };
  return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(d)) };
};
const л = new H.Лента(запрос, sid);
let строки = await л.начать();
out.хвост_after = л.after;
let всего = [...строки];
let порций = 1;
for (;;) {
  const р = await л.выше();
  if (р === null) break;
  всего = [...р, ...всего];
  if (++порций > 300) break;
}
out.до_начала = л.before === null;
out.порций = порций;
out.виды = всего.map(r => [r.kind, r.text, r.cs]);
out.выше_после_начала = await л.выше();
// дописывание: снятые ответы — дописанное C, затем /clear (more) и D с начала
л.after = снято[Object.keys(снято)[0]].after;
const низ = await л.ниже();
out.низ_первый = низ.map(r => r.text);
const низ2 = await л.ниже();
out.низ_второй = низ2.map(r => [r.kind, r.text]);
out.after_конец = л.after;
out.спрошено = спрошено.length;
// разметка
const t = new Date('2026-09-25T12:00:00');
out.html = {
  user: H.строкаHTML({ role: 'user', kind: 'text', text: '<b>я</b> & ты', at: '2026-09-25T09:03:00' }, t),
  tool: H.строкаHTML({ role: 'assistant', kind: 'tool', text: 'Bash: ls -la' }, t),
  result: H.строкаHTML({ role: 'tool', kind: 'result', text: 'итого 0' }, t),
  think: H.строкаHTML({ role: 'assistant', kind: 'thinking', text: 'думаю' }, t),
  compact: H.строкаHTML({ role: 'system', kind: 'compact', text: 'сводка' }, t),
  clear: H.строкаHTML({ kind: 'clear', cs: 'abcdef0123', at: '2026-09-24T10:05:00' }, t),
  start: H.строкаHTML({ kind: 'start', cs: 'abcdef0123', at: '2025-01-02T03:04:00' }, t),
  ans: H.строкаHTML({ role: 'assistant', kind: 'text', text: 'готово' }, t),
};
// колесо и клавиши
const буф = (y, type = 'normal') => ({ viewportY: y, type });
out.колесо = [
  H.колесоОткрывает({ deltaY: -3 }, буф(0)), H.колесоОткрывает({ deltaY: -3 }, буф(5)),
  H.колесоОткрывает({ deltaY: 3 }, буф(0)), H.колесоОткрывает({ deltaY: -3 }, буф(0, 'alternate')),
];
out.шифт = [
  H.клавишаОткрывает({ type: 'keydown', key: 'PageUp', shiftKey: true }, буф(0)),
  H.клавишаОткрывает({ type: 'keydown', key: 'PageUp', shiftKey: false }, буф(0)),
  H.клавишаОткрывает({ type: 'keydown', key: 'PageUp', shiftKey: true }, буф(3)),
];
const К = (key, m = {}) => H.клавиша({ type: 'keydown', key, ...m });
out.клавиши = {
  esc: К('Escape'), end: К('End'), pgup: К('PageUp'), up: К('ArrowUp'), home: К('Home'),
  буква: К('ж'), enter: К('Enter'), ctrlc: К('c', { ctrlKey: true }), ctrlf: К('f', { ctrlKey: true }),
  ctrlfru: К('а', { ctrlKey: true }), shift: К('Shift'), alt: К('x', { altKey: true }),
};
out.ввод = [H.вводКлавиши('ж'), H.вводКлавиши('Enter'), H.вводКлавиши('Backspace'), H.вводКлавиши('F5')];
console.log(JSON.stringify(out));
"""
    js = tmp / "слой.mjs"
    js.write_text(сценарий, encoding="utf-8")
    р = subprocess.run([узел, str(js), копия.as_uri(), str(tmp / "снято.json"), с.id],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    try:
        итог = json.loads(р.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        итог = {}
        print("  вывод node:", р.stdout[-600:], р.stderr[-900:])
    проверка("Лента: вверх по курсорам маршрута до начала первой переписки",
             итог.get("до_начала") is True and итог.get("выше_после_начала") is None
             and [tuple(x) for x in итог.get("виды", [])] == got, итог.get("порций"))
    низ2 = итог.get("низ_второй", [])
    проверка("Лента: дописывание — новое, затем через /clear дальше без ожидания (more)",
             итог.get("низ_первый") == ["C новый запрос"]
             and низ2[:2] == [["text", "C новый ответ"], ["clear", ""]]
             and низ2[2:3] == [["text", "D запрос 0"]] and len(низ2) == 10
             and итог.get("after_конец", {}).get("cs") == ids["d"],
             (итог.get("низ_первый"), низ2[:4], итог.get("after_конец")))
    h = итог.get("html", {})
    проверка("разметка: запрос с чертой времени и экранированием",
             'hi-turn' in h.get("user", "") and "09:03" in h.get("user", "")
             and "&lt;b&gt;я&lt;/b&gt; &amp; ты" in h.get("user", ""), h.get("user"))
    проверка("разметка: инструмент ● Имя(аргумент), результат ⎿, ответ ●",
             "<b>Bash</b>(" in h.get("tool", "") and "ls -la" in h.get("tool", "")
             and "⎿" in h.get("result", "") and "●" in h.get("ans", ""), (h.get("tool"), h.get("result")))
    проверка("разметка: мышление и сжатие свёрнуты",
             "мышление" in h.get("think", "") and "hidden" in h.get("think", "")
             and "сжатие контекста" in h.get("compact", "") and "hidden" in h.get("compact", ""))
    проверка("разметка: «── /clear ── 24.09 10:05 ──» и «── начало переписки abcdef01 · 02.01.2025 03:04 ──»",
             "── /clear ── 24.09 10:05 ──" in h.get("clear", "")
             and "── начало переписки abcdef01 · 02.01.2025 03:04 ──" in h.get("start", ""),
             (h.get("clear"), h.get("start")))
    проверка("колесо открывает только вверх, у верха и не на запасном экране",
             итог.get("колесо") == [True, False, False, False], итог.get("колесо"))
    проверка("Shift+PageUp открывает только у верха", итог.get("шифт") == [True, False, False],
             итог.get("шифт"))
    кл = итог.get("клавиши", {})
    проверка("клавиши: Esc/End — к живому, листание не уходит в сессию, печатное — ввод, Ctrl+F — свой поиск",
             кл == {"esc": "закрыть", "end": "закрыть", "pgup": "листать", "up": "листать",
                    "home": "листать", "буква": "ввод", "enter": "ввод", "ctrlc": None,
                    "ctrlf": "искать", "ctrlfru": "искать", "shift": None, "alt": None}, кл)
    проверка("ввод клавиши, если фокус был в слое", итог.get("ввод") == ["ж", "\r", "\x7f", ""],
             итог.get("ввод"))

# ── подключение: index.html, term-shell.html, телефон ───────────────────────
print("подключение:")
стр = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
проверка("index.html: модуль, кнопка, пассивное колесо, Shift+PageUp, закрытие при смене сессии",
         "import * as HI from './static/history-ui.js'" in стр and 'id="histbtn"' in стр
         and "HI.колесоОткрывает(e, term.buffer.active)" in стр
         and "HI.клавишаОткрывает(e, term.buffer.active)" in стр
         and "passive: true" in стр and "HI.закрыть({ тихо: true })" in стр)
проверка("index.html: кнопки нет у оболочки",
         "document.getElementById('histbtn').style.display = историяМожно()" in стр
         and "const историяМожно = () => !!current && !currentShell" in стр)
тел = (ROOT / "phone" / "app" / "src" / "main" / "assets" / "term-shell.html").read_text(encoding="utf-8")
проверка("term-shell.html: модуль с ПК по трубе, слой поверх сцены, пульт.история",
         "import('/static/history-ui.js')" in тел and "куда: document.body" in тел
         and "история: sid => история(sid)" in тел)
kt_dir = ROOT / "phone" / "app" / "src" / "main" / "kotlin" / "ru" / "razrab" / "pult"
мост = (kt_dir / "TermWeb.kt").read_text(encoding="utf-8")
акт = (kt_dir / "MainActivity.kt").read_text(encoding="utf-8")
проверка("телефон: кнопка «⤒» в шапке терминала (не у оболочки) зовёт пульт.история",
         'fun история(сессия: String) = зов("пульт.история(' in мост
         and 'if (!оболочка) Значок("⤒", СЕРЫЙ) { пульт.история(id) }' in акт)
нач = акт.find("private suspend fun сХодомМодели")
тело = акт[нач:акт.find("т.запрос(", нач)] if нач >= 0 else ""
проверка("телефон: сХодомМодели берёт turn панели до всякого опроса",
         '(j.opt("turn") as? Boolean)?.let { return it }' in тело)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nитого: {ок} прошло, {сбой} провалено")
sys.exit(1 if сбой else 0)
