"""
Ограничения узла с панели: каталог правил, проверка частичной политики,
вид для страницы `/nodes-policy` и ручки `GET|PATCH /api/nodes/{id}/policy`.

До 25.09 политика узла правилась только в `uzel.toml` на устройстве, панель
её показывала. Человек пересмотрел это («сними ограничения и сделай
страницу, где их можно опционально выключать»): теперь панель шлёт узлу
`policy.set` с частичной политикой, узел проверяет, пишет `uzel.toml` и
применяет живьём, отвечает `policy.applied` или `policy.refused`
(`Registry.set_policy` в `app/nodes.py`). Узел — последняя инстанция; панель
проверяет то же самое заранее, чтобы страница получала отказ сразу и знала
границы полей. Границы и тексты отказов у обеих сторон одни — договор в
`tools/fixtures/nodes/policy_set.json`, его гоняют и Go-тест
(`uzel/internal/config/policy_test.go`), и `tools/check_nodes_policy.py`.

Роль `shell` (`[roles]` в `uzel.toml`) отсюда не переключается никогда: это
доверие хозяина устройства, а не панели (docs/nodes.md §11 п. 16).

Модуль нижнего уровня: `nodes.py` берёт отсюда каталог для снимка, сервер
зовёт `подключить`. Сам он ни `nodes`, ни `server` не импортирует.
"""
from __future__ import annotations

import json
import math
from typing import Any, Callable

FEATURE = "policy.set"   # строка в caps.features узла, умеющего policy.set
TIMEOUT = 10.0           # ждать policy.applied не дольше, секунд

SHELL_REFUSAL = ("роль shell с панели не переключается — доверие хозяина устройства: "
                 "uzel.toml → [roles] shell (docs/nodes.md §11 п. 16)")

# Ключ → (вид, низ, верх). Верх None — память устройства (mem_total_mb):
# потолок и резерв больше неё — опечатка, а снятие потолка — ровно вся
# память. Те же числа, что в uzel/internal/config/policy.go (PolicyRules).
KEYS: dict[str, tuple[str, float, float | None]] = {
    "idle_after_s":        ("int", 0, 86400),
    "pause_on_busy":       ("bool", 0, 0),
    "kill_after_paused_s": ("int", 0, 7 * 86400),
    "cpu_cap_percent":     ("int", 1, 100),
    "mem_cap_mb":          ("int", 256, None),
    "mem_reserve_mb":      ("int", 0, None),
    "disk_cap_mb":         ("int", 0, 100_000_000),
    "max_jobs":            ("int", 1, 64),
    "allow_metered":       ("bool", 0, 0),
    "require_charging":    ("bool", 0, 0),
    "min_battery_pct":     ("int", 0, 100),
    "max_temp_c":          ("float", 20, 150),
    "busy_load":           ("float", 0.05, 1),
    "busy_on_fullscreen":  ("bool", 0, 0),
    "busy_on_input":       ("bool", 0, 0),
}

PC = ("windows", "linux", "darwin")
ALL = ("windows", "linux", "darwin", "android")

