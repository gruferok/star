"""
Делегирование муторной задачи отдельному процессу движка.

Смысл ровно один: работа, которую жалко делать дорогой моделью в живой
сессии — переписать полсотни файлов по образцу, разобрать выгрузку, прогнать
однообразную правку, — уходит в отдельный процесс, который к контексту
родителя не имеет отношения и стоит столько, сколько стоит.

Почему отдельный процесс, а не субагент внутри сессии: субагент делит с
родителем и лимит, и очередь, и модель. Здесь же модель можно закрепить —
у openclaude за её именем стоит балансировщик, и дешёвая модель обходится в
чужую квоту, а не в лимит аккаунта. Как именно закрепить, сказано в `pin()`:
одним флагом или одной переменной это не делается.

Закреплять её нужно всегда, и выбирать по суточному запасу, а не по уму.
У моделей за балансировщиком разный формат ответа — подписи размышлений одной
другая не принимает, — поэтому подмена модели посреди разговора рвёт историю.
А подмена случится сама: без закрепления роутер возьмёт умную по приоритету,
та выест свои два десятка суточных запросов за минуты и уйдёт на следующую.

Одного суточного запаса, однако, мало: у модели свой минутный лимит токенов,
и у самой щедрой на сутки он может быть меньше одного обращения. У gemma
14 400 запросов в сутки при 16 тысячах токенов в минуту, а запрос сессии со
всеми инструментами весит около 22 тысяч — она отказывает на первом же.
Пригодную модель приложение подставляет само: сначала те, кто берёт запрос
целиком, среди них — с наибольшим остатком на сегодня.

Три правила взяты из опыта работы с этими моделями и нарушать их нельзя:

  * только --print: интерактивная сессия ждёт человека, которого здесь нет;
  * таймаут обязателен — в --print модель, решившая задать вопрос, ждёт
    ответа вечно, и процесс висит до перезагрузки;
  * WebSearch по умолчанию запрещён: именно на нём чаще всего и возникает
    вопрос, которого некому услышать.

Успех меряется не кодом возврата: в --print он бывает нулевым при пустой
работе. Поэтому наружу отдаётся весь лог, а решение принимает человек или
родительская сессия, которой лог приезжает по шине.

MCP-серверы — только названные (`--strict-mcp-config`, с 25.09). Без флага
`claude -p` поднимает всё, что объявлено у движка и в каталоге: задача
openclaude тянула восемь серверов, включая fl-studio и reaper, и описание
каждого инструмента ехало в каждом запросе к модели — у делегата, в отличие
от живой сессии, схемы не грузятся по требованию. Итог родителю шлёт панель
(`_report` → шина), так что делегату для ответа MCP не нужен вовсе; по
умолчанию список пуст. Настраивается в config.json: `delegate.mcp`
(список имён или "all" — как было) и `delegate.mcp_web` (добавка при
`allow_web`, по умолчанию свой сервер websearch, если он у движка есть).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import engines

LOG_DIR = ".claude/office/delegated"

# Сколько хвоста лога уезжает в родительскую сессию. Больше нет смысла: это
# резидентный контекст родителя, то есть прямая надбавка к его счёту.
TAIL = 2000

DEFAULT_TIMEOUT = 1200          # 20 минут: отдельные задачи идут 5-25 минут
MAX_TIMEOUT = 7200

# Переменные Claude Code, которые нельзя наследовать: с ними порождённый
# процесс считает себя дочерней сессией и не ведёт свой транскрипт.
INHERITED = (
    "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_BRIDGE_SESSION_ID",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_PID",
    "CLAUDE_EFFORT",
    "CLAUDECODE",
)

# Какие MCP-серверы давать делегату, если в config.json не сказано иного.
# Пусто: итог родителю доставляет панель, а сам делегат работает с файлами
# каталога встроенными инструментами.
DEFAULT_MCP: list[str] = []
# Добавка при allow_web. У openclaude встроенный WebSearch снят (падает на
# капчу duckduckgo, см. config.json), и поиск идёт своим сервером websearch;
# у claude такого сервера нет — имя просто не найдётся, и работает встроенный.
DEFAULT_MCP_WEB: list[str] = ["websearch"]
# Значение `mcp`, при котором флаг не ставится вовсе: поднимать всё, как было.
MCP_ALL = ("all", "все", "*")


def _json(path: Path) -> dict:
    """JSON с диска или пустой словарь: настройки чужие, и битые не повод падать."""
    try:
        # utf-8-sig: BOM в начале файла встречается — стоит один раз записать
        # файл из PowerShell.
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def mcp_servers(engine: str, cwd: str = "") -> dict[str, dict]:
    """
    Все MCP-серверы, которые движок поднял бы сам, запущенный в `cwd`.

    Три места, как у самого движка: пользовательские (`mcpServers` в
    реестре — `~/.claude.json` или `~/.openclaude.json`), локальные этого
    каталога (`projects[<cwd>].mcpServers` там же) и проектные (`.mcp.json` в
    каталоге). Позднее перекрывает раннее — ближний к проекту выигрывает.
    """
    реестр = _json(engines.get(engine).get("registry") or "")
    out: dict[str, dict] = dict(реестр.get("mcpServers") or {})
    if cwd:
        ключ = str(Path(cwd).resolve()).replace("\\", "/").rstrip("/").lower()
        for путь, проект in (реестр.get("projects") or {}).items():
            if str(путь).replace("\\", "/").rstrip("/").lower() == ключ:
                out.update((проект or {}).get("mcpServers") or {})
        out.update(_json(Path(cwd) / ".mcp.json").get("mcpServers") or {})
    return {k: v for k, v in out.items() if isinstance(v, dict)}


def mcp_args(engine: str, names, cwd: str, where: Path) -> tuple[list[str], list[str], list[str]]:
    """
    Ключи строгого списка MCP: (аргументы, какие серверы даны, каких не нашлось).

    Список — в файле `where`, а не строкой в аргументе: у openclaude за именем
    стоит шим npm, аргументы идут сквозь cmd.exe, а тот увечит кавычки — JSON
    строкой не доехал бы. Файл кладётся рядом с логом: видно, что давали.
    В файл попадают только названные серверы — их настройки целиком, как у
    движка (у чужих серверов там бывают пароли, поэтому «все» сюда не
    копируются, для этого есть "all" — без флага вовсе).

    Флаг ставится перед другими ключами: `--mcp-config` принимает несколько
    значений и забрал бы себе следующее слово, не начинающееся с «-».
    """
    if isinstance(names, str) and names.strip().lower() in MCP_ALL:
        return [], [], []
    имена = [str(n).strip() for n in (names or []) if str(n).strip()]
    есть = mcp_servers(engine, cwd) if имена else {}
    даны = {n: есть[n] for n in имена if n in есть}
    нет = [n for n in имена if n not in есть]
    where = Path(where)
    where.parent.mkdir(parents=True, exist_ok=True)
    # Через временный файл и замену: консультант пишет его на каждое
    # сообщение, и параллельный запуск не должен прочитать половину.
    tmp = where.with_name(f"{where.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps({"mcpServers": даны}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    os.replace(tmp, where)
    return ["--strict-mcp-config", "--mcp-config", str(where)], list(даны), нет


def resolve(command: str) -> list[str]:
    """
    Во что превращается имя движка при запуске без терминала.

    Терминальный запуск идёт через ConPTY, и тот сам разбирается с шимами
    npm. Здесь терминала нет, а CreateProcess .cmd напрямую не берёт и
    отвечает «не удаётся найти указанный файл» — притом что файл на месте.
    Поэтому имя разворачивается в полный путь, а шим отдаётся cmd.exe.
    """
    found = shutil.which(command) or command
    if found.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c", found]
    return [found]


def pin(engine: str, model: str) -> tuple[list[str], dict[str, str]]:
    """
    Чем именно закрепить модель. Отдаёт добавку к аргументам и к окружению.

    Флага мало. Замерено на живом запуске: с `--model gemini-3.1-flash-lite`
    балансировщик получил «123» — имя из профиля, а не запрошенное. То же с
    `OPENAI_MODEL` в окружении и с `--settings {"env":{...}}`: выбранный
    профиль пересобирает окружение провайдера под себя и затирает всё.

    Работает единственный способ: `--provider openai` — тогда движок берёт
    настройки провайдера прямо из окружения и профиль не читает вовсе. Поэтому
    профиль приходится повторить целиком, подменив в нём одну модель; адрес и
    ключ берутся из него же, чтобы выбор провайдера остался за человеком.

    Для claude всё по-прежнему `--model`: `--provider` есть только у форка,
    у самого Claude Code такого флага нет — он бы просто не запустился. Свой
    профиль провайдера в `~/.claude.json` при этом лежать может, поэтому
    решает движок, а не наличие профиля.
    """
    if not model or engines.resolve(engine) != "openclaude":
        return (["--model", model], {}) if model else ([], {})
    prof = engines.active_profile(engine)
    openai_like = (prof.get("apiFormat") == "chat_completions"
                   or prof.get("provider") in ("custom", "openai"))
    if not (prof.get("baseUrl") and openai_like):
        return ["--model", model], {}
    return ["--provider", "openai"], {
        "OPENAI_BASE_URL": str(prof["baseUrl"]),
        "OPENAI_MODEL": model,
        "OPENAI_API_FORMAT": str(prof.get("apiFormat") or "chat_completions"),
        # Балансировщик ключа не спрашивает, но без переменной движок считает
        # провайдера ненастроенным и не стартует.
        "OPENAI_API_KEY": str(prof.get("apiKey") or "local"),
    }


@dataclass
class Job:
    id: str
    project: str
    cwd: str
    engine: str
    model: str
    task: str
    parent: str
    timeout: float
    log: str
    argv: list[str] = field(default_factory=list)
    # Чем и откуда пускать. Нужно затем, что запуск теперь бывает отложенным:
    # задача ждёт очереди, и к моменту старта под рукой должно быть всё.
    env: dict = field(default_factory=dict)
    prompt_file: str = ""
    # По умолчанию «в очереди», а не «в работе»: пока процесса нет, задача не
    # работает. С прежним умолчанием новая задача считала в работе саму себя, и
    # при пределе в две штуки вторая уходила в очередь на пустом месте.
    status: str = "queued"       # queued | running | done | failed | timeout | cancelled
    started: float = field(default_factory=time.time)
    ended: float | None = None
    code: int | None = None
    proc: subprocess.Popen | None = None
    # Какие MCP-серверы даны и каких из названных у движка не нашлось.
    # None — строгого списка нет ("all"): движок поднял всё своё.
    mcp: list | None = None
    mcp_missing: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "id": self.id, "project": self.project, "cwd": self.cwd,
            "engine": self.engine, "model": self.model, "task": self.task,
            "parent": self.parent, "status": self.status, "code": self.code,
            "started": self.started, "ended": self.ended,
            "timeout": self.timeout, "log": self.log,
            "elapsed": round((self.ended or time.time()) - self.started, 1),
            "argv": self.argv,
            "mcp": self.mcp, "mcp_missing": self.mcp_missing,
        }


class Delegator:
    """
    Владелец делегированных процессов. Держит их в памяти, как супервизор —
    сессии: переживать собственный перезапуск они всё равно не умеют, а
    история остаётся в журнале событий и в логах на диске.
    """

    def __init__(self, store, deliver=None, parallel: int = 3):
        self.store = store
        # Сколько задач держим в работе разом. На free tier это не украшение:
        # каждый процесс движка ест из тех же двадцати запросов в сутки, и
        # десяток разом означает, что не доедет ни одна. Остальные ждут.
        self.parallel = max(1, int(parallel))
        # Чем доставить результат родителю. Приходит снаружи, чтобы правило
        # доставки жило в одном месте — там же, где обычная отправка по шине.
        self.deliver = deliver
        self.jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    # --- запуск ------------------------------------------------------------

    def start(self, project: str, cwd: str, command: str, engine: str,
              task: str, model: str = "", parent: str = "",
              timeout: float = DEFAULT_TIMEOUT, allow_web: bool = False,
              env_extra: dict[str, str] | None = None,
              mcp=None, mcp_web=None) -> Job:
        cwd = str(Path(cwd).resolve())
        if not Path(cwd).is_dir():
            raise ValueError(f"нет такого каталога: {cwd}")
        task = (task or "").strip()
        if not task:
            raise ValueError("нужна задача: пустой промпт делегировать нечего")
        timeout = max(30.0, min(float(timeout or DEFAULT_TIMEOUT), MAX_TIMEOUT))

        jid = uuid.uuid4().hex[:12]
        log_dir = Path(cwd) / LOG_DIR
        log_dir.mkdir(parents=True, exist_ok=True)
        log = log_dir / f"{jid}.log"

        # Список MCP: из настроек (None — умолчание модуля), с добавкой для
        # поиска, если он разрешён. "all" — без строгого списка, как было.
        имена = DEFAULT_MCP if mcp is None else mcp
        if allow_web and not (isinstance(имена, str) and имена.strip().lower() in MCP_ALL):
            имена = list(имена or []) + [n for n in (DEFAULT_MCP_WEB if mcp_web is None
                                                    else mcp_web or [])
                                        if n not in (имена or [])]
        mcp_argv, mcp_даны, mcp_нет = mcp_args(engine, имена, cwd,
                                              log_dir / f"{jid}.mcp.json")

        argv = [*resolve(command), "--dangerously-skip-permissions", *mcp_argv, "--print"]
        pin_argv, pin_env = pin(engine, model)
        argv += pin_argv
        if not allow_web:
            # Без этого модель в --print может уйти в web-поиск, упереться и
            # спросить разрешения — а ответить ей некому.
            argv += ["--disallowedTools", "WebSearch"]

        # Задача уходит на stdin, а не аргументом. Через шим npm аргументы
        # проходят сквозь cmd.exe, а тот увечит кириллицу, кавычки и переводы
        # строк — то есть ровно то, из чего состоит осмысленный промпт.
        # Заодно файл остаётся рядом с логом: видно, что именно поручали.
        prompt_file = log_dir / f"{jid}.prompt.txt"
        prompt_file.write_text(task, encoding="utf-8")

        env = {k: v for k, v in os.environ.items() if k not in INHERITED}
        # Здесь цвет наоборот вреден: вывод идёт не в терминал, а в файл,
        # который потом читают глазами и разбирают программой. Управляющие
        # последовательности в нём — мусор в обоих случаях.
        env["NO_COLOR"] = "1"
        env.update({str(k): str(v) for k, v in (env_extra or {}).items()})
        # Закрепление модели идёт последним: набор запуска не должен случайно
        # вернуть движок на профиль, у которого модель своя.
        env.update(pin_env)

        job = Job(id=jid, project=project, cwd=cwd, engine=engine, model=model,
                  task=task, parent=parent, timeout=timeout, log=str(log),
                  argv=argv, env=env, prompt_file=str(prompt_file),
                  mcp=mcp_даны if mcp_argv else None, mcp_missing=mcp_нет)
        with self._lock:
            self.jobs[jid] = job
            место = len([j for j in self.jobs.values() if j.status == "running"])

        if место >= self.parallel:
            # Очередь, а не отказ: поручивший не обязан знать, сколько сейчас
            # занято, а отказ заставил бы его повторять попытку вручную.
            job.status = "queued"
            self.store.event("delegate", "queued", {
                "id": jid, "project": project, "cwd": cwd, "engine": engine,
                "model": model, "parent": parent, "в работе": место,
                "предел": self.parallel, "task": task[:400],
            })
            return job

        self._пустить(job)
        return job

    def _пустить(self, job: "Job") -> None:
        """
        Завести процесс задачи. Отдельно от `start`, потому что запуск бывает
        отложенным: задача могла простоять в очереди сколько угодно.
        """
        if job.status == "cancelled":
            return                    # сняли, пока ждала места
        handle = Path(job.log).open("ab")
        feed = Path(job.prompt_file).open("rb")
        try:
            job.proc = subprocess.Popen(
                job.argv, cwd=job.cwd, env=job.env, stdout=handle,
                stderr=subprocess.STDOUT, stdin=feed,
            )
        except OSError as exc:
            handle.close()
            feed.close()
            raise ValueError(f"не удалось запустить {job.argv[0]}: {exc}") from exc
        feed.close()
        job.status = "running"
        job.started = time.time()

        self.store.event("delegate", "started", {
            "id": job.id, "project": job.project, "cwd": job.cwd,
            "engine": job.engine, "model": job.model, "parent": job.parent,
            "timeout": job.timeout, "task": job.task[:400], "log": job.log,
        })
        threading.Thread(target=self._wait, args=(job, handle), daemon=True).start()

    # --- очередь ------------------------------------------------------------

    def в_работе(self) -> int:
        with self._lock:
            return len([j for j in self.jobs.values() if j.status == "running"])

    def _следующая(self) -> None:
        """
        Пустить очередную из ждущих, если освободилось место.

        Зовётся из хвоста `_wait`: место освобождается ровно тогда, когда
        задача кончилась, и опрашивать очередь по часам было бы кругом ни за
        чем.
        """
        while self.в_работе() < self.parallel:
            with self._lock:
                ждут = sorted((j for j in self.jobs.values() if j.status == "queued"),
                              key=lambda j: j.started)
                job = ждут[0] if ждут else None
                if job is not None:
                    # Под тем же замком, что и отмена: иначе между выбором и
                    # запуском её успели бы снять, а она всё равно пошла бы.
                    job.status = "running"
            if job is None:
                return
            try:
                self._пустить(job)
            except Exception as exc:      # не смогли — очередь не держим
                job.status = "failed"
                job.ended = time.time()
                self.store.event("delegate", "failed",
                                 {"id": job.id, "error": str(exc)})
                self._report(job)

    def подобрать_оборванные(self) -> list[dict]:
        """
        Признать мёртвыми задачи, которые унёс перезапуск панели.

        Процессы задач живут в памяти панели и не переживают её. Продолжить их
        нельзя: транскрипта у задачи нет, а запустить заново — значит сделать
        работу дважды и заплатить за неё дважды. Поэтому не воскрешаем, а
        закрываем и говорим родителю: он ждёт письма, которого иначе не будет
        никогда.

        Ищем по журналу: «начата» без парного конца. Журнал переживает
        перезапуск, память — нет, и это единственный след.
        """
        начатые: dict[str, dict] = {}
        with self.store._conn() as c:
            for r in c.execute("SELECT kind, payload FROM events"
                               " WHERE source='delegate' ORDER BY at"):
                try:
                    d = json.loads(r["payload"] or "{}")
                except ValueError:
                    continue
                jid = d.get("id")
                if not jid:
                    continue
                if r["kind"] in ("started", "queued"):
                    начатые[jid] = d
                else:
                    начатые.pop(jid, None)
        оборваны = []
        for jid, d in начатые.items():
            self.store.event("delegate", "оборвано",
                             {"id": jid, "почему": "перезапуск панели"})
            оборваны.append(d)
            родитель = d.get("parent") or ""
            if родитель and self.deliver is not None:
                try:
                    self.deliver(
                        f"делегат {jid}", родитель,
                        "Задача оборвана перезапуском панели и НЕ возобновлена: у "
                        "делегированной задачи нет транскрипта, продолжить её нечем, "
                        "а запускать заново значит сделать работу дважды. "
                        f"Задача: {str(d.get('task') or '')[:400]} "
                        f"Лог остался: {d.get('log') or '—'}",
                        "делегирование оборвано")
                except Exception:
                    pass
        return оборваны

    def _wait(self, job: Job, handle) -> None:
        # Снятие человеком решает исход само. Раньше поток-ожидатель, дождавшись
        # убитого процесса, видел ненулевой код и перетирал «cancelled» на
        # «failed» — родителю уходило «упала», хотя её сняли руками.
        try:
            job.code = job.proc.wait(timeout=job.timeout)
            if job.status != "cancelled":
                job.status = "done" if job.code == 0 else "failed"
        except subprocess.TimeoutExpired:
            # Зависший процесс не освободится сам: в --print он ждёт ответа,
            # которого никто не даст. Убиваем и говорим об этом прямо.
            if job.status != "cancelled":
                job.status = "timeout"
            try:
                job.proc.kill()
                job.proc.wait(timeout=10)
            except Exception:
                pass
        except Exception:
            if job.status != "cancelled":
                job.status = "failed"
        finally:
            job.ended = time.time()
            try:
                handle.close()
            except Exception:
                pass

        self.store.event("delegate", job.status, {
            "id": job.id, "code": job.code, "elapsed": job.as_dict()["elapsed"],
            "model": job.model, "engine": job.engine, "log": job.log,
        })
        self._report(job)
        # Место освободилось — пускаем следующую из очереди.
        self._следующая()

    def _report(self, job: Job) -> None:
        """Отдать результат родителю, если он был назван."""
        if not job.parent or self.deliver is None:
            return
        head = (f"задача делегирована {job.engine}"
                + (f" на модели {job.model}" if job.model else "")
                + f", итог: {job.status}"
                + (f" (код {job.code})" if job.code is not None else "")
                + f", {job.as_dict()['elapsed']} с")
        body = f"{head}\n\nЗадача: {job.task[:400]}\n\nХвост лога:\n{self.tail(job.id)}"
        try:
            self.deliver(f"делегат {job.id}", job.parent, body,
                         f"делегирование {job.status}")
        except Exception:
            pass    # доставка не имеет права уронить учёт задачи

    # --- чтение и управление ------------------------------------------------

    def tail(self, jid: str, limit: int = TAIL) -> str:
        job = self.jobs.get(jid)
        if job is None:
            return ""
        p = Path(job.log)
        if not p.is_file():
            return "лог пуст"
        try:
            st = p.stat()
            with p.open("rb") as fh:
                if st.st_size > limit:
                    fh.seek(st.st_size - limit)
                return fh.read().decode("utf-8", errors="replace")
        except OSError as exc:
            return f"лог не прочитан: {exc}"

    def alive(self, jid: str) -> bool:
        job = self.jobs.get(jid)
        return bool(job and job.proc and job.proc.poll() is None)

    def cancel(self, jid: str) -> bool:
        job = self.jobs.get(jid)
        if job is None:
            return False
        with self._lock:
            if job.status == "queued" and job.proc is None:
                # Ждущая в очереди: процесса у неё нет, снимать нечего — но
                # и пускать её потом нельзя. Раньше отмена отвечала «нет» и
                # задача всё равно шла, когда освобождалось место.
                job.status = "cancelled"
                job.ended = time.time()
                ждала = True
            else:
                ждала = False
        if ждала:
            self.store.event("delegate", "cancelled", {"id": jid, "в очереди": True})
            # Родитель ждёт письма об этой задаче: ни процесса, ни потока-
            # ожидателя у неё не было, и сказать больше некому.
            self._report(job)
            return True
        if job.proc is None or job.status in ("done", "failed", "timeout", "cancelled"):
            # Кончилась сама — переписывать её исход «снятием» значило бы
            # соврать о том, чем она кончилась.
            return False
        # Отметка ДО снятия: поток-ожидатель проснётся от смерти процесса и
        # должен уже видеть, что её сняли, а не решить «упала».
        прежнее = job.status
        job.status = "cancelled"
        if job.proc.poll() is None:
            try:
                job.proc.kill()
            except Exception:
                job.status = прежнее      # не сняли — и врать, что сняли, нельзя
                return False
        self.store.event("delegate", "cancelled", {"id": jid})
        return True

    def listing(self, cwd: str = "") -> list[dict]:
        rows = [j.as_dict() for j in self.jobs.values()
                if not cwd or j.cwd.lower() == cwd.lower()]
        rows.sort(key=lambda r: -r["started"])
        return rows
