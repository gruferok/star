"""
Мост к браузеру: сторона приложения.

Расширение (`ext/browser`) держит подключение сюда и выполняет присланные
команды. Отсюда же их шлёт `mcp/browser_mcp.py` — через обычный HTTP, про сокет
он не знает вовсе.

Устройство простое до скуки, и это намеренно: вся сложность у расширения, где
живёт страница. Здесь — очередь ожидающих ответа и список проводов.

Почему проводов несколько. Раньше держался ровно один, и новое подключение
закрывало прежнее. Пока расширение стояло в одном браузере, это было лечением
от мёртвых проводов: расширение переустанавливают часто, старый сокет
закрывается не сразу и выглядит живым.

Но копий оказалось две — в разных браузерах, и намеренно. Они начали вытеснять
друг друга по кругу: замерено 27 подключений подряд, провод жил 2.3 секунды.
Команды попадали то в одну копию, то в другую, а ответ, посланный за миг до
подмены, терялся — это и был «бесконечный running».

Теперь копии живут рядом. От мёртвых проводов защищает не вытеснение, а метка
`who`: расширение придумывает её себе один раз и хранит у себя. Подключилась
копия с той же меткой — прежний провод именно её, он и закрывается. Разные
метки — разные браузеры, оба нужны.

Команда уходит первой копии, и если та ответила «нет такой вкладки» или «нет
доступа», пробуется следующая: вкладка Arena живёт в одном браузере, панель в
другом, и перебор сам находит нужный.

Если копия названа (`who` — метка из её приветствия, её отдаёт
`GET /api/browser` в проводах), команда идёт только ей, без перебора. Раньше
назвать было нечем, и MCP выбирал копию обходным путём — командой find по
несуществующей вкладке, — а каждый такой отказ накручивал копиям счётчик
отказов на пустом месте.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable


class BrowserError(Exception):
    """Отказ, у которого есть причина, пригодная для чтения человеком."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class Связь:
    """Один подключённый браузер."""

    __slots__ = ("ws", "hello", "открыт", "кто", "номер", "удач", "отказов")

    def __init__(self, ws: Any, номер: int) -> None:
        self.ws = ws
        self.hello: dict = {}
        self.открыт = time.time()
        self.кто = ""
        self.номер = номер
        self.удач = 0
        self.отказов = 0

    def имя(self) -> str:
        имя = str(self.hello.get("browser") or "")
        return имя[:60] or f"провод {self.номер}"

    def свод(self) -> dict:
        return {"номер": self.номер, "кто": self.кто, "открыт": self.открыт,
                "живёт": round(time.time() - self.открыт, 1),
                "удач": self.удач, "отказов": self.отказов, **self.hello}