# Строки страницы. off — чем правило выключается: число, True/False или
# «mem_total»/«threads» (считается по инвентарю узла). Платформы — где
# правило вообще срабатывает: сигнал полного экрана есть только у Windows,
# батарея и температура приходят только от оболочки телефона, нагрузка
# сервера — только у Linux без экрана. Правило, которому на платформе нечем
# сработать, страница не показывает — его «включено» ничего бы не значило.
RULES: list[dict[str, Any]] = [
    {"key": "pause_on_busy", "title": "Пауза при занятости", "platforms": ALL, "off": False,
     "protects": "Хозяин занят (ввод, полный экран, экран телефона, чужая нагрузка сервера) — идущие задачи "
                 "замораживаются и продолжают, когда он уйдёт. Выключено — задачи работают под хозяином; "
                 "новые всё равно не стартуют, пока узел не свободен."},
    {"key": "idle_after_s", "title": "Тишина ввода перед стартом", "platforms": PC, "off": 0, "unit": "с",
     "protects": "Столько секунд без мыши и клавиатуры, прежде чем узел сочтут свободным. До того он "
                 "«уступает»: новых задач не берёт, идущим режет CPU вдвое. Выключено (0) — свободен "
                 "сразу после последнего нажатия."},
    {"key": "busy_on_input", "title": "Ввод → занят", "platforms": PC, "off": False,
     "protects": "Нажатие или движение мыши в последнюю секунду — узел «занят» (и пауза задач, если "
                 "действует пауза при занятости). Выключено — ввод задачи не останавливает."},
    {"key": "busy_on_fullscreen", "title": "Полноэкранное → занят", "platforms": ("windows",), "off": False,
     "protects": "Игра, презентация, видео во весь экран — узел «занят». Выключено — полный экран "
                 "задачам не мешает."},
    {"key": "mem_reserve_mb", "title": "Запас памяти хозяину", "platforms": ALL, "off": 0, "unit": "МБ",
     "protects": "Свободной памяти меньше — узел «недоступен»: новые задачи не идут, а самая большая "
                 "идущая снимается сразу (evicted). Выключено (0) — хозяину запаса не оставляют."},
    {"key": "mem_cap_mb", "title": "Потолок памяти задач", "platforms": ALL, "off": "mem_total", "unit": "МБ",
     "protects": "Сколько памяти в сумме могут держать задачи узла; просьба задачи выше — урезается. "
                 "Выключено — вся память устройства. Действует на новые задачи: идущая держит свой потолок."},
    {"key": "cpu_cap_percent", "title": "Потолок CPU", "platforms": ALL, "off": 100, "unit": "%",
     "protects": "Доля всех ядер на все задачи разом — делится между идущими, при «уступает» вдвое. "
                 "Выключено — 100 %. Идущим задачам применяется сразу."},
    {"key": "max_jobs", "title": "Задач одновременно", "platforms": ALL, "off": "threads",
     "protects": "Сколько задач узел берёт сразу. Выключено — по числу потоков: больше задач, чем потоков, "
                 "только толкаются. Идущие сверх нового числа доработают."},
    {"key": "kill_after_paused_s", "title": "Снятие после долгой паузы", "platforms": ALL, "off": 0, "unit": "с",
     "protects": "Переставляемая (preemptible) задача, простоявшая на паузе по занятости дольше этого, "
                 "снимается и уходит на другой узел. Выключено (0) — ждёт сколько угодно."},
    {"key": "require_charging", "title": "Только на зарядке", "platforms": ("android", "darwin"), "off": False,
     "protects": "Не на зарядке — узел «недоступен», батарею задачами не сажают. Выключено — работает и от батареи."},
    {"key": "min_battery_pct", "title": "Нижний заряд батареи", "platforms": ("android",), "off": 0, "unit": "%",
     "protects": "Заряд ниже — узел «недоступен». Выключено (0) — до разряда."},
    {"key": "max_temp_c", "title": "Предел температуры", "platforms": ("android",), "off": 150, "unit": "°C",
     "protects": "Горячее — узел «недоступен», чтобы не жечь телефон. Выключено — 150 °C, не срабатывает."},
    {"key": "allow_metered", "title": "Не в мобильной сети", "platforms": ("android",), "off": True,
     "protects": "В метрированной сети (мобильный интернет) узел «недоступен»: наборы и снимки съели бы "
                 "трафик. Выключено — работает и в ней."},
    {"key": "busy_load", "title": "Нагрузка сервера", "platforms": ("linux",), "off": 1, "unit": "доля",
     "protects": "Сервер без экрана: чужая нагрузка выше этой доли всех ядер — узел «занят». "
                 "Выключено — 1.0, не срабатывает."},
]
RULE_OF = {r["key"]: r for r in RULES}


# --- проверка ------------------------------------------------------------


def _num(v: float) -> str:
    """Число как у Go (strconv 'f', -1): 16384, 0.05, -1."""
    f = float(v)
    return str(int(f)) if f == int(f) else repr(f)


