"""
Мост к LM Arena: картинка, нарисованная моделью, которой нет в ключах.

Зачем здесь, а не в роутере, где живёт мост к Студии. Студия отвечает текстом, и
её ответ ложится в обычный ответ модели — оттого ей место среди бэкендов. Здесь
ответ файл, и его надо положить на диск рядом с чужим звуком: это работа
панели, у неё и провод к браузеру, и файловая система.

Двери две, и это требование, а не удобство:

    POST /api/arena/image   — для скриптов; сборщик видео зовёт её сам;
    mcp/arena_mcp.py        — для моделей, тонкий клиент поверх той же точки.

Обе ведут сюда, поэтому расходиться им нечем.

Как это работает и почему так. Своего API у Arena нет, поэтому страницу
приходится вести как человек: вписать запрос, нажать, дождаться. Три места, где
наивный способ не работает:

* Значение в поле надо ставить **родным сеттером** и слать `input`. React держит
  значение у себя и о простом присваивании не узнаёт: поле будет выглядеть
  заполненным, а кнопка отправки останется серой.

* Готовую картинку **нельзя забрать запросом**. Она лежит в чужом хранилище по
  подписанному адресу: со страницы мешает перекрёстный запрет, снаружи подпись
  не принимают вовсе. Берёт её браузер — обычной загрузкой, теми же правами,
  какими только что её показал.

* Ждать приходится **долго и молча**: две минуты на картинку здесь норма, и
  признаков жизни на странице в это время нет.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import time
from pathlib import Path
from typing import Any

# Куда смотреть, если не сказали иначе. Прямой чат живёт на /c/<идентификатор>,
# и по одному имени узла нашлись бы ещё и таблица лидеров, и главная.
TAB = "arena.ai/c/"
# Признак готовой картинки: чужое хранилище, куда Arena кладёт нарисованное.
ХРАНИЛИЩЕ = "r2.cloudflarestorage"
ЖДАТЬ = 420.0      # предел ожидания картинки
ОПРОС = 3.0        # как часто заглядывать на страницу


class ArenaError(Exception):
    """Отказ с причиной, пригодной для чтения человеком."""


# ── куски, выполняемые на странице ─────────────────────────────────────────
# Каждый возвращает значение сам: обещаний расширение не разворачивает, и
# асинхронный код вернул бы пустоту.

ОСМОТР = """
var ta=document.querySelector('textarea[name="message"]');
var send=document.querySelector('button[aria-label="Send message"]');
var model=[].map.call(document.querySelectorAll('button'),function(e){
  return (e.innerText||'').trim();}).filter(function(t){
  return t && t.length<40 && /^[a-z0-9][a-z0-9.\\-]*$/i.test(t) && /-|\\d/.test(t);});
var seen=[].map.call(document.querySelectorAll('img'),function(e){return e.src;})
  .filter(function(s){return s.indexOf('%(store)s')>=0;});
return {ready:!!ta, send:!!send, busy:send?send.disabled:null,
        models:model.slice(0,6), seen:seen.length, url:location.href};
"""

ВПИСАТЬ = """
var ta=document.querySelector('textarea[name="message"]');
if(!ta) return {err:'поля ввода нет'};
var seen=[].map.call(document.querySelectorAll('img'),function(e){return e.src;})
  .filter(function(s){return s.indexOf('%(store)s')>=0;});
var set=Object.getOwnPropertyDescriptor(
  window.HTMLTextAreaElement.prototype,'value').set;
set.call(ta, %(text)s);
ta.dispatchEvent(new Event('input',{bubbles:true}));
return {seen:seen, filled:ta.value.length};
"""

ОТПРАВИТЬ = """
var b=document.querySelector('button[aria-label="Send message"]');
if(!b) return {err:'кнопки отправки нет'};
if(b.disabled) return {err:'кнопка отправки серая: страница не приняла запрос'};
b.click();
return {sent:1};
"""

ГОТОВО = """
var a=[].map.call(document.querySelectorAll('img'),function(e){return e.src;})
  .filter(function(s){return s.indexOf('%(store)s')>=0;});
