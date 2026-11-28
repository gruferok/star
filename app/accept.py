"""
Живучая приёмная: панель не должна переставать слушать порт из-за одного
сорвавшегося соединения.

Что случилось 21 августа 2026. Панель работала, шесть сессий шли своим чередом,
терминалы в открытой вкладке отвечали — а новая вкладка получала «не удаётся
соединиться». В журнале, следом за обрывом провода к реле, лежало:

    OSError: [WinError 64] Указанное сетевое имя более недоступно
    Accept failed on a socket
    socket: <asyncio.TransportSocket fd=1344, laddr=('127.0.0.1', 8931)>

Это не отказ панели, а особенность asyncio на Windows. В `ProactorEventLoop`
приём устроен цепочкой: принял соединение — заказал следующее. Заказ на приём
исполняется заранее, и если клиент оборвёт соединение между тем, как система
его приняла, и тем, как за ним пришёл цикл событий, `f.result()` отдаёт OSError.
Ловит его в CPython одна ветка на всё сразу (`proactor_events.py`,
`_start_serving`): она закрывает **слушающий** сокет и не заказывает следующий
приём. Цепочка обрывается навсегда.

Дальше самое неприятное — тишина. Процесс жив, цикл событий крутится, снимок
оболочек пишется, старые сокеты отвечают. Мёртв только приём новых соединений,
и узнаётся это в тот миг, когда человек открывает панель, — а сессии к тому
времени идут вслепую уже которую минуту.

Отсюда починка в два слоя:

* `поставить()` — цепочка приёма, где сорвавшееся соединение и негодная
  приёмная разведены. Первое считается и продолжается, второе, как и в CPython,
  прекращает приём: заказать его больше не на чем.
* `сторож()` — мерный пригляд. Если приёмная всё же закрылась, он заводит на том
  же адресе новую. Это на случай причин, которых мы не предвидели: цена ошибки
  здесь — потерянная связь с панелью, а не потерянные данные, и молчать о таком
  хуже, чем перестраховаться.
"""
from __future__ import annotations

import asyncio
import socket
import time
from asyncio import trsock
from asyncio.proactor_events import BaseProactorEventLoop

ПРОВЕРЯТЬ = 30.0                 # как часто смотреть, жива ли приёмная
МОЛЧАТЬ = 60.0                   # реже этого об обрывах не докладывать

# Что известно про каждую приёмную: порт -> чем и как его слушают. Нужно
# сторожу — чтобы было из чего завести новую взамен закрытой.
_приёмные: dict[int, dict] = {}

_родное = BaseProactorEventLoop._start_serving
_сказать = None
_работаем = True


def _доложить(текст: str) -> None:
    if _сказать is not None:
        _сказать(текст)


def _start_serving(self, protocol_factory, sock, sslcontext=None, server=None,
                   backlog=100, ssl_handshake_timeout=None,
                   ssl_shutdown_timeout=None):
    """Замена `BaseProactorEventLoop._start_serving` — см. docstring модуля."""
    приём = {
        "loop": self, "factory": protocol_factory, "sock": sock,
        "sslcontext": sslcontext, "server": server, "backlog": backlog,
        "рукопожатие": ssl_handshake_timeout, "прощание": ssl_shutdown_timeout,
        "семья": sock.family, "тип": sock.type, "протокол": sock.proto,
        "сорвано": 0, "сказано": 0.0,
    }
    try:
        приём["адрес"] = sock.getsockname()
    except OSError:
        приём["адрес"] = None
    if приём["адрес"]:
        _приёмные[приём["адрес"][1]] = приём

    def вручить(f) -> None:
        conn, addr = f.result()
        protocol = protocol_factory()
        if sslcontext is not None:
            self._make_ssl_transport(
                conn, protocol, sslcontext, server_side=True,
                extra={"peername": addr}, server=server,
                ssl_handshake_timeout=ssl_handshake_timeout,
                ssl_shutdown_timeout=ssl_shutdown_timeout)
        else:
            self._make_socket_transport(
                conn, protocol, extra={"peername": addr}, server=server)

    def дальше(f=None) -> None:
        if self.is_closed():
            return
        if f is not None:
            try:
                вручить(f)
            except asyncio.CancelledError:
                # Приём отменяют при остановке сервера — тогда сокет и правда
                # пора закрыть.
                sock.close()
                return
            except OSError as exc:
                # Ровно тот случай, ради которого писан модуль: не стало одного
                # соединения, а не приёмной. Считаем и заказываем следующее.
                приём["сорвано"] += 1
                сейчас = time.monotonic()
                if сейчас - приём["сказано"] >= МОЛЧАТЬ:
                    приём["сказано"] = сейчас
                    _доложить(f"⚠ соединение сорвалось на приёме "
                              f"({exc}); всего таких {приём['сорвано']}, "
                              f"порт слушаем дальше")

        try:
            следующий = self._proactor.accept(sock)
        except asyncio.CancelledError:
            sock.close()
            return
        except OSError as exc:
            # А это уже сама приёмная: заказать приём не на чем. Ведём себя как
            # CPython — жалуемся и закрываемся; поднимет сторож.
            if sock.fileno() != -1:
                self.call_exception_handler({
                    "message": "Accept failed on a socket",
                    "exception": exc,
                    "socket": trsock.TransportSocket(sock),
                })
                sock.close()
            return

        self._accept_futures[sock.fileno()] = следующий
        следующий.add_done_callback(дальше)

    self.call_soon(дальше)