class Bridge:
    # Отказы, при которых стоит спросить следующую копию: команда не подошла
    # этому браузеру, но может подойти соседнему. Всё прочее — настоящая
    # ошибка выполнения, и повторять её у соседа незачем.
    #
    # `unknown` — команды, которой эта копия не знает: копии обновляются
    # порознь (человек перезагружает расширение руками в каждом браузере), и
    # прежняя сборка рядом с новой — обычное дело. Её «не знаю» не значит, что
    # не знает и соседняя.
    МИМО = ("no_tab", "no_access", "not_allowed", "no_match", "disconnected", "unknown")

    def __init__(self, log: Callable[[str, str], None] | None = None) -> None:
        self._links: list[Связь] = []
        # На каждый ожидающий ответ помним, по какому проводу он ушёл: обрыв
        # одного провода не должен обрывать ждущих на другом.
        self._pending: dict[str, tuple[Связь, asyncio.Queue]] = {}
        self._seq = 0
        self._номеров = 0
        self._любимый = 0          # кто ответил удачно последним
        self.connected_at = 0.0
        self.hello: dict = {}
        self._log = log or (lambda mark, text: None)
        # Сколько раз расширение подключалось и когда об этом писали в журнал.
        # Нужно затем, что за сутки набежало тридцать тысяч одинаковых строк и
        # пять с половиной мегабайт: писать каждое подключение можно, только
        # пока их единицы.
        self.reconnects = 0
        self.last_life = 0.0
        self._said_at = 0.0
        self._said_who = ""

    @property
    def online(self) -> bool:
        return bool(self._links)

    @property
    def links(self) -> list[Связь]:
        return list(self._links)

    def attach(self, ws: Any) -> Связь:
        """
        Принять провод. Прежние не трогаем — их может быть несколько законно.

        Мёртвый провод той же копии закроется, когда придёт её `hello` с меткой:
        до метки мы не знаем, кто именно подключился.
        """
        self._номеров += 1
        связь = Связь(ws, self._номеров)
        self._links.append(связь)
        self.last_life = time.time() - self.connected_at if self.connected_at else 0.0
        self.connected_at = time.time()
        self.hello = {}
        self.reconnects += 1
        return связь

    def detach(self, ws: Any) -> None:
        """Убрать свой провод и оборвать ждущих только на нём."""
        связь = next((s for s in self._links if s.ws is ws), None)
        if связь is None:
            return
        self._links.remove(связь)
        for rid, (чей, q) in list(self._pending.items()):
            if чей is связь:
                # Ответа из закрытого браузера не будет, а молчание до срока
                # выглядит как зависание.
                q.put_nowait({"t": "error", "reason": "disconnected",
                              "detail": "расширение отключилось"})
        if not self._links:
            self._log("🔌", "Расширение браузера отключилось")

    async def on_message(self, raw: str, ws: Any = None) -> None:
        try:
            msg = json.loads(raw)
        except (TypeError, ValueError):
            return
        if not isinstance(msg, dict):
            return
        kind = msg.get("t")

        if kind == "hello":
            связь = next((s for s in self._links if s.ws is ws), None)
            if связь is None:
                связь = self._links[-1] if self._links else None
            if связь is None:
                return
            связь.hello = {k: v for k, v in msg.items() if k != "t"}
            связь.кто = str(msg.get("who") or msg.get("browser") or "")
            self.hello = связь.hello
            await self._выгнать_двойников(связь)
            self._say_hello(связь)
            return
        if kind == "ping":
            return
        if kind in ("result", "error"):
            пара = self._pending.get(str(msg.get("id") or ""))
            if пара:
                пара[1].put_nowait(msg)

    async def _выгнать_двойников(self, свежая: Связь) -> None:
        """
        Закрыть прежние провода той же копии расширения.

        Именно здесь лечится мёртвый провод: копия переподключилась, значит её
        прошлый сокет — труп, даже если ещё не закрылся. Чужие копии с другой
        меткой не трогаем: они и есть смысл всей переделки.

        Без метки (старое расширение) двойников не ищем: одинаковая строка
        браузера у Opera и Chrome — не повод считать их одной копией.
        """
        метка = str(свежая.hello.get("who") or "")
        if not метка:
            return
        for старая in list(self._links):
            if старая is свежая or старая.кто != метка:
                continue
            self._links.remove(старая)
            for rid, (чей, q) in list(self._pending.items()):
                if чей is старая:
                    q.put_nowait({"t": "error", "reason": "disconnected",
                                  "detail": "копия переподключилась"})
            try:
                await старая.ws.close(code=4000)
            except Exception:
                pass

    # Не чаще раза в минуту на один и тот же браузер.
    SAY_EVERY = 60.0

    def _say_hello(self, связь: Связь) -> None:
        """
        Сказать о расширении — но не тридцать тысяч раз за сутки.

        Строка на каждое подключение годилась, пока подключение было событием.
        Когда провод начал рваться раз в две секунды, она перестала сообщать
        что-либо и просто топила журнал: за сутки 30 420 одинаковых строк на
        5.5 МБ, и настоящие записи в них терялись.

        Молчание при этом не должно скрывать саму беду, поэтому раз в минуту
        говорим и о том, сколько раз провод поднимался и сколько прожил
        прошлый: частые переподключения так остаются видны, а журнал — читаем.
        """
        кто = связь.имя()
        сейчас = time.time()
        свежо = сейчас - self._said_at < self.SAY_EVERY
        if свежо and кто == self._said_who:
            return
        было = self.reconnects - 1 if self._said_at else 0
        хвост = ""
        if было > 1:
            хвост = (f" (подключений с прошлой записи: {было}, "
                     f"прошлое прожило {self.last_life:.1f} с — провод рвётся)")
        if len(self._links) > 1:
            хвост += f" · копий на связи: {len(self._links)}"
        self._log("🌐", "Расширение браузера на связи"
                        + (f": {кто}" if кто else "") + хвост)
        self._said_at, self._said_who = сейчас, кто
        self.reconnects = 1

    def status(self) -> dict:
        return {"online": self.online, "connected_at": self.connected_at,
                "waiting": len(self._pending),
                "reconnects": self.reconnects,
                "last_life": round(self.last_life, 2),
                "копий": len(self._links),
                "провода": [s.свод() for s in self._links],
                **self.hello}

    def _порядок(self) -> list[Связь]:
        """
        Кого спрашивать первым.

        Впереди тот, кто последним ответил удачно: подряд идущие команды обычно
        про одну и ту же страницу, и незачем каждый раз начинать с браузера, где
        её нет.
        """
        links = list(self._links)
        links.sort(key=lambda s: (s.номер != self._любимый, s.номер))
        return links

    async def call(self, cmd: str, args: dict | None = None,
                   timeout: float = 120.0, who: str = "") -> dict:
        """
        Отдать команду расширению и дождаться ответа.

        Копий может быть несколько, поэтому команда идёт по очереди: получив
        «нет такой вкладки» или «нет доступа», спрашиваем следующую. Общий срок
        при этом один на всех — иначе два браузера удвоили бы ожидание.

        `who` — метка копии: команда идёт только ей, без перебора. Отказ
        названной копии — её ответ, соседям его не передаём: спрашивали её.

        Срок здесь есть, в отличие от моста к Студии: там ждали ответа модели,
        который пишется минутами, а тут все действия мгновенные — щелчок,
        снимок, переход. Молчание дольше срока означает не «долго думает», а
        «страница не отвечает», и ждать её вечно незачем.
        """
        links = self._порядок()
        if not links:
            raise BrowserError("offline",
                               "расширение браузера не на связи: откройте браузер "
                               "и проверьте токен в настройках расширения")
        who = str(who or "").strip()
        if who:
            links = [s for s in links
                     if s.кто == who or str(s.hello.get("who") or "") == who]
            if not links:
                на_связи = ", ".join(s.кто or s.имя() for s in self._links)
                raise BrowserError("no_copy", f"копии {who} нет на связи; "
                                              f"на связи: {на_связи}")
        срок = time.time() + timeout
        беда: BrowserError | None = None
        for связь in links:
            остаток = срок - time.time()
            if остаток <= 0.5:
                break
            try:
                ответ = await self._спросить(связь, cmd, args, остаток)
            except BrowserError as exc:
                беда = exc
                связь.отказов += 1
                if exc.reason not in self.МИМО:
                    raise               # настоящая ошибка — у соседа будет та же
                continue
            связь.удач += 1
            self._любимый = связь.номер
            return ответ
        assert беда is not None
        if len(links) > 1 and беда.reason in self.МИМО:
            raise BrowserError(беда.reason,
                               f"{беда.detail} (спрошены все копии: {len(links)})")
        raise беда

    async def _спросить(self, связь: Связь, cmd: str, args: dict | None,
                        timeout: float) -> dict:
        self._seq += 1
        rid = f"b{self._seq}"
        q: asyncio.Queue = asyncio.Queue()
        self._pending[rid] = (связь, q)
        try:
            await связь.ws.send_text(json.dumps(
                {"t": "cmd", "id": rid, "cmd": cmd, **(args or {})},
                ensure_ascii=False))
            msg = await asyncio.wait_for(q.get(), timeout=timeout)
        except asyncio.TimeoutError:
            raise BrowserError("timeout", f"расширение молчит {int(timeout)}с") from None
        except Exception as exc:
            # Провод порвался под рукой: считаем это «мимо», чтобы спросить
            # следующую копию, а не падать всей командой.
            raise BrowserError("disconnected", f"провод оборван: {exc}") from None
        finally:
            self._pending.pop(rid, None)

        if msg.get("t") == "error":
            raise BrowserError(str(msg.get("reason") or "error"),
                               str(msg.get("detail") or ""))
        return msg.get("result") or {}

    async def ping_loop(self, every: float = 20.0) -> None:
        """
        Мерное движение по проводу. Нужно не нам, а расширению.

        Служебный процесс третьей версии манифеста засыпает через тридцать
        секунд без работы и уносит с собой сокет. Снаружи это выглядит не
        поломкой, а работой «через раз»: будильник поднимает провод раз в
        минуту, тот живёт полминуты и падает, и половина команд получает
        «расширение не на связи». Событие на сокете сбрасывает этот отсчёт —
        поэтому пинг здесь не проверка связи, а условие жизни. Та же беда была
        у моста к Студии и лечится там тем же.

        Ответа не ждём: пинг нужен самим фактом прихода, и расширение молча его
        глотает. Двадцать секунд против тридцати — запас на неспешную доставку.
        """
        while True:
            await asyncio.sleep(every)
            for связь in list(self._links):
                try:
                    await связь.ws.send_text(json.dumps({"t": "ping", "at": time.time()}))
                except Exception:
                    # Обрыв заметит обработчик сокета и отцепит мост сам. Здесь
                    # молчим: иначе петля умрёт на первом же закрытии провода, и
                    # пинги прекратятся до перезапуска приложения.
                    pass
