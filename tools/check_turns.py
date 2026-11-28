# -*- coding: utf-8 -*-
"""
Признак «был ход модели» в записи архива (`turn`, app/turns.py) и кнопка
«⏵ возобновить» на ПК, которая его берёт.

Договор сервера:

* ходом считается строка с ролью `assistant` (роль — из сообщения, иначе
  тип строки, как у `reader._blocks`) с непустым текстом, размышлением или
  вызовом инструмента;
* синтетические ответы движка — `model: "<synthetic>"` или
  `isApiErrorMessage` — ходом не считаются (замер 2026-09-25: четыре
  заглушки на диске держались только на них);
* порога по размеру нет: заглушка крупнее 256 000 байт (вывод хуков) —
  `False`, переписка с первым ходом дальше 256 КБ — `True`;
* файла нет — `False` (поднимать нечем), бюджет кончился — `None`, чтение
  продолжается со следующего вызова с того же байта; строка длиннее доли на
  файл не застревает;
* ответ помнится по размеру: «да» больше не читается, «нет» при том же
  размере не читается, при росте дочитывается только прибавка; укоротился —
  заново; недописанная последняя строка дочитывается, когда допишется;
* журнал проекта: у `ПОМЕЧАТЬ` свежих записей `turn` — ответ, у старших —
  `None`; у каждого движка свой корень.

Договор клиента ПК (`hasTurn`/`pickResume` из index.html, под node): есть
`turn` — запросов нет; поля нет или `null` — прежний опрос; тексты отказов
те же, что у телефона (`чтоВозобновить` в MainActivity.kt).

    C:\\ProgramData\\anaconda3\\python.exe tools/check_turns.py

Живой панели не требует, домашние каталоги движков подменяет временными.
Без node часть про клиента пропускается.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

import engines      # noqa: E402
import discovery    # noqa: E402
import turns        # noqa: E402

ок = сбой = 0


def проверка(имя, условие, подробность=""):
    global ок, сбой
    if условие:
        ок += 1
        print(f"  ok   {имя}")
    else:
        сбой += 1
        print(f"  СБОЙ {имя} {подробность}")


def строка(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"


def хук(n: int = 200) -> bytes:
    return строка({"parentUuid": None, "isSidechain": False, "type": "attachment",
                   "attachment": {"type": "hook_success", "hookName": "SessionStart:clear",
                                  "content": "офис " + "x" * n}})


def команда(имя="/usage") -> bytes:
    return строка({"type": "user", "message": {
        "role": "user", "content": f"<command-name>{имя}</command-name>"}})


def ответ(содержимое=None, model="claude-opus-5-5", **сверху) -> bytes:
    msg = {"id": "msg_1", "type": "message", "role": "assistant", "model": model,
           "content": содержимое if содержимое is not None
           else [{"type": "text", "text": "Готово."}]}
    return строка({"parentUuid": "p", "type": "assistant", "message": msg, **сверху})


СИНТ = ответ([{"type": "text", "text": "You've hit your session limit · resets 3am"}],
             model="<synthetic>", isApiErrorMessage=False)
ОШИБКА_API = ответ([{"type": "text", "text": "API Error: 529 Overloaded"}],
                   model="<synthetic>", isApiErrorMessage=True)

print("какая строка — ход модели:")
проверка("ответ текстом", turns.ход_в_строке(ответ()))
проверка("вызов инструмента", turns.ход_в_строке(
    ответ([{"type": "tool_use", "name": "Read", "input": {}}])))
проверка("одно размышление", turns.ход_в_строке(
    ответ([{"type": "thinking", "thinking": "хм"}])))
проверка("строка-содержимое", turns.ход_в_строке(ответ("просто текст")))
проверка("пустой текст — не ход", not turns.ход_в_строке(
    ответ([{"type": "text", "text": "  "}])))
проверка("синтетический «session limit» — не ход", not turns.ход_в_строке(СИНТ))
проверка("синтетический API Error — не ход", not turns.ход_в_строке(ОШИБКА_API))
проверка("isApiErrorMessage и без <synthetic> — не ход", not turns.ход_в_строке(
    ответ(isApiErrorMessage=True)))
проверка("«No response requested.» — не ход", not turns.ход_в_строке(
    ответ([{"type": "text", "text": "No response requested."}], model="<synthetic>")))
проверка("роли нет, тип строки assistant — ход (как reader._blocks)",
         turns.ход_в_строке(строка({"type": "assistant", "message": {
             "content": [{"type": "text", "text": "a"}]}})))
проверка("человек пишет слово \"assistant\" — не ход", not turns.ход_в_строке(строка(
    {"type": "user", "message": {"role": "user", "content": "назови \"assistant\""}})))
проверка("вывод хука, заглушка /usage — не ход",
         not turns.ход_в_строке(хук()) and not turns.ход_в_строке(команда()))
проверка("битый JSON — не ход", not turns.ход_в_строке(b'{"type":"assistant", obr'))
проверка("битый UTF-8 — не ход, без исключения",
         not turns.ход_в_строке(b'{"type":"assistant","x":"\xff"}\n'))

врем = Path(tempfile.mkdtemp(prefix="ходы-"))


def файл(имя: str, *строки: bytes) -> str:
    п = врем / имя
    п.parent.mkdir(parents=True, exist_ok=True)
    п.write_bytes(b"".join(строки))
    return str(п)


def спросить(путь: str, бюджет: int = turns.БЮДЖЕТ):
    б = [бюджет]
    return turns.был_ход(путь, os.path.getsize(путь) if os.path.exists(путь) else 0, б), бюджет - б[0]


print("файл целиком:")
turns.сбросить()
заглушка = файл("заглушка.jsonl", хук(), хук(), команда(), команда("/clear"))
проверка("заглушка /usage после хуков — нет", спросить(заглушка)[0] is False)
синт = файл("синт.jsonl", хук(), команда("/exit"), СИНТ, ОШИБКА_API)
проверка("заглушка только с синтетическими ответами — нет", спросить(синт)[0] is False)
крупная = файл("крупная.jsonl", *(хук(20_000) for _ in range(15)), команда())
проверка("заглушка крупнее 256 000 байт — нет",
         os.path.getsize(крупная) > 256_000 and спросить(крупная)[0] is False,
         os.path.getsize(крупная))
далёкий = файл("далёкий.jsonl", *(хук(30_000) for _ in range(30)), ответ(), хук())
проверка("первый ход дальше 900 КБ — да", спросить(далёкий)[0] is True)
работа = файл("работа.jsonl", хук(), ответ(), СИНТ)
проверка("работа, кончившаяся синтетическим — да", спросить(работа)[0] is True)
проверка("файла нет — нет (поднимать нечем)",
         turns.был_ход(str(врем / "нет.jsonl"), 100, [turns.БЮДЖЕТ]) is False)

print("память и дочитывание:")
turns.сбросить()
живая = файл("живая.jsonl", хук(), команда())
отв, прочтено = спросить(живая)
проверка("свежая без ответа — нет, прочитана целиком",
         отв is False and прочтено == os.path.getsize(живая), (отв, прочтено))
отв, прочтено = спросить(живая, 10)
проверка("тот же размер — ответ из памяти, ни байта", отв is False and прочтено == 0,
         (отв, прочтено))
прибавка = ответ()
with open(живая, "ab") as fh:
    fh.write(хук(50) + прибавка)
отв, прочтено = спросить(живая)
проверка("файл вырос — дочитана только прибавка, и в ней ход",
         отв is True and прочтено <= len(хук(50)) + len(прибавка), (отв, прочтено))
with open(живая, "ab") as fh:
    fh.write(хук(5000))
отв, прочтено = спросить(живая, 10)
проверка("«да» не перечитывается и после роста", отв is True and прочтено == 0,
         (отв, прочтено))
Path(живая).write_bytes(хук() + команда())
проверка("файл укоротился (переписан) — читается заново: нет", спросить(живая)[0] is False)

полстроки = ответ()
недопис = файл("недопис.jsonl", хук(), полстроки[:40])
проверка("недописанная последняя строка — пока нет", спросить(недопис)[0] is False)
with open(недопис, "ab") as fh:
    fh.write(полстроки[40:])
проверка("дописалась — да", спросить(недопис)[0] is True)
безперевода = файл("без-перевода.jsonl", хук(), ответ()[:-1])
проверка("целая последняя строка без перевода строки — да", спросить(безперевода)[0] is True)

print("бюджет:")
turns.сбросить()
длинный = файл("длинный.jsonl", *(хук(100_000) for _ in range(30)), ответ())
шаги, отв, всего = 0, None, 0
while отв is None and шаги < 10:
    отв, прочтено = спросить(длинный)
    всего += прочтено
    шаги += 1
проверка("3 МБ до хода: долями по снимкам, а не разом", отв is True and шаги == 3,
         (отв, шаги))
проверка("за все снимки прочитан файл один раз",
         всего <= os.path.getsize(длинный) + 200_000, (всего, os.path.getsize(длинный)))
проверка("бюджет снимка кончился — None и ни байта",
         turns.был_ход(заглушка, os.path.getsize(заглушка), [0]) is None)
turns.сбросить()
огромная = файл("огромная.jsonl", строка({"type": "user", "message": {
    "role": "user", "content": "картинка " + "A" * 2_000_000}}), ответ())
первый, _ = спросить(огромная)
второй, _ = спросить(огромная)
проверка("строка длиннее доли на файл не застревает: None, затем да",
         первый is None and второй is True, (первый, второй))
turns.сбросить()
б = [turns.БЮДЖЕТ]
for i in range(8):
    turns.был_ход(файл(f"много/{i}.jsonl", *(хук(100_000) for _ in range(10))), 0, б)
проверка("общий бюджет снимка соблюдается (мягко, на строку)",
         turns.БЮДЖЕТ - б[0] <= turns.БЮДЖЕТ + 110_000, turns.БЮДЖЕТ - б[0])

print("журнал проекта:")
turns.сбросить()
прежние = {name: eng["home"] for name, eng in engines.ENGINES.items()}
основной, *остальные = engines.NAMES
for name in engines.NAMES:
    engines.ENGINES[name]["home"] = врем / "дом" / name
проект = str(врем / "рабочий")
слаг = engines.slug_for(проект)
СЕЙЧАС = time.time()


def транскрипт(движок: str, sid: str, давность: float, *строки: bytes) -> None:
    п = врем / "дом" / движок / "projects" / слаг / f"{sid}.jsonl"
    п.parent.mkdir(parents=True, exist_ok=True)
    п.write_bytes(b"".join(строки))
    os.utime(п, (СЕЙЧАС - давность, СЕЙЧАС - давность))


транскрипт(основной, "00000000-usage", 10, хук(), команда())
транскрипт(основной, "11111111-synth", 20, хук(), команда("/exit"), СИНТ)
транскрипт(основной, "22222222-work", 30, хук(), ответ())
for i in range(3, 18):
    транскрипт(основной, f"{i:02d}{i:02d}{i:02d}{i:02d}-old", 100 + i, хук(), ответ())
if остальные:
    транскрипт(остальные[0], "99999999-open", 15, хук(), ответ())
try:
    журнал = discovery.session_journal(проект)
finally:
    for name, home in прежние.items():
        engines.ENGINES[name]["home"] = home
по_id = {r["full_id"]: r for r in журнал}
проверка("у каждой записи есть поле turn", all("turn" in r for r in журнал))
проверка("заглушка /usage — false", по_id["00000000-usage"]["turn"] is False)
проверка("заглушка с синтетическим — false", по_id["11111111-synth"]["turn"] is False)
проверка("работа — true", по_id["22222222-work"]["turn"] is True)
помечено = [r for r in журнал if r["turn"] is not None]
проверка(f"ответ — только у {turns.ПОМЕЧАТЬ} свежих, старше — null",
         len(помечено) == turns.ПОМЕЧАТЬ
         and all(r["turn"] is None for r in журнал[turns.ПОМЕЧАТЬ:])
         and len(журнал) > turns.ПОМЕЧАТЬ, (len(помечено), len(журнал)))
if остальные:
    проверка("второй движок — из своего корня",
             по_id.get("99999999-open", {}).get("turn") is True
             and по_id["99999999-open"]["engine"] == остальные[0], по_id.get("99999999-open"))

print("клиент ПК (index.html под node):")
страница = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
нач = страница.find("const TURN_ASK_BELOW")
кон = страница.find("\nfunction paint(", нач)
код = страница[нач:кон] if нач >= 0 and кон > нач else ""
проверка("hasTurn/pickResume найдены", "async function pickResume" in код)
узел = shutil.which("node")
if not узел or not код:
    print("  пропуск: нет node или кода")
else:
    сценарий = r"""
