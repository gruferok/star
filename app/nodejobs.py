"""
Задачи поверх реестра узлов: постановка, передачи кусками (наборы, снимки,
артефакты), лог для вкладки, сверка после обрыва, файловый API привязанного
режима. Планировщик решает «куда», здесь — «как довезти и что записать».
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import re
import tarfile
import time
from pathlib import Path

import frame
import jobspec

CHUNK = 64 * 1024
STATUS_OF_OUTCOME = {"ok": "done", "failed": "failed", "timeout": "timeout", "memory-limit": "failed",
                     "cancelled": "cancelled", "evicted": "evicted", "lost-bundle": "failed", "lost": "lost"}
# Сообщения, по которым видно, что узел задачу держит или ведёт: на такое от
# узла, которому задача не назначена, панель отвечает job.cancel (см. _mine).
LIVENESS = frozenset({"job.accepted", "job.started", "job.log", "job.progress", "job.paused", "job.resumed", "job.artifact"})
REFUSED_KEEP = 600.0  # секунд помнить отказ узла; планировщику нужна минута (REFUSE_COOLDOWN), дальше запись — мусор


def _num(v, default: float = 0.0) -> float:
    """Число от узла — с недоверием: чужое сообщение может прислать что угодно."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _int_or_none(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class _Sink:
    """Приём одной передачи от узла: файл, размер, хэш; закрывается на END."""

    def __init__(self, path: Path, size: int, sha256: str, on_done):
        self.path, self.size, self.sha, self.on_done = path, size, sha256, on_done
        self.f = open(path, "wb")
        self.h = hashlib.sha256()
        self.got = 0

    def write(self, data: bytes) -> None:
        self.f.write(data)
        self.h.update(data)
        self.got += len(data)

    def close(self) -> str | None:
        self.f.close()
        if self.got != self.size:
            return f"получено {self.got} из {self.size}"
        if self.sha and self.h.hexdigest() != self.sha:
            return "хэш не сошёлся"
        return None


def _safe_extract(tar: tarfile.TarFile, dst: Path) -> None:
    """
    Только внутрь `dst`. `str(p).startswith(str(dst))` — ловушка: у
    `out/` и `out2/` общий префикс строки без разделителя, и участник
    `../out2/x` тихо ложится рядом с распаковкой, а `../out.txt` —
    поверх захваченного stdout задачи. Сравнение через `parents`
    разделитель пути учитывает всегда.
    """
    dst = dst.resolve()
    for m in tar.getmembers():
        p = (dst / m.name).resolve()
        if not (p == dst or dst in p.parents) or m.issym() or m.islnk():
            continue
        tar.extract(m, dst)


