"""
Размещение задач: очередь FIFO, кандидаты по возможностям и состоянию узлов,
перестановка потерянных и снятых. Приоритетов между агентами нет намеренно
(спека, «Чего здесь нет»): узлов и агентов пока по одному на каждого.
"""
from __future__ import annotations

import asyncio
import time

import jobspec

LOST_AFTER = 120.0
ASSIGN_TIMEOUT = 30.0
LOST_GIVE_UP = 3600.0
MAX_ATTEMPTS = 3
REFUSE_COOLDOWN = 60.0


def mem_room(n: dict) -> dict:
    """
    Сколько памяти узел даст новой задаче прямо сейчас, и из чего это число.

    Одна функция на планировщик (candidates) и на показ (снимок узла в
    /api/nodes и /api/state, карточка, nodes_list): два расчёта разошлись бы
    при первой правке одного из них, и агент ужимал бы limits.mem_mb под
    цифру, по которой планировщик уже не отсеивает.

    room_mb = min(потолок − занято задачами, свободно − резерв хозяину).
    Занятое — по урезанным просьбам идущих задач: узел каждую режет до своего
    потолка (Accept), и просьба выше потолка не занимает больше потолка.
    Может быть отрицательным (хозяин уже залез в резерв) — сравнивать как
    есть, показывать через max(0, …).
    """
    pol, load = n.get("policy") or {}, n.get("load") or {}
    cap = int(pol.get("mem_cap_mb") or 0)
    used = sum(min(int(j.get("mem_mb") or 0), cap) if cap else int(j.get("mem_mb") or 0) for j in n.get("jobs") or [])
    free, reserve = int(load.get("mem_free_mb") or 0), int(pol.get("mem_reserve_mb") or 0)
    return {"room_mb": min(cap - used, free - reserve), "cap_mb": cap, "used_mb": used,
            "free_mb": free, "reserve_mb": reserve}