const calls = [];
let reply = {};
const q = o => new URLSearchParams(o).toString();
async function api(url) {
  calls.push(url);
  const id = new URLSearchParams(url.split('?')[1]).get('id');
  const r = reply[id];
  if (!r) return { ok: false, status: 500, json: async () => null };
  return { ok: r.status === 200, status: r.status, json: async () => ({ rows: r.rows }) };
}
""" + код + r"""
(async () => {
  const cell = { path: 'C:\\x' };
  const J = (id, size, turn) => {
    const j = { id: id.slice(0, 8), full_id: id, engine: 'claude', size, at: 1 };
    if (turn !== undefined) j.turn = turn;
    return j;
  };
  const out = {};
  const run = async (name, list, rep) => {
    calls.length = 0; reply = rep || {};
    const r = await pickResume(cell, list);
    out[name] = { pick: r.j ? r.j.full_id : null, empty: r.empty, why: r.why || '', calls: calls.length };
  };
  await run('флаги', [J('a', 10, false), J('b', 300000, false), J('c', 10, true)]);
  await run('старая панель', [J('d', 10), J('e', 10)],
            { d: { status: 200, rows: [{ role: 'user' }] }, e: { status: 200, rows: [{ role: 'assistant' }] } });
  await run('null — опрос', [J('f', 10, null)], { f: { status: 404 } });
  await run('крупная без поля', [J('g', 300000)]);
  await run('восемь пустых', Array.from({ length: 9 }, (_, i) => J('h' + i, 10, false)));
  await run('панель молчит', [J('k', 10)]);
  console.log(JSON.stringify(out));
})();
"""
    js = врем / "клиент.js"
    js.write_text(сценарий, encoding="utf-8")
    р = subprocess.run([узел, str(js)], capture_output=True, text=True, encoding="utf-8",
                       timeout=60)
    try:
        итог = json.loads(р.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        итог = {}
        print("  вывод node:", р.stdout[-400:], р.stderr[-400:])
    ф = итог.get("флаги", {})
    проверка("есть turn — ни одного запроса; крупная заглушка с false пропущена",
             ф.get("pick") == "c" and ф.get("empty") == 2 and ф.get("calls") == 0, ф)
    с = итог.get("старая панель", {})
    проверка("поля нет (старая панель) — прежний опрос",
             с.get("pick") == "e" and с.get("empty") == 1 and с.get("calls") == 2, с)
    н = итог.get("null — опрос", {})
    проверка("turn: null — опрос, 404 — пусто",
             н.get("pick") is None and н.get("calls") == 1
             and н.get("why") == "в архиве только пустые переписки: модель в них не ответила ни разу", н)
    к = итог.get("крупная без поля", {})
    проверка("старая панель: крупная — без запроса, как раньше",
             к.get("pick") == "g" and к.get("calls") == 0, к)
    в = итог.get("восемь пустых", {})
    проверка("больше восьми пустых — отказ с числом",
             в.get("why") == "последние 8 переписок — без единого хода модели; старше — в архиве"
             and в.get("calls") == 0, в)
    м = итог.get("панель молчит", {})
    проверка("опрос не удался — «архив не проверить»",
             м.get("why") == "архив не проверить: панель не ответила", м)

print("тексты отказов — как у телефона:")
kt = ROOT / "phone" / "app" / "src" / "main" / "kotlin" / "ru" / "razrab" / "pult" / "MainActivity.kt"
if not kt.is_file():
    print("  пропуск: нет MainActivity.kt")
else:
    тел = kt.read_text(encoding="utf-8")
    нач = тел.find("private suspend fun чтоВозобновить")
    тел = тел[нач:нач + 2000] if нач >= 0 else ""

    def тексты(src: str, шаблон: str) -> set:
        return {re.sub(шаблон, "N", t) for t in re.findall(r"[\"'`]([^\"'`\n]*(?:переписк|архив)[^\"'`\n]*)[\"'`]", src)}

    пк = тексты(код, r"\$\{[^}]+\}")
    ан = тексты(тел, r"\$\w+")
    проверка("все три отказа совпадают дословно", len(пк) == 3 and пк == ан,
             (sorted(пк), sorted(ан)))

shutil.rmtree(врем, ignore_errors=True)
print(f"\nитого: {ок} прошло, {сбой} провалено")
sys.exit(1 if сбой else 0)