def build_snapshot(spec: dict, dst: Path) -> tuple[int, str]:
    """
    tar.gz из корней снимка по include/exclude. Один корень — его содержимое в
    work/, несколько — каждый в work/<имя каталога>/. Потолок workspace.max_mb:
    больше — ValueError, агенту скажут «снимок велик, сузьте exclude».
    """
    ws = spec["workspace"]
    roots = ws["roots"]
    limit = int(ws.get("max_mb") or 512) << 20
    total = 0
    with tarfile.open(dst, "w:gz", compresslevel=6) as tar:
        for r in roots:
            base = Path(r["path"])
            if not base.is_dir():
                raise ValueError(f"корень снимка не каталог: {base}")
            prefix = "" if len(roots) == 1 else base.name + "/"
            for dirpath, dirnames, filenames in os.walk(base):
                rel_dir = Path(dirpath).relative_to(base).as_posix()
                rel_dir = "" if rel_dir == "." else rel_dir + "/"
                # Исключённые каталоги не обходятся вовсе: node_modules — это минуты.
                dirnames[:] = [d for d in dirnames if not any(jobspec.glob_match(rel_dir + d + "/x", e) or
                                                              jobspec.glob_match(rel_dir + d, e.rstrip("/*")) for e in r["exclude"])]
                for fn in filenames:
                    rel = rel_dir + fn
                    if not any(jobspec.glob_match(rel, i) for i in r["include"]):
                        continue
                    if any(jobspec.glob_match(rel, e) for e in r["exclude"]):
                        continue
                    full = Path(dirpath) / fn
                    try:
                        size = full.stat().st_size
                    except OSError:
                        continue
                    total += size
                    if total > limit:
                        raise ValueError(f"снимок больше {limit >> 20} МБ: сузьте include/exclude или поднимите workspace.max_mb")
                    tar.add(full, arcname=prefix + rel, recursive=False)
    h = hashlib.sha256()
    with open(dst, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return dst.stat().st_size, h.hexdigest()


class JobFlow:
    def __init__(self, store, reg, root: Path, cfg_get, log=print):
        self.store, self.reg, self.root, self.cfg_get, self.log = store, reg, Path(root), cfg_get, log
        self.on_terminal = None
        self.on_done = None
        self.watchers: dict[str, set[asyncio.Queue]] = {}
        self._watch_drops: dict[str, int] = {}  # jid → сколько строк лога не влезло в очередь вкладки
        self.refused: dict[tuple[str, str], float] = {}
        self._sinks: dict[tuple[str, int], _Sink] = {}
        self._art_tasks: dict[str, asyncio.Task] = {}  # jid → фоновая распаковка финального артефакта
        self._finishing: set[str] = set()  # jid, чей job.done уже учитывается отдельной задачей (ждёт распаковку)
        self._log_pos: dict[str, int] = {}  # jid → сплошная граница лога (кэш файла log_pos)
        self._log_pending: dict[str, dict[int, int]] = {}  # jid → {pos: next} записей, забежавших вперёд границы
        self._bg: set[asyncio.Task] = set()
        (self.root / "jobs").mkdir(parents=True, exist_ok=True)

    def _spawn(self, coro) -> None:
        t = asyncio.create_task(coro)
        self._bg.add(t)
        t.add_done_callback(self._bg.discard)

    def job_dir(self, jid: str) -> Path:
        d = self.root / "jobs" / jid
        d.mkdir(parents=True, exist_ok=True)
        return d

    # --- постановка -----------------------------------------------------------

    def _secrets(self, names: list[str]) -> dict[str, str]:
        src = (self.cfg_get() or {}).get("secrets") or {}
        out = {}
        for n in names:
            v = src.get(n) if isinstance(src, dict) else None
            if v is None:
                v = os.environ.get(n)
            if v is not None:
                out[n] = str(v)
        return out

    async def submit(self, link, job: dict, bundle: dict | None) -> bool:
        jid, nid = job["id"], link.node["id"]
        spec = job["spec"]
        d = self.job_dir(jid)
        (d / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        log_pos = int((job.get("log_pos") or 0))
        try:
            wired = jobspec.wire(spec, jid, bundle, log_pos)
        except ValueError as exc:
            self.store.job_update(jid, status="failed", error=str(exc), finished_at=time.time())
            return False
        attempts = int(job.get("attempts") or 0)
        # Строка помечается assigned ДО отправки, не после: узел, ответивший
        # job.accepted быстрее, чем наш await send() вернёт управление, иначе
        # застал бы задачу ещё без node_id — и _mine() отбросил бы его ответ
        # как чужой. Отказ отправки откатывает пометку назад. assigned_at —
        # для таймаута постановки у планировщика.
        self.store.job_update(jid, status="assigned", node_id=nid, error=None, assigned_at=time.time(),
                              log_path=str(d / "log.txt"), attempts=attempts)
        if not await self.reg.send(nid, {"t": "job.submit", "job": wired}):
            self.store.job_update(jid, status="queued", node_id=None, assigned_at=None)
            return False
        # Позиция лога — та, что сказали узлу: при перестановке он начинает
        # лог с нуля, и хранимая позиция прежней попытки иначе заставила бы
        # _append_log отбрасывать строки новой как повторы. Забежавшие
        # диапазоны прежней попытки — тоже прочь.
        self._set_log_pos(jid, log_pos)
        self._log_pending.pop(jid, None)
        if attempts:
            # Попытки делят один log.txt: без разделителя вывод второй шёл бы
            # сразу за первой, и в вкладке их не различить.
            self._append_log(jid, "err", f"--- попытка {attempts + 1} ---\n", None, mark=True)
        self.store.job_event(jid, "submitted", {"node": link.node["name"], "bundle": (bundle or {}).get("hash")})
        # Секреты — всегда отдельным сообщением, пусть и пустым: узел ждёт его.
        await self.reg.send(nid, {"t": "job.secrets", "id": jid, "env": self._secrets(spec.get("secrets") or [])})
        return True

    async def cancel(self, jid: str) -> bool:
        j = self.store.job(jid)
        if not j:
            return False
        if j["status"] == "queued":
            self.store.job_update(jid, status="cancelled", outcome="cancelled", finished_at=time.time())
            self.store.job_event(jid, "cancelled", {"where": "queue"})
            return True
        if j["status"] in self.store.ACTIVE_JOB and j.get("node_id"):
            return await self.reg.send(j["node_id"], {"t": "job.cancel", "id": jid})
        return False

    async def pause(self, jid: str, on: bool) -> bool:
        j = self.store.job(jid)
        if not j or j["status"] not in ("running", "paused") or not j.get("node_id"):
            return False
        return await self.reg.send(j["node_id"], {"t": "job.pause" if on else "job.resume", "id": jid})

    # --- сообщения узла -------------------------------------------------------

    async def _mine(self, link, msg) -> dict | None:
        """
        Строка задачи, если она назначена этому узлу; чужие сообщения — в
        журнал и с ответом узлу. Ответ обязателен: узел, принявший задачу
        позже ASSIGN_TIMEOUT (сеть встала на минуту, rimma сменила адрес),
        крутит её у себя, пока панель ставит ту же задачу заново на другой
        узел, — двойное исполнение с побочными эффектами и занятый слот
        max_jobs до следующего переподключения. job.cancel по первому же
        живому сообщению снимает сироту сразу; узлу он идемпотентен.
        Завершённой чужой задаче — job.forget: снимать нечего.
        """
        jid = msg.get("id")
        t = msg.get("t")
        j = self.store.job(jid) if isinstance(jid, str) else None
        if not j:
            self.log(f"узел «{link.node['name']}»: сообщение о неизвестной задаче {str(jid)[:8]} ({t})")
            if isinstance(jid, str) and t in LIVENESS:
                await self.reg.send(link.node["id"], {"t": "job.cancel", "id": jid})
            elif isinstance(jid, str) and t == "job.done":
                await self.reg.send(link.node["id"], {"t": "job.forget", "id": jid})
            return None
        if j.get("node_id") != link.node["id"]:
            self.log(f"узел «{link.node['name']}»: задача {jid[:8]} назначена не ему — {t} отброшено")
            if t in LIVENESS:
                await self.reg.send(link.node["id"], {"t": "job.cancel", "id": jid})
                self.store.job_event(jid, "orphan", {"node": link.node["name"], "msg": t})
                # Этот узел — мимо на минуту (REFUSE_COOLDOWN): перестановка
                # той же задачи на него в тот же такт застала бы у него
                # снятую копию, и его идемпотентный submit дослал бы старый
                # итог cancelled вместо нового запуска.
                self.refused[(jid, link.node["id"])] = time.time()
            elif t == "job.done":
                await self.reg.send(link.node["id"], {"t": "job.forget", "id": jid})
            return None
        return j

    async def on_msg(self, link, msg: dict) -> None:
        t = msg.get("t")
        nid = link.node["id"]
        if t == "bundle.need":
            self._spawn(self.send_bundle(link, str(msg.get("hash") or "")))
            return
        if t == "bundle.cached":
            if isinstance(msg.get("hash"), str):
                link.bundles.add(msg["hash"])
            return
        if t == "fs.list":
            # Задачей, не await: иначе до 64 МБ fs.read держат приёмный
            # цикл этого узла, и job.log/job.done/ответ на PING всех его
            # остальных задач ждут своей очереди за одним чтением диска.
            self._spawn(self._fs_list(link, msg))
            return
        if t == "fs.read":
            self._spawn(self._fs_read(link, msg))
            return
        j = await self._mine(link, msg)
        if not j:
            return
        jid = j["id"]
        # lost — не конец для своего узла: панель так отметила задачу, пока
        # узел молчал, а он вернулся и ведёт её дальше (или уже довёл). Его
        # job.started/log/done принимаются как у идущей задачи.
        terminal = j["status"] in self.store.TERMINAL_JOB and j["status"] != "lost"
        if t == "job.accepted":
            if j["status"] == "assigned":
                self.store.job_update(jid, status="preparing")
                self.store.job_event(jid, "accepted")
                if j["spec"]["workspace"]["mode"] == "snapshot":
                    self._spawn(self.send_snapshot(link, j))
        elif t == "job.refused":
            reason = str(msg.get("reason") or "узел отказал")
            now = time.time()
            self.refused[(jid, nid)] = now
            # Иначе словарь растёт на запись с каждым отказом всю жизнь панели.
            for key in [k for k, at in self.refused.items() if now - at > REFUSED_KEEP]:
                del self.refused[key]
            self.store.job_update(jid, status="queued", node_id=None, assigned_at=None, error=f"{link.node['name']}: {reason}")
            self.store.job_event(jid, "refused", {"node": link.node["name"], "reason": reason})
        elif t == "job.started":
            if not terminal:
                fields = dict(status="running", outcome=None, finished_at=None)
                if not j.get("started_at"):
                    fields["started_at"] = time.time()
                    # Событие — один раз: узел повторяет job.started на каждой
                    # сверке, и без этого карточка после пары переподключений
                    # была бы усыпана «started».
                    self.store.job_event(jid, "started", {"limits": msg.get("limits"), "storage": msg.get("storage")})
                self.store.job_update(jid, **fields)
        elif t == "job.log":
            self._append_log(jid, str(msg.get("s") or "out"), str(msg.get("text") or ""), msg.get("next"), msg.get("pos"))
        elif t == "job.progress":
            if not terminal:
                self.store.job_update(jid, cpu_s=_num(msg.get("cpu_s")), peak_mb=_num(msg.get("peak_mb")))
        elif t == "job.paused":
            if not terminal:
                self.store.job_update(jid, status="paused")
                self.store.job_event(jid, "paused", {"reason": msg.get("reason")})
        elif t == "job.resumed":
            if not terminal:
                self.store.job_update(jid, status="running")
                self.store.job_event(jid, "resumed")
        elif t == "job.artifact":
            self._expect_artifact(link, j, msg)
        elif t == "job.done":
            if terminal or jid in self._finishing:
                return  # повтор после сверки — уже учтено (или ещё доучитывается)
            if jid in self._art_tasks:
                # Распаковка финального артефакта ещё идёт, и _finish её
                # дождётся. Но ждать здесь, внутри приёмного цикла узла,
                # нельзя: job.log/job.done остальных его задач и ответ на
                # PING встали бы за одной распаковкой — та же беда, что была
                # у fs.read. Уводим в задачу; повтор job.done за это время
                # (после переподключения и сверки) отсекает _finishing.
                self._finishing.add(jid)
                self._spawn(self._finish_detached(link, j, msg))
                return
            await self._finish(link, j, msg)

    def _append_log(self, jid: str, stream: str, text: str, nxt, pos=None, mark: bool = False) -> None:
        d = self.job_dir(jid)
        # Каждая запись лога ложится на диск ровно один раз, в каком бы
        # порядке ни пришла. log_pos — СПЛОШНАЯ граница: всё до неё уже на
        # диске. Запись с pos выше границы (после переподключения узел шлёт
        # свежие строки живьём раньше, чем дошлёт пропущенные за обрыв по
        # job.sync) пишется сразу, но границу не двигает — её диапазон
        # запоминается как забежавший вперёд; иначе job.sync спросил бы с
        # позиции за пропуском, а досылку пропущенных строк отбросил бы как
        # повтор: вместо задвоения — потеря. Запись на самой границе двигает
        # её вперёд и через все примкнувшие забежавшие диапазоны. Повтор —
        # либо ниже границы, либо уже среди забежавших — отбрасывается.
        advance = None
        if isinstance(pos, (int, float)) and isinstance(nxt, (int, float)):
            pos, nxt = int(pos), int(nxt)
            stored = self.log_pos(jid)
            pend = self._log_pending.setdefault(jid, {})
            if pos < stored or pos in pend:
                return
            if pos == stored:
                advance = nxt
                while advance in pend:
                    advance = pend.pop(advance)
            else:
                pend[pos] = nxt
        elif isinstance(nxt, (int, float)):
            advance = int(nxt)  # без pos (прямой вызов): граница по слову вызывающего
        # newline="": лог узла байт-в-байт (\n из log.jsonl), без перевода
        # Python'ом в \r\n на Windows — иначе бинарное чтение хвоста
        # (log_text) и текстовое (out_err) расходились бы посимвольно.
        with open(d / "log.txt", "a", encoding="utf-8", errors="replace", newline="") as f:
            f.write(text)
        if not mark:  # разделитель попыток — только в общий лог, потоки задачи он не портит
            with open(d / ("out.txt" if stream == "out" else "err.txt"), "a", encoding="utf-8", errors="replace", newline="") as f:
                f.write(text)
        if advance is not None:
            self._set_log_pos(jid, advance)  # после записи: сорвись она — граница не уйдёт вперёд
        for q in list(self.watchers.get(jid) or ()):
            try:
                q.put_nowait(text)
            except asyncio.QueueFull:
                # Отстающая вкладка не должна тормозить узел: строку теряем,
                # но не молча — считаем и говорим об этом один раз на задачу,
                # а не на каждый потерянный кусок.
                n = self._watch_drops.get(jid, 0) + 1
                self._watch_drops[jid] = n
                if n == 1:
                    self.log(f"задача {jid[:8]}: вкладка отстала, строки лога теряются")

    def log_pos(self, jid: str) -> int:
        # Кэш поверх файла: позиция нужна на каждую строку лога (отсев
        # повторов), а файл переживает перезапуск панели.
        v = self._log_pos.get(jid)
        if v is None:
            p = self.root / "jobs" / jid / "log_pos"
            try:
                v = int(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                v = 0
            self._log_pos[jid] = v
        return v

    def _set_log_pos(self, jid: str, pos: int) -> None:
        self._log_pos[jid] = pos
        (self.job_dir(jid) / "log_pos").write_text(str(pos), encoding="utf-8")

    def _expect_artifact(self, link, j: dict, msg: dict) -> None:
        name = str(msg.get("name") or "")
        name = re.sub(r"[^\w./-]", "_", name).replace("..", "_").lstrip("/")
        if not name:
            return
        d = self.job_dir(j["id"])
        final = bool(msg.get("final"))
        path = d / "out.tar.gz" if final else d / "out" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        jid = j["id"]

        size = int(msg.get("size") or 0)

        def done(err: str | None):
            if err:
                self.store.job_event(jid, "artifact-failed", {"name": name, "error": err})
                path.unlink(missing_ok=True)
                return
            if final:
                # Распаковка — до artifacts.max_mb (по умолчанию 512 МБ)
                # gzip: синхронно она занимала бы цикл событий панели целиком
                # на секунды. Задачей, в потоке — on_end этим не блокируется.
                # Ссылка в self._art_tasks — чтобы _finish дождался её на
                # job.done, который узел шлёт сразу вслед за артефактом.
                t = asyncio.create_task(self._finish_artifact(jid, path, d, name, size))
                self._art_tasks[jid] = t
                self._bg.add(t)

                def _cleanup(_t, jid=jid) -> None:
                    self._bg.discard(_t)
                    # Только свою ссылку: после сверки узел мог прислать
                    # артефакт заново, и в словаре уже лежит новая задача.
                    if self._art_tasks.get(jid) is _t:
                        del self._art_tasks[jid]
                t.add_done_callback(_cleanup)
                return
            self.store.job_event(jid, "artifact", {"name": name, "size": size, "final": False})
        self._sinks[(link.node["id"], int(msg.get("ch") or 0))] = _Sink(path, size, str(msg.get("sha256") or ""), done)

    async def _finish_artifact(self, jid: str, path: Path, d: Path, name: str, size: int) -> None:
        out = d / "out"
        out.mkdir(exist_ok=True)

        def extract() -> None:
            with tarfile.open(path) as tar:
                _safe_extract(tar, out)
        try:
            await asyncio.to_thread(extract)
        except Exception as exc:
            self.store.job_event(jid, "artifact-failed", {"name": name, "error": str(exc)})
            self.log(f"распаковка артефакта задачи {jid[:8]}: {type(exc).__name__}: {exc}")
            return
        finally:
            path.unlink(missing_ok=True)
        self.store.job_update(jid, artifacts_path=str(out))
        self.store.job_event(jid, "artifact", {"name": name, "size": size, "final": True})

    def on_chunk(self, link, ch: int, data: bytes) -> None:
        key = (link.node["id"], ch)
        s = self._sinks.get(key)
        if s is None:
            return
        try:
            s.write(data)
        except Exception as exc:
            # Не оставляем сток на месте: без уборки каждый следующий кусок
            # той же передачи повторял бы ту же ошибку в журнал до самого END.
            self._sinks.pop(key, None)
            with contextlib.suppress(Exception):
                s.f.close()
            self.log(f"приём файла узла «{link.node['name']}»: {type(exc).__name__}: {exc}")
            # Через тот же on_done(err), что и у END с расхождением размера:
            # событие artifact-failed в карточке задачи и уборка недописанного
            # файла — иначе об оборванном артефакте знал бы только журнал.
            try:
                s.on_done(f"запись: {type(exc).__name__}: {exc}")
            except Exception as exc2:
                self.log(f"артефакт задачи: {type(exc2).__name__}: {exc2}")

    def on_end(self, link, ch: int) -> None:
        s = self._sinks.pop((link.node["id"], ch), None)
        if s is not None:
            try:
                s.on_done(s.close())
            except Exception as exc:  # артефакт не должен ронять связь
                self.log(f"артефакт задачи: {type(exc).__name__}: {exc}")

    def on_link_closed(self, link) -> None:
        for key in [k for k in self._sinks if k[0] == link.node["id"]]:
            s = self._sinks.pop(key)
            s.f.close()
            s.path.unlink(missing_ok=True)

    async def _finish_detached(self, link, j: dict, msg: dict) -> None:
        """_finish задачей, не в приёмном цикле узла: ошибки — в журнал, метка _finishing — снять."""
        jid = j["id"]
        try:
            await self._finish(link, j, msg)
        except Exception as exc:
            # В приёмном цикле это ловил бы Registry._on_msg; у задачи
            # ловить некому, а «исключение никто не забрал» всплыло бы
            # только при сборке мусора.
            self.log(f"итог задачи {jid[:8]} не записан: {type(exc).__name__}: {exc}")
        finally:
            self._finishing.discard(jid)

    async def _finish(self, link, j: dict, msg: dict) -> None:
        jid = j["id"]
        # Узел шлёт job.done сразу вслед за финальным артефактом; его
        # распаковка идёт отдельной задачей (self._art_tasks) и могла не
        # успеть. Ждём здесь, до исхода и письма — иначе «артефакты N МБ»
        # (server._job_done_notice) и /api/jobs/{id}.artifacts видят out/
        # пустым или распакованным наполовину. shield — чтобы истечение
        # таймаута обрывало только это ожидание, а не саму распаковку.
        art = self._art_tasks.get(jid)
        if art is not None:
            try:
                await asyncio.wait_for(asyncio.shield(art), timeout=300)
            except asyncio.TimeoutError:
                self.log(f"задача {jid[:8]}: распаковка артефакта не уложилась в 300 с, считаем исход не дожидаясь")
            except Exception:
                pass  # свою причину _finish_artifact уже записала событием
            # Пока ждали, строку мог переписать кто-то ещё: сверка после
            # переподключения (lost → requeued), отмена. Поверх такого
            # «done» не пишем — узлу про эту задачу скажет следующая сверка.
            cur = self.store.job(jid)
            if not cur or (cur["status"] in self.store.TERMINAL_JOB and cur["status"] != "lost") \
                    or cur.get("node_id") != link.node["id"]:
                self.log(f"задача {jid[:8]}: за время распаковки стала {cur['status'] if cur else 'удалённой'} — job.done отброшен")
                return
        outcome = str(msg.get("outcome") or "failed")
        status = STATUS_OF_OUTCOME.get(outcome, "failed")
        if status == "lost" and not (j["spec"].get("politeness") or {}).get("preemptible", True):
            # lost от самого узла («узел перезапущен»): вытесняемую задачу
            # on_terminal переставит, а невытесняемой ждать час возврата узла
            # незачем — узел уже вернулся и сказал, что задачи нет. Причина
            # узла остаётся в error.
            status = "failed"
        now = time.time()
        # Числа и rc — с недоверием: чужое сообщение может прислать строку
        # там, где ждут число, или объект там, где ждут rc. `job_update` бьёт
        # прямо в колонки sqlite, и без коэрции такое значение роняло бы
        # исключение внутрь приёмного цикла узла (см. журнал правок).
        error = str(msg.get("error")) if msg.get("error") else ("узел перезапущен посреди задачи" if outcome == "lost" else None)
        self.store.job_update(jid, status=status, outcome=outcome, rc=_int_or_none(msg.get("rc")),
                              wall_s=_num(msg.get("wall_s")), cpu_s=_num(msg.get("cpu_s")),
                              peak_mb=_num(msg.get("peak_mb")), finished_at=now, error=error)
        self.store.job_event(jid, "done", {"outcome": outcome, "rc": msg.get("rc"), "dropped": msg.get("dropped"),
                                           "limits": msg.get("limits")})
        for q in list(self.watchers.get(jid) or ()):
            with contextlib.suppress(asyncio.QueueFull):
                q.put_nowait(None)  # конец потока для вкладки
        self._log_pending.pop(jid, None)  # лога больше не будет; память за задачей не держим
        row = self.store.job(jid)
        owner = row.get("owner") or {}
        if owner.get("canary"):
            self._record_canary(row)
        requeued = False
        if self.on_terminal is not None:
            try:
                requeued = bool(self.on_terminal(row))
            except Exception as exc:
                self.log(f"on_terminal задачи {jid[:8]}: {type(exc).__name__}: {exc}")
        if not requeued and self.on_done is not None:
            try:
                self.on_done(self.store.job(jid))
            except Exception as exc:
                self.log(f"on_done задачи {jid[:8]}: {type(exc).__name__}: {exc}")
        # Узел держит завершённую задачу в hello до нашего слова.
        await self.reg.send(link.node["id"], {"t": "job.forget", "id": jid})

    def _record_canary(self, row: dict) -> None:
        out, _ = self.out_err(row["id"])
        line = next((ln for ln in out.splitlines() if ln.startswith("CANARY ")), "")
        results = {"outcome": row.get("outcome"), "seconds": row.get("wall_s"), "peak_mb": row.get("peak_mb")}
        with contextlib.suppress(ValueError):
            results.update(json.loads(line[7:]) if line else {})
        self.store.node_bench_add(row["owner"]["canary"], "canary", results, None)

    # --- сверка ---------------------------------------------------------------

    async def on_hello(self, link, briefs: list[dict]) -> None:
        nid = link.node["id"]
        seen = set()
        for b in briefs:
            jid = b.get("id")
            if not isinstance(jid, str):
                continue
            seen.add(jid)
            j = self.store.job(jid)
            # lost на своём узле — не terminal для сверки: панель так отметила
            # задачу, пока узел молчал дольше LOST_AFTER, а невытесняемая
            # (фасад fast, канарейка) ждёт его возврата до часа именно ради
            # этого момента. Узел вернулся с ней — ведём дальше или принимаем
            # итог, а не отвечаем forget и держим строку до истечения часа.
            lost_mine = bool(j) and j["status"] == "lost" and j.get("node_id") == nid
            if not j or (j["status"] in self.store.TERMINAL_JOB and not lost_mine):
                await self.reg.send(nid, {"t": "job.forget", "id": jid})
            elif j.get("node_id") != nid:
                # Переставлена, пока узла не было: там она лишняя.
                await self.reg.send(nid, {"t": "job.cancel" if b.get("status") != "done" else "job.forget", "id": jid})
            else:
                if lost_mine:
                    # Узел говорит done — возвращаем running: по job.sync он
                    # дошлёт лог, артефакты и job.done, и _finish поставит исход.
                    back = b.get("status") if b.get("status") in ("running", "paused", "preparing") else "running"
                    self.store.job_update(jid, status=back, outcome=None, finished_at=None, error=None)
                    self.store.job_event(jid, "recovered", {"node": link.node["name"], "node_status": b.get("status")})
                elif b.get("status") in ("running", "paused", "preparing") and j["status"] != b["status"]:
                    self.store.job_update(jid, status=b["status"])
                self.store.job_event(jid, "synced", {"node_status": b.get("status")})
                await self.reg.send(nid, {"t": "job.sync", "id": jid, "log_pos": self.log_pos(jid)})
                if b.get("status") == "preparing":
                    # Секреты идут отдельным кадром сразу за job.submit; обрыв
                    # между ними оставил бы узел стартовать через 30 с без
                    # них. Повтор узлу безвреден (secretsOK).
                    await self.reg.send(nid, {"t": "job.secrets", "id": jid,
                                              "env": self._secrets(j["spec"].get("secrets") or [])})
                    # Снимок — одноразовая передача, а не задача узла: job.sync
                    # досылает лог и артефакты готовой задачи, но не переигрывает
                    # снимок, оборванный посреди пересылки. Без этого задача,
                    # застрявшая в preparing на обрыве, ждёт потери узла
                    # (LOST_AFTER) и час до failed вместо того, чтобы просто
                    # продолжиться. Только по слову узла «preparing»: узлу с
                    # готовой задачей снимок ни к чему. build_snapshot каждый
                    # раз собирает tar с нуля — переслать его заново безопасно.
                    if j["spec"]["workspace"]["mode"] == "snapshot":
                        self._spawn(self.send_snapshot(link, self.store.job(jid) or j))
        for j in self.store.jobs(node_id=nid, status="lost", limit=200):
            if j["id"] not in seen:
                # Узел вернулся, а этой задачи у него нет (перезапущен и всё
                # стёр): ждать час возврата больше незачем — её не вернёт никто.
                # Письма нет, как и у часового срока: владелец его получил,
                # когда задача стала lost.
                self.store.job_update(j["id"], status="failed", finished_at=time.time(),
                                      error="узел вернулся без этой задачи")
                self.store.job_event(j["id"], "failed", {"error": "узел вернулся без этой задачи", "node": link.node["name"]})
        for j in self.store.jobs_active_by_node().get(nid, []):
            if j["id"] not in seen and j["status"] in ("preparing", "running", "paused"):
                # Узел не знает задачу (перезапущен и всё стёр): потеряна.
                self.store.job_update(j["id"], status="lost", outcome="lost", finished_at=time.time(),
                                      error="узел вернулся без этой задачи")
                self.store.job_event(j["id"], "lost", {"node": link.node["name"]})
                row = self.store.job(j["id"])
                requeued = False
                if self.on_terminal is not None:
                    try:
                        requeued = bool(self.on_terminal(row))
                    except Exception as exc:
                        self.log(f"on_terminal (сверка) задачи {j['id'][:8]}: {type(exc).__name__}: {exc}")
                if not requeued and self.on_done is not None:
                    try:
                        self.on_done(row)
                    except Exception as exc:
                        self.log(f"on_done (сверка) задачи {j['id'][:8]}: {type(exc).__name__}: {exc}")

    # --- передачи -------------------------------------------------------------

    async def _send_file(self, link, path: Path, ch: int) -> bool:
        nid = link.node["id"]
        try:
            with open(path, "rb") as f:
                while True:
                    data = await asyncio.to_thread(f.read, CHUNK)
                    if not data:
                        break
                    if link is not self.reg.links.get(nid):
                        return False
                    await link.send(frame.CHUNK, data, ch)
            await link.send(frame.END, b"", ch)
            return True
        except Exception as exc:
            self.log(f"передача узлу «{link.node['name']}» оборвана: {type(exc).__name__}: {exc}")
            return False

    async def send_bundle(self, link, hash: str) -> None:
        b = self.store.bundle(hash) if len(hash) == 64 else None
        nid = link.node["id"]
        if not b or not Path(b["path"]).exists():
            await self.reg.send(nid, {"t": "bundle.refused", "hash": hash, "reason": "такого набора на панели нет"})
            return
        m = b["manifest"] or {}
        ch = link.next_ch()
        if not await self.reg.send(nid, {"t": "bundle.offer", "hash": hash, "size": int(b["size"]),
                                         "sha256": m.get("sha256") or "", "archive": m.get("archive") or "bundle.zip", "ch": ch}):
            return
        self.log(f"набор {hash[:12]} → «{link.node['name']}», {int(b['size']) >> 20} МБ")
        if await self._send_file(link, Path(b["path"]), ch):
            self.store.bundle_touch(hash)

    async def send_snapshot(self, link, j: dict) -> None:
        jid, nid = j["id"], link.node["id"]
        # Имя файла — своё на каждую пересылку, не общее snapshot.tar.gz:
        # после обрыва посреди снимка сверка (on_hello) шлёт его заново, а
        # прежняя пересылка могла ещё собирать tar в потоке — две сборки в
        # один файл дали бы битый архив, а unlink старой (на Windows — по
        # открытому новой файлу) ронял бы задачу. Своё имя делает повтор
        # безопасным: старая пересылка видит смену связи в _send_file,
        # выходит и убирает только свой файл.
        dst = self.job_dir(jid) / f"snapshot-{time.time_ns()}.tar.gz"
        try:
            size, sha = await asyncio.to_thread(build_snapshot, j["spec"], dst)
        except Exception as exc:
            dst.unlink(missing_ok=True)  # обрыв сборки мог оставить недописанный tar.gz
            self.store.job_update(jid, status="failed", outcome="failed", finished_at=time.time(), error=f"снимок: {exc}")
            self.store.job_event(jid, "snapshot-failed", {"error": str(exc)})
            await self.reg.send(nid, {"t": "job.cancel", "id": jid})
            if self.on_done is not None:
                try:
                    self.on_done(self.store.job(jid))
                except Exception as exc:
                    self.log(f"on_done (снимок) задачи {jid[:8]}: {type(exc).__name__}: {exc}")
            return
        if link is not self.reg.links.get(nid):
            # Связь сменилась, пока собирался tar: reg.send ушёл бы уже по
            # новой связи, а _send_file по старой — вышел бы сразу, оставив
            # узлу предложение без единого куска. Новой связи снимок пошлёт
            # сверка (on_hello) — своей пересылкой.
            dst.unlink(missing_ok=True)
            return
        ch = link.next_ch()
        if await self.reg.send(nid, {"t": "snapshot.offer", "id": jid, "size": size, "sha256": sha, "ch": ch}):
            await self._send_file(link, dst, ch)
        dst.unlink(missing_ok=True)

    # --- файловый API ---------------------------------------------------------

    def _fs_roots(self) -> list[Path]:
        """
        Разрешённые корни привязанного режима.

        `nodes.fs_roots` из настроек — как есть; если он пуст, панель
        (`server._nodes_cfg_full`) подкладывает под ключом `_roots_fallback`
        список корней парка проектов из `config.json → roots`, чтобы
        привязанный режим не требовал отдельной настройки, если корни
        проектов и так объявлены. Явный `fs_roots` всегда перекрывает его.
        """
        cfg = self.cfg_get() or {}
        roots = cfg.get("fs_roots") or cfg.get("_roots_fallback") or []
        return [Path(r).resolve() for r in roots if isinstance(r, str) and r]

    def _fs_path(self, p) -> Path | None:
        if not isinstance(p, str) or not p:
            return None
        try:
            full = Path(p).resolve()
        except OSError:
            return None
        for root in self._fs_roots():
            if full == root or root in full.parents:
                return full
        return None

    async def _fs_list(self, link, msg: dict) -> None:
        req = msg.get("req")
        p = self._fs_path(msg.get("path"))
        if p is None or not p.is_dir():
            await self.reg.send(link.node["id"], {"t": "fs.entries", "req": req, "entries": [], "error": "нет такого каталога или он вне разрешённых корней"})
            return
        ents = []
        with contextlib.suppress(OSError):
            for e in sorted(p.iterdir(), key=lambda x: x.name.lower()):
                with contextlib.suppress(OSError):
                    st = e.stat()
                    ents.append({"name": e.name, "dir": e.is_dir(), "size": st.st_size, "mtime": st.st_mtime})
        await self.reg.send(link.node["id"], {"t": "fs.entries", "req": req, "entries": ents, "error": ""})

    async def _fs_read(self, link, msg: dict) -> None:
        req, nid = msg.get("req"), link.node["id"]
        p = self._fs_path(msg.get("path"))
        if p is None or not p.is_file():
            await self.reg.send(nid, {"t": "fs.data", "req": req, "size": 0, "ch": 0, "error": "нет такого файла или он вне разрешённых корней"})
            return
        off = max(0, int(msg.get("offset") or 0))
        ln = int(msg.get("len") or 0)
        total = p.stat().st_size
        size = max(0, min(total - off, ln if ln > 0 else total - off, 64 << 20))
        ch = link.next_ch()
        if not await self.reg.send(nid, {"t": "fs.data", "req": req, "size": size, "ch": ch, "error": ""}):
            return
        try:
            with open(p, "rb") as f:
                f.seek(off)
                left = size
                while left > 0:
                    data = await asyncio.to_thread(f.read, min(CHUNK, left))
                    if not data:
                        break
                    left -= len(data)
                    await link.send(frame.CHUNK, data, ch)
            await link.send(frame.END, b"", ch)
        except Exception as exc:
            self.log(f"fs.read {p}: {type(exc).__name__}: {exc}")

    # --- логи и списки --------------------------------------------------------

    def watch(self, jid: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self.watchers.setdefault(jid, set()).add(q)
        return q

    def unwatch(self, jid: str, q: asyncio.Queue) -> None:
        s = self.watchers.get(jid)
        if s:
            s.discard(q)
            if not s:
                del self.watchers[jid]

    def log_text(self, jid: str, tail_bytes: int = 65536) -> str:
        p = self.root / "jobs" / jid / "log.txt"
        try:
            size = p.stat().st_size
            with open(p, "rb") as f:
                if size > tail_bytes:
                    f.seek(size - tail_bytes)
                return f.read().decode("utf-8", "replace")
        except OSError:
            return ""

    def out_err(self, jid: str) -> tuple[str, str]:
        d = self.root / "jobs" / jid
        rd = lambda n: (d / n).read_text(encoding="utf-8", errors="replace") if (d / n).exists() else ""  # noqa: E731
        return rd("out.txt"), rd("err.txt")

    def _view(self, j: dict, names: dict) -> dict:
        spec = j.get("spec") or {}
        return {"id": j["id"], "name": spec.get("name") or j["id"][:8], "status": j["status"], "outcome": j.get("outcome"),
                "node_id": j.get("node_id"), "node": names.get(j.get("node_id") or "", ""),
                "owner": j.get("owner") or {}, "attempts": j.get("attempts") or 0,
                "created_at": j.get("created_at"), "started_at": j.get("started_at"), "finished_at": j.get("finished_at"),
                "wall_s": j.get("wall_s"), "cpu_s": j.get("cpu_s"), "peak_mb": j.get("peak_mb"),
                "timeout_s": (spec.get("limits") or {}).get("timeout_s"), "mem_mb": (spec.get("limits") or {}).get("mem_mb"),
                "error": j.get("error"), "pack": (spec.get("pack") or {}).get("kind"),
                "preemptible": (spec.get("politeness") or {}).get("preemptible", True)}

    def listing(self, limit: int = 100) -> list[dict]:
        names = {n["id"]: n["name"] for n in self.store.nodes()}
        rows = {j["id"]: j for j in self.store.jobs(limit=limit)}
        for j in self.store.jobs_active():
            rows.setdefault(j["id"], j)
        return [self._view(j, names) for j in sorted(rows.values(), key=lambda r: r.get("created_at") or 0, reverse=True)]

    def active_by_node(self) -> dict[str, list[dict]]:
        names = {n["id"]: n["name"] for n in self.store.nodes()}
        return {nid: [self._view(j, names) for j in rows] for nid, rows in self.store.jobs_active_by_node().items()}