def поставить(сказать=None) -> None:
    """
    Заменить приёмную цепочку asyncio на живучую. Зовётся до `uvicorn.run`.

    Правка идёт на класс, а не на цикл событий: цикл к этому времени ещё не
    заведён, а заводит его uvicorn сам и наружу не отдаёт.
    """
    global _сказать, _работаем
    _сказать = сказать
    _работаем = True
    if BaseProactorEventLoop._start_serving is not _start_serving:
        BaseProactorEventLoop._start_serving = _start_serving


def снять() -> None:
    """Вернуть родную приёмную. Нужно испытаниям, в работе панели — нет."""
    BaseProactorEventLoop._start_serving = _родное


def прекратить() -> None:
    """Сказать сторожу, что панель останавливают и поднимать ничего не надо."""
    global _работаем
    _работаем = False


def забыть_чужие() -> None:
    """
    Выбросить записи о приёмных, чей цикл событий уже закрыт.

    В панели цикл один на всю жизнь процесса, и чистить нечего. Но модуль
    правит класс, а не цикл, и в чужом хозяйстве — в испытаниях, в другом
    сервере — записи от прошлых циклов остались бы навсегда, а сторож ходил бы
    поднимать порт в закрытом цикле.
    """
    for порт, приём in list(_приёмные.items()):
        if приём["loop"].is_closed():
            del _приёмные[порт]


def жива(порт: int) -> bool:
    """Слушает ли ещё панель этот порт. Незнакомый порт считается живым."""
    приём = _приёмные.get(порт)
    if приём is None or приём["loop"].is_closed():
        return True
    return приём["sock"].fileno() != -1


def оживить(порт: int) -> bool:
    """
    Завести новую приёмную взамен закрытой. Возвращает, вышло ли.

    Сокет именно новый: тот, что закрыли, не открыть обратно. Старый при этом
    подменяется в списке сокетов сервера — иначе при остановке закроют
    покойника, а порт останется занят живым.
    """
    приём = _приёмные.get(порт)
    if приём is None or приём["sock"].fileno() != -1 or not приём["адрес"]:
        return False
    if приём["loop"].is_closed():
        del _приёмные[порт]
        return False

    свежий = socket.socket(приём["семья"], приём["тип"], приём["протокол"])
    try:
        свежий.setblocking(False)
        свежий.bind(приём["адрес"])
        свежий.listen(приём["backlog"])
    except OSError:
        свежий.close()
        raise

    старый, сервер = приём["sock"], приём["server"]
    if сервер is not None:
        try:
            сокеты = list(сервер._sockets or ())
            if старый in сокеты:
                сокеты[сокеты.index(старый)] = свежий
                сервер._sockets = сокеты
        except Exception:
            # Подменить не вышло — это мелочь по сравнению с тем, что панель
            # снова слушает порт.
            pass

    # Зовём уже поставленную цепочку: она же и перезапишет запись о приёмной.
    приём["loop"]._start_serving(
        приём["factory"], свежий, приём["sslcontext"], сервер,
        приём["backlog"], приём["рукопожатие"], приём["прощание"])
    return True


async def сторож(проверять: float = ПРОВЕРЯТЬ, сказать=None) -> None:
    """
    Мерно смотреть, слушает ли панель свои порты. Живёт всё время работы.

    Порты не называются, а берутся из того, что поставленная приёмная о себе
    записала: номер задаётся ключом запуска, и угадывать его тут значило бы
    сторожить не тот порт ровно в том случае, когда он не по умолчанию.
    """
    global _сказать
    if сказать is not None:
        _сказать = сказать

    while _работаем:
        await asyncio.sleep(проверять)
        забыть_чужие()
        for порт in list(_приёмные):
            if not _работаем or жива(порт):
                continue
            try:
                поднялась = оживить(порт)
            except OSError as exc:
                _доложить(f"⛔ приёмная на {порт} закрылась, и поднять её не "
                          f"вышло: {exc}. Панель недоступна — нужен перезапуск.")
                continue
            if поднялась:
                _доложить(f"♻ приёмная на {порт} закрылась — подняли заново; "
                          f"открытые сессии не тронуты.")
