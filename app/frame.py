"""
Кадр трубы: открытая шапка, шифрованное тело.

Шапка открыта не по недосмотру: реле обязано знать, в какой канал переложить
кадр и можно ли его копить, — и не должно знать больше. Всё остальное (путь,
заголовки, токен панели, байты терминала) лежит внутри шифра.

Шапка идёт связанными данными: подменить номер канала или тип, не сломав
проверку целостности, нельзя. Иначе реле могло бы переложить кадр в чужой
канал, оставшись при этом «честным почтальоном».
"""
from __future__ import annotations

import os
import struct
import zlib

# Шифр берётся внутри pack/unpack, а не здесь, и это не мелочь. Тот же файл
# лежит на реле, а реле не шифрует и не расшифровывает ничего: ему хватает
# head_of, которому нужен один struct. С импортом наверху реле пришлось бы
# ставить cryptography — ради кода, которым оно не пользуется, на машину, где
# ключа нет и не должно быть. Наступили на это при выкатке: в чистом venv
# служба падала на импорте, а на сервере было тесно с местом.

VERSION = 1

HELLO, PING, SNAPSHOT, DELTA = 1, 2, 3, 4
REQ, RESP, CHUNK, END = 5, 6, 7, 8
OPEN, DATA, CLOSE, ERR = 9, 10, 11, 12

# Сообщение узла: JSON в теле, канал 0. Отдельный тип, а не REQ/RESP: у
# узла нет запросов-ответов по каналам, только поток событий в обе стороны.
# Реле этого типа не знает и не должно: узлы ходят на свой слушатель, а
# реле перекладывает кадры трубы, не читая их типов дальше шапки.
MSG = 20

# версия · тип · канал · номер · признаки · nonce
_FMT = ">BBIIB12s"
HEAD = struct.calcsize(_FMT)          # 23 байта

# Признаки: младший бит — «можно копить», следующий — «тело сжато».
QUEUEABLE, GZIP = 1, 2

# Мельче этого сжимать незачем: заголовок deflate съедает выигрыш, а на пакет
# байтов терминала уходит время на каждый чих.
GZIP_MIN = 4096

# Сжимаем до шифра, а не после: после — бессмысленно, шифротекст не жмётся.
# Плата за это — длина кадра говорит о сжимаемости тела. Здесь это не беда:
# реле и так видит длины всех кадров, а подобрать секрет по длине можно лишь
# тогда, когда в одно тело попадают и секрет, и данные нападающего. У нас в
# теле нет секретов вовсе: токен панели наружу не выходит.


class BadFrame(Exception):
    """Кадр не наш: не расшифровался, обрезан или подменён."""


def pack(key: bytes, kind: int, ch: int, seq: int, payload: bytes,
         queueable: bool = False) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    flags = QUEUEABLE if queueable else 0
    if len(payload) >= GZIP_MIN:
        сжатое = zlib.compress(payload, 6)
        # Уже сжатое (картинка, архив) от deflate только распухает — тогда
        # везём как есть.
        if len(сжатое) < len(payload):
            payload, flags = сжатое, flags | GZIP

    nonce = os.urandom(12)
    head = struct.pack(_FMT, VERSION, kind, ch, seq, flags, nonce)
    return head + AESGCM(key).encrypt(nonce, payload, head)


def unpack(key: bytes, raw: bytes) -> tuple[int, int, int, bool, bytes]:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if len(raw) <= HEAD:
        raise BadFrame("кадр короче шапки")
    head, body = raw[:HEAD], raw[HEAD:]
    version, kind, ch, seq, flags, nonce = struct.unpack(_FMT, head)
    if version != VERSION:
        raise BadFrame(f"версия кадра {version}, ждали {VERSION}")
    try:
        payload = AESGCM(key).decrypt(nonce, body, head)
    except InvalidTag:
        raise BadFrame("не расшифровался: чужой ключ или подмена") from None
    if flags & GZIP:
        # Разжимаем после проверки подлинности, а не до: до неё тело —
        # это байты, которые прислал кто угодно, и скармливать их
        # распаковщику значит распаковывать чужое.
        try:
            payload = zlib.decompress(payload)
        except zlib.error as exc:
            raise BadFrame(f"тело помечено сжатым, но не разжалось: {exc}") from None
    return kind, ch, seq, bool(flags & QUEUEABLE), payload


def head_of(raw: bytes) -> tuple[int, int, int, bool]:
    """
    Разбор шапки без ключа — для реле и для клиента, читающего тип кадра.

    Кадр ровно в шапку длиной — законный: у отказа (`ERR`) тела нет вовсе, реле
    собирает его само, а шифровать ему нечем. Поэтому здесь `<`, а не `<=`, как
    в `unpack`, которому тело необходимо. Пока стояло `<=`, реле отправляло
    кадр, который не мог прочитать ни один клиент, — и это не всплывало,
    потому что в тестах шапку разбирали руками через `struct`, минуя эту
    функцию.
    """
    if len(raw) < HEAD:
        raise BadFrame("кадр короче шапки")
    version, kind, ch, seq, flags, _ = struct.unpack(_FMT, raw[:HEAD])
    if version != VERSION:
        raise BadFrame(f"версия кадра {version}, ждали {VERSION}")
    return kind, ch, seq, bool(flags & 1)