def bounds(key: str, total_mb: int | None) -> tuple[float, float]:
    kind, lo, hi = KEYS[key]
    if hi is None:
        hi = float(total_mb) if total_mb and total_mb > 0 else float(1 << 20)
    return float(lo), float(hi)


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def apply_patch(base: dict, patch, total_mb: int | None) -> tuple[dict, list[str], list[str]]:
    """
    Частичная политика поверх base — так же, как `config.PatchPolicy` узла:
    всё или ничего, причины по ключам в алфавитном порядке. Возвращает
    (политика, сменившиеся ключи, ошибки); при ошибках политика — base.
    """
    if not isinstance(patch, dict):
        return dict(base), [], ["политика — не словарь ключ → значение"]
    errors: list[str] = []
    vals: dict[str, Any] = {}
    shell_said = False
    for k in sorted(patch):
        v = patch[k]
        if k in ("roles", "shell") or k.startswith("roles."):
            if not shell_said:
                errors.append(SHELL_REFUSAL)
                shell_said = True
            continue
        if k not in KEYS:
            errors.append(f"незнакомый ключ «{k}»")
            continue
        kind = KEYS[k][0]
        shown = json.dumps(v, ensure_ascii=False)
        if kind == "bool":
            if not isinstance(v, bool):
                errors.append(f"{k}: нужно true или false, пришло {shown}")
                continue
            vals[k] = v
            continue
        if not _is_num(v) or not math.isfinite(float(v)):
            errors.append(f"{k}: нужно {'целое число' if kind == 'int' else 'число'}, пришло {shown}")
            continue
        if kind == "int" and float(v) != int(v):
            errors.append(f"{k}: нужно целое число, пришло {shown}")
            continue
        lo, hi = bounds(k, total_mb)
        if not lo <= float(v) <= hi:
            errors.append(f"{k}: {_num(v)} вне границ {_num(lo)}…{_num(hi)}")
            continue
        vals[k] = int(v) if kind == "int" else float(v)
    if errors:
        return dict(base), [], errors
    out = {**base, **vals}
    changed = sorted(k for k in vals if not _same(base.get(k), out[k]))
    return out, changed, []


