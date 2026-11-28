"""
Реестр узлов: кто подключён, что умеет, в каком состоянии.

Точка входа для кадров одна — `serve`: и слушатель локальной сети, и (в
фазе 5) труба через реле отдают кадры сюда. Панель узлу ничего не должна,
кроме ответов: узел стучится сам, панель принимает.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import math
import time
from pathlib import Path

import frame
# Место под задачу считает планировщик; снимок берёт ту же функцию, чтобы
# цифра на странице и в nodes_list была ровно той, по которой он отсеивает.
from scheduler import mem_room

LOST_AFTER = 120.0   # секунд молчания, после которых узел считается потерянным
PING_EVERY = 30.0

# Из чего складывается очко: отношение к эталону по каждому и среднее
# геометрическое. Устойчивость в очко не входит — она про троттлинг и
# показывается рядом.
_SCORE_KEYS = (("cpu1", "sha256_mbs"), ("cpu1", "matmul_mflops"),
               ("cpun", "sha256_mbs"), ("cpun", "matmul_mflops"),
               ("mem_gbs", None), ("disk", "read_mbs"), ("disk", "rand_iops"))


def _pick(results: dict, key: tuple) -> float | None:
    a, b = key
    v = results.get(a)
    if b is not None:
        v = (v or {}).get(b) if isinstance(v, dict) else None
    try:
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


def _dict(v) -> dict:
    """Поле сообщения, которое обязано быть словарём. Что угодно другое — пусто."""
    return v if isinstance(v, dict) else {}


async def _close_quiet(ws, code: int) -> None:
    """
    Закрыть сокет, не споткнувшись о то, что он уже закрыт.

    Гость, ушедший до первого кадра, оставляет сокет закрытым с его стороны;
    закрытие вдогонку uvicorn считает ошибкой приложения и пишет трассировку
    в журнал. Любая проба порта из сети давала бы по такой трассировке.
    """
    with contextlib.suppress(Exception):
        await ws.close(code=code)


class NodeLink:
    """Одно живое подключение узла."""

    def __init__(self, node: dict, ws):
        self.node = node
        self.ws = ws
        self.key = base64.b64decode(node["key"])
        self.seq_out = 0
        self.seq_in = 0
        self.last_seen = time.time()
        self.rtt_ms: float | None = None
        self.ping_sent: float | None = None
        self.bundles: set[str] = set()
        self._ch = 999  # каналы передач панели — нечётные с 1001

    def next_ch(self) -> int:
        self._ch += 2
        return self._ch

    async def send(self, kind: int, payload: bytes, ch: int = 0) -> None:
        self.seq_out += 1
        await self.ws.send_bytes(frame.pack(self.key, kind, ch, self.seq_out, payload))


class Registry:
    def __init__(self, store, root: Path, urls: list[str], relay: dict, log=print):
        self.store = store
        self.root = Path(root)
        self.urls = urls
        self.relay = relay or {}
        self.log = log
        self.links: dict[str, NodeLink] = {}
        # Задачи закрытия чужих сокетов: ссылка держится, пока задача жива,
        # иначе сборщик мусора вправе унести её недоделанной.
        self._bg: set[asyncio.Task] = set()
        self.root.mkdir(parents=True, exist_ok=True)
        self.jobs = None  # nodejobs.JobFlow, подключается сервером

    def _detach(self, task: asyncio.Task) -> None:
        self._bg.add(task)
        task.add_done_callback(self._bg.discard)

    # --- связка ---------------------------------------------------------

    def enroll_text(self, node: dict) -> str:
        # Адрес реле в связке — с суффиксом `/node`: реле разводит панель и
        # узлы по разным путям, и узел не должен знать об этом сам.
        relay_url = self.relay.get("url") or ""
        relay = {"url": relay_url + "/node" if relay_url else "",
                 "fp": self.relay.get("fingerprint") or "", "token": node["relay_token"]}
        return json.dumps({
            "id": node["id"], "name": node["name"], "key": node["key"], "token": node["token"],
            "urls": list(self.urls),
            "relay": relay,
        }, ensure_ascii=False)

    # --- приём ----------------------------------------------------------

    async def serve(self, ws, node_id: str) -> None:
        node = self.store.node(node_id)
        if not node or node["status"] == "disabled":
            await _close_quiet(ws, 4401)
            return
        link = NodeLink(node, ws)
        try:
            raw = await asyncio.wait_for(ws.receive_bytes(), 10)
            kind, ch, seq, _, payload = frame.unpack(link.key, raw)
        except (frame.BadFrame, asyncio.TimeoutError, Exception):
            # Не расшифровалось — чужой ключ или чужой гость. Ни слова в ответ:
            # объяснять, почему не пустили, значит помогать подбирать.
            await _close_quiet(ws, 4401)
            return
        if kind != frame.HELLO:
            await _close_quiet(ws, 4401)
            return
        link.seq_in = seq
        old = self.links.get(node_id)
        if old is not None:
            # Новый вытесняет прежнего, как у реле: узел переподключился, а
            # старый сокет ещё не понял, что умер. Закрытие — задачей, не
            # ожиданием: полумёртвый сокет тянет рукопожатие закрытия до
            # десяти секунд, и всё это время новый ждал бы своего hello.ok.
            self.log(f"узел «{link.node['name']}»: прежняя связь закрыта, новая на её месте")
            self._detach(asyncio.create_task(_close_quiet(old.ws, 4000)))
        self.links[node_id] = link
        pinger = asyncio.create_task(self._ping(link))
        try:
            while True:
                # Сырое событие ASGI, а не receive_bytes: тому текстовый кадр
                # — KeyError, и он вылетал бы мимо разбора кадра, обрывая
                # связь. Здесь текст — просто не наш кадр, и уход узла —
                # событие, а не исключение.
                message = await ws.receive()
                if message.get("type") == "websocket.disconnect":
                    self.log(f"узел «{link.node['name']}» отключился ({message.get('code')})")
                    break
                raw = message.get("bytes")
                if raw is None:
                    self.log(f"узел «{link.node['name']}»: текстовый кадр отброшен")
                    continue
                try:
                    kind, ch, seq, _, payload = frame.unpack(link.key, raw)
                except Exception as exc:
                    self.log(f"узел «{link.node['name']}»: чужой кадр, {type(exc).__name__}: {exc}")
                    continue
                if seq <= link.seq_in:
                    self.log(f"узел «{link.node['name']}»: повтор seq={seq} отброшен")
                    continue
                link.seq_in = seq
                link.last_seen = time.time()
                if kind == frame.PING:
                    # Узел отвечает PING на PING: по этому считается задержка
                    # канала, по ней планировщик решает про привязанные задачи.
                    if link.ping_sent:
                        link.rtt_ms = round((time.time() - link.ping_sent) * 1000, 1)
                        link.ping_sent = None
                    continue
                if kind == frame.CHUNK:
                    if self.jobs is not None:
                        try:
                            self.jobs.on_chunk(link, ch, payload)
                        except Exception as exc:
                            # Кусок одной передачи не должен рвать связь узла
                            # целиком: рвёт — теряются все его прочие задачи
                            # разом, а узел, переподключившись, попадает в ту
                            # же сверку и то же сообщение по кругу.
                            self.log(f"узел «{link.node['name']}»: on_chunk споткнулся, {type(exc).__name__}: {exc}")
                    continue
                if kind == frame.END:
                    if self.jobs is not None:
                        try:
                            self.jobs.on_end(link, ch)
                        except Exception as exc:
                            self.log(f"узел «{link.node['name']}»: on_end споткнулся, {type(exc).__name__}: {exc}")
                    continue
                if kind == frame.MSG:
                    try:
                        msg = json.loads(payload)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        continue
                    if isinstance(msg, dict):
                        await self._on_msg(link, msg)
        except Exception as exc:
            # Обрыв по ошибке — не то же, что уход узла. Ронять слушатель
            # нельзя, но и молчать нельзя: без строки в журнале «узел пропал»
            # и «панель споткнулась на его сообщении» неотличимы, а узел при
            # этом переподключается и попадает в ту же ошибку по кругу.
            self.log(f"узел «{link.node['name']}»: связь оборвана, {type(exc).__name__}: {exc}")
        finally:
            pinger.cancel()
            if self.jobs is not None:
                self.jobs.on_link_closed(link)
            if self.links.get(node_id) is link:
                del self.links[node_id]

    async def _ping(self, link: NodeLink) -> None:
        while True:
            await asyncio.sleep(PING_EVERY)
            try:
                link.ping_sent = time.time()
                await link.send(frame.PING, b"")
            except Exception:
                return

    async def kick(self, nid: str, code: int = 4000, reason: bytes = b"", link: NodeLink | None = None) -> bool:
        """
        Разорвать связь с узлом, сказав ему, почему.

        Одно место для «выключить» и «забыть»: узлу шлётся отказ (`ERR` с
        причиной), сокет закрывается, связь убирается из живых. Иначе
        выключение действовало бы только при следующем подключении, а
        забытый узел стучался бы с ключом, которого панель больше не знает.
        """
        cur = self.links.get(nid)
        link = cur if link is None else link
        if link is None:
            return False
        # Из живых убираем только если это та самая связь: у узла, который
        # успел переподключиться, на её месте уже стоит новая.
        if cur is link:
            del self.links[nid]
        with contextlib.suppress(Exception):
            await link.send(frame.ERR, reason)
        await _close_quiet(link.ws, code)
        return True

    async def _on_msg(self, link: NodeLink, msg: dict) -> None:
        nid = link.node["id"]
        t = msg.get("t")
        now = time.time()
        # Строка узла перечитывается на каждое сообщение: имя могли сменить, а
        # узел — выключить, пока он на связи. Выключенному не даём вернуть
        # себе online сердцебиением — рвём связь и объясняем.
        fresh = self.store.node(nid)
        if not fresh or fresh["status"] == "disabled":
            await self.kick(nid, 4000, b"disabled" if fresh else b"forgotten", link=link)
            return
        link.node = fresh
        if t == "hello":
            # Поля-словари берутся через _dict: узел уже прошёл ключ, но его
            # сообщение всё ещё чужие данные, и список на месте инвентаря не
            # должен обрывать связь на AttributeError.
            inv = _dict(msg.get("inventory"))
            fields = dict(status="online", platform=str(inv.get("os") or ""), arch=str(inv.get("arch") or ""),
                          inventory=inv, caps=_dict(msg.get("caps")), policy=_dict(msg.get("policy")),
                          last_seen=now)
            if not link.node.get("enrolled_at"):
                fields["enrolled_at"] = now
            self.store.node_update(nid, **fields)
            link.node = self.store.node(nid)
            bench = _dict(msg.get("bench"))
            if bench and not self.store.node_bench_last(nid):
                self.store.node_bench_add(nid, "native", bench, self.score(bench))
            await link.send(frame.MSG, json.dumps({"t": "hello.ok", "name": link.node["name"], "now": now}).encode())
            self.log(f"узел «{link.node['name']}» на связи: {inv.get('cpu_model', '?')}, {inv.get('threads', '?')} потоков")
            link.bundles = {h for h in (msg.get("bundles") or []) if isinstance(h, str)}
            if self.jobs is not None:
                try:
                    await self.jobs.on_hello(link, [j for j in (msg.get("jobs") or []) if isinstance(j, dict)])
                except Exception as exc:
                    self.log(f"узел «{link.node['name']}»: сверка задач споткнулась, {type(exc).__name__}: {exc}")
        elif t == "state":
            self.store.node_state_set(nid, str(msg.get("avail") or "unavailable"), str(msg.get("reason") or ""),
                                      _dict(msg.get("load")))
            self.store.node_update(nid, last_seen=now, status="online")
        elif t == "bench":
            res = _dict(msg.get("results"))
            kind = str(msg.get("kind") or "native")
            self.store.node_bench_add(nid, kind, res, self.score(res) if kind == "native" else None)
            self.store.node_update(nid, last_seen=now)
        elif t == "policy":
            self.store.node_update(nid, policy=_dict(msg.get("policy")), last_seen=now)
        elif isinstance(t, str) and t.startswith(("job.", "bundle.", "fs.")):
            if self.jobs is not None:
                try:
                    await self.jobs.on_msg(link, msg)
                except Exception as exc:
                    self.log(f"узел «{link.node['name']}»: сообщение {t} споткнулось, {type(exc).__name__}: {exc}")

    # --- исходящее ------------------------------------------------------

    async def send(self, nid: str, obj: dict) -> bool:
        link = self.links.get(nid)
        if link is None:
            return False
        try:
            await link.send(frame.MSG, json.dumps(obj, ensure_ascii=False).encode("utf-8"))
            return True
        except Exception:
            return False

    async def request_bench(self, nid: str, kind: str = "native") -> bool:
        return await self.send(nid, {"t": "bench.run", "kind": kind})

    # --- очко -----------------------------------------------------------

    def score(self, results: dict) -> float | None:
        ref_path = self.root / "reference.json"
        vals = {k: _pick(results, k) for k in _SCORE_KEYS}
        if any(v is None for v in vals.values()):
            return None
        if not ref_path.exists():
            # Первый честный замер парка — эталон. Обычно это этот ПК: он
            # связывается первым. Файл человек может заменить руками.
            ref_path.write_text(json.dumps(results, indent=1), encoding="utf-8")
        try:
            ref = json.loads(ref_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            # Эталон правят руками, и опечатка в нём не должна рвать связь с
            # каждым узлом, который прислал замер: очка просто не будет.
            self.log(f"эталон {ref_path} не читается: {exc}")
            return None
        if not isinstance(ref, dict):
            self.log(f"эталон {ref_path} не словарь")
            return None
        logs = []
        for k, v in vals.items():
            r = _pick(ref, k)
            if not r:
                return None
            logs.append(math.log(v / r))
        return round(1000 * math.exp(sum(logs) / len(logs)), 1)

    # --- снимок и метла -------------------------------------------------

    def sweep(self) -> None:
        now = time.time()
        for n in self.store.nodes():
            if n["status"] == "online" and (now - (n.get("last_seen") or 0)) > LOST_AFTER \
                    and n["id"] not in self.links:
                self.store.node_update(n["id"], status="offline")

    def snapshot(self) -> list[dict]:
        self.sweep()
        states = self.store.node_states()
        jobs_by = self.jobs.active_by_node() if self.jobs is not None else {}
        out = []
        for n in self.store.nodes():
            st = states.get(n["id"], {})
            b = self.store.node_bench_last(n["id"])
            snap = {
                "id": n["id"], "name": n["name"], "status": n["status"],
                "online": n["id"] in self.links,
                "platform": n["platform"], "arch": n["arch"],
                "inventory": n["inventory"], "caps": n["caps"], "policy": n["policy"],
                "avail": st.get("avail") or "unavailable", "reason": st.get("reason") or "",
                "load": st.get("load") or {}, "state_at": st.get("at"),
                "last_seen": n.get("last_seen"),
                "bench": ({"score": b["score"], "at": b["at"],
                           "sustain": (b["results"] or {}).get("sustain")} if b else None),
                "px": n.get("px"), "py": n.get("py"), "grp": n.get("grp") or "", "note": n.get("note") or "",
                "jobs": jobs_by.get(n["id"], []),
                "rtt_ms": (self.links[n["id"]].rtt_ms if n["id"] in self.links else None),
                "bundles": sorted(self.links[n["id"]].bundles) if n["id"] in self.links else [],
            }
            # Сколько памяти узел даст новой задаче сейчас: агент ужимает
            # limits.mem_mb до этой цифры, иначе задача ждёт в очереди.
            mem = mem_room(snap)
            snap["room_mb"], snap["mem_used_mb"] = max(mem["room_mb"], 0), mem["used_mb"]
            out.append(snap)
        return out
