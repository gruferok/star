#!/usr/bin/env python3
"""
MCP-сервер Арены Агентов (Agent Arena MCP Server).
"""
from __future__ import annotations

import json
import os
import random
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AGENTS = 16
QUICK_AGENTS = 8
DEFAULT_WAVE = 10
ROOT_DIR = ".arena"
LATEST = "LATEST"
STATE_FILE = "arena.json"

WEIGHTS = (
    ("correctness", 30),
    ("completeness", 25),
    ("specificity", 15),
    ("robustness", 20),
    ("clarity", 10),
)

STRATEGIES_DATA = {
    "reasoning": [
        {"id": "first-principles", "name": "First principles", "how": "Strip the task down to the facts and requirements nobody can argue with. Rebuild the answer from those alone."},
        {"id": "inversion", "name": "Inversion", "how": "Ask what would make this answer fail. List every way, then build the answer that makes each failure impossible."},
        {"id": "adversarial", "name": "Adversarial", "how": "Picture the harshest expert reviewer trying to tear the answer apart. Write their attacks down first and build backwards."},
        {"id": "constraint-first", "name": "Constraint first", "how": "List every hard constraint: time, budget, tools, format. Solve strictly inside that box."},
        {"id": "decomposition", "name": "Decomposition", "how": "Break the task into independent sub-problems. Solve each completely, then integrate and test seams."},
        {"id": "evidence-first", "name": "Evidence first", "how": "Ground every claim in checkable facts: task text, files, numbers. Anything uncheckable is an assumption."},
    ],
    "workflows": [
        {"id": "draft-critique-rewrite", "name": "Draft, critique, rewrite", "how": "Write a complete first draft. Critique it line by line against the task. Rewrite from scratch."},
        {"id": "test-first", "name": "Test first", "how": "Write acceptance criteria / tests first, then write the answer and run every check against it."},
        {"id": "smallest-version-first", "name": "Smallest version first", "how": "Produce the smallest complete working version, then extend it step by step."},
        {"id": "build-then-break", "name": "Build, then break", "how": "Build the answer, throw hostile inputs at it, and patch every break."},
    ],
    "strategies": [
        {"id": "simplest", "name": "Simplest thing that works", "how": "Pick the least complicated answer that fully does the job."},
        {"id": "maximal-rigour", "name": "Maximal rigour", "how": "Be exhaustive and exact. Check every step, verify every claim."},
        {"id": "edge-cases-first", "name": "Edge cases first", "how": "Hunt failure modes and weird inputs first, design around surviving them."},
        {"id": "clarity", "name": "Clarity above all", "how": "Plain words, obvious structure, easiest answer to read and act on."},
    ]
}

DEFAULT_RUBRIC = """# Agent Arena Scoring Rubric
Score each solution from 0 to 10 across five weighted dimensions:
1. correctness (30%): Does it solve the task accurately without bugs?
2. completeness (25%): Does it cover all requirements and constraints?
3. specificity (15%): Are there concrete details, code, paths, and values?
4. robustness (20%): Does it handle edge cases and failure modes?
5. clarity (10%): Is it well-structured and easy to understand?
"""


class ArenaError(Exception):
    pass


def load_strategies():
    return STRATEGIES_DATA


def combo_count(data):
    return len(data["reasoning"]) * len(data["workflows"]) * len(data["strategies"])


def agent_ids(n):
    width = max(3, len(str(n)))
    return ["a%0*d" % (width, i) for i in range(1, n + 1)]


