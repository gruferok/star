"""
Агент трубы: сторона ПК.

Подключается сам: у панели нет входящего адреса, и достучаться до неё снаружи
нельзя. То же правило, по которому устроены мосты к Студии и к браузеру.

Присланные запросы выполняются обычным HTTP на петле — через ту же дверь и с
той же проверкой, что у браузерной вкладки. Чёрного хода в обход авторизации
здесь нет намеренно: он появился бы ровно в тот день, когда о нём забыли.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import ssl
import time
from pathlib import Path
from typing import Any, Callable

import httpx
from websockets.asyncio.client import connect

import frame
import projection

SNAPSHOT_EVERY = 5.0          # чаще телефону незачем, а радио будить дорого
COALESCE = 0.05               # окно склейки кусков терминала
CHUNK_SIZE = 64 * 1024        # больше этого ответ едет кусками
# Сколько ввода держать за каналом, пока поток панели ещё открывается. Там
# лежит то, что телефон успел послать до ответа панели: первый размер экрана,
# заявка на окно, нажатия. Это сотни байт; предел — от телефона, который шлёт
# в неоткрывающийся канал без остановки.
ДО_ОТКРЫТИЯ = 256 * 1024

# Со скольки секунд запрос телефона считается долгим и попадает в журнал.
#
# Пишем не всё подряд: экран графа опрашивает `/api/state` каждые три секунды, и
# строка на каждый опрос топит журнал так же, как байты терминала топили дневник
# на телефоне. Пишем ровно то, чего не видно ниоткуда иначе: что именно телефон
# просил, когда «граф не грузится». Здесь единственное место, где видны обе
# стороны — и путь, и сколько он занял.
ДОЛГО = 1.0


def отпечаток_pem(pem: str) -> str:
    """SHA-256 сертификата — то же число, что печатает openssl."""
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest().upper()


def только_знаки(текст: str) -> str:
    """
    Оставить от отпечатка одни шестнадцатеричные знаки.

    openssl печатает его с двоеточиями и приставкой, человек вписывает как
    придётся. Сверять надо суть, а не оформление.
    """
    return re.sub(r"[^0-9A-Fa-f]", "", текст or "").upper()


def доверие(url: str, отпечаток: str, кэш: Path) -> ssl.SSLContext:
    """
    Закрепить сертификат реле корнем, а не проверять его цепочкой.

    Домена у реле нет и не будет — только голый адрес и свой сертификат,
    подтвердить который некому. Обычная проверка цепочки такой сертификат
    отвергает, и агент до реле не доходил вовсе: в журнале висело
    «CERTIFICATE_VERIFY_FAILED: self-signed certificate», а реле честно
    отвечало телефону «ПК на связи не был».

    Выключить проверку целиком было бы проще и хуже. Самоподписанный
    сертификат сам себе корень, поэтому кладём его в доверенные — и проверка
    проходит ровно для него одного, во время рукопожатия, до единого
    отправленного байта. Подставной сервер срежется там же, а не после того,
    как получит наш токен.

    Сам сертификат забираем один раз и сверяем с отпечатком из настроек — тем
    самым, что человек перенёс с сервера руками. Это не доверие первому
    встречному: первый встречный с чужим сертификатом отсеивается здесь же.
    Дальше он лежит в файле рядом с настройками. Перевыпустили на сервере —
    связь оборвётся вслух, и связку заводят заново.

    Имя не проверяем намеренно: в сертификате нет адреса реле, и проверка
    имени валит рукопожатие с «IP address mismatch». Подлинность здесь держит
    закреплённый корень, а не совпадение строк.
    """
    ждали = только_знаки(отпечаток)
    if not ждали:
        raise ValueError("в настройках нет отпечатка сертификата реле")

    pem = ""
    try:
        pem = кэш.read_text(encoding="ascii")
    except OSError:
        pass
    if pem and отпечаток_pem(pem) != ждали:
        pem = ""                       # на сервере другой сертификат

    if not pem:
        хост, порт = url.split("//", 1)[1].rsplit(":", 1)
        # Заходов несколько: реле сейчас рвёт примерно половину рукопожатий
        # ровно через пять секунд — беда серверная, разбирается отдельно. Один
        # заход означал бы, что связка удаётся через раз на пустом месте, а
        # сертификат нужен всего однажды: дальше он лежит в файле.
        for попытка in range(5):
            try:
                pem = ssl.get_server_certificate((хост, int(порт)), timeout=20)
                break
            except OSError:
                if попытка == 4:
                    raise
                time.sleep(1.0)
        свой = отпечаток_pem(pem)
        if свой != ждали:
            raise ValueError(
                f"отпечаток реле не сошёлся: {свой[:16]}… против {ждали[:16]}…")
        try:
            кэш.write_text(pem, encoding="ascii")
        except OSError:
            pass                       # не записалось — заберём в следующий раз

    ctx = ssl.create_default_context(cadata=pem)
    ctx.check_hostname = False
    return ctx


class Uplink:
    def __init__(self, url: str, token: str, key: bytes,
                 state: Callable[[], dict], panel: str, token_panel: str = "",
                 fingerprint: str = "", cert_cache: Path | None = None,
                 log: Callable[[str, str], None] | None = None) -> None:
        self.url = url
        self.token = token                  # для реле
        self.token_panel = token_panel      # для панели, машину не покидает
        self.key = key
        self.state = state
        self.panel = panel
        self.fingerprint = fingerprint
        self.cert_cache = cert_cache or Path(__file__).resolve().parent.parent / ".relay.pem"
        self._ssl: ssl.SSLContext | None = None
        self._log = log or (lambda mark, text: None)
        self._ws: Any = None
        self._seq = 0
        self._sent: dict | None = None      # последняя отданная проекция
        self._pipes: dict[int, Any] = {}    # открытые потоки по каналам
        # Чей поток открыт в канале и заявлено ли уже право на окно. Нужно
        # затем, что окно сессии принадлежит тому, кто в ней работает, а
        # телефон о своей работе иначе не сообщает: письма он шлёт по HTTP
        # мимо потока, и на том конце их не отличить от опроса состояния.
        self._pipe_sid: dict[int, str] = {}
        self._claimed: set[int] = set()
        # Каналы, чей поток панели ещё открывается, и ввод, пришедший в них за
        # это время (D9). Прежде такой ввод выбрасывался: канал неизвестен,
        # пока `connect` к панели не вернулся, — а телефон шлёт свой размер
        # сразу вслед за OPEN. Окно тогда оставалось у ПК, и кадры в 219
        # колонок резались на 52.
        self._opening: dict[int, list[str]] = {}
        self._opening_bytes: dict[int, int] = {}
        self._resync: asyncio.Event | None = None   # «телефон пришёл, шли снимок»

    @property
    def online(self) -> bool:
        return self._ws is not None

    async def run(self) -> None:
        """
        Вечная петля с нарастающей паузой. Сервер перезагружают, сеть пропадает,
        машина уходит в сон — обрыв здесь обычное дело, а не поломка.
        """
        pause = 1.0
        # Заводим здесь, а не в `__init__`: событию нужна работающая петля, а
        # объект создают до неё.
        self._resync = asyncio.Event()
        while True:
            try:
                # Доверие строим лениво и один раз: за сертификатом надо
                # сходить на сервер, а сервера может не быть под рукой ровно
                # тогда, когда поднимается панель.
                if self._ssl is None and self.url.startswith("wss://"):
                    self._ssl = доверие(self.url, self.fingerprint,
                                        self.cert_cache)
                async with connect(f"{self.url}/uplink?token={self.token}",
                                   ssl=self._ssl,
                                   max_size=8 * 1024 * 1024) as ws:
                    self._ws = ws
                    self._sent = None       # новое соединение — новый снимок
                    pause = 1.0
                    self._log("🔗", "Труба к реле открыта")
                    await self._send(frame.HELLO, 0,
                                     json.dumps({"at": time.time()}).encode())
                    pump = asyncio.ensure_future(self._push_state())
                    try:
                        async for raw in ws:
                            await self._on_frame(raw)
                    finally:
                        pump.cancel()
            except Exception as exc:
                self._log("✗", f"труба оборвалась: {exc}")
            finally:
                self._ws = None
            await asyncio.sleep(pause)
            pause = min(pause * 2, 30.0)

    async def _send(self, kind: int, ch: int, payload: bytes) -> None:
        ws = self._ws
        if ws is None:
            return
        self._seq += 1
        await ws.send(frame.pack(self.key, kind, ch, self._seq, payload))

    async def _push_state(self) -> None:
        """Первый раз — снимок целиком, дальше только изменения."""
        while True:
            now = projection.project(self.state())
            if self._sent is None:
                await self._send(frame.SNAPSHOT, 0,
                                 json.dumps(now, ensure_ascii=False).encode())
                self._sent = now
            else:
                d = projection.diff(self._sent, now)
                if d["upd"] or d["del"]:
                    await self._send(frame.DELTA, 0,
                                     json.dumps(d, ensure_ascii=False).encode())
                    self._sent = now
            # Спим до срока или до просьбы телефона — что раньше. Ждать пять
            # секунд с уже сброшенным `_sent` значило бы держать телефон на
            # чужом снимке ровно тогда, когда он только что попросил свой.
            if self._resync is not None:
                try:
                    await asyncio.wait_for(self._resync.wait(), SNAPSHOT_EVERY)
                except asyncio.TimeoutError:
                    pass
                else:
                    self._resync.clear()
            else:
                await asyncio.sleep(SNAPSHOT_EVERY)

    async def _on_frame(self, raw: bytes) -> None:
        try:
            kind, ch, seq, _, payload = frame.unpack(self.key, raw)
        except frame.BadFrame as exc:
            # Рвём связь немедленно: это либо чужой, либо разошлись ключи, и в
            # обоих случаях продолжать нельзя.
            self._log("✗", f"чужой кадр, рву связь: {exc}")
            if self._ws is not None:
                await self._ws.close(code=4400)
            return
        if kind == frame.PING:
            return
        if kind == frame.HELLO:
            # Телефон пришёл и здоровается — значит ему нужен снимок целиком.
            #
            # Своего снимка у него нет: реле отдаёт подключившемуся тот, что
            # лежит у него в запасе, — а это **последний снимок, посланный
            # нами**, то есть снимок минуты, когда подключились мы. Всё, что
            # случилось между нашим подключением и его, уехало разницами, и
            # разницы эти реле не копит: пока телефона нет, они выбрасываются.
            #
            # Замерено на живом: панель перезапустилась в 15:02, снимок ушёл
            # тогда же — в нём было две сессии. Остальные пять поднялись
            # следом и уехали разницей. Телефон подключился в 15:05, получил
            # тот снимок с двумя, а пять оставшихся больше ни разу не менялись
            # — они простаивали — и в разницу не попадали никогда. На экране
            # так и висели две сессии из семи.
            self._sent = None
            if self._resync is not None:
                self._resync.set()
            return
        if kind == frame.REQ:
            asyncio.ensure_future(self._do_req(ch, seq, payload))
            return
        if kind == frame.OPEN:
            # Отметка «открывается» ставится здесь, а не в `_do_open`: задача
            # заведётся не сразу, а следующий кадр — DATA того же канала —
            # может прийти раньше неё.
            копилка: list[str] = []
            self._opening[ch] = копилка
            self._opening_bytes[ch] = 0
            asyncio.ensure_future(self._do_open(ch, payload, копилка))
            return
        if kind == frame.DATA:
            текст = payload.decode("utf-8", "replace")
            ждёт = self._opening.get(ch)
            if ждёт is not None:
                # Поток ещё открывается — копим, отдаст `_do_open` по порядку.
                вес = self._opening_bytes.get(ch, 0) + len(payload)
                if вес > ДО_ОТКРЫТИЯ:
                    if self._opening_bytes.get(ch, 0) <= ДО_ОТКРЫТИЯ:
                        self._log("✗", f"канал {ch}: ввод до открытия потока "
                                       f"больше {ДО_ОТКРЫТИЯ:,} байт, лишнее брошено")
                    self._opening_bytes[ch] = вес
                    return
                self._opening_bytes[ch] = вес
                ждёт.append(текст)
                return
            pipe = self._pipes.get(ch)
            if pipe is not None:
                await pipe.send(текст)
                await self._заявка(ch, текст)
            return
        if kind == frame.CLOSE:
            # Закрыт, пока открывался: копилку бросаем, а `_do_open`, увидев,
            # что отметки нет, закроет поток сам, не заводя насос.
            self._opening.pop(ch, None)
            self._opening_bytes.pop(ch, None)
            pipe = self._pipes.pop(ch, None)
            self._pipe_sid.pop(ch, None)
            self._claimed.discard(ch)
            if pipe is not None:
                await pipe.close()
            return

    async def _заявка(self, ch: int, текст: str) -> None:
        """
        Заявить право телефона на окно сессии — один раз за открытый поток.

        Окно у сессии одно, а ширина у него одна, и держит её тот, кто в сессии
        работает. Панель на ПК заявляет право сама, телефон заявить не может:
        его прошивку отсюда не поменять. Заявляем за него — открытый поток и
        есть то самое явное действие, ради которого правило заводилось: экран
        сессии на телефоне открывают руками, а не он сам.

        Ждём его первого `resize`, а не шлём заявку сразу по открытию: до
        первого размера телефона нет среди смотрящих, и заявка пропала бы
        впустую — супервизор отвергает её от того, кто не смотрит.
        """
        if ch in self._claimed or '"resize"' not in текст:
            return
        self._claimed.add(ch)
        pipe = self._pipes.get(ch)
        if pipe is not None:
            await pipe.send('{"t":"touch"}')

    async def _заявка_по_сессии(self, sid: str) -> None:
        """
        То же право, но по письму, а не по потоку.

        Письмо с телефона идёт отдельным запросом мимо потока, и на том конце
        его не отличить от опроса состояния, который телефон шлёт постоянно.
        Отличить можно здесь: тут видно и способ, и адрес ручки.
        """
        for канал, чья in list(self._pipe_sid.items()):
            if чья != sid:
                continue
            pipe = self._pipes.get(канал)
            if pipe is not None:
                await pipe.send('{"t":"touch"}')
            return

    def _бросить_копилку(self, ch: int, копилка: list[str] | None) -> None:
        """Снять отметку «открывается» — только свою: канал могли открыть заново."""
        if копилка is not None and self._opening.get(ch) is копилка:
            del self._opening[ch]
            self._opening_bytes.pop(ch, None)

    async def _do_open(self, ch: int, payload: bytes,
                       копилка: list[str] | None = None) -> None:
        """
        Открыть поток панели и гнать его в свой канал.

        Куски склеиваются окном в 50 мс: ConPTY сыплет по несколько байт, и
        кадр на каждый чих будит радио телефона впустую. Байты при этом не
        трогаем ничем — управляющие последовательности разбирает движок VT на
        телефоне, а любая чистка по дороге убьёт ту самую стилистику.

        `копилка` — ввод телефона, пришедший, пока поток открывался. Отдаётся
        панели первым и по порядку, до всего, что придёт после.
        """
        try:
            path = json.loads(payload).get("path") or ""
        except ValueError:
            self._бросить_копилку(ch, копилка)
            await self._send(frame.ERR, ch, b'{"reason":"bad_open"}')
            return
        url = self.panel.replace("http://", "ws://") + path
        try:
            ws = await connect(f"{url}?token={self.token_panel}",
                               max_size=8 * 1024 * 1024)
        except Exception as exc:
            self._бросить_копилку(ch, копилка)
            await self._send(frame.ERR, ch,
                             json.dumps({"reason": "no_stream",
                                         "detail": str(exc)}).encode())
            return
        if копилка is not None and self._opening.get(ch) is not копилка:
            # Телефон закрыл канал (или открыл его заново), пока панель
            # отвечала. Поток этот никому не нужен, и гнать его некуда.
            await ws.close()
            return
        self._pipes[ch] = ws
        # Сессия этого канала: по ней письмо, пришедшее отдельным запросом,
        # находит поток, которому принадлежит.
        self._pipe_sid[ch] = path.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
        buf: list[bytes] = []

        async def flush() -> None:
            while ch in self._pipes:
                await asyncio.sleep(COALESCE)
                if buf:
                    chunk, buf[:] = b"".join(buf), []
                    await self._send(frame.DATA, ch, chunk)

        pump = asyncio.ensure_future(flush())
        начало, отдано, беда = time.monotonic(), 0, ""
        try:
            # Накопленный ввод — первым. Пока копилка не пуста, отметка
            # «открывается» стоит, и новый DATA ложится в хвост копилки, а не
            # мимо неё: порядок нажатий сохраняется. Отметка снимается тем же
            # шагом, что увидел копилку пустой, — без await между ними.
            while копилка is not None and self._opening.get(ch) is копилка:
                if not копилка:
                    self._бросить_копилку(ch, копилка)
                    break
                текст = копилка.pop(0)
                await ws.send(текст)
                await self._заявка(ch, текст)
            async for piece in ws:
                байты = piece.encode() if isinstance(piece, str) else piece
                отдано += len(байты)
                buf.append(байты)
        except Exception as exc:
            # Молчать здесь нельзя, и это выяснилось дорого. Поток рвётся и от
            # беды на стороне панели, и от нашего же предела на размер кадра
            # (`max_size` выше) — а с телефона оба случая выглядят одинаково:
            # «терминал отвалился через полсекунды». Пока причина глоталась
            # этим `except`, единственным следом был чужой обрыв в журнале
            # панели, не называвший ни сессии, ни размера.
            беда = f"{type(exc).__name__}: {exc}"
        finally:
            pump.cancel()
            self._бросить_копилку(ch, копилка)
            self._log("✗" if беда else "⌁",
                      f"поток {path}: {отдано:,} байт за "
                      f"{time.monotonic() - начало:.1f} с"
                      + (f", оборван — {беда}" if беда else ""))
            self._pipe_sid.pop(ch, None)
            self._claimed.discard(ch)
            # Канал мог быть уже снят кадром CLOSE — тогда закрывать и
            # объявлять нечего, телефон и так знает.
            if self._pipes.pop(ch, None) is not None:
                await self._send(frame.CLOSE, ch, b"{}")

    async def _do_req(self, ch: int, seq: int, payload: bytes) -> None:
        """
        Выполнить присланный запрос на петле и вернуть ответ.

        Токен подставляем свой и только свой: он и так есть у панели, а гонять
        его через чужой сервер незачем. Присланный не принимаем вовсе — иначе
        труба стала бы способом ходить в панель с любым токеном.
        """
        try:
            req = json.loads(payload)
        except ValueError:
            await self._send(frame.ERR, ch, b'{"reason":"bad_request"}')
            return
        # Токен именно domешивается: `params=` заменяет строку запроса целиком, и
        # у любой ручки с хвостом — `?path=…`, `?limit=…` — он молча пропадал по
        # дороге. Ручка при этом отвечала 200 на что-то другое, чем просили.
        адрес = httpx.URL(f"{self.panel}{req.get('path', '/')}") \
            .copy_merge_params({"token": self.token_panel})
        тело = base64.b64decode(req.get("body") or "")
        headers = dict(req.get("headers") or {})
        # Без этого заголовка панель отвечала 422 на **каждое** письмо с
        # телефона. FastAPI разбирает тело в модель, только когда ему сказали,
        # что это JSON; без объявления он видит строку и отвечает «ожидался
        # объект». Тело здесь всегда JSON — иного телефон не шлёт, — но
        # объявить его было некому: в конверте заголовки приезжали пустыми.
        # Ставим только если своего нет: чужое мнение о теле важнее нашей
        # догадки.
        if тело and not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = "application/json"
        # Письмо в сессию — это работа в ней, а значит заявка на её окно.
        # Сверяем и способ, и адрес: снимок состояния телефон опрашивает
        # непрерывно, и засчитывай мы всякий запрос, окно уезжало бы к нему
        # само собой, без единого действия с вашей стороны.
        письмо = re.fullmatch(r"/api/sessions/([^/?]+)/command",
                              (req.get("path") or "").split("?")[0])
        if письмо and req.get("method", "GET").upper() == "POST":
            await self._заявка_по_сессии(письмо.group(1))
        начало = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                r = await client.request(
                    req.get("method", "GET"), адрес,
                    headers=headers, content=тело)
        except Exception as exc:
            self._log("✗", f"панель не ответила на {req.get('path', '/')}: {exc}")
            await self._send(frame.ERR, ch,
                             json.dumps({"reason": "panel_unreachable",
                                         "detail": str(exc)}).encode())
            return
        сколько = time.monotonic() - начало
        if сколько >= ДОЛГО or r.status_code >= 400:
            self._log("⧗", f"{req.get('method', 'GET')} {req.get('path', '/')}"
                           f" → {r.status_code}, {len(r.content):,} байт"
                           f" за {сколько:.1f} с")

        big = len(r.content) > CHUNK_SIZE
        # Метка обязательна: у большого ответа тело здесь пустое, и без неё
        # клиенту не отличить «тело едет следом» от «тела нет вовсе». Пока её
        # не было, ответ на /api/state — четверть мегабайта — приходил пустым
        # с кодом 200, и это выглядело не поломкой, а пустым парком.
        await self._send(frame.RESP, ch, json.dumps({
            "status": r.status_code,
            "headers": dict(r.headers),
            "chunked": big,
            "body": "" if big else base64.b64encode(r.content).decode(),
        }).encode())
        # Большой ответ доезжает кусками. Код и заголовки уходят первыми:
        # телефон должен узнать про отказ до того, как начнёт копить тело.
        if big:
            for i in range(0, len(r.content), CHUNK_SIZE):
                await self._send(frame.CHUNK, ch, r.content[i:i + CHUNK_SIZE])
            await self._send(frame.END, ch, b"")
