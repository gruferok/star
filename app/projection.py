"""
Проекция снимка для телефона и разница между проекциями.

Телефону нужны не все поля, а те, что видны на экране: чем занят проект, жива
ли сессия, сколько съедено контекста. Знания, архив, раскладка графа и штат
остаются на ПК — их всё равно негде показать, а весят они больше остального.

Сущности лежат плоской картой с составным идентификатором, а не деревом:
разница по плоской карте считается и применяется в три строки и не зависит от
глубины вложенности. Дерево телефон соберёт сам — по полю `project`.

**Сведение считается здесь, а не на телефоне.** Панель показывает один список
живых сессий (`liveSessions()` в `app/static/index.html`), где транскриптная
сессия и управляющий ею терминал — одна строка. Связывает их не `claude_sid`, а
дерево процессов: у openclaude движок живёт не в том процессе, которым его
завели, и по одному pid своя же сессия выглядит чужой. Дерево — это `pids`,
десятки чисел на сессию, и меняется оно на каждый запуск башни. Гнать его на
телефон значило бы слать разницу каждые пять секунд ради поля, которое телефону
нужно ровно один раз — чтобы поставить сессию рядом с терминалом. Поэтому здесь
сведение уже сделано: у сессии стоит `managed` — ключ её терминала или пусто.
"""
from __future__ import annotations

import cachettl


def _hash(text: str) -> int:
    """
    Тот же хеш строки, каким панель разводит офисы по цветам.

    Списан с `index.html` знак в знак, включая обрезку до 32 бит со знаком
    (`| 0` в JS): цвет проекта без своего оттенка должен совпасть с настольным,
    иначе один и тот же офис на графе и в списке окрашен по-разному.
    """
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
        if h >= 0x80000000:
            h -= 0x100000000
    return abs(h)


def _hsl(deg: int, sat: float, light: float) -> str:
    """HSL в шестнадцатеричный цвет: телефону нужен готовый, он не CSS."""
    c = (1 - abs(2 * light - 1)) * sat
    x = c * (1 - abs((deg / 60.0) % 2 - 1))
    m = light - c / 2
    rgb = [(c, x, 0), (x, c, 0), (0, c, x),
           (0, x, c), (x, 0, c), (c, 0, x)][int(deg / 60) % 6]
    return "#" + "".join(f"{round((v + m) * 255):02x}" for v in rgb)


def color_of(project: dict, groups: list[dict]) -> str:
    """
    Цвет офиса: сперва группа, потом свой оттенок, потом выведенный из пути.

    Порядок тот же, что у `projColor` на ПК, и это не украшение: цветом
    подписан проект в строке сессии, и разойтись он не имеет права — иначе на
    графе офис одного цвета, а в списке другого, и связь между ними теряется
    ровно там, где она и нужна.
    """
    space = project.get("space") or {}
    имя = project.get("grp") or space.get("group")
    if имя:
        for g in groups or []:
            if g.get("name") == имя and g.get("color"):
                return str(g["color"])
    if space.get("accent"):
        return str(space["accent"])
    return _hsl(_hash(project.get("path") or "") % 360, 0.62, 0.58)


def _внутри(cwd: str, корень: str) -> bool:
    низ = (cwd or "").lower().replace("/", "\\").rstrip("\\")
    к = (корень or "").lower().replace("/", "\\").rstrip("\\")
    return bool(к) and (низ == к or низ.startswith(к + "\\"))


def _owner(cwd: str, name: str, offices: list[tuple[str, str]]) -> str:
    """
    Чей это терминал.

    Сверка каталога с корнем строка в строку теряла сессии: оболочку открывают
    не в корне проекта, а там, где идёт работа. Но и один каталог правды не
    даёт — живой случай с этой машины: оболочка запущена в
    `F:\\СТАТЬИ ПОЛЕЗНЫЕ\\WORKER`, а панель числит её за офисом `site`, который
    лежит совсем в другом месте. По каталогу вышел бы «СТАТЬИ ПОЛЕЗНЫЕ» — и
    список на телефоне разошёлся бы с полосой на ПК на ровном месте.

    Поэтому первое слово за именем, которое панель записала при запуске: это
    прямое высказывание о принадлежности, а не вывод из пути. Каталог остаётся
    запасным ходом — для сессий, заведённых до того, как имя стали писать.
    """
    if name:
        по_имени = [p for p, n in offices if n == name]
        if по_имени:
            # Имена офисов не обязаны быть неповторимыми: на этой машине `mob`
            # есть и в `C:\WORKS`, и в корне диска. Из одноимённых берём тот,
            # внутри которого каталог и лежит.
            вложенные = [p for p in по_имени if _внутри(cwd, p)]
            return (вложенные or по_имени)[0]
    лучший = ""
    for p, _ in offices:
        if _внутри(cwd, p) and len(p) > len(лучший):
            лучший = p
    return лучший or cwd