def bracket_sizes(n):
    sizes = [n]
    while sizes[-1] > 1:
        sizes.append((sizes[-1] + 1) // 2)
    return sizes


def deal(n, seed, data):
    R, W, S = len(data["reasoning"]), len(data["workflows"]), len(data["strategies"])
    total = R * W * S
    if n < 1 or n > total:
        raise ArenaError("can deal between 1 and %d cards, not %d" % (total, n))
    rng = random.Random("arena-deal:%s" % seed)
    pr, pw, ps = list(range(R)), list(range(W)), list(range(S))
    rng.shuffle(pr)
    rng.shuffle(pw)
    rng.shuffle(ps)
    triples = []
    for i in range(n):
        r = pr[i % R]
        w = pw[(i + i // max(1, R)) % W]
        s = ps[i % S]
        triples.append((r, w, s))
    rng.shuffle(triples)
    return triples


def spawn_out(d, aid):
    return os.path.join(d, "r0", aid + ".md")


def new_state(n, seed, data, run_dir, wave=DEFAULT_WAVE, has_baseline=False):
    run_dir = os.path.abspath(run_dir)
    ids = agent_ids(n)
    agents = {}
    for aid, (r, w, s) in zip(ids, deal(n, seed, data)):
        agents[aid] = {
            "card": {
                "reasoning": dict(data["reasoning"][r]),
                "workflow": dict(data["workflows"][w]),
                "strategy": dict(data["strategies"][s]),
            },
            "solution": spawn_out(run_dir, aid),
            "alive": True,
            "eliminated_in": None,
            "eliminated_by": None,
            "byes": 0,
        }
    state = {
        "version": 1,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "seed": seed,
        "agents_n": n,
        "cards_available": combo_count(data),
        "wave": wave,
        "dir": run_dir,
        "has_baseline": bool(has_baseline),
        "agents": agents,
        "rounds": [],
        "champion": None,
        "final": None,
    }
    open_round(state, ids)
    return state


def pair_round(state, rnd, alive):
    agents = state["agents"]
    rng = random.Random("arena-pair:%s:%d" % (state["seed"], rnd))
    pool = sorted(alive)
    rng.shuffle(pool)
    bye = None
    if len(pool) % 2:
        fewest = min(agents[a]["byes"] for a in pool)
        bye = next(a for a in pool if agents[a]["byes"] == fewest)
        pool.remove(bye)
    width = max(2, len(str(len(pool) // 2)))
    matches = []
    while pool:
        a = pool.pop(0)
        b = pool.pop(0)
        if rng.random() < 0.5:
            a, b = b, a
        matches.append({
            "id": "r%d-m%0*d" % (rnd, width, len(matches) + 1),
            "a": a, "b": b,
            "winner": None, "loser": None, "reason": None,
            "survived": [], "scores": None, "source": None,
        })
    return matches, bye


def open_round(state, alive):
    alive = sorted(alive)
    if len(alive) == 1:
        state["champion"] = alive[0]
        return None
    rnd = len(state["rounds"]) + 1
    matches, bye = pair_round(state, rnd, alive)
    rd = {"n": rnd, "alive": alive, "matches": matches, "bye": bye, "closed": False}
    state["rounds"].append(rd)
    return rd


def current_round(state):
    if state["champion"] or not state["rounds"]:
        return None
    rd = state["rounds"][-1]
    return None if rd["closed"] else rd


def find_match(state, mid):
    rd = current_round(state)
    if rd is None:
        raise ArenaError("no round is open")
    raw = str(mid).strip().lower()
    for m in rd["matches"]:
        if m["id"] == raw:
            return rd, m
    raise ArenaError("no match '%s'" % mid)


def record(state, mid, winner, reason=None, survived=None, scores=None, source="manual"):
    rd, m = find_match(state, mid)
    if winner not in (m["a"], m["b"]):
        raise ArenaError("winner not in match")
    m["winner"] = winner
    m["loser"] = m["b"] if winner == m["a"] else m["a"]
    m["reason"] = reason or None
    m["survived"] = list(survived or [])
    m["scores"] = scores
    m["source"] = source
    return m


def advance(state):
    rd = current_round(state)
    if rd is None:
        raise ArenaError("no round is open")
    survivors = []
    for m in rd["matches"]:
        if not m["winner"]:
            raise ArenaError("match %s has no winner" % m["id"])
        loser = state["agents"][m["loser"]]
        loser["alive"] = False
        loser["eliminated_in"] = rd["n"]
        loser["eliminated_by"] = m["winner"]
        survivors.append(m["winner"])
    if rd["bye"]:
        state["agents"][rd["bye"]]["byes"] += 1
        survivors.append(rd["bye"])
    rd["closed"] = True
    open_round(state, survivors)
    return survivors


def run_dir_from(dir_path=None):
    if dir_path:
        return os.path.abspath(dir_path)
    latest = os.path.join(ROOT_DIR, LATEST)
    if os.path.isfile(latest):
        with open(latest, encoding="utf-8") as fh:
            return fh.read().strip()
    raise ArenaError("no arena run active. Initialize first.")


def load_state(dir_path=None):
    d = run_dir_from(dir_path)
    path = os.path.join(d, STATE_FILE)
    if not os.path.isfile(path):
        raise ArenaError("no arena.json in %s" % d)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save_state(state):
    path = os.path.join(state["dir"], STATE_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, path)


def t_init(args: dict) -> str:
    n = int(args.get("agents") or QUICK_AGENTS)
    task = str(args.get("task") or "").strip()
    if not task:
        return "Ошибка: задача (task) не задана."
    seed = int(args.get("seed") or random.SystemRandom().randrange(1, 1000000))
    wave = int(args.get("wave") or DEFAULT_WAVE)

    d = os.path.abspath(os.path.join(ROOT_DIR, f"run-{time.strftime('%Y%m%d-%H%M%S')}-s{seed}"))
    os.makedirs(d, exist_ok=True)

    with open(os.path.join(d, "task.md"), "w", encoding="utf-8") as fh:
        fh.write(task + "\n")
    with open(os.path.join(d, "rubric.md"), "w", encoding="utf-8") as fh:
        fh.write(DEFAULT_RUBRIC)

    data = load_strategies()
    state = new_state(n, seed, data, d, wave=wave)
    save_state(state)

    os.makedirs(ROOT_DIR, exist_ok=True)
    with open(os.path.join(ROOT_DIR, LATEST), "w", encoding="utf-8") as fh:
        fh.write(d + "\n")

    total_rounds = len(bracket_sizes(n)) - 1
    return (f"Арена успешно инициализирована!\n"
            f"Директория: {d}\n"
            f"Агентов: {n}, Раундов: {total_rounds}, Сид: {seed}\n"
            f"Используйте agent_arena_status или agent_arena_pairings для продолжения.")


def t_status(args: dict) -> str:
    try:
        state = load_state(args.get("dir"))
    except Exception as e:
        return f"Ошибка загрузки состояния арены: {e}"

    alive = [a for a, v in state["agents"].items() if v["alive"]]
    rounds_info = []
    for rd in state["rounds"]:
        recorded = sum(1 for m in rd["matches"] if m["winner"])
        rounds_info.append(f"Раунд {rd['n']}: живых {len(rd['alive'])}, матчей {len(rd['matches'])}, записано {recorded}/{len(rd['matches'])}")

    return (f"Статус арены ({state['dir']}):\n"
            f"Всего агентов: {state['agents_n']}, Сид: {state['seed']}\n"
            f"Живых сейчас: {len(alive)}\n"
            f"Чемпион: {state['champion'] or 'ещё не определен'}\n"
            f"Прогресс раундов:\n" + "\n".join(rounds_info))


def t_pairings(args: dict) -> str:
    try:
        state = load_state(args.get("dir"))
    except Exception as e:
        return f"Ошибка: {e}"
    rd = current_round(state)
    if not rd:
        if state["champion"]:
            return f"Турнир завершен! Чемпион: {state['champion']}"
        return "Нет активного раунда."

    lines = [f"Пары раунда {rd['n']} (бай: {rd['bye'] or 'нет'}):"]
    agents = state["agents"]
    for m in rd["matches"]:
        ra = agents[m["a"]]["card"]["reasoning"]["name"]
        rb = agents[m["b"]]["card"]["reasoning"]["name"]
        res = f"победитель: {m['winner']}" if m["winner"] else "бой идет"
        lines.append(f"  {m['id']}: {m['a']} ({ra}) vs {m['b']} ({rb}) -> {res}")
    return "\n".join(lines)


def t_record(args: dict) -> str:
    try:
        state = load_state(args.get("dir"))
        m = record(state, args["match_id"], args["winner_id"], reason=args.get("reason"))
        save_state(state)
        return f"Матч {m['id']} записан: победил {m['winner']} (проиграл {m['loser']})."
    except Exception as e:
        return f"Ошибка записи матча: {e}"


def t_advance(args: dict) -> str:
    try:
        state = load_state(args.get("dir"))
        survivors = advance(state)
        save_state(state)
        if state["champion"]:
            return f"Раунд закрыт. Турнир завершен! Опубликован чемпион: {state['champion']}"
        rd = current_round(state)
        return f"Раунд закрыт. Прошло дальше: {len(survivors)}. Открыт раунд {rd['n']} с {len(rd['matches'])} матчами."
    except Exception as e:
        return f"Ошибка продвижения раунда: {e}"


def t_winner(args: dict) -> str:
    try:
        state = load_state(args.get("dir"))
    except Exception as e:
        return f"Ошибка: {e}"
    champ = state["champion"]
    if not champ:
        return "Чемпион еще не определен."
    agent = state["agents"][champ]
    card = agent["card"]
    card_str = f"{card['reasoning']['name']} + {card['workflow']['name']} + {card['strategy']['name']}"
    return (f"🏆 ЧЕМПИОН АРЕНЫ: {champ}\n"
            f"Стратегия: {card_str}\n"
            f"Файл решения: {agent['solution']}\n"
            f"Всего агентов в турнире: {state['agents_n']}")


TOOLS = [
    {
        "name": "agent_arena_init",
        "description": "[ТОЛЬКО ПО ПРЯМОМУ ЗАПРОСУ ПОЛЬЗОВАТЕЛЯ] Инициализировать новый турнир арены агентов.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "Задача для решения турниром"},
                "agents": {"type": "integer", "description": "Количество агентов"},
                "seed": {"type": "integer", "description": "Сид"}
            },
            "required": ["task"]
        },
        "fn": t_init,
    },
    {
        "name": "agent_arena_status",
        "description": "[ТОЛЬКО ПО ПРЯМОМУ ЗАПРОСУ ПОЛЬЗОВАТЕЛЯ] Показать текущий статус турнира.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Директория"}
            }
        },
        "fn": t_status,
    },
    {
        "name": "agent_arena_pairings",
        "description": "[ТОЛЬКО ПО ПРЯМОМУ ЗАПРОСУ ПОЛЬЗОВАТЕЛЯ] Показать пары текущего раунда.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Директория"}
            }
        },
        "fn": t_pairings,
    },
    {
        "name": "agent_arena_record",
        "description": "[ТОЛЬКО ПО ПРЯМОМУ ЗАПРОСУ ПОЛЬЗОВАТЕЛЯ] Записать результат матча.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "match_id": {"type": "string", "description": "ID матча"},
                "winner_id": {"type": "string", "description": "ID победителя"},
                "reason": {"type": "string", "description": "Причина"},
                "dir": {"type": "string", "description": "Директория"}
            },
            "required": ["match_id", "winner_id"]
        },
        "fn": t_record,
    },
    {
        "name": "agent_arena_advance",
        "description": "[ТОЛЬКО ПО ПРЯМОМУ ЗАПРОСУ ПОЛЬЗОВАТЕЛЯ] Закрыть раунд и запустить следующий.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Директория"}
            }
        },
        "fn": t_advance,
    },
    {
        "name": "agent_arena_winner",
        "description": "[ТОЛЬКО ПО ПРЯМОМУ ЗАПРОСУ ПОЛЬЗОВАТЕЛЯ] Получить информацию о чемпионе.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Директория"}
            }
        },
        "fn": t_winner,
    },
]