class Scheduler:
    def __init__(self, store, reg, flow, packer, cfg_get, log=print, now=time.time):
        self.store, self.reg, self.flow, self.packer, self.cfg_get, self.log, self.now = store, reg, flow, packer, cfg_get, log, now
        self._event = asyncio.Event()
        self._reasons: dict[str, str] = {}
        # Кому из ждущих задач уже сказано «не хватает памяти» и про какие узлы.
        self._room_said: dict[str, tuple] = {}
        # Порог потери узла — поле, не только константа модуля: сквозной
        # проверке нужны секунды, а не две минуты настоящего молчания.
        self.lost_after = LOST_AFTER

    def wake(self) -> None:
        self._event.set()

    # --- кандидаты (чистая часть) --------------------------------------------

    def candidates(self, job: dict, nodes: list[dict], bundle_of,
                   short: dict | None = None) -> tuple[list[tuple[float, dict, dict | None]], list[str]]:
        """
        short — необязательный словарь, куда кладётся разбор памяти узлов,
        отсеянных только из-за неё ({имя: mem_room + need_mb}): place() пишет
        его в событие задачи, а причины-строки остаются для карточки.
        """
        spec = job["spec"]
        pl = spec.get("placement") or {}
        lim = spec["limits"]
        out, reasons = [], []
        # Имя узла может быть опечаткой или узлом, которого забыли завести:
        # без явной причины карточка сказала бы «ни одного узла в парке»,
        # хотя парк совсем не пуст — просто ни один не подошёл под имя.
        if pl.get("node") and not any(pl["node"].lower() in (n["name"].lower(), n["id"]) for n in nodes):
            return out, [f"узел «{pl['node']}» не найден в парке"]
        for n in nodes:
            name = n["name"]
            why = None
            caps, pol, load = n.get("caps") or {}, n.get("policy") or {}, n.get("load") or {}
            jobs_here = n.get("jobs") or []
            if pl.get("node") and pl["node"].lower() not in (name.lower(), n["id"]):
                continue
            if not n.get("online") or n.get("status") != "online":
                why = "не на связи"
            elif n.get("avail") != "free":
                why = f"{n.get('avail')}" + (f"/{n['reason']}" if n.get("reason") else "")
            elif len(jobs_here) >= int(caps.get("max_jobs") or pol.get("max_jobs") or 1):
                why = f"занят: {len(jobs_here)} задач"
            elif pl.get("platform") and n.get("platform") != pl["platform"]:
                why = f"платформа {n.get('platform')}"
            elif not set(pl.get("roles") or []) <= set(caps.get("roles") or []):
                why = f"нет ролей {sorted(set(pl['roles']) - set(caps.get('roles') or []))}"
            elif pl.get("min_score") and ((n.get("bench") or {}).get("score") or 0) < pl["min_score"]:
                why = f"очко {((n.get('bench') or {}).get('score') or 0):.0f} < {pl['min_score']}"
            elif lim.get("gpu") and not caps.get("gpu"):
                why = "нет GPU"
            elif spec["network"]["mode"] not in ((caps.get("isolation") or {}).get("network") or []):
                why = f"сеть {spec['network']['mode']} не поддерживается"
            elif "ram" in (pl.get("require") or []) and "ram" not in (caps.get("storage") or []):
                why = "нет хранилища ram"
            elif spec["workspace"]["mode"] == "attached" and (n.get("rtt_ms") is None or n["rtt_ms"] >= 200):
                why = f"привязанный режим: задержка {n.get('rtt_ms')} мс"
            if why:
                reasons.append(f"{name}: {why}"); continue
            mem = mem_room(n)
            cap, room = mem["cap_mb"], mem["room_mb"]
            # Как узел в Accept: просьбу выше своего потолка он режет до
            # потолка, а отказывает лишь когда не хватает остатка. Сравнивать
            # неурезанную просьбу значило бы никогда не ставить на rimma
            # (потолок ≈2730) ни задачу с умолчанием 4096, ни канарейку (3072).
            need = min(lim["mem_mb"], cap) if cap else lim["mem_mb"]
            if need < 256:
                reasons.append(f"{name}: потолок памяти {cap} МБ меньше минимума 256"); continue
            if need > room:
                if short is not None:
                    # room и need первыми: nodes_job режет payload события до 80 знаков.
                    short[name] = {"room_mb": max(room, 0), "need_mb": need, "cap_mb": cap, "used_mb": mem["used_mb"],
                                   "free_mb": mem["free_mb"], "reserve_mb": mem["reserve_mb"]}
                reasons.append(f"{name}: памяти под потолком {max(room, 0)} МБ, нужно {need}"); continue
            if lim["disk_mb"] > int(load.get("disk_free_mb") or 0) - 1024:
                reasons.append(f"{name}: диска {int(load.get('disk_free_mb') or 0)} МБ, нужно {lim['disk_mb']}"); continue
            if self.now() - self.flow.refused.get((job["id"], n["id"]), 0) < REFUSE_COOLDOWN:
                reasons.append(f"{name}: отказал минуту назад"); continue
            bundle = None
            packs = caps.get("packs") or []
            if spec["pack"]["kind"] == "shell":
                if "shell" not in packs:
                    reasons.append(f"{name}: роль shell выключена"); continue
            else:
                target = jobspec.target_for(n.get("platform") or "", n.get("arch") or "")
                if not target or f"bundle-{target}" not in packs:
                    reasons.append(f"{name}: не исполняет bundle-{target}"); continue
                bundle = bundle_of(spec, target)
                if bundle is None:
                    reasons.append(f"{name}: нет набора {target}"); continue
                if (bundle.get("manifest") or {}).get("target") != target:
                    reasons.append(f"{name}: набор под {(bundle.get('manifest') or {}).get('target')}, а узел {target}"); continue
            score = 0.0
            if bundle and bundle["hash"] in (n.get("bundles") or []):
                score += 1000
            score += float((n.get("bench") or {}).get("score") or 0)
            score -= 500 * len(jobs_here)
            out.append((score, n, bundle))
        out.sort(key=lambda x: -x[0])
        return out, reasons

    # --- наборы ---------------------------------------------------------------

    def _bundle_of(self, spec: dict, target: str) -> dict | None:
        pack = spec["pack"]
        if pack["kind"] == "hash":
            return self.store.bundle(pack["hash"])
        if pack["kind"] == "python":
            b = self.packer.find(pack, target)
            if b is None and self.packer.supports(target):
                st = self.packer.status(pack, target)
                if st.get("state") != "building" and st.get("state") != "error":
                    self.packer.ensure_async(pack, target)
            return b
        return None

    # --- размещение -----------------------------------------------------------

    async def place(self, job: dict, nodes: list[dict]) -> bool:
        spec = job["spec"]
        if spec["pack"]["kind"] == "hash" and not self.store.bundle(spec["pack"]["hash"]):
            self._fail(job, f"набора {spec['pack']['hash'][:12]} на панели нет")
            return False
        short: dict[str, dict] = {}
        cands, reasons = self.candidates(job, nodes, self._bundle_of, short)
        for _, n, bundle in cands:
            link = self.reg.links.get(n["id"])
            if link is None:
                continue
            job["attempts"] = int(job.get("attempts") or 0)
            job["log_pos"] = 0
            cap = int((n.get("policy") or {}).get("mem_cap_mb") or 0)
            asked = int(spec["limits"]["mem_mb"])
            if cap and asked > cap:
                # Спецификация не трогается: просьба выше потолка — дело
                # узла (Accept режет до потолка и сообщает действующие
                # потолки в job.started.limits), а перестановка после
                # вытеснения должна нести исходную просьбу на узел, где она
                # поместится целиком. Событие — только для сведения в карточке.
                self.store.job_event(job["id"], "clamped", {"node": n["name"], "mem_mb": cap, "asked_mb": asked})
            if await self.flow.submit(link, job, bundle):
                self._reasons.pop(job["id"], None)
                self._room_said.pop(job["id"], None)
                return True
        if short and not cands:
            self._say_room(job, short)
        # Причина — в карточке; в событиях не копится (каждую секунду одно и то же).
        pack = spec["pack"]
        if pack["kind"] == "python":
            for n in nodes:
                target = jobspec.target_for(n.get("platform") or "", n.get("arch") or "")
                if target and self.packer.supports(target):
                    st = self.packer.status(pack, target)
                    if st.get("state") == "building":
                        reasons.insert(0, f"собирается набор {target} ({', '.join(pack['packages'][:3])}…)")
                    elif st.get("state") == "error":
                        self._fail(job, f"набор {target} не собрался: {st.get('error')}")
                        return False
        text = "нет узла: " + ("; ".join(reasons) if reasons else "ни одного узла в парке")
        if self._reasons.get(job["id"]) != text:
            self._reasons[job["id"]] = text
            self.store.job_update(job["id"], error=text[:500])
        return False

    def _say_room(self, job: dict, short: dict[str, dict]) -> None:
        """
        Задача ждёт в очереди, потому что памяти узлам не хватает: разбор места
        в событие задачи (no-room) и строку в журнал панели.

        Раз на смену набора узлов, а не на каждую цифру: свободная память
        дрожит на десятки мегабайт каждые 15 с, и событие на каждое колебание
        забило бы историю (как и причины в place(): «в событиях не копится»).
        Текущая цифра и так живёт в error строки задачи — её пишет place() при
        каждой смене текста причины; событие — с чего ожидание началось и
        сколько просить (limits.mem_mb ≤ room_mb), чтобы встать сразу.
        """
        key = tuple(sorted(short))
        if self._room_said.get(job["id"]) == key:
            return
        self._room_said[job["id"]] = key
        self.store.job_event(job["id"], "no-room", {"nodes": short})
        self.log(f"задача {job['id'][:8]} ждёт памяти: " + "; ".join(
            f"{name} — место {m['room_mb']} МБ, нужно {m['need_mb']} (потолок {m['cap_mb']} − занято {m['used_mb']}, "
            f"свободно {m['free_mb']} − резерв {m['reserve_mb']})" for name, m in sorted(short.items())))

    def _fail(self, job: dict, why: str) -> None:
        self.store.job_update(job["id"], status="failed", outcome="failed", error=why, finished_at=self.now())
        self.store.job_event(job["id"], "failed", {"error": why})
        if self.flow.on_done:
            try:
                self.flow.on_done(self.store.job(job["id"]))
            except Exception as exc:
                # Без защиты одно письмо, упавшее здесь, обрывало бы tick()
                # посреди цикла — остальные задачи этого прохода не
                # дождались бы размещения ещё секунду.
                self.log(f"on_done задачи {job['id'][:8]}: {type(exc).__name__}: {exc}")

    # --- перестановки ---------------------------------------------------------

    def on_terminal(self, row: dict) -> bool:
        """evicted/lost: preemptible — заново в очередь (до MAX_ATTEMPTS); иначе остаётся."""
        if row["status"] not in ("evicted", "lost"):
            return False
        spec = row["spec"]
        if not (spec.get("politeness") or {}).get("preemptible", True):
            return False
        attempts = int(row.get("attempts") or 0) + 1
        if attempts >= MAX_ATTEMPTS:
            self.store.job_update(row["id"], error=f"{row['status']} {attempts} раз — больше не переставляется")
            return False
        self.store.job_update(row["id"], status="queued", node_id=None, attempts=attempts, outcome=None,
                              finished_at=None, started_at=None, error=f"переставлена после {row['status']} (попытка {attempts + 1})")
        self.store.job_event(row["id"], "requeued", {"after": row["status"], "attempt": attempts + 1})
        self.wake()
        return True

    async def tick(self) -> None:
        now = self.now()
        nodes = self.reg.snapshot()
        by_id = {n["id"]: n for n in nodes}
        for j in self.store.jobs_active():
            st = j["status"]
            n = by_id.get(j.get("node_id") or "")
            if st == "assigned":
                # Время постановки — из строки (assigned_at, ставит submit), а
                # не поиском события submitted среди первых ста: у болтливой
                # переставленной задачи оно могло не попасть в выборку, и она
                # не снималась бы никогда. Запоздалый job.accepted после снятия
                # получит от _mine job.cancel — сироты на узле не остаётся.
                at = j.get("assigned_at") or j.get("created_at") or now
                if now - at > ASSIGN_TIMEOUT:
                    self.store.job_update(j["id"], status="queued", node_id=None, assigned_at=None,
                                          error="узел не ответил на постановку")
                    self.store.job_event(j["id"], "unanswered", {"node": (n or {}).get("name")})
            elif st in self.store.ACTIVE_JOB and n is not None and n.get("status") != "online" \
                    and now - (n.get("last_seen") or 0) > self.lost_after:
                self.store.job_update(j["id"], status="lost", outcome="lost", finished_at=now,
                                      error=f"узел «{n['name']}» молчит {int(now - (n.get('last_seen') or now))} с")
                self.store.job_event(j["id"], "lost", {"node": n["name"]})
                row = self.store.job(j["id"])
                if not self.on_terminal(row) and self.flow.on_done:
                    try:
                        self.flow.on_done(row)
                    except Exception as exc:
                        # Как в _fail: письмо, упавшее здесь, не должно
                        # срывать остаток прохода — очередь ниже ждёт.
                        self.log(f"on_done задачи {j['id'][:8]}: {type(exc).__name__}: {exc}")
        # Не-preemptible потерянные: ждём узел час, потом failed.
        for j in self.store.jobs(status="lost", limit=50):
            if now - (j.get("finished_at") or now) > LOST_GIVE_UP:
                self.store.job_update(j["id"], status="failed", error="узел не вернулся за час")
                self.store.job_event(j["id"], "failed", {"error": "узел не вернулся за час"})
        for j in self.store.jobs_active():
            if j["status"] == "queued":
                await self.place(j, nodes)

    async def run(self, every: float = 1.0) -> None:
        while True:
            try:
                await asyncio.wait_for(self._event.wait(), timeout=every)
            except asyncio.TimeoutError:
                pass
            self._event.clear()
            try:
                await self.tick()
            except Exception as exc:  # планировщик не должен умирать от одной задачи
                self.log(f"планировщик споткнулся: {type(exc).__name__}: {exc}")

    # --- канарейка ------------------------------------------------------------

    async def canary(self, node: dict) -> dict:
        presets = (self.cfg_get() or {}).get("presets") or {}
        spec = jobspec.normalize(jobspec.canary_raw(node["name"]), presets)
        row = self.store.job_create(spec, {"canary": node["id"]})
        self.wake()
        return row
