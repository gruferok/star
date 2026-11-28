"""
Хранилище состояния control plane.

Единственный источник правды и контракт между процессами: супервизор пишет
жизненный цикл сессий, коллектор — события хуков и срезы телеметрии, UI и
движок политик только читают. Поэтому здесь нет ничего, кроме схемы и
примитивов доступа: любая логика, попавшая сюда, свяжет компоненты между
собой в обход контракта.
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterable

import limits as limits_mod

DB_PATH = Path(__file__).parent.parent / "state.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id           TEXT PRIMARY KEY,
    project      TEXT NOT NULL,
    cwd          TEXT NOT NULL,
    kind         TEXT NOT NULL,          -- managed | observed
    status       TEXT NOT NULL,          -- starting | running | exited
    claude_sid   TEXT,                   -- session_id, каким его знает сам Claude Code
    pid          INTEGER,
    created_at   REAL NOT NULL,
    ended_at     REAL,
    exit_code    INTEGER
);

CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    source     TEXT NOT NULL,            -- supervisor | hook | statusline
    kind       TEXT NOT NULL,
    payload    TEXT NOT NULL,            -- JSON
    at         REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS metrics (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL,
    ctx_pct       REAL,
    ctx_size      INTEGER,
    limit_5h_pct  REAL,
    limit_5h_reset REAL,
    limit_7d_pct  REAL,
    limit_7d_reset REAL,
    -- Понедельное помодельное окно (Fable). Строка состояния его не шлёт:
    -- её контракт знает только five_hour и seven_day. Сюда его кладёт
    -- отдельный поллер панели, читающий кэш ответа на `/usage`.
    limit_fable_pct REAL,
    limit_fable_reset REAL,
    cost_usd      REAL,
    model         TEXT,
    at            REAL NOT NULL
);

-- Пользовательская разметка проектов. Сами проекты не хранятся: они
-- обнаруживаются заново на каждом опросе (discovery.py), а здесь лежит
-- только то, что обнаружением не выводится — решения пользователя.
CREATE TABLE IF NOT EXISTS project_prefs (
    path      TEXT PRIMARY KEY COLLATE NOCASE,
    favorite  INTEGER NOT NULL DEFAULT 0,
    hidden    INTEGER NOT NULL DEFAULT 0,
    rank      INTEGER NOT NULL DEFAULT 0,      -- приоритет для будущих политик
    tags      TEXT NOT NULL DEFAULT '',
    note      TEXT NOT NULL DEFAULT ''
);

-- Группы, которые заводит пользователь. Отдельная таблица, а не поле в
-- настройках проекта: у группы есть собственные свойства (цвет, порядок),
-- и она должна переживать удаление последнего входящего в неё проекта.
CREATE TABLE IF NOT EXISTS groups (
    name  TEXT PRIMARY KEY COLLATE NOCASE,
    color TEXT NOT NULL DEFAULT '',
    rank  INTEGER NOT NULL DEFAULT 0,
    at    REAL NOT NULL
);

-- Настройки самого приложения: то, что человек переключает в интерфейсе и
-- что обязано пережить перезапуск. В базе, а не в config.json: тот файл
-- человек правит руками, и запись в него из панели затирала бы его
-- пояснения. Значение хранится JSON-ом — сегодняшний выключатель булев, а
-- завтрашние настройки будут числами и списками.
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL,                 -- JSON
    at    REAL NOT NULL
);

-- Узлы парка: устройства, связанные с панелью. Ключ и токены лежат здесь,
-- а не в config.json: их выдаёт панель, человек их не правит, и в файле
-- настроек им было бы так же не место, как токену самой панели.
CREATE TABLE IF NOT EXISTS nodes (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    key          TEXT NOT NULL,              -- base64, 32 байта, AES-GCM канала
    token        TEXT NOT NULL,              -- пропуск на слушатель панели
    relay_token  TEXT NOT NULL,              -- пропуск на реле (фаза 5)
    status       TEXT NOT NULL DEFAULT 'pending',  -- pending | online | offline | disabled
    platform     TEXT NOT NULL DEFAULT '',
    arch         TEXT NOT NULL DEFAULT '',
    inventory    TEXT NOT NULL DEFAULT '{}', -- JSON
    caps         TEXT NOT NULL DEFAULT '{}', -- JSON
    policy       TEXT NOT NULL DEFAULT '{}', -- JSON, только чтение: правится на узле
    created_at   REAL NOT NULL,
    enrolled_at  REAL,
    last_seen    REAL,
    px           REAL,
    py           REAL,
    grp          TEXT NOT NULL DEFAULT '',
    note         TEXT NOT NULL DEFAULT ''
);

-- Последнее состояние узла: одна строка на узел, перезаписывается. История
-- состояний никому не нужна, а писать её значит растить базу на каждое
-- сердцебиение.
CREATE TABLE IF NOT EXISTS node_state (
    node_id TEXT PRIMARY KEY,
    avail   TEXT NOT NULL,                   -- free | yielding | busy | unavailable
    reason  TEXT NOT NULL DEFAULT '',
    load    TEXT NOT NULL DEFAULT '{}',      -- JSON
    at      REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS node_bench (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id TEXT NOT NULL,
    kind    TEXT NOT NULL,                   -- native | canary
    results TEXT NOT NULL,                   -- JSON
    score   REAL,
    at      REAL NOT NULL
);

-- Задачи узлов (фаза 2 наполняет; таблицы заведены сразу, чтобы долив
-- схемы случился один раз).
CREATE TABLE IF NOT EXISTS jobs (
    id             TEXT PRIMARY KEY,
    node_id        TEXT,
    owner          TEXT NOT NULL DEFAULT '{}',  -- JSON
    spec           TEXT NOT NULL,               -- JSON
    status         TEXT NOT NULL,               -- queued | assigned | preparing | running | paused | done | failed | timeout | cancelled | evicted | lost
    attempts       INTEGER NOT NULL DEFAULT 0,
    outcome        TEXT,
    rc             INTEGER,
    wall_s         REAL,
    cpu_s          REAL,
    peak_mb        REAL,
    created_at     REAL NOT NULL,
    assigned_at    REAL,                        -- когда назначена узлу (таймаут постановки)
    started_at     REAL,
    finished_at    REAL,
    log_path       TEXT,
    artifacts_path TEXT,
    error          TEXT
);

CREATE TABLE IF NOT EXISTS job_events (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id  TEXT NOT NULL,
    kind    TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    at      REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS bundles (
    hash       TEXT PRIMARY KEY,
    manifest   TEXT NOT NULL,                -- JSON
    path       TEXT NOT NULL,
    size       INTEGER NOT NULL,
    created_at REAL NOT NULL,
    last_used  REAL
);

CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id, at DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_session ON metrics(session_id, at DESC);
-- По одному времени, без сессии: так ходит `latest_limits` — «последний
-- отчёт, знающий окно» и «наибольшее в окне». Индекс по (session_id, at)
-- ему не помощник: сессия в условии не названа. Без этого индекса каждый
-- из его четырёх запросов — полный скан с сортировкой во временном дереве;
-- замерено 2026-09-20 на живой базе в 107 тысяч строк: 0.33 с на вызов,
-- два вызова на снимок, снимок раз в две секунды — главный поток панели
-- держал полядра сутками. С индексом — 0.05 с.
CREATE INDEX IF NOT EXISTS idx_metrics_at ON metrics(at DESC);
CREATE INDEX IF NOT EXISTS idx_node_bench ON node_bench(node_id, kind, at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_node ON jobs(node_id, status);
CREATE INDEX IF NOT EXISTS idx_job_events ON job_events(job_id, at);
"""