BY_NAME = {t["name"]: t for t in TOOLS}
_write = threading.Lock()


def reply(msg: dict) -> None:
    line = json.dumps(msg, ensure_ascii=False) + "\n"
    with _write:
        sys.stdout.write(line)
        sys.stdout.flush()


def run_tool(tool: dict, rid, arguments: dict) -> None:
    try:
        text = tool["fn"](arguments)
        reply({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "content": [{"type": "text", "text": text}]
            }
        })
    except Exception as exc:
        reply({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "content": [{"type": "text", "text": f"Ошибка арены: {exc}"}],
                "isError": True
            }
        })


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", newline="")
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass

    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        method = req.get("method")
        rid = req.get("id")

        if method == "initialize":
            reply({
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "agent_arena", "version": "1.0.0"}
                }
            })
        elif method == "notifications/initialized":
            pass
        elif method == "tools/list":
            reply({
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "tools": [{k_: t[k_] for k_ in ("name", "description", "inputSchema")} for t in TOOLS]
                }
            })
        elif method == "tools/call":
            params = req.get("params") or {}
            tool = BY_NAME.get(params.get("name"))
            if tool is None:
                reply({
                    "jsonrpc": "2.0",
                    "id": rid,
                    "error": {"code": -32602, "message": "нет такого инструмента"}
                })
                continue
            threading.Thread(
                target=run_tool,
                args=(tool, rid, params.get("arguments") or {}),
                daemon=True
            ).start()
        elif rid is not None:
            reply({"jsonrpc": "2.0", "id": rid, "result": {}})


if __name__ == "__main__":
    main()