def _same(a, b) -> bool:
    """Равенство значений политики: 45 и 45.0 — одно, True и 1 — разное."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if _is_num(a) and _is_num(b):
        return float(a) == float(b)
    return a == b


def check_patch(patch, total_mb: int | None) -> list[str]:
    """Только ошибки — для ручки: узлу уходит ровно присланное."""
    return apply_patch({}, patch, total_mb)[2]


# --- каталог для страницы, снимка и nodes_list ---------------------------


def off_value(rule: dict, inv: dict):
    off = rule["off"]
    if off == "mem_total":
        return int(inv.get("mem_total_mb") or 0) or None
    if off == "threads":
        t = int(inv.get("threads") or 0)
        return min(64, max(1, t)) if t else None
    return off


def is_active(rule: dict, value, inv: dict) -> bool | None:
    """Действует ли правило при этом значении; None — значения нет."""
    if value is None:
        return None
    off = off_value(rule, inv)
    if isinstance(rule["off"], bool):
        return bool(value) != rule["off"]
    if off is None:
        return True
    if rule["off"] in ("mem_total", "threads") or (_is_num(off) and off > 0):
        return float(value) < float(off)       # выключено — «максимум»
    return float(value) != float(off)          # выключено — ноль


def applicable(platform: str) -> list[dict]:
    """Правила платформы; платформа неизвестна (узел ещё не сказал hello) — общие."""
    if platform in ALL:
        return [r for r in RULES if platform in r["platforms"]]
    return [r for r in RULES if r["platforms"] == ALL]


def off_titles(policy: dict, platform: str, inv: dict) -> list[str]:
    """Названия выключенных правил — строка в снимке, карточке и nodes_list."""
    out = []
    for r in applicable(platform):
        if r["key"] in (policy or {}) and is_active(r, policy[r["key"]], inv or {}) is False:
            out.append(r["title"])
    return out


def editable(node: dict) -> tuple[bool, str]:
    """Можно ли править сейчас и почему нет (текст для страницы и ответа 409)."""
    name = node.get("name") or node.get("id")
    if not node.get("online"):
        return False, (f"узел «{name}» не на связи: ограничения меняются только у живого узла "
                       f"(или руками в uzel.toml на устройстве, с перезапуском узла)")
    if FEATURE not in ((node.get("caps") or {}).get("features") or []):
        ver = (node.get("inventory") or {}).get("version") or "?"
        return False, (f"узел «{name}» (версия {ver}) не поддерживает правку ограничений с панели — "
                       f"нужна сборка узла с policy.set (25.09 или новее); обновить: "
                       f"tools/uzel_deploy_rimma.py --update или tools/nodes_install.py --update-node")
    return True, ""


def view(node: dict, defaults: dict | None) -> dict:
    """Всё, что нужно странице об одном узле: состояние, правила, умолчания."""
    inv, pol = node.get("inventory") or {}, node.get("policy") or {}
    ok, why = editable(node)
    rules = []
    for r in applicable(node.get("platform") or ""):
        kind, lo, hi = KEYS[r["key"]][0], *bounds(r["key"], inv.get("mem_total_mb"))
        v = pol.get(r["key"])
        rules.append({"key": r["key"], "title": r["title"], "protects": r["protects"], "kind": kind,
                      "unit": r.get("unit", ""), "min": lo, "max": hi, "off": off_value(r, inv),
                      "value": v, "active": is_active(r, v, inv),
                      "default": (defaults or {}).get(r["key"])})
    return {"node": {k: node.get(k) for k in ("id", "name", "status", "online", "platform", "arch",
                                               "avail", "reason", "room_mb")}
            | {"version": inv.get("version"), "host": inv.get("host"),
               "mem_total_mb": inv.get("mem_total_mb"), "threads": inv.get("threads")},
            "policy": pol, "defaults": defaults or None, "editable": ok, "why": why,
            "shell": "shell" in ((node.get("caps") or {}).get("packs") or []),
            "rules": rules, "off": off_titles(pol, node.get("platform") or "", inv)}


# --- ручки --------------------------------------------------------------


def подключить(app, *, reg, require_token: Callable, page: Callable | None = None) -> None:
    """
    Завести страницу `/nodes-policy` и ручки `GET|PATCH /api/nodes/{nid}/policy`.

    `reg` — `nodes.Registry` (снимок узлов, `set_policy`, умолчания живого
    узла из его hello). Правка — только у живого узла, умеющего policy.set;
    иначе честный отказ 409, а не молчаливый успех.
    """
    from fastapi import Body, Depends, HTTPException
    from fastapi.responses import JSONResponse

    def _node(nid: str) -> dict:
        for n in reg.snapshot():
            if n["id"] == nid:
                return n
        raise HTTPException(404, "нет такого узла")

    def _defaults(nid: str) -> dict | None:
        link = reg.links.get(nid)
        return (getattr(link, "policy_defaults", None) or None) if link else None

    if page is not None:
        @app.get("/nodes-policy")
        async def nodes_policy_page():
            """Отдельная страница ограничений узлов; токен — из адреса, как у карты."""
            return page("nodes-policy.html")

    @app.get("/api/nodes/{nid}/policy", dependencies=[Depends(require_token)])
    async def nodes_policy_get(nid: str) -> JSONResponse:
        return JSONResponse(view(_node(nid), _defaults(nid)))

    @app.patch("/api/nodes/{nid}/policy", dependencies=[Depends(require_token)])
    async def nodes_policy_set(nid: str, body: dict = Body(...)) -> JSONResponse:
        node = _node(nid)
        patch = body.get("policy") if isinstance(body, dict) else None
        if not isinstance(patch, dict) or not patch:
            raise HTTPException(400, "нужно {\"policy\": {ключ: значение, …}} хотя бы с одним ключом")
        errors = check_patch(patch, (node.get("inventory") or {}).get("mem_total_mb"))
        if errors:
            raise HTTPException(400, "; ".join(errors))
        ok, why = editable(node)
        if not ok:
            raise HTTPException(409, why)
        res = await reg.set_policy(nid, patch, TIMEOUT)
        name = node["name"]
        if not res.get("ok"):
            kind = res.get("why")
            if kind == "refused":
                raise HTTPException(400, f"узел «{name}» отказал: {res.get('reason')}")
            if kind == "timeout":
                raise HTTPException(504, f"узел «{name}» не ответил на policy.set за {TIMEOUT:.0f} с — "
                                         f"применено ли, покажет обновление страницы")
            if kind == "unsupported":
                raise HTTPException(409, editable({**node, "caps": {}})[1])
            raise HTTPException(409, f"узел «{name}»: {res.get('reason') or 'связь оборвалась'}")
        return JSONResponse({"ok": True, "changed": res.get("changed") or [], "policy": res.get("policy") or {},
                             "view": view(_node(nid), _defaults(nid))})