class Store:
    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(path)
        self._local = threading.local()
        # Сводка лимитов досчитывается по новым строкам (`app/limits.py`).
        self._лимиты = limits_mod.Сводка()
        self._лимиты_замок = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)
            # Координаты появились позже схемы, поэтому доливаем их отдельно:
            # база уже могла быть создана без них.
            for col in ("px REAL", "py REAL", "grp TEXT", "forgotten INTEGER"):
                try:
                    c.execute(f"ALTER TABLE project_prefs ADD COLUMN {col}")
                except sqlite3.OperationalError:
                    pass  # столбец уже есть
            # Движок сессии появился позже схемы. У записей, заведённых до
            # него, движок неизвестен — и это честнее, чем задним числом
            # объявить их все claude: часть из них поднимал openclaude.
            try:
                c.execute("ALTER TABLE sessions ADD COLUMN engine TEXT")
            except sqlite3.OperationalError:
                pass
            # Положение узла группы задаётся руками: по умолчанию он встаёт
            # там, где считает раскладка, а это не всегда удобно глазу.
            for col in ("hx REAL", "hy REAL"):
                try:
                    c.execute(f"ALTER TABLE groups ADD COLUMN {col}")
                except sqlite3.OperationalError:
                    pass
            # Помодельное окно появилось позже схемы — это первый долитый
            # столбец таблицы метрик. Долить обязаны здесь, до первого чтения:
            # имя колонки подставляется в SQL и в `latest_limits`, и в
            # `rules.скорость()`, а «нет такого столбца» на живой базе уронило
            # бы весь обход правил, а не одну полоску.
            #
            # Сверяемся с PRAGMA, а не глотаем OperationalError: у ALTER TABLE
            # и у «база занята» она одна и та же, и глотать вторую нельзя.
            есть = {r["name"] for r in c.execute("PRAGMA table_info(metrics)")}
            for имя, тип in (("limit_fable_pct", "REAL"),
                             ("limit_fable_reset", "REAL")):
                if имя not in есть:
                    c.execute(f"ALTER TABLE metrics ADD COLUMN {имя} {тип}")
            # Время назначения задачи узлу появилось позже таблицы jobs (её
            # завела ещё фаза 1, и живая база уже с ней): по нему планировщик
            # снимает задачу, которую узел не подтвердил за ASSIGN_TIMEOUT, —
            # раньше он искал событие submitted среди первых ста событий и у
            # болтливой задачи мог его не найти вовсе.
            есть = {r["name"] for r in c.execute("PRAGMA table_info(jobs)")}
            if "assigned_at" not in есть:
                c.execute("ALTER TABLE jobs ADD COLUMN assigned_at REAL")
            # Последний размер окна сессии, который выставил смотрящий. По нему
            # сессия, поднятая заново (восстановление, перенятие, будильник),
            # стартует в размере того, кто на неё смотрел, а не в 40×120 —
            # иначе первый кадр и голова ленты рисуются по чужой ширине (D3).
            # Не `rows`: это слово языка запросов (оконные функции).
            есть = {r["name"] for r in c.execute("PRAGMA table_info(sessions)")}
            for имя in ("win_rows", "win_cols"):
                if имя not in есть:
                    c.execute(f"ALTER TABLE sessions ADD COLUMN {имя} INTEGER")
            # Чей это замер — claude или openclaude. С 25.09 строку состояния
            # шлёт и openclaude (окно 262 144, модель qwen), а «экран» лимитов
            # (`latest_limits`: окно по умолчанию, модель, цена) брал самую
            # свежую строку с окном, чьей бы она ни была. У старых строк движка
            # нет — это claude: другого до 25.09 не было. Старая панель колонку
            # не знает и не пишет — у её строк она пуста, то есть «claude».
            есть = {r["name"] for r in c.execute("PRAGMA table_info(metrics)")}
            if "engine" not in есть:
                c.execute("ALTER TABLE metrics ADD COLUMN engine TEXT")

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            # WAL позволяет читателям (UI, политики) не блокировать писателей.
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        return conn

    # --- сессии -----------------------------------------------------------

    def session_started(self, sid: str, project: str, cwd: str,
                        kind: str, pid: int | None,
                        engine: str = "claude",
                        rows: int | None = None, cols: int | None = None) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO sessions"
                " (id, project, cwd, kind, status, pid, created_at, engine,"
                "  win_rows, win_cols)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (sid, project, cwd, kind, "running", pid, time.time(), engine,
                 rows, cols),
            )

    def session_size(self, sid: str, rows: int, cols: int) -> None:
        """Запомнить размер окна, который сессии выставил смотрящий."""
        with self._conn() as c:
            c.execute("UPDATE sessions SET win_rows=?, win_cols=? WHERE id=?",
                      (int(rows), int(cols), sid))

    def last_size(self, claude_sid: str | None = None) -> tuple[int, int] | None:
        """
        Последний известный размер окна: сессий этой переписки, а без неё —
        самой свежей сессии, у которой он записан. None — не знаем.
        """
        q = "SELECT win_rows, win_cols FROM sessions WHERE win_rows IS NOT NULL" \
            " AND win_cols IS NOT NULL"
        args: tuple = ()
        if claude_sid:
            q += " AND claude_sid=?"
            args = (claude_sid,)
        q += " ORDER BY created_at DESC LIMIT 1"
        with self._conn() as c:
            r = c.execute(q, args).fetchone()
        return (int(r[0]), int(r[1])) if r else None

    def session_ended(self, sid: str, exit_code: int | None) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE sessions SET status='exited', ended_at=?, exit_code=?"
                " WHERE id=?",
                (time.time(), exit_code, sid),
            )

    def bind_claude_sid(self, sid: str, claude_sid: str) -> None:
        """Связать наш идентификатор с тем, что Claude Code считает session_id."""
        with self._conn() as c:
            c.execute("UPDATE sessions SET claude_sid=? WHERE id=?", (claude_sid, sid))

    def sessions(self, include_exited: bool = True) -> list[dict[str, Any]]:
        q = "SELECT * FROM sessions"
        if not include_exited:
            q += " WHERE status != 'exited'"
        q += " ORDER BY created_at DESC"
        with self._conn() as c:
            return [dict(r) for r in c.execute(q)]

    # --- события и метрики -------------------------------------------------

    def event(self, source: str, kind: str, payload: dict,
              session_id: str | None = None) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO events (session_id, source, kind, payload, at)"
                " VALUES (?,?,?,?,?)",
                (session_id, source, kind,
                 json.dumps(payload, ensure_ascii=False), time.time()),
            )

    def metric(self, session_id: str, at: float | None = None, **fields: Any) -> None:
        # `at` — когда показание было снято, если не сейчас: поллер `/usage`
        # ставит время снимка сервера (`fetchedAtMs`), а не время записи.
        # Ключи, которых здесь нет, теряются МОЛЧА: словарь фильтруется по
        # этому кортежу. Добавляя поле в схему, добавь его и сюда.
        cols = ("ctx_pct", "ctx_size", "limit_5h_pct", "limit_5h_reset",
                "limit_7d_pct", "limit_7d_reset",
                "limit_fable_pct", "limit_fable_reset", "cost_usd", "model", "engine")
        values = [fields.get(c) for c in cols]
        with self._conn() as c:
            c.execute(
                f"INSERT INTO metrics (session_id, {','.join(cols)}, at)"
                f" VALUES (?,{','.join('?' * len(cols))},?)",
                (session_id, *values, time.time() if at is None else float(at)),
            )

    def latest_metrics(self) -> dict[str, dict[str, Any]]:
        """Последний срез по каждой сессии — то, что рисует граф."""
        with self._conn() as c:
            rows = c.execute(
                "SELECT m.* FROM metrics m JOIN ("
                "  SELECT session_id, MAX(at) AS mx FROM metrics GROUP BY session_id"
                ") t ON m.session_id = t.session_id AND m.at = t.mx"
            )
            return {r["session_id"]: dict(r) for r in rows}

    def _досчитать_лимиты(self, c: sqlite3.Connection, сейчас: float) -> None:
        """Скормить сводке строки, пришедшие с прошлого раза. Под замком."""
        сводка = self._лимиты
        поля = ", ".join(f"{п}, {с}" for п, с, _ in limits_mod.ОКНА)
        # По первичному ключу, а не по `at`: порядок записи и есть порядок
        # событий, а диапазон по id — это поиск по индексу без сортировки.
        строки = c.execute(
            f"SELECT id, session_id, {поля}, at FROM metrics"
            f" WHERE id > ? AND at >= ? ORDER BY id",
            (сводка.последний_id, сейчас - limits_mod.ГЛУБИНА)).fetchall()
        сводка.принять(строки)

    def latest_limits(self) -> dict[str, Any]:
        """
        Состояние лимитов аккаунта.

        Лимит общий на аккаунт, сообщают его все живые сессии и поллер
        `/usage`, и видят они разное. Что из этого показание, а что эхо
        застывшей сессии, и как отличить досрочный сброс от разнобоя, —
        разобрано в `app/limits.py`. Здесь только подача строк и поля экрана.

        `at` — когда в последний раз пришло показание (не эхо), `свежесть` —
        сколько секунд назад. Строка состояния перерисовывается каждые
        полминуты и у молчащей сессии, поэтому возраст последнего отчёта
        вообще ничего не говорит: он всегда около нуля.
        """
        сейчас = time.time()
        with self._conn() as c, self._лимиты_замок:
            self._досчитать_лимиты(c, сейчас)
            out = self._лимиты.сводка(сейчас)
            if not out:
                return {}
            # Размер окна контекста знает только строка состояния; `build_state`
            # раздаёт его всем сессиям как размер окна.
            # Только замеры claude: окно openclaude (262 144, qwen) — не окно
            # сессий Claude, и раздать его всем как «окно по умолчанию» значило
            # бы соврать о доле окна у каждой. Модель проверяется вторым
            # замком — на случай строки состояния, не назвавшей движок.
            экран = c.execute(
                "SELECT ctx_pct, ctx_size, cost_usd, model FROM metrics"
                " WHERE ctx_size IS NOT NULL"
                "   AND (engine IS NULL OR engine = 'claude')"
                "   AND (model IS NULL OR model LIKE 'claude%')"
                " ORDER BY at DESC LIMIT 1").fetchone()
            for поле in ("ctx_pct", "ctx_size", "cost_usd", "model"):
                out[поле] = экран[поле] if экран else None
        return out

    def ряд_лимита(self, поле: str, с: float) -> list[tuple[float, float]]:
        """Показание окна поминутно с момента `с` — для `rules.скорость()`."""
        сейчас = time.time()
        with self._conn() as c, self._лимиты_замок:
            self._досчитать_лимиты(c, сейчас)
            return self._лимиты.ряд(поле, с, сейчас)

    # --- прополка замеров --------------------------------------------------
    #
    # Зачем. Таблица `metrics` росла без предела: замер шлёт каждая работающая
    # сессия каждой перерисовкой строки состояния, и на девяти сессиях это
    # тысяча строк в час — около пяти мегабайт в сутки. За месяц набежало сорок
    # тысяч строк, и ни один запрос панели столько не читает.
    #
    # Почему лестницей, а не одним сроком. Подробность нужна не везде
    # одинаково, и это видно по тем, кто ряд читает:
    #
    #   `rules.скорость()` смотрит последние двадцать минут и сама сводит ряд к
    #   поминутным максимумам — тоньше минуты ей не нужно ничего и никогда;
    #
    #   `latest_limits` берёт наибольшее в окне: пятичасовом и недельном. Дальше
    #   недели за лимитами не смотрит никто;
    #
    #   `latest_metrics` берёт последнюю строку КАЖДОЙ сессии — в том числе
    #   давно завершённой. Эту строку терять нельзя ни на каком сроке, иначе с
    #   карты пропадёт последнее известное состояние старой сессии.
    #
    # Отсюда сроки. Двое суток полной подробности — это пятичасовое окно с
    # десятикратным запасом, и его хватает пережить ночь, когда машина спала.
    # Месяц поминутно — недельное окно с запасом вчетверо. Полгода почасово —
    # уже не для расчётов, а чтобы можно было оглянуться назад глазами. Дальше
    # не держим ничего, кроме последней строки сессии.
    #
    # Замерено на живой базе 4 сентября 2026: 40 211 строк за 34 дня; поминутное
    # прореживание сжимает старое почти вшестеро (33 976 строк старше двух суток
    # укладываются в 5 486 пар «сессия-минута»).
    #
    # Место в файле прополка не возвращает: SQLite оставляет освободившиеся
    # страницы себе и пишет в них дальше. Это и надо — расти база перестаёт, а
    # `VACUUM` на живой базе запирает её целиком, и делать это ради мегабайтов
    # под работающей панелью не стоит.

    ПОДРОБНО = 2 * 86400            # моложе этого — не трогаем вовсе
    ПО_МИНУТЕ = 30 * 86400          # до этого срока — строка на сессию в минуту
    ПО_ЧАСУ = 180 * 86400           # до этого — строка на сессию в час

    def прополоть(self, подробно: float = ПОДРОБНО,
                  по_минуте: float = ПО_МИНУТЕ,
                  по_часу: float = ПО_ЧАСУ,
                  сейчас: float | None = None) -> dict[str, int]:
        """
        Проредить старые замеры. Возвращает, сколько строк снято на каждой
        ступени и сколько осталось.

        Последняя строка каждой сессии не удаляется никогда и ни на какой
        ступени: на ней держится `latest_metrics`, а значит и последнее
        известное состояние завершённых сессий на карте.
        """
        сейчас = time.time() if сейчас is None else сейчас
        рубеж_подробно = сейчас - подробно
        рубеж_минуты = сейчас - по_минуте
        рубеж_часа = сейчас - по_часу
        снято = {"минуты": 0, "часы": 0, "старьё": 0, "осталось": 0}

        with self._conn() as c:
            древнее = c.execute("SELECT MIN(at) FROM metrics").fetchone()[0]
            if древнее is None or древнее >= рубеж_подробно:
                # Нечего полоть: вся таблица моложе срока подробности. Выходим
                # до тяжёлых запросов — сторож ходит часто, а работа тут редкая.
                снято["осталось"] = c.execute(
                    "SELECT COUNT(*) FROM metrics").fetchone()[0]
                return снято

            # «Последняя строка сессии» считается один раз и по всей таблице:
            # если считать её внутри ступени, последняя строка старой сессии
            # окажется последней в своей ступени и уцелеет случайно, а не по
            # правилу. Случайности здесь хватило бы ровно до первой сессии,
            # которая писала замеры на двух ступенях сразу.
            беречь = {r[0] for r in c.execute(
                "SELECT MAX(id) FROM metrics GROUP BY session_id")}

            # Что удалять, решаем ДО удаления и запоминаем номерами. Написать
            # это одним `DELETE ... WHERE id NOT IN (SELECT MAX(id) ...)` было
            # бы короче, но там подзапрос считается по той же таблице, из
            # которой идёт удаление, и полагаться на то, когда именно движок
            # его вычислит, — значит поставить правильность в зависимость от
            # частностей SQLite.
            def лишние(снизу: float, сверху: float, шаг: int) -> list[int]:
                держим = {r[0] for r in c.execute(
                    f"SELECT MAX(id) FROM metrics WHERE at < ? AND at >= ?"
                    f" GROUP BY session_id, CAST(at/{шаг} AS INT)",
                    (сверху, снизу))}
                держим |= беречь
                return [r[0] for r in c.execute(
                    "SELECT id FROM metrics WHERE at < ? AND at >= ?",
                    (сверху, снизу)) if r[0] not in держим]

            def выбросить(ids: list[int]) -> int:
                # Пачками: на первой прополке живой базы их набирается под
                # тридцать тысяч, а длина запроса в SQLite не бесконечна.
                сколько = 0
                for i in range(0, len(ids), 500):
                    кусок = ids[i:i + 500]
                    сколько += c.execute(
                        f"DELETE FROM metrics WHERE id IN "
                        f"({','.join('?' * len(кусок))})", кусок).rowcount
                return сколько

            for ключ, шаг, снизу, сверху in (
                    ("минуты", 60, рубеж_минуты, рубеж_подробно),
                    ("часы", 3600, рубеж_часа, рубеж_минуты)):
                if сверху <= древнее:
                    continue
                снято[ключ] = выбросить(лишние(снизу, сверху, шаг))

            старьё = [r[0] for r in c.execute(
                "SELECT id FROM metrics WHERE at < ?", (рубеж_часа,))
                if r[0] not in беречь]
            снято["старьё"] = выбросить(старьё)
            снято["осталось"] = c.execute(
                "SELECT COUNT(*) FROM metrics").fetchone()[0]
        return снято

    # --- разметка проектов -------------------------------------------------

    def project_prefs(self) -> dict[str, dict[str, Any]]:
        with self._conn() as c:
            return {
                r["path"].lower(): dict(r)
                for r in c.execute("SELECT * FROM project_prefs")
            }

    def set_positions(self, items: Iterable[tuple[str, float, float]]) -> int:
        """
        Разложить много ячеек разом, одной записью.

        Поштучно это шестьдесят запросов подряд, и дело не в нагрузке на базу:
        ответ на запись настроек идёт больше секунды, потому что снимок
        состояния держит цикл. Автосортировка ста офисов растянулась бы на
        минуту, а карта всё это время дёргалась бы, догоняя саму себя.
        """
        rows = [(str(p), float(x), float(y)) for p, x, y in items]
        if not rows:
            return 0
        with self._conn() as c:
            c.executemany("INSERT INTO project_prefs (path) VALUES (?)"
                          " ON CONFLICT(path) DO NOTHING",
                          [(p,) for p, _, _ in rows])
            c.executemany("UPDATE project_prefs SET px=?, py=? WHERE path=?",
                          [(x, y, p) for p, x, y in rows])
        return len(rows)

    def clear_positions(self) -> None:
        """Вернуть все ячейки в автоматическую раскладку."""
        with self._conn() as c:
            c.execute("UPDATE project_prefs SET px=NULL, py=NULL")

    # --- группы -----------------------------------------------------------

    def groups(self) -> list[dict[str, Any]]:
        with self._conn() as c:
            return [dict(r) for r in
                    c.execute("SELECT * FROM groups ORDER BY rank, name")]

    def set_group(self, name: str, color: str | None = None,
                  rank: int | None = None,
                  hx: float | None = None, hy: float | None = None) -> None:
        """
        Завести группу или поправить её свойства.

        Каждое свойство трогается, только если о нём сказали: перетаскивание
        узла шлёт одни координаты, палитра — один цвет, и ни то ни другое не
        должно обнулять соседнее. Поэтому «не сказано» — это None, а пустая
        строка в цвете — полноценное значение, «цвета нет».
        """
        name = name.strip()[:40]
        if not name:
            raise ValueError("имя группы не может быть пустым")
        with self._conn() as c:
            c.execute("INSERT INTO groups (name, color, rank, at) VALUES (?,?,?,?)"
                      " ON CONFLICT(name) DO NOTHING",
                      (name, color or "", rank or 0, time.time()))
            if color is not None:
                c.execute("UPDATE groups SET color=? WHERE name=?", (color, name))
            if rank is not None:
                c.execute("UPDATE groups SET rank=? WHERE name=?", (rank, name))
            if hx is not None and hy is not None:
                c.execute("UPDATE groups SET hx=?, hy=? WHERE name=?", (hx, hy, name))

    def rename_group(self, name: str, to: str) -> None:
        """
        Сменить имя, не разрывая связь с офисами.

        Имя группы — её ключ, и офисы держатся за него строкой. Поэтому вместе
        с самой записью переписываются все ссылки на неё; порознь это дало бы
        группу без офисов и офисы без группы.
        """
        to = to.strip()[:40]
        if not to:
            raise ValueError("имя группы не может быть пустым")
        with self._conn() as c:
            if name.lower() != to.lower() and c.execute(
                    "SELECT 1 FROM groups WHERE name=?", (to,)).fetchone():
                raise ValueError(f"группа «{to}» уже есть")
            c.execute("UPDATE groups SET name=? WHERE name=?", (to, name))
            c.execute("UPDATE project_prefs SET grp=? WHERE grp=?", (to, name))

    def drop_group(self, name: str) -> None:
        """Убрать группу. Проекты не теряются — они возвращаются в общий парк."""
        with self._conn() as c:
            c.execute("DELETE FROM groups WHERE name=?", (name,))
            c.execute("UPDATE project_prefs SET grp=NULL WHERE grp=?", (name,))

    def forget(self, path: str) -> None:
        """Убрать ячейку с карты, ничего не удаляя с диска."""
        self.set_pref(path, forgotten=1, hidden=1)

    def set_pref(self, path: str, **fields: Any) -> None:
        allowed = {"favorite", "hidden", "rank", "tags", "note", "px", "py",
                   "grp", "forgotten"}
        fields = {k: v for k, v in fields.items() if k in allowed}
        if not fields:
            return
        assigns = ", ".join(f"{k}=?" for k in fields)
        with self._conn() as c:
            c.execute(
                "INSERT INTO project_prefs (path) VALUES (?)"
                " ON CONFLICT(path) DO NOTHING", (path,),
            )
            c.execute(
                f"UPDATE project_prefs SET {assigns} WHERE path=?",
                (*fields.values(), path),
            )

    # --- узлы ---------------------------------------------------------------

    _NODE_JSON = ("inventory", "caps", "policy")
    _NODE_FIELDS = {"name", "status", "platform", "arch", "inventory", "caps", "policy",
                    "enrolled_at", "last_seen", "px", "py", "grp", "note"}

    @staticmethod
    def _node_row(r) -> dict:
        d = dict(r)
        for k in Store._NODE_JSON:
            try:
                d[k] = json.loads(d.get(k) or "{}")
            except json.JSONDecodeError:
                d[k] = {}
        return d

    def node_create(self, name: str) -> dict:
        name = name.strip()
        if self.node_by_name(name):
            # Тот же отказ, что дала бы база на латинице: UNIQUE в схеме
            # ловит «Rimma»/«rimma», а «Тест»/«тест» — только эта строка.
            raise sqlite3.IntegrityError(f"UNIQUE constraint failed: nodes.name («{name}» уже есть)")
        row = {"id": str(uuid.uuid4()), "name": name,
               "key": base64.b64encode(os.urandom(32)).decode("ascii"),
               "token": secrets.token_urlsafe(24), "relay_token": secrets.token_urlsafe(24),
               "created_at": time.time()}
        with self._conn() as c:
            c.execute("INSERT INTO nodes (id, name, key, token, relay_token, created_at) "
                      "VALUES (:id, :name, :key, :token, :relay_token, :created_at)", row)
        return self.node(row["id"])

    def nodes(self) -> list[dict]:
        with self._conn() as c:
            return [self._node_row(r) for r in c.execute("SELECT * FROM nodes ORDER BY name")]

    def node(self, nid: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM nodes WHERE id = ?", (nid,)).fetchone()
        return self._node_row(r) if r else None

    def node_by_name(self, name: str) -> dict | None:
        # Не `COLLATE NOCASE`: в SQLite он знает только латиницу, и «тест» с
        # «ТЕСТ» для него разные имена. Узлов считанные единицы, поэтому
        # сравниваем сами через casefold, а не заводим свою сортировку в
        # схеме — её пришлось бы регистрировать в каждом соединении, включая
        # чужие инструменты, открывающие эту базу.
        want = name.strip().casefold()
        with self._conn() as c:
            for r in c.execute("SELECT * FROM nodes"):
                if str(r["name"]).casefold() == want:
                    return self._node_row(r)
        return None

    def node_update(self, nid: str, **fields) -> None:
        bad = set(fields) - self._NODE_FIELDS
        if bad:
            # Ключ и токены меняются только пересвязкой: подмена через общий
            # update означала бы, что любой маршрут может отобрать узел.
            raise ValueError(f"поля узла не правятся так: {sorted(bad)}")
        if not fields:
            return
        vals = {k: (json.dumps(v, ensure_ascii=False) if k in self._NODE_JSON else v)
                for k, v in fields.items()}
        sets = ", ".join(f"{k} = :{k}" for k in vals)
        vals["id"] = nid
        with self._conn() as c:
            c.execute(f"UPDATE nodes SET {sets} WHERE id = :id", vals)

    def node_delete(self, nid: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM node_bench WHERE node_id = ?", (nid,))
            c.execute("DELETE FROM node_state WHERE node_id = ?", (nid,))
            c.execute("DELETE FROM nodes WHERE id = ?", (nid,))

    def node_state_set(self, nid: str, avail: str, reason: str, load: dict) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO node_state (node_id, avail, reason, load, at) VALUES (?, ?, ?, ?, ?) "
                      "ON CONFLICT(node_id) DO UPDATE SET avail = excluded.avail, reason = excluded.reason, "
                      "load = excluded.load, at = excluded.at",
                      (nid, avail, reason or "", json.dumps(load or {}), time.time()))

    def node_states(self) -> dict[str, dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM node_state").fetchall()
        out = {}
        for r in rows:
            d = dict(r)
            d["load"] = json.loads(d.get("load") or "{}")
            out[d.pop("node_id")] = d
        return out

    def node_bench_add(self, nid: str, kind: str, results: dict, score: float | None) -> int:
        with self._conn() as c:
            cur = c.execute("INSERT INTO node_bench (node_id, kind, results, score, at) VALUES (?, ?, ?, ?, ?)",
                            (nid, kind, json.dumps(results), score, time.time()))
            return int(cur.lastrowid)

    def node_bench_last(self, nid: str, kind: str = "native") -> dict | None:
        # Добор по id: два замера в один тик часов иначе разошлись бы с тем,
        # что прополка бережёт как последний (она держит MAX(id)).
        with self._conn() as c:
            r = c.execute("SELECT * FROM node_bench WHERE node_id = ? AND kind = ? ORDER BY at DESC, id DESC LIMIT 1",
                          (nid, kind)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["results"] = json.loads(d["results"])
        return d

    def node_bench_history(self, nid: str, limit: int = 20) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM node_bench WHERE node_id = ? ORDER BY at DESC, id DESC LIMIT ?",
                             (nid, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["results"] = json.loads(d["results"])
            out.append(d)
        return out

    def nodes_prune(self, keep_days: int) -> int:
        edge = time.time() - keep_days * 86400
        with self._conn() as c:
            cur = c.execute(
                "DELETE FROM node_bench WHERE at < ? AND id NOT IN "
                "(SELECT MAX(id) FROM node_bench GROUP BY node_id, kind)", (edge,))
            n = cur.rowcount
            n += c.execute("DELETE FROM job_events WHERE at < ?", (edge,)).rowcount
        return n

    # --- задачи узлов -------------------------------------------------------

    ACTIVE_JOB = ("assigned", "preparing", "running", "paused")
    TERMINAL_JOB = ("done", "failed", "timeout", "cancelled", "evicted", "lost")
    _JOB_JSON = ("owner", "spec")
    _JOB_FIELDS = {"node_id", "status", "attempts", "outcome", "rc", "wall_s", "cpu_s", "peak_mb",
                   "assigned_at", "started_at", "finished_at", "log_path", "artifacts_path", "error", "spec"}

    @staticmethod
    def _job_row(r) -> dict:
        d = dict(r)
        for k in Store._JOB_JSON:
            try:
                d[k] = json.loads(d.get(k) or "{}")
            except json.JSONDecodeError:
                d[k] = {}
        return d

    def job_create(self, spec: dict, owner: dict | None = None) -> dict:
        jid = uuid.uuid4().hex
        with self._conn() as c:
            c.execute("INSERT INTO jobs (id, owner, spec, status, created_at) VALUES (?, ?, ?, 'queued', ?)",
                      (jid, json.dumps(owner or {}, ensure_ascii=False), json.dumps(spec, ensure_ascii=False), time.time()))
        return self.job(jid)

    def job(self, jid: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
        return self._job_row(r) if r else None

    def jobs(self, node_id: str | None = None, status: str | None = None,
             owner_session: str | None = None, limit: int = 200) -> list[dict]:
        q, args = "SELECT * FROM jobs WHERE 1=1", []
        if node_id:
            q += " AND node_id = ?"; args.append(node_id)
        if status:
            q += " AND status = ?"; args.append(status)
        if owner_session:
            # Точное сравнение в SQL (JSON1), а не LIKE по подстроке с отсевом
            # после LIMIT: отсев после — у занятой сессии мог вернуться пустой
            # или укороченный список, хотя её задач в базе больше limit.
            q += " AND json_extract(owner, '$.session') = ?"; args.append(owner_session)
        q += " ORDER BY created_at DESC LIMIT ?"; args.append(int(limit))
        with self._conn() as c:
            rows = [self._job_row(r) for r in c.execute(q, args)]
        return rows

    def jobs_active(self) -> list[dict]:
        marks = ",".join("?" * (len(self.ACTIVE_JOB) + 1))
        with self._conn() as c:
            return [self._job_row(r) for r in c.execute(
                f"SELECT * FROM jobs WHERE status IN ({marks}) ORDER BY created_at", ("queued", *self.ACTIVE_JOB))]

    def jobs_active_by_node(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for j in self.jobs_active():
            if j.get("node_id") and j["status"] in self.ACTIVE_JOB:
                out.setdefault(j["node_id"], []).append(j)
        return out

    def job_update(self, jid: str, **fields) -> None:
        bad = set(fields) - self._JOB_FIELDS
        if bad:
            raise ValueError(f"поля задачи не правятся так: {sorted(bad)}")
        if not fields:
            return
        vals = {k: (json.dumps(v, ensure_ascii=False) if k in self._JOB_JSON else v) for k, v in fields.items()}
        sets = ", ".join(f"{k} = :{k}" for k in vals)
        vals["id"] = jid
        with self._conn() as c:
            c.execute(f"UPDATE jobs SET {sets} WHERE id = :id", vals)

    def job_event(self, jid: str, kind: str, payload: dict | None = None) -> int:
        with self._conn() as c:
            cur = c.execute("INSERT INTO job_events (job_id, kind, payload, at) VALUES (?, ?, ?, ?)",
                            (jid, kind, json.dumps(payload or {}, ensure_ascii=False), time.time()))
            return int(cur.lastrowid)

    def job_events(self, jid: str, limit: int = 100) -> list[dict]:
        """
        Последние limit событий в хронологическом порядке. Именно последние:
        задача на ПК, пока хозяин печатает, каждые секунды рождает пару
        paused/resumed, и первые сто событий через несколько минут — одни
        переключения, без started и done; карточка и nodes_job показывали бы
        хвост, которого нет.
        """
        with self._conn() as c:
            rows = c.execute("SELECT * FROM job_events WHERE job_id = ? ORDER BY at DESC, id DESC LIMIT ?",
                             (jid, limit)).fetchall()
        out = []
        for r in reversed(rows):
            d = dict(r)
            d["payload"] = json.loads(d.get("payload") or "{}")
            out.append(d)
        return out

    def jobs_prune(self, keep_days: int) -> list[str]:
        """Завершённые задачи старше keep_days — вместе с событиями. Каталоги убирает сервер."""
        edge = time.time() - keep_days * 86400
        marks = ",".join("?" * len(self.TERMINAL_JOB))
        with self._conn() as c:
            ids = [r[0] for r in c.execute(
                f"SELECT id FROM jobs WHERE status IN ({marks}) AND COALESCE(finished_at, created_at) < ?",
                (*self.TERMINAL_JOB, edge))]
            for jid in ids:
                c.execute("DELETE FROM job_events WHERE job_id = ?", (jid,))
                c.execute("DELETE FROM jobs WHERE id = ?", (jid,))
        return ids

    # --- наборы --------------------------------------------------------------

    @staticmethod
    def _bundle_row(r) -> dict:
        d = dict(r)
        try:
            d["manifest"] = json.loads(d.get("manifest") or "{}")
        except json.JSONDecodeError:
            d["manifest"] = {}
        return d

    def bundle_add(self, hash: str, manifest: dict, path: str, size: int) -> dict:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO bundles (hash, manifest, path, size, created_at, last_used) "
                      "VALUES (?, ?, ?, ?, ?, ?)",
                      (hash, json.dumps(manifest, ensure_ascii=False), str(path), int(size), time.time(), time.time()))
        return self.bundle(hash)

    def bundle(self, hash: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM bundles WHERE hash = ?", (hash,)).fetchone()
        return self._bundle_row(r) if r else None

    def bundles(self) -> list[dict]:
        with self._conn() as c:
            return [self._bundle_row(r) for r in c.execute("SELECT * FROM bundles ORDER BY created_at DESC")]

    def bundle_touch(self, hash: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE bundles SET last_used = ? WHERE hash = ?", (time.time(), hash))

    def bundle_find(self, decl_key: str) -> dict | None:
        """Последний собранный набор по ключу объявления (manifest.decl_key)."""
        for b in self.bundles():
            if (b["manifest"] or {}).get("decl_key") == decl_key:
                return b
        return None

    def bundle_delete(self, hash: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM bundles WHERE hash = ?", (hash,))

    # --- настройки приложения ---------------------------------------------

    def get_setting(self, key: str, default: Any = None) -> Any:
        """
        Значение настройки или умолчание, если её не ставили.

        Битое значение — тоже «не ставили»: настройку читают на каждом снимке
        состояния, и уронить его из-за одной испорченной строки нельзя.
        """
        with self._conn() as c:
            row = c.execute("SELECT value FROM settings WHERE key=?",
                            (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except (TypeError, ValueError):
            return default

    def set_setting(self, key: str, value: Any) -> None:
        """Записать настройку. Прежнее значение не сливается, а замещается."""
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO settings (key, value, at) VALUES (?,?,?)",
                (key, json.dumps(value, ensure_ascii=False), time.time()),
            )

    # Хуки движков (`tools/hook_forward.py`, с 25.09): Stop, SubagentStop,
    # PreCompact, Notification, SessionEnd — строка в `events` на каждый ход,
    # субагента и уведомление, по 0,4–1,5 КБ. Читают из них только последнее
    # событие сессии (`последние_хуки`), поэтому держим неделю: столько длится
    # недельное окно лимита, и сессия, молчавшая неделю, на карте уже не живая.
    # Остальные события (supervisor, delegate, bus…) не трогаем: по ним
    # подбираются оборванные задачи и читается история снятых писем.
    ХУКИ_ДЕРЖАТЬ = 7 * 86400

    def прополоть_хуки(self, держать: float = ХУКИ_ДЕРЖАТЬ,
                       сейчас: float | None = None) -> int:
        """Снять события хуков старше срока. Возвращает, сколько снято."""
        рубеж = (time.time() if сейчас is None else сейчас) - держать
        with self._conn() as c:
            return c.execute("DELETE FROM events WHERE source='hook' AND at < ?",
                             (рубеж,)).rowcount or 0

    # Что из хуков показывать на карте и что значит каждое.
    ХУКИ_КАРТЫ = ("Stop", "Notification", "PreCompact", "SessionEnd")

    def последние_хуки(self, sids: list[str]) -> dict[str, dict]:
        """
        Последнее событие хука по каждой переписке: чем кончился ход.

        Stop — ход кончился, Notification — ждёт человека, PreCompact —
        сжимается, SessionEnd — закрыта (с причиной). По одному запросу на
        сессию: индекс `idx_events_session` (session_id, at) отдаёт последнюю
        строку сразу, без обхода таблицы.
        """
        out: dict[str, dict] = {}
        виды = ",".join("?" * len(self.ХУКИ_КАРТЫ))
        with self._conn() as c:
            for sid in {s for s in sids if s}:
                r = c.execute(
                    f"SELECT kind, payload, at FROM events WHERE session_id=?"
                    f" AND source='hook' AND kind IN ({виды})"
                    f" ORDER BY at DESC LIMIT 1", (sid, *self.ХУКИ_КАРТЫ)).fetchone()
                if r is None:
                    continue
                try:
                    p = json.loads(r["payload"] or "{}")
                except (TypeError, ValueError):
                    p = {}
                запись = {"событие": r["kind"], "at": r["at"]}
                # Одна строка пояснения, а не пакет целиком: он едет в каждом
                # снимке, а пакет хука несёт путь транскрипта и прочее ненужное.
                пояснение = p.get("message") or p.get("reason") or p.get("trigger") or ""
                if пояснение:
                    запись["пояснение"] = str(пояснение)[:160]
                out[sid] = запись
        return out

    def recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM events ORDER BY at DESC LIMIT ?", (limit,)
            )
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["payload"] = json.loads(d["payload"])
                except (TypeError, json.JSONDecodeError):
                    pass
                out.append(d)
            return out