return {all:a};
"""


def _js(шаблон: str, **поля: Any) -> str:
    return шаблон % {"store": ХРАНИЛИЩЕ, **поля}


async def _eval(bridge: Any, код: str, tab: str) -> dict:
    d = await bridge.call("eval", {"code": код, "match": tab}, timeout=60)
    if d.get("error"):
        raise ArenaError(f"страница не приняла код: {d['error']}")
    знач = d.get("value")
    if not isinstance(знач, dict):
        raise ArenaError("страница ответила не тем, чего ждали")
    if знач.get("err"):
        raise ArenaError(str(знач["err"]))
    return знач


async def осмотреть(bridge: Any, tab: str = TAB) -> dict:
    """Что сейчас на странице: готова ли она и какая модель выбрана."""
    return await _eval(bridge, _js(ОСМОТР), tab)


async def нарисовать(bridge: Any, prompt: str, model: str = "",
                     tab: str = TAB, ждать: float = ЖДАТЬ) -> str:
    """
    Заказать картинку и дождаться её. Возвращает адрес готовой.

    `model` — не выбор, а проверка. Переключать модель со стороны нельзя:
    выбор живёт в чужом хранилище состояния, и нажатие вслепую меняло бы его
    молча и не всегда. Поэтому если на странице не то, чего просили, работа не
    начинается вовсе — иначе картинка пришла бы от другой модели, и понять это
    было бы уже не по чему.
    """
    prompt = (prompt or "").strip()
    if not prompt:
        raise ArenaError("нечего рисовать: запрос пуст")

    вид = await осмотреть(bridge, tab)
    if not вид.get("ready"):
        raise ArenaError("на странице нет поля ввода: это не прямой чат Arena")
    if model and model not in (вид.get("models") or []):
        raise ArenaError(
            f"на странице выбрана не та модель: просили «{model}», "
            f"а там {вид.get('models') or '—'}. Переключите её руками во вкладке.")

    было = set((await _eval(bridge, _js(ВПИСАТЬ, text=json.dumps(prompt)), tab))
               .get("seen") or [])
    await _eval(bridge, _js(ОТПРАВИТЬ), tab)

    # Ждём молча и долго: две минуты здесь норма, признаков работы на странице
    # в это время нет вовсе.
    край = time.time() + ждать
    while time.time() < край:
        await asyncio.sleep(ОПРОС)
        try:
            все = (await _eval(bridge, _js(ГОТОВО), tab)).get("all") or []
        except ArenaError:
            continue                     # страница перерисовывается — не беда
        новые = [s for s in все if s not in было]
        if новые:
            return новые[-1]
    raise ArenaError(f"картинки нет за {int(ждать)} с — посмотрите вкладку")


async def забрать(bridge: Any, url: str, куда: Path) -> Path:
    """
    Скачать картинку браузером и положить туда, где её ждут.

    Загрузка идёт в обычную папку загрузок — иначе браузер не умеет, — и уже
    оттуда файл переносится на место. Расширение исходника сохраняем: сборщик
    видео читает любое, а подменять png на jpg значило бы врать в имени.
    """
    d = await bridge.call("download", {"url": url, "wait": 120000}, timeout=150)
    источник = Path(str(d.get("path") or ""))
    if not источник.is_file():
        raise ArenaError(f"браузер сказал, что скачал, но файла нет: {источник}")

    куда = куда.with_suffix(источник.suffix or куда.suffix or ".png")
    куда.parent.mkdir(parents=True, exist_ok=True)
    # Переносим, а не копируем: копия оставила бы в загрузках двойника, и на
    # десятке статей папка загрузок превратилась бы в свалку.
    try:
        shutil.move(str(источник), str(куда))
    except OSError as exc:
        raise ArenaError(f"файл не лёг на место: {exc}") from None
    return куда


def рядом_со_звуком(звук: Path) -> Path:
    """
    Куда класть картинку, чтобы сборщик видео нашёл её сам.

    Он ищет картинку с тем же именем, что у звука, и только потом — любую в
    папке. Одинаковое имя единственное, что работает, когда в папке несколько
    статей: по нему пара собирается однозначно.
    """
    return звук.parent / (звук.stem + ".png")