def _карточка_кэша(stats: dict, сейчас: float) -> dict | None:
    """
    Таймер кэша сессии на момент снимка — или None, если считать не из чего.

    `live.py` копит сырые `cache_ttl`/`cache_at`/`ctx_tokens`/`model` в
    `stats.cache`; здесь они одним вызовом `cachettl.оценить` превращаются в
    готовую карточку (осталось, истёк, доплата) — то же самое, что легло бы
    в чат консультанта. Считать на телефоне и на странице заново нечем и
    незачем: у обоих нет доступа к транскрипту, только к этому полю снимка.
    """
    сырое = stats.get("cache")
    if not isinstance(сырое, dict):
        сырое = {}
    return cachettl.оценить(сырое.get("at"), сырое.get("ttl"),
                             сырое.get("ctx") or 0, сырое.get("model") or "",
                             сейчас)


def project(state: dict) -> dict:
    ent: dict[str, dict] = {}
    groups = state.get("groups") or []
    сейчас = state.get("at") or 0.0

    # Живые терминалы понадобятся ещё при разборе проектов — сессия должна
    # узнать свой терминал до того, как попадёт в карту.
    живые = [s for s in (state.get("sessions") or []) if s.get("alive")]

    def терминал_для(pid: int) -> str:
        """
        Чей это процесс.

        Сверяем со всем деревом процессов сессии, а не с одним pid: у
        openclaude движок живёт не в том процессе, которым его завели. Правило
        то же, по которому сводит настольная панель.
        """
        if not pid:
            return ""
        for m in живые:
            if m.get("pid") == pid or pid in (m.get("pids") or []):
                return str(m.get("id") or "")
        return ""

    офисы = [(p.get("path") or "", p.get("name") or "")
             for p in (state.get("projects") or [])]

    for p in state.get("projects") or []:
        path = p.get("path") or ""
        tasks = p.get("tasks") or []
        space = p.get("space") or {}
        ent[f"p:{path}"] = {
            "kind": "project",
            "name": p.get("name") or "",
            "live": bool(p.get("live")),
            "live_sessions": int(p.get("live_sessions") or 0),
            "sessions_total": int(p.get("sessions_total") or 0),
            "label": space.get("label") or "",
            "accent": space.get("accent") or "",
            # Готовый цвет, а не сырьё для него: хеш пути и разбор групп на
            # телефоне — это второе место, где то же правило можно написать
            # по-другому, и однажды оно бы разошлось.
            "color": color_of(p, groups),
            "tasks_open": sum(1 for t in tasks if t.get("status") == "open"),
        }
        for s in p.get("sessions") or []:
            # Признака «жива» у сессии нет и не нужно: `live.py` не кладёт в
            # снимок те, чей процесс уже мёртв (проверка `_pid_alive`), —
            # присутствие здесь и означает жизнь. Состояние человек читает по
            # `status_label` («работает», «ждёт ввода»), а не по булеву флагу.
            stats = s.get("stats") or {}
            ent[f"s:{s.get('sid')}"] = {
                "kind": "session",
                "project": path,
                "name": s.get("name") or "",
                "role": s.get("role") or "",
                "engine": s.get("engine") or "",
                "status": s.get("status") or "",
                "label": s.get("status_label") or "",
                "ctx_pct": s.get("ctx_pct"),
                # Во что обошёлся разговор. Стоит рядом с долей контекста,
                # потому что говорят они о разном: доля — сколько осталось
                # места, цена — сколько уже потрачено.
                "cost": int((stats.get("cost") or {}).get("srv_total") or 0),
                # Таймер продления кэша: готовая карточка или None, если
                # сессия ещё не создавала и не читала кэш вовсе — «нечего
                # показать» и «кэш остыл» это разные состояния, путать нельзя.
                "cache": _карточка_кэша(stats, сейчас),
                "updated": s.get("updated") or 0.0,
                "subagents": len(s.get("subagents") or []),
                # Ключ терминала, если сессия под управлением. Пусто — сессия
                # наблюдаемая: её видно, но подключиться к ней нечем.
                "managed": терминал_для(int(s.get("pid") or 0)),
            }

    # Управляемые сессии — отдельным видом, и вот почему их нельзя смешивать с
    # предыдущими. Живой терминал открывается по `/ws/<id>`, где `id` —
    # супервизорский, а не транскриптный `sid`: по второму панель отвечает
    # отказом. Это два разных пространства имён.
    #
    # Мёртвые не берём вовсе: в снимке их сотни (на этой машине 275 при двух
    # живых), это вся история запусков. Телефону нужны те, куда можно
    # подключиться, а история — по запросу и не в каждом кадре состояния.
    for s in живые:
        cwd = s.get("cwd") or ""
        ent[f"m:{s.get('id')}"] = {
            "kind": "terminal",
            # Каталог оболочки и корень проекта — разные вещи, и раньше здесь
            # лежал первый под именем второго. Теперь оба и каждый под своим.
            "cwd": cwd,
            "project": _owner(cwd, s.get("project") or "", офисы),
            "project_name": s.get("project") or "",
            "engine": s.get("engine") or "",
            "status": s.get("status") or "",
            "claude_sid": s.get("claude_sid") or "",
            "launcher": s.get("launcher") or "",
            "pid": s.get("pid") or 0,
            "started": s.get("created_at") or 0.0,
        }
    # Узлы — сущности верхнего уровня: они не принадлежат проектам и живут
    # дольше сессий. Телефону нужны имя, состояние и очко — карточка узла
    # на нём появится своим экраном, здесь только данные.
    for n in state.get("nodes") or []:
        load = n.get("load") or {}
        bench = n.get("bench") or {}
        ent[f"n:{n.get('id')}"] = {
            "kind": "node",
            "name": n.get("name") or "",
            "platform": n.get("platform") or "",
            "avail": n.get("avail") or "unavailable",
            "reason": n.get("reason") or "",
            "online": bool(n.get("online")),
            "score": bench.get("score"),
            "cpu_pct": load.get("cpu_pct"),
            "mem_free_mb": load.get("mem_free_mb"),
            "battery_pct": load.get("battery_pct"),
            "jobs": len(n.get("jobs") or []),
        }
    # Задачи узлов — тоже верхнего уровня: телефону нужны имя, узел и статус,
    # чтобы показать «что крутится» без карточки.
    for j in state.get("jobs") or []:
        ent[f"j:{j.get('id')}"] = {
            "kind": "job", "name": j.get("name") or "", "node": j.get("node") or "",
            "status": j.get("status") or "", "outcome": j.get("outcome"),
            "started_at": j.get("started_at"), "finished_at": j.get("finished_at"), "wall_s": j.get("wall_s"),
        }
    # Лимиты — отдельным полем, не сущностью: они общие на аккаунт, и ни к
    # проекту, ни к сессии не привязаны. Телефону они нужны так же, как ПК:
    # это единственный ответ на вопрос «сколько ещё можно работать».
    return {"at": state.get("at") or 0.0, "ent": ent,
            "limits": state.get("limits") or {}}


def diff(old: dict, new: dict) -> dict:
    """
    Что изменилось с прошлого раза.

    Сравнение целыми сущностями, а не по полям: сущность мелкая, а разбор по
    полям дал бы выигрыш в байтах ценой разбирательств «почему на телефоне
    половина старая».
    """
    a, b = old.get("ent") or {}, new.get("ent") or {}
    return {
        "at": new.get("at") or 0.0,
        "upd": {k: v for k, v in b.items() if a.get(k) != v},
        "del": [k for k in a if k not in b],
        # Лимиты едут целиком, а не разницей: это десяток чисел, экономить на
        # них нечего, а показать на телефоне устаревший процент — значит
        # соврать ровно там, где по нему принимают решение.
        "limits": new.get("limits") or {},
    }


def apply(base: dict, delta: dict) -> dict:
    ent = dict(base.get("ent") or {})
    ent.update(delta.get("upd") or {})
    for k in delta.get("del") or []:
        ent.pop(k, None)
    return {"at": delta.get("at") or 0.0, "ent": ent,
            "limits": delta.get("limits") or base.get("limits") or {}}
