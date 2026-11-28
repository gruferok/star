"""
KILLER — режимы выжимки подписки: хранение, проверка и ручки.

Этап «кнопки и настройки» (docs/killer.md): таблица `killer_modes` (схема —
в `store.py`, рядом с остальными), умолчания, проверка значений и ручки
панели. Этап A — «поставленные задачи» и активатор окна. Этап B — лестница
(`/api/ladder`), план окна (`/api/killer/plan`), журнал (`killer_log`,
`/api/killer/journal`) и петля решений в СУХОМ прогоне: формулы и решение —
`app/killer_engine.py`, здесь — сбор входа и запись журнала. Выжимщиков
петля не поднимает и писем не шлёт (этап C), поэтому включённый режим и
теперь «взведён», а что петля сделала бы — строка статуса и журнал.

Подключается одной вставкой в `server.py` — функцией `подключить`: всё, что
модулю нужно от панели (хранилище, проверка токена, отдача страницы, парк),
передаётся явно, и проверка (`tools/check_killer_ui.py`) собирает то же самое
на временной базе без живой панели.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, StrictBool

import assigned
import killer_engine

РЕЖИМЫ = ("killer", "queen", "all", "router")

ИМЕНА = {
    "killer": "KILLER",
    "queen": "KILLER QUEEN",
    "all": "ВСЯ ПОДПИСКА",
    "router": "ОТЖИМ РОУТЕРА",
}
# Надпись на кнопке верхней полосы: там тесно, полное имя — в подсказке.
КОРОТКО = {"killer": "KILLER", "queen": "QUEEN", "all": "ВСЯ", "router": "РОУТЕР"}

ОПИСАНИЯ = {
    "killer": ("Выжать текущее 5-часовое окно: сразу по кнопке, до сброса "
               "этого окна, потом выключается сам. Цель окна считается с "
               "учётом резерва недели."),
    "queen": ("Взводится в каждом окне и дожимает его остаток: стартует за "
              "N ч до сброса окна (или сразу — «без ограничения»). Если окно "
              "уже съел человек, почти ничего не делает."),
    "all": ("Все окна подряд с первой минуты: бюджет недели поровну на "
            "оставшиеся окна. Недельный триггер — за N ч до недельного "
            "сброса выжать остаток недели без резерва."),
    "router": ("Суточные квоты языковых моделей роутера — не подписка Claude. "
               "Очередь заданий прогоняется за N ч до сброса квот, если "
               "неизрасходовано больше порога; резерв квоты — всегда "
               "openclaude-сессиям и делегатам."),
}

# Что говорит строка статуса о движке. Одна фраза на всех: и кнопки, и окно
# настроек показывают её дословно. Этап B — сухой прогон: петля решает и
# пишет «сделал бы» в журнал, но ничего не запускает; `engine` в ответах
# остаётся false — «подключён» кнопки понимают как «тратит подписку».
ДВИЖОК = "сухой прогон — решает и пишет «сделал бы» в журнал, ничего не запускает"

МОДЕЛИ_CLAUDE = ("opus", "sonnet", "haiku")

# Настройки режима: ключ → описание. Виды: bool, int, num (дробное), enum,
# str. Окно настроек рисует поля по этому же описанию (`GET /api/killer/modes`
# отдаёт его как `schema`), поэтому новая ручка — одна строка здесь.
_ОБЩИЕ: dict[str, dict] = {
    "reserve_week_pct": {"kind": "int", "default": 15, "min": 0, "max": 100,
                         "label": "резерв недели, %",
                         "hint": "эту долю недели режим не трогает: она человека"},
    "max_sessions": {"kind": "int", "default": 4, "min": 1, "max": 12,
                     "label": "потолок сессий",
                     "hint": "больше выжимщиков разом режим не поднимет"},
    "model": {"kind": "enum", "default": "opus",
              "choices": [[m, m] for m in МОДЕЛИ_CLAUDE],
              "label": "модель выжимщиков", "hint": "решение человека: Opus"},
    "fable": {"kind": "bool", "default": False, "label": "Fable",
              "hint": "своё недельное ведро; выключен до калибровки"},
}
_НЕДЕЛЯ: dict[str, dict] = {
    "weekly_trigger": {"kind": "bool", "default": True,
                       "label": "недельный триггер",
                       "hint": "перед недельным сбросом выжать остаток недели (резерв 0)"},
    "weekly_hours": {"kind": "num", "default": 24, "min": 1, "max": 72,
                     "label": "за сколько часов до недельного сброса"},
}
НАСТРОЙКИ: dict[str, dict[str, dict]] = {
    "killer": dict(_ОБЩИЕ),
    "queen": {
        "start": {"kind": "enum", "default": "before_reset",
                  "choices": [["before_reset", "за N ч до сброса окна"],
                              ["any", "без ограничения"]],
                  "label": "старт в окне"},
        "start_hours": {"kind": "num", "default": 2, "min": 0.5, "max": 5,
                        "label": "N — часов до сброса окна"},
        **_НЕДЕЛЯ, **_ОБЩИЕ,
    },
    "all": {**_НЕДЕЛЯ, **_ОБЩИЕ},
    "router": {
        "model": {"kind": "str", "default": "gemini-3.1-flash-lite",
                  "label": "закреплённая модель роутера",
                  "hint": "выбирается по суточному запасу и минутному пределу"},
        "before_reset_hours": {"kind": "num", "default": 3, "min": 0.5, "max": 24,
                               "label": "за сколько часов до сброса квот"},
        "unspent_pct": {"kind": "int", "default": 30, "min": 0, "max": 100,
                        "label": "порог неизрасходованного, %",
                        "hint": "прогон, если у модели осталось больше этой доли суток"},
        "reserve_day_pct": {"kind": "int", "default": 20, "min": 0, "max": 100,
                            "label": "резерв суточной квоты, %",
                            "hint": "openclaude-сессиям и делегатам — всегда"},
    },
}

ДОСТУП_КЛЮЧИ = ("projects", "groups", "exclude")
ДОСТУП_ПРЕДЕЛ = 300          # строк в одном списке доступа
_ИМЯ_МОДЕЛИ = re.compile(r"^[\w.:/@+-]{1,80}$")

# Чтение-правка-запись режима идёт под замком: две вкладки, нажавшие разом,
# иначе затёрли бы правку друг друга (каждая пишет режим целиком).
_замок = threading.Lock()


class Ошибка(ValueError):
    """Неверное значение от человека — уходит ответом 400 с пояснением."""


# --- умолчания и проверка ----------------------------------------------------

def умолчания(mode: str) -> dict:
    return {к: о["default"] for к, о in НАСТРОЙКИ[mode].items()}


def _значение(ключ: str, о: dict, v: Any) -> Any:
    вид = о["kind"]
    if вид == "bool":
        if not isinstance(v, bool):
            raise Ошибка(f"{ключ}: нужно true или false")
        return v
    if вид in ("int", "num"):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise Ошибка(f"{ключ}: нужно число")
        if вид == "int":
            if float(v) != int(v):
                raise Ошибка(f"{ключ}: нужно целое")
            v = int(v)
        if v != v or not (о["min"] <= v <= о["max"]):
            raise Ошибка(f"{ключ}: от {о['min']} до {о['max']}")
        return v
    if вид == "enum":
        можно = [c[0] for c in о["choices"]]
        if v not in можно:
            raise Ошибка(f"{ключ}: одно из {', '.join(можно)}")
        return v
    if вид == "str":
        if not isinstance(v, str) or not _ИМЯ_МОДЕЛИ.match(v.strip()):
            raise Ошибка(f"{ключ}: имя модели — буквы, цифры и . : / @ + - _, до 80 знаков")
        return v.strip()
    raise Ошибка(f"{ключ}: неизвестный вид {вид}")


def проверить_настройки(mode: str, текущие: dict, правка: dict) -> dict:
    """
    Новые настройки режима: текущие поверх умолчаний, правка поверх них.

    Незнакомый ключ — ошибка, а не молчаливое «принято»: опечатка в имени
    настройки выглядела бы сохранённой и не делала бы ничего.
    """
    if not isinstance(правка, dict):
        raise Ошибка("settings: нужен объект")
    схема = НАСТРОЙКИ[mode]
    лишние = sorted(set(правка) - set(схема))
    if лишние:
        raise Ошибка(f"settings: у режима {mode} нет настроек {', '.join(лишние)}")
    out = умолчания(mode)
    for к, v in (текущие or {}).items():
        if к in схема:
            try:
                out[к] = _значение(к, схема[к], v)
            except Ошибка:
                pass                      # битое старое значение — умолчание
    for к, v in правка.items():
        out[к] = _значение(к, схема[к], v)
    return out


def доступ_как_есть(access: dict | None) -> dict:
    """Записанный доступ в полном виде: три списка строк, лишнее отброшено."""
    access = access if isinstance(access, dict) else {}
    return {к: [str(x) for x in (access.get(к) or []) if isinstance(x, str)]
            for к in ДОСТУП_КЛЮЧИ}


def проверить_доступ(правка: dict, прежний: dict, парк: list[dict],
                     группы: list[str]) -> tuple[dict, list[str]]:
    """
    Доступ режима, сведённый к каноническим именам: проекты — пути, группы —
    имена как в базе.

    Проект называют путём, именем каталога или меткой офиса (без регистра);
    имя, под которым в парке два проекта, — ошибка: доступ, выданный «не
    тому app», хуже отказа. Незнакомое имя — ошибка, кроме одного случая:
    оно уже было записано раньше (проект пропал из парка). Такое остаётся —
    иначе окно настроек не сохранило бы ничего, пока человек не найдёт
    пропажу, — но возвращается предупреждением.
    """
    if not isinstance(правка, dict):
        raise Ошибка("access: нужен объект")
    лишние = sorted(set(правка) - set(ДОСТУП_КЛЮЧИ))
    if лишние:
        raise Ошибка(f"access: нет полей {', '.join(лишние)} (есть projects, groups, exclude)")
    прежний = доступ_как_есть(прежний)
    по_пути: dict[str, str] = {}
    по_имени: dict[str, set[str]] = {}
    for p in парк:
        путь = str(p.get("path") or "")
        if not путь:
            continue
        по_пути[путь.lower()] = путь
        for поле in ("name", "label"):
            имя = str(p.get(поле) or "").strip().lower()
            if имя:
                по_имени.setdefault(имя, set()).add(путь)
    по_группе = {г.lower(): г for г in группы}
    out = dict(прежний)
    предупреждения: list[str] = []
    for ключ in ДОСТУП_КЛЮЧИ:
        if ключ not in правка:
            continue
        список = правка[ключ]
        if not isinstance(список, list) or not all(isinstance(x, str) for x in список):
            raise Ошибка(f"access.{ключ}: нужен список строк")
        if len(список) > ДОСТУП_ПРЕДЕЛ:
            raise Ошибка(f"access.{ключ}: не больше {ДОСТУП_ПРЕДЕЛ}")
        итог: list[str] = []
        неизвестные: list[str] = []
        for сырое in список:
            имя = сырое.strip()
            if not имя:
                continue
            if ключ == "groups":
                найдено = по_группе.get(имя.lower())
            else:
                найдено = по_пути.get(имя.lower())
                if найдено is None:
                    пути = по_имени.get(имя.lower()) or set()
                    if len(пути) > 1:
                        raise Ошибка(f"access.{ключ}: «{имя}» неоднозначно — "
                                     f"{', '.join(sorted(пути))}; назовите путём")
                    найдено = next(iter(пути), None)
            if найдено is None:
                if имя in прежний[ключ]:
                    найдено = имя
                    предупреждения.append(f"access.{ключ}: «{имя}» нет в парке — оставлено как было")
                else:
                    неизвестные.append(имя)
                    continue
            if найдено.lower() not in {x.lower() for x in итог}:
                итог.append(найдено)
        if неизвестные:
            что = "групп" if ключ == "groups" else "проектов"
            raise Ошибка(f"access.{ключ}: нет таких {что}: {', '.join(неизвестные)}")
        out[ключ] = итог
    return out, предупреждения


def раскрыть_доступ(access: dict, члены_групп: dict[str, list[str]]) -> list[str]:
    """
    Пути проектов, куда режиму можно, — в момент решения.

    Группы раскрываются здесь, а не при записи: проект, добавленный в группу
    позже, попадает в доступ сам (§4.3). Исключения сильнее всего. Пустой
    доступ — пустой список: «никуда», а не «везде».
    """
    a = доступ_как_есть(access)
    пути: dict[str, str] = {}
    for p in a["projects"]:
        пути.setdefault(p.lower(), p)
    по_группе = {г.lower(): ч for г, ч in члены_групп.items()}
    for г in a["groups"]:
        for p in по_группе.get(г.lower(), []):
            пути.setdefault(p.lower(), p)
    for p in a["exclude"]:
        пути.pop(p.lower(), None)
    return list(пути.values())


# --- лестница и план окна (этап B, §4.1, §4.4) --------------------------------

def найти_проект(имя: str, парк: list[dict], известные: list[str] = ()) -> str:
    """
    Путь проекта парка по пути, имени каталога или метке офиса (без регистра).

    Так же, как доступ: неоднозначное имя — ошибка с перечнем путей, а не
    первый попавшийся. `известные` — уже записанные пути (строка лестницы
    пропавшего из парка проекта): их можно назвать точным путём.
    """
    имя = str(имя or "").strip()
    if not имя:
        raise Ошибка("project: пусто — нужен путь, имя каталога или метка офиса")
    ключ = имя.replace("/", "\\").rstrip("\\").lower()
    for p in парк:
        путь = str(p.get("path") or "")
        if путь and путь.replace("/", "\\").rstrip("\\").lower() == ключ:
            return путь
    пути = sorted({str(p["path"]) for p in парк if p.get("path") and имя.lower() in
                   {str(p.get("name") or "").strip().lower(), str(p.get("label") or "").strip().lower()}})
    if len(пути) > 1:
        raise Ошибка(f"project: «{имя}» неоднозначно — {', '.join(пути)}; назовите путём")
    if пути:
        return пути[0]
    for путь in известные:
        if путь.replace("/", "\\").rstrip("\\").lower() == ключ:
            return путь
    raise Ошибка(f"project: нет такого проекта в парке: {имя}")


ЛЕСТНИЦА_УМОЛЧАНИЯ = {"rank": None, "weight": 1.0, "mission": "", "recipe": "",
                      "inexhaustible": False, "killer_ok": True, "max_sessions": 1}
ЛЕСТНИЦА_СХЕМА: dict[str, dict] = {
    "rank": {"kind": "int", "min": -10000, "max": 10000},
    "weight": {"kind": "num", "min": 0, "max": 100},
    "mission": {"kind": "text", "max": 2000},
    "recipe": {"kind": "text", "max": 4000},
    "inexhaustible": {"kind": "bool"},
    "killer_ok": {"kind": "bool"},
    "max_sessions": {"kind": "int", "min": 1, "max": 12},
}
КТО_ПРЕДЕЛ = 40


def _поле_лестницы(ключ: str, v: Any) -> Any:
    о = ЛЕСТНИЦА_СХЕМА[ключ]
    if о["kind"] == "text":
        if not isinstance(v, str):
            raise Ошибка(f"{ключ}: нужна строка")
        if len(v) > о["max"]:
            raise Ошибка(f"{ключ}: не длиннее {о['max']} знаков")
        return v.strip()
    return _значение(ключ, о, v)


def проверить_лестницу(строки: Any, прежние: list[dict], парк: list[dict]) -> list[dict]:
    """
    Правка лестницы: [{project, поля…, delete?}] → [{path, row | None}].

    Поля — частичные, поверх записанной строки (или умолчаний у новой).
    Незнакомое поле — ошибка, как у настроек режимов: опечатка выглядела бы
    принятой. Новая строка без rank встаёт в конец (наибольший rank + 10).
    """
    if not isinstance(строки, list) or not строки:
        raise Ошибка("rows: нужен непустой список строк лестницы")
    if len(строки) > 200:
        raise Ошибка("rows: не больше 200")
    по_пути = {str(с["project_path"]).lower(): с for с in прежние}
    известные = [str(с["project_path"]) for с in прежние]
    конец = max([int(с.get("rank") or 0) for с in прежние] or [0])
    out: list[dict] = []
    for сырая in строки:
        if not isinstance(сырая, dict):
            raise Ошибка("rows: каждая строка — объект {project, …}")
        лишние = sorted(set(сырая) - set(ЛЕСТНИЦА_СХЕМА) - {"project", "delete"})
        if лишние:
            raise Ошибка(f"rows: нет полей {', '.join(лишние)} (есть project, "
                         f"{', '.join(ЛЕСТНИЦА_СХЕМА)}, delete)")
        путь = найти_проект(сырая.get("project"), парк, известные)
        if сырая.get("delete") is True:
            out.append({"path": путь, "row": None})
            continue
        было = по_пути.get(путь.lower())
        стр = {к: (было[к] if было else ЛЕСТНИЦА_УМОЛЧАНИЯ[к]) for к in ЛЕСТНИЦА_СХЕМА}
        for к in ЛЕСТНИЦА_СХЕМА:
            if к in сырая:
                стр[к] = _поле_лестницы(к, сырая[к])
        if стр["rank"] is None:
            конец += 10
            стр["rank"] = конец
        out.append({"path": путь, "row": стр})
    return out


ПЛАН_ПОЛЯ = ("mode", "window_reset", "valid_until", "valid_min", "items", "target_pct", "by")
ПЛАН_ПУНКТ = ("project", "sessions", "task", "model")
ПЛАН_ДОЛЬШЕ = 24 * 3600.0       # «годен до» дальше суток — опечатка, а не план


def проверить_план(тело: Any, парк: list[dict], сейчас: float) -> dict:
    """
    План окна от оркестратора (§4.4) → {mode, window_reset, valid_until, body, by}.

    «Годен до» — `valid_until` (epoch) или `valid_min` (минут от сейчас),
    в будущем и не дальше суток. Проекты — как в доступе (путь, имя, метка);
    доступ и лестницу здесь не проверяем: план вне доступа записывается, а
    петля пропускает такой пункт с записью в журнал (§3) — отказ записи
    оставил бы режим без плана вовсе.
    """
    if not isinstance(тело, dict):
        raise Ошибка("план: нужен объект")
    лишние = sorted(set(тело) - set(ПЛАН_ПОЛЯ))
    if лишние:
        raise Ошибка(f"план: нет полей {', '.join(лишние)} (есть {', '.join(ПЛАН_ПОЛЯ)})")
    mode = тело.get("mode")
    if mode not in ("killer", "queen", "all"):
        raise Ошибка("mode: killer, queen или all")
    if тело.get("valid_until") is not None:
        до = тело["valid_until"]
        if isinstance(до, bool) or not isinstance(до, (int, float)) or до != до:
            raise Ошибка("valid_until: нужно число — epoch, секунды")
        до = float(до)
        if до <= сейчас:
            raise Ошибка("valid_until: уже прошёл — план был бы просрочен с рождения")
        if до > сейчас + ПЛАН_ДОЛЬШЕ:
            raise Ошибка("valid_until: дальше суток — план окна столько не живёт")
    elif тело.get("valid_min") is not None:
        до = сейчас + 60 * _значение("valid_min", {"kind": "num", "min": 1, "max": 1440},
                                     тело["valid_min"])
    else:
        raise Ошибка("нужен «годен до»: valid_until (epoch) или valid_min (минут)")
    окно = тело.get("window_reset")
    if окно is not None:
        окно = _значение("window_reset", {"kind": "num", "min": 0, "max": 1e11}, окно)
    пункты = тело.get("items")
    if not isinstance(пункты, list) or len(пункты) > 20:
        raise Ошибка("items: список пунктов {project, sessions, task, model?}, до 20")
    out_п = []
    for п in пункты:
        if not isinstance(п, dict):
            raise Ошибка("items: каждый пункт — объект {project, sessions, task, model?}")
        лишние = sorted(set(п) - set(ПЛАН_ПУНКТ))
        if лишние:
            raise Ошибка(f"items: нет полей {', '.join(лишние)} (есть {', '.join(ПЛАН_ПУНКТ)})")
        сессий = _значение("sessions", {"kind": "int", "min": 1, "max": 12}, п.get("sessions", 1))
        задание = п.get("task", "")
        if not isinstance(задание, str) or len(задание) > 2000:
            raise Ошибка("items.task: строка до 2000 знаков")
        пункт = {"project": найти_проект(п.get("project"), парк), "sessions": сессий,
                 "task": задание.strip()}
        if п.get("model") is not None:
            if п["model"] not in МОДЕЛИ_CLAUDE:
                raise Ошибка(f"items.model: одно из {', '.join(МОДЕЛИ_CLAUDE)}")
            пункт["model"] = п["model"]
        out_п.append(пункт)
    body: dict = {"items": out_п}
    if тело.get("target_pct") is not None:
        body["target_pct"] = _значение("target_pct", {"kind": "num", "min": 0, "max": 100},
                                       тело["target_pct"])
    return {"mode": mode, "window_reset": окно, "valid_until": до, "body": body,
            "by": _кто(тело.get("by"), "оркестратор")}


def _кто(v: Any, умолчание: str) -> str:
    """Кто пишет (оркестратор / человек / сессия …) — одна строка, до 40 знаков."""
    s = " ".join(str(v or "").split())[:КТО_ПРЕДЕЛ]
    return s or умолчание


# --- представление -----------------------------------------------------------

def состояние(запись: dict) -> str:
    """
    выкл / взведён / работает / резерв.

    Пока движка нет, включённый режим только «взведён»: «работает» и
    «резерв» (план оркестратора просрочен, решает панель) появятся вместе с
    ним. Слова те же, что на кнопках.
    """
    return "взведён" if запись.get("enabled") else "выкл"


def вид_режима(mode: str, запись: dict | None) -> dict:
    запись = запись or {}
    try:
        настройки = проверить_настройки(mode, запись.get("settings") or {}, {})
    except Ошибка:
        настройки = умолчания(mode)
    доступ = доступ_как_есть(запись.get("access"))
    return {
        "mode": mode, "name": ИМЕНА[mode], "short": КОРОТКО[mode],
        "about": ОПИСАНИЯ[mode],
        "enabled": bool(запись.get("enabled")),
        "state": состояние(запись),
        "settings": настройки, "access": доступ,
        "access_empty": not (доступ["projects"] or доступ["groups"]),
        "updated_at": запись.get("updated_at"),
        # Когда включили (этап B): KILLER работает до сброса окна, в котором
        # нажат. Нет (строка старой панели) — движок берёт updated_at.
        "armed_at": запись.get("armed_at"),
    }


def _лимиты(store) -> dict:
    """Лимиты 5ч / 7д / Fable из того, что панель уже знает (без обхода транскриптов)."""
    try:
        m = store.latest_limits() or {}
    except Exception:
        return {}
    сейчас = time.time()
    out: dict = {}
    for ключ in ("5h", "7d", "fable"):
        pct, срок = m.get(f"limit_{ключ}_pct"), m.get(f"limit_{ключ}_reset")
        if pct is None:
            continue
        out[ключ] = {"pct": pct, "reset": срок,
                     "left_sec": max(0, round(срок - сейчас)) if срок else None}
    if m.get("свежесть") is not None:
        out["свежесть"] = m["свежесть"]
    return out


class РежимЗапрос(BaseModel):
    enabled: StrictBool | None = None
    settings: dict | None = None
    access: dict | None = None


# --- активатор окна (§7.2) ------------------------------------------------------
#
# 5-часовое окно начинается с первого промпта (§1): если после сброса никто не
# работает, окно не открыто и время до первой работы пропадает. Активатор в
# срок сброса + 30 с делает один минимальный вызов — окно открыто и тикает.
#
# Режим — `config.json` → `killer.activator`: «сухо» (по умолчанию — пишет в
# журнал, что сделал бы, и ничего не вызывает), «вкл», «выкл». Незнакомое
# значение читается как «сухо»: ошибка в конфиге не должна тратить подписку.
# Живой вызов — только после калибровки 1 (§9.3) по «да» человека.

АКТИВАТОР_РЕЖИМЫ = {"сухо": "сухо", "dry": "сухо", "вкл": "вкл", "on": "вкл",
                    "live": "вкл", "выкл": "выкл", "off": "выкл"}
АКТИВАТОР_ЗАДЕРЖКА = 30.0       # с после срока сброса
АКТИВАТОР_ПОВТОР = 90.0         # с между попытками живого вызова
АКТИВАТОР_ПОПЫТОК = 3           # вызов и до двух повторов (§7.2)
АКТИВАТОР_ШАГ = 15.0            # с между проверками
АКТИВАТОР_СИСТЕМА = "Reply with a single dot."
# Переменные, по которым вызов привязался бы к сессии панели или проекту.
АКТИВАТОР_БЕЗ_ОКРУЖЕНИЯ = ("RAZRAB_SESSION", "CLAUDE_PROJECT_DIR", "CLAUDECODE",
                           "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")


def активатор_режим(cfg: dict | None) -> str:
    сырое = str(((cfg or {}).get("killer") or {}).get("activator") or "сухо")
    return АКТИВАТОР_РЕЖИМЫ.get(сырое.strip().lower(), "сухо")


def активатор_каталог(cfg: dict | None) -> Path:
    """Пустой каталог вне проектов: ни CLAUDE.md, ни настроек проекта по пути вверх."""
    свой = ((cfg or {}).get("killer") or {}).get("activator_dir")
    return Path(свой) if свой else Path(tempfile.gettempdir()) / "razrab-activator"


def команда_активатора(claude: str = "claude") -> list[str]:
    """
    Вызов §7.2, флаги сверены по `claude --help` (2.1.282, без вызова модели):
    Haiku, без инструментов, без MCP (только пустой `--mcp-config`), настройки
    только project,local — в пустом каталоге их нет, пользовательские хуки не
    читаются; системная подсказка одной строкой; сессия не сохраняется.
    Отсекает ли `--setting-sources` хуки у живого вызова — калибровка 1.
    """
    return [claude, "-p", "--model", "haiku", "--tools", "", "--strict-mcp-config",
            "--mcp-config", '{"mcpServers":{}}', "--setting-sources", "project,local",
            "--system-prompt", АКТИВАТОР_СИСТЕМА, "--no-session-persistence", "1"]


def окружение_активатора(env: dict | None = None) -> dict:
    env = dict(os.environ if env is None else env)
    for k in list(env):
        if k in АКТИВАТОР_БЕЗ_ОКРУЖЕНИЯ or k.startswith("RAZRAB_"):
            env.pop(k)
    return env


def запустить_активатор(каталог: Path, таймаут: float = 120.0) -> dict:
    """Живой вызов (режим «вкл»). Сухой режим сюда не заходит никогда."""
    каталог = Path(каталог)
    каталог.mkdir(parents=True, exist_ok=True)
    claude = shutil.which("claude") or "claude"
    флаги = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run(команда_активатора(claude), cwd=str(каталог),
                       env=окружение_активатора(), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=таймаут, creationflags=флаги)
    return {"code": r.returncode, "out": (r.stdout or "")[-300:],
            "err": (r.stderr or "")[-300:]}


class Активатор:
    """
    Решение активатора по лёгкому снимку: лимиты (`5h.reset`) и живые сессии.

    Окно считается открытым, если известен срок сброса в будущем (кто-то уже
    отчитался о новом окне) или какая-то сессия работает — её запрос окно и
    откроет. Иначе, через `АКТИВАТОР_ЗАДЕРЖКА` после срока, — вызов (или в
    сухом режиме запись «сделал бы»). На каждый срок сброса — одно решение.
    """

    def __init__(self, режим: Callable[[], str], журнал: Callable[[str, dict], Any],
                 запуск: Callable[[], dict] | None = None,
                 письмо: Callable[[str], Any] | None = None) -> None:
        self.режим, self.журнал, self.запуск, self.письмо = режим, журнал, запуск, письмо
        self.ждём: float | None = None      # срок сброса, после которого стрелять
        self.решено: float | None = None    # срок, по которому решение принято
        self.попыток = 0
        self.последняя = 0.0
        self.итог: dict = {}                # последнее решение — для статуса

    def _решить(self, действие: str, причина: str, числа: dict, сейчас: float) -> dict:
        self.итог = {"действие": действие, "причина": причина, "в": сейчас, **числа}
        self.журнал(действие, {"кто": "панель-механика", "причина": причина, **числа})
        return self.итог

    def шаг(self, лимиты: dict, сессии: list[dict], сейчас: float) -> dict | None:
        в5 = (лимиты or {}).get("5h") or {}
        срок = в5.get("reset")
        срок = float(срок) if срок else None
        if срок is not None and срок > сейчас:
            if self.ждём is not None and срок != self.ждём and self.попыток:
                self._решить("активатор: окно открылось", "виден новый срок сброса",
                             {"сброс": срок, "попыток": self.попыток}, сейчас)
            if срок != self.ждём:
                self.ждём, self.попыток = срок, 0
            return None
        if срок is not None and self.ждём is None:
            self.ждём = срок                  # панель поднялась уже после сброса
        if self.ждём is None or сейчас < self.ждём + АКТИВАТОР_ЗАДЕРЖКА:
            return None
        if self.решено == self.ждём and not self.попыток:
            return None
        числа = {"сброс": self.ждём, "p5": в5.get("pct"),
                 "после_сброса_с": round(сейчас - self.ждём)}
        занятые = [s.get("name") or s.get("sid") for s in сессии or []
                   if s.get("status") == "busy"
                   and (s.get("engine") or "claude") == "claude"]   # openclaude окна Claude не открывает
        if занятые and not self.попыток:
            self.решено = self.ждём
            return self._решить("активатор: не нужен",
                                f"окно открывает работа: {', '.join(map(str, занятые[:3]))}",
                                числа, сейчас)
        режим = self.режим()
        if режим == "выкл":
            self.решено = self.ждём
            return self._решить("активатор: выключен", "config.json killer.activator=выкл",
                                числа, сейчас)
        if режим != "вкл":
            self.решено = self.ждём
            return self._решить("активатор: сухо", "сделал бы: " + " ".join(
                a if a and " " not in a else repr(a) for a in команда_активатора()),
                числа, сейчас)
        if self.попыток and сейчас - self.последняя < АКТИВАТОР_ПОВТОР:
            return None
        if self.попыток >= АКТИВАТОР_ПОПЫТОК:
            self.решено, self.попыток = self.ждём, 0
            итог = self._решить("активатор: окно не открылось",
                                f"{АКТИВАТОР_ПОПЫТОК} вызова, нового срока сброса нет",
                                числа, сейчас)
            if self.письмо:
                self.письмо("Активатор окна: после сброса окно не открылось — "
                            f"{АКТИВАТОР_ПОПЫТОК} вызова без нового срока. Нужна проверка.")
            return итог
        self.попыток += 1
        self.последняя = сейчас
        self.решено = self.ждём
        try:
            ответ = self.запуск() if self.запуск else {"code": None, "err": "нечем звать"}
        except Exception as exc:          # вызов не должен ронять петлю
            ответ = {"code": None, "err": f"{type(exc).__name__}: {exc}"}
        return self._решить("активатор: вызов", f"попытка {self.попыток}",
                            {**числа, "ответ": ответ}, сейчас)


class ПоставленныеЗапрос(BaseModel):
    path: str
    text: str
    version: str = ""           # "" — файла не было, когда редактор его открыл


def проект_парка(путь: str, проекты: list[dict]) -> str | None:
    """
    Путь проекта парка, совпадающий с `путь` (без регистра и косых), или None.

    Ручка «поставленных задач» пишет файл в каталог проекта: писать разрешено
    только туда, где проект парка, — иначе токен панели значил бы запись в
    любой каталог диска.
    """
    ключ = str(путь or "").strip().replace("/", "\\").rstrip("\\").lower()
    if not ключ:
        return None
    for п in проекты:
        с = str(п.get("path") or "")
        if с.replace("/", "\\").rstrip("\\").lower() == ключ:
            return с
    return None


# --- вход петли (этап B) -------------------------------------------------------

РОЛЬ_ВЫЖИМЩИКА = "killer"
ДВИЖОК_ШАГ = 45.0          # с между решениями (§5: раз в 30–60 с)
K_КЭШ = 600.0              # с: k по недельному ряду пересчитывается раз в 10 мин


def выжимщики(сессии: list[dict]) -> list[dict]:
    """
    Живые сессии с ролью `killer` — по `roles.json` офиса в каталоге сессии.

    Только они — выжимщики: письма протокола и снятие касаются их одних
    (§9.1 п. 1). Роль ищется так же, как на карте (`server.build_state`):
    по id сессии, его началу или имени.
    """
    роли_каталога: dict[str, dict] = {}
    out: list[dict] = []
    for s in сессии or []:
        cwd = str(s.get("cwd") or "")
        if not cwd:
            continue
        роли = роли_каталога.get(cwd.lower())
        if роли is None:
            try:
                роли = json.loads((Path(cwd) / ".claude" / "office" / "roles.json")
                                  .read_text(encoding="utf-8"))
            except (OSError, ValueError):
                роли = {}
            роли = роли if isinstance(роли, dict) else {}
            роли_каталога[cwd.lower()] = роли
        sid = str(s.get("sid") or "")
        роль = роли.get(sid) or (роли.get(sid[:8]) if sid else None) \
            or роли.get(str(s.get("name") or "")) or ""
        if str(роль).strip().lower() == РОЛЬ_ВЫЖИМЩИКА:
            out.append({"sid": sid, "project": cwd, "status": s.get("status")})
    return out


# --- подключение к панели ------------------------------------------------------

def подключить(app: FastAPI, *, store, require_token: Callable,
               page: Callable[[str], HTMLResponse] | None = None,
               парк: Callable[[], list[dict]] | None = None,
               лимиты: Callable[[], dict] | None = None,
               сессии: Callable[[], list[dict]] | None = None,
               конфиг: Callable[[], dict] | None = None,
               скорость: Callable[[], float] | None = None) -> APIRouter:
    """
    Завести ручки KILLER в приложении панели.

    `лимиты` (как `limits_view`), `сессии` (живые, со `status`) и `конфиг`
    (`load_config`) нужны активатору окна (§7.2) и петле этапа B: без них
    петли не заводятся. Режимы активатора и движка читаются из конфига на
    каждом шаге — правка `config.json` действует без перезапуска.
    `скорость` — п.п./мин 5ч по ряду (`rules.Правила.скорость`); без неё
    v = 0 и петля считает, что окно стоит.

    `парк` — проекты парка ([{path, name, label}]) для проверки доступа;
    зовётся в отдельном потоке (обход корней не должен вставать в цикл
    событий, по которому идут терминалы). `page` — отдача страницы с
    меткой сборки, как у карты; без неё маршрута `/killer` нет.
    """
    r = APIRouter()
    охрана = [Depends(require_token)]

    def _конфиг() -> dict:
        try:
            return (конфиг() if конфиг else {}) or {}
        except Exception:
            return {}

    def в_журнал(actor: str, mode: str, action: str, reason: str,
                 numbers: dict | None = None, at: float | None = None) -> None:
        """Журнал KILLER (§4.5). Сбой записи не должен ронять ни ручку, ни петлю."""
        try:
            store.killer_log_add(actor, mode, action, reason, numbers, at)
        except Exception as exc:
            store.event("killer", "журнал: сбой записи", {"error": f"{type(exc).__name__}: {exc}"})

    async def _парк() -> list[dict]:
        if парк is None:
            return []
        try:
            return await asyncio.to_thread(парк)
        except Exception as exc:  # парк не собрался — проекта не проверить
            raise HTTPException(status_code=503, detail=f"парк не собран: {exc}")

    def группы_и_члены() -> tuple[list[dict], dict[str, list[str]]]:
        члены: dict[str, list[str]] = {}
        for путь, п in store.project_prefs().items():
            if п.get("grp") and not п.get("forgotten"):
                члены.setdefault(str(п["grp"]).lower(), []).append(п.get("path") or путь)
        группы = [{"name": г["name"], "color": г.get("color") or "",
                   "members": члены.get(г["name"].lower(), [])}
                  for г in store.groups()]
        return группы, {г["name"]: г["members"] for г in группы}

    def все_режимы() -> dict[str, dict]:
        записи = store.killer_modes()
        return {m: вид_режима(m, записи.get(m)) for m in РЕЖИМЫ}

    @r.get("/api/killer/modes", dependencies=охрана)
    async def killer_modes() -> JSONResponse:
        группы, _ = группы_и_члены()
        return JSONResponse({
            "order": list(РЕЖИМЫ), "modes": все_режимы(), "schema": НАСТРОЙКИ,
            "groups": группы, "движок": ДВИЖОК, "engine": False, "at": time.time()})

    @r.post("/api/killer/modes/{mode}", dependencies=охрана)
    async def killer_mode_set(mode: str, req: РежимЗапрос) -> JSONResponse:
        if mode not in РЕЖИМЫ:
            raise HTTPException(status_code=404,
                                detail=f"нет режима {mode}: есть {', '.join(РЕЖИМЫ)}")
        if req.enabled is None and req.settings is None and req.access is None:
            raise HTTPException(status_code=400,
                                detail="нечего менять: нужно enabled, settings или access")
        проекты: list[dict] = []
        if req.access is not None and парк is not None:
            try:
                проекты = await asyncio.to_thread(парк)
            except Exception as exc:  # парк не собрался — доступ не проверить
                raise HTTPException(status_code=503, detail=f"парк не собран: {exc}")
        with _замок:
            было = store.killer_modes().get(mode) or {}
            прежние = вид_режима(mode, было)
            try:
                настройки = проверить_настройки(
                    mode, прежние["settings"], req.settings or {})
                доступ, предупреждения = прежние["access"], []
                if req.access is not None:
                    группы, _ = группы_и_члены()
                    доступ, предупреждения = проверить_доступ(
                        req.access, прежние["access"], проекты,
                        [г["name"] for г in группы])
            except Ошибка as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            включён = прежние["enabled"] if req.enabled is None else bool(req.enabled)
            изменения: dict[str, Any] = {}
            if включён != прежние["enabled"]:
                изменения["enabled"] = [прежние["enabled"], включён]
            настр = {к: [прежние["settings"].get(к), v] for к, v in настройки.items()
                     if прежние["settings"].get(к) != v}
            if настр:
                изменения["settings"] = настр
            if доступ != прежние["access"]:
                изменения["access"] = [прежние["access"], доступ]
            if изменения or not было:
                # Отметка включения — только при переходе выкл → вкл: правка
                # настроек не переносит KILLER в следующее окно.
                store.killer_mode_put(mode, включён, настройки, доступ,
                                      armed_at=time.time() if включён and not прежние["enabled"]
                                      else None)
            if изменения:
                # SPEC C1: у каждого действия режима — кто и почему. Здесь
                # всегда человек: ручку зовут кнопка и окно настроек.
                действие = ("включён" if включён else "выключен") \
                    if "enabled" in изменения else "настройки"
                store.event("killer", действие, {
                    "mode": mode, "кто": "человек", "причина": "человек",
                    "изменения": изменения})
                в_журнал("человек", mode, f"{ИМЕНА[mode]}: {действие}", "кнопка или окно /killer",
                         {"изменения": изменения})
        вид = все_режимы()[mode]
        return JSONResponse({"ok": True, "mode": вид, "changed": bool(изменения),
                             "предупреждения": предупреждения
                             + (["доступ пуст — режим никуда не пойдёт"]
                                if вид["enabled"] and вид["access_empty"] else [])})

    @r.post("/api/killer/stop", dependencies=охрана)
    async def killer_stop() -> JSONResponse:
        """Стоп-кран: все режимы выключены разом. Настройки и доступ не трогаются."""
        with _замок:
            записи = store.killer_modes()
            сняты = []
            for m in РЕЖИМЫ:
                з = записи.get(m)
                if з and з.get("enabled"):
                    вид = вид_режима(m, з)
                    store.killer_mode_put(m, False, вид["settings"], вид["access"])
                    сняты.append(m)
            store.event("killer", "стоп-кран", {
                "кто": "человек", "причина": "человек", "сняты": сняты})
            в_журнал("человек", "", "стоп-кран", "все режимы выключены разом",
                     {"сняты": сняты})
        return JSONResponse({"ok": True, "stopped": сняты, "modes": все_режимы()})

    @r.get("/api/killer/status", dependencies=охрана)
    async def killer_status() -> JSONResponse:
        """
        Лёгкая строка статуса: состояние режимов, движок, лимиты.

        Лёгкая — значит без парка и обхода транскриптов: её опрашивает
        верхняя полоса каждые несколько секунд.
        """
        режимы = {}
        итог = движок.итог or {}
        for m, в in все_режимы().items():
            режимы[m] = {
                "name": в["name"], "short": в["short"], "about": в["about"],
                "enabled": в["enabled"], "state": в["state"],
                "access_empty": в["access_empty"],
                "access": {к: len(в["access"][к]) for к in ДОСТУП_КЛЮЧИ},
                "updated_at": в["updated_at"],
                # Что сказала бы петля о режиме: работает / ждёт старта /
                # окно кончилось… `state` остаётся «взведён»: сухой прогон
                # ничего не тратит, и зелёная кнопка соврала бы.
                "решение": (итог.get("режимы") or {}).get(m)}
        return JSONResponse({
            "order": list(РЕЖИМЫ), "modes": режимы,
            "armed": [m for m in РЕЖИМЫ if режимы[m]["enabled"]],
            "движок": ДВИЖОК, "engine": False,
            "engine_mode": killer_engine.движок_режим(_конфиг()),
            "строка": итог.get("строка") or ("движок ещё не сделал шага" if петля_движка
                                             else "петля движка не заведена"),
            "решение": ({к: итог.get(к) for к in ("действие", "причина", "режим", "актор",
                                                   "числа", "план", "резерв", "куда", "at")}
                        if итог else None),
            "limits": _лимиты(store),
            "активатор": ({"режим": активатор.режим(), "ждём_сброс": активатор.ждём,
                           "итог": активатор.итог} if активатор else None),
            "at": time.time()})

    # --- лестница (§4.1): окно /killer и office_set ladder ----------------------

    def _вид_лестницы() -> list[dict]:
        out = []
        for с in store.ladder():
            try:
                текст, в = assigned.прочитать(assigned.путь(с["project_path"]))
            except OSError:
                текст, в = "", ""
            с["поставленные"] = ({**{к: v for к, v in assigned.сводка(текст).items() if к != "пункты"},
                                  "свободных_авто": assigned.свободных_авто(текст)} if в else None)
            с["name"] = killer_engine._имя(с["project_path"])
            out.append(с)
        return out

    @r.get("/api/ladder", dependencies=охрана)
    async def ladder_get() -> JSONResponse:
        """Лестница приоритетов по порядку, с числами «поставленных» каждого проекта."""
        return JSONResponse({"rows": await asyncio.to_thread(_вид_лестницы),
                             "schema": ЛЕСТНИЦА_СХЕМА, "at": time.time()})

    @r.put("/api/ladder", dependencies=охрана)
    async def ladder_put(тело: dict = Body(...)) -> JSONResponse:
        """
        Правка строк лестницы: {rows: [{project, поля…}], by?} — частично
        поверх записанного; `delete: true` — убрать строку. Пишут человек
        (окно /killer, по умолчанию) и оркестратор (`office_set ladder`).
        Тело разбирается здесь, а не моделью: строгие виды (`"4"` вместо
        числа — отказ) и незнакомые поля — ошибка, как у настроек режимов.
        """
        лишние = sorted(set(тело) - {"rows", "by"})
        if лишние:
            raise HTTPException(status_code=400, detail=f"нет полей {', '.join(лишние)} (есть rows, by)")
        проекты = await _парк()
        кто = _кто(тело.get("by"), "человек")
        with _замок:
            прежние = store.ladder()
            try:
                правки = проверить_лестницу(тело.get("rows"), прежние, проекты)
            except Ошибка as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            по_пути = {с["project_path"].lower(): с for с in прежние}
            изменения: list[dict] = []
            for п in правки:
                было = по_пути.get(п["path"].lower())
                if п["row"] is None:
                    if store.ladder_delete(п["path"]):
                        изменения.append({"project": п["path"], "убрана": True})
                    continue
                разница = {к: [было.get(к) if было else None, v] for к, v in п["row"].items()
                           if not было or было.get(к) != v}
                if разница:
                    store.ladder_put(п["path"], п["row"], кто)
                    изменения.append({"project": п["path"], "новая": было is None, **разница})
            if изменения:
                в_журнал(кто, "", "лестница", f"строк изменено: {len(изменения)}",
                         {"изменения": изменения})
        return JSONResponse({"ok": True, "changed": len(изменения), "изменения": изменения,
                             "rows": await asyncio.to_thread(_вид_лестницы)})

    # --- план окна (§4.4): оркестратор пишет, петля исполняет (сухо) ------------

    def _доступ_режимов() -> dict[str, list[str]]:
        _, члены = группы_и_члены()
        записи = store.killer_modes()
        return {m: раскрыть_доступ(вид_режима(m, записи.get(m))["access"], члены)
                for m in killer_engine.РЕЖИМЫ}

    @r.post("/api/killer/plan", dependencies=охрана)
    async def killer_plan_post(тело: dict = Body(...)) -> JSONResponse:
        """
        План окна: {mode, items: [{project, sessions, task, model?}],
        valid_until | valid_min, window_reset?, target_pct?, by?}.
        Пункт вне доступа режима или вне лестницы записывается, но петля его
        пропустит с записью в журнал — ответ предупреждает сразу.
        """
        проекты = await _парк()
        сейчас = time.time()
        try:
            план = проверить_план(тело, проекты, сейчас)
        except Ошибка as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        доступ = {p.lower() for p in (await asyncio.to_thread(_доступ_режимов))[план["mode"]]}
        лестница = {с["project_path"].lower(): с for с in store.ladder()}
        предупреждения = []
        for п in план["body"]["items"]:
            путь = п["project"].lower()
            if путь not in доступ:
                предупреждения.append(f"{п['project']}: вне доступа {ИМЕНА[план['mode']]} — будет пропущен")
            elif путь not in лестница:
                предупреждения.append(f"{п['project']}: вне лестницы — будет пропущен (сначала строка)")
            elif not лестница[путь]["killer_ok"]:
                предупреждения.append(f"{п['project']}: в лестнице killer_ok = нет — будет пропущен")
        if not (store.killer_modes().get(план["mode"]) or {}).get("enabled"):
            предупреждения.append(f"режим {ИМЕНА[план['mode']]} выключен — план ждёт его включения")
        pid = store.killer_plan_add(план["mode"], план["window_reset"], план["valid_until"],
                                    план["body"], план["by"])
        в_журнал(план["by"], план["mode"], f"план окна №{pid}",
                 f"годен до {time.strftime('%H:%M', time.localtime(план['valid_until']))}, "
                 f"пунктов {len(план['body']['items'])}",
                 {"план": pid, "valid_until": план["valid_until"],
                  "window_reset": план["window_reset"],
                  "target_pct": план["body"].get("target_pct"),
                  "проекты": [п["project"] for п in план["body"]["items"]],
                  "предупреждения": предупреждения})
        return JSONResponse({"ok": True, "id": pid, "plan": {**план, "id": pid},
                             "предупреждения": предупреждения})

    @r.get("/api/killer/plan", dependencies=охрана)
    async def killer_plan_get(mode: str = "") -> JSONResponse:
        """Действующие планы режимов, история и раскрытый доступ (его только читают)."""
        сейчас = time.time()
        в5 = _лимиты(store).get("5h") or {}
        планы = store.killer_plans(limit=50)
        return JSONResponse({
            "действующие": {m: killer_engine.действующий_план(планы, m, в5.get("reset"), сейчас)
                            for m in killer_engine.РЕЖИМЫ},
            "история": store.killer_plans(mode or None, limit=10),
            "доступ": await asyncio.to_thread(_доступ_режимов),
            "at": сейчас})

    # --- журнал (§4.5) -----------------------------------------------------------

    @r.get("/api/killer/journal", dependencies=охрана)
    async def killer_journal(mode: str = "", actor: str = "", limit: int = 100) -> JSONResponse:
        return JSONResponse({"rows": store.killer_log(mode, actor, limit), "at": time.time()})

    # --- петля решений (этап B, сухо): раз в ДВИЖОК_ШАГ ------------------------

    движок = killer_engine.Петля(lambda з: в_журнал(
        з["actor"], з["mode"], з["action"], з["reason"], з["numbers"], з.get("at")))
    r.движок = движок
    _k: dict = {"at": 0.0, "k": None}

    def вход_движка(сейчас: float) -> dict:
        """Лёгкий снимок для шага: база, файлы «поставленных» лестницы, конфиг."""
        записи = store.killer_modes()
        виды = {m: вид_режима(m, записи.get(m)) for m in killer_engine.РЕЖИМЫ}
        лестница = store.ladder()
        поставленные: dict[str, dict] = {}
        for с in лестница:
            try:
                текст, _ = assigned.прочитать(assigned.путь(с["project_path"]))
            except OSError:
                continue
            поставленные[с["project_path"].lower()] = {
                "свободных_авто": assigned.свободных_авто(текст)}
        if _k["k"] is None or сейчас - _k["at"] > K_КЭШ:
            _k.update(at=сейчас, k=killer_engine.доля_недели(
                store.ряд_поллера(сейчас - killer_engine.НЕДЕЛЯ)))
        cfg = _конфиг()
        s1 = (cfg.get("killer") or {}).get("s1")
        try:
            v = float(скорость()) if скорость else 0.0
        except Exception:
            v = 0.0
        return {"сейчас": сейчас, "движок": killer_engine.движок_режим(cfg),
                "лимиты": _лимиты(store), "v": v, "k": _k["k"], "режимы": виды,
                "доступ": _доступ_режимов(), "лестница": лестница,
                "поставленные": поставленные, "планы": store.killer_plans(limit=50),
                "выжимщики": выжимщики(list(сессии() or [])) if сессии else [],
                "s1": s1 if isinstance(s1, (int, float)) and not isinstance(s1, bool)
                and s1 > 0 else None}

    r.вход_движка = вход_движка
    петля_движка = лимиты is not None and сессии is not None
    if петля_движка:
        async def _петля_движка() -> None:
            while True:
                await asyncio.sleep(ДВИЖОК_ШАГ)
                try:
                    await asyncio.to_thread(lambda: движок.шаг(вход_движка(time.time())))
                except Exception as exc:      # петля не должна ронять панель
                    store.event("killer", "движок: сбой", {"error": f"{type(exc).__name__}: {exc}"})

        async def _старт_движка() -> None:
            r.петля_движка = asyncio.create_task(_петля_движка())

        app.on_event("startup")(_старт_движка)

    # --- активатор окна (§7.2): петля раз в АКТИВАТОР_ШАГ ------------------------

    активатор: Активатор | None = None
    if лимиты is not None and сессии is not None:
        def _журнал(действие: str, данные: dict) -> None:
            store.event("killer", действие, данные)
            в_журнал(str(данные.get("кто") or "панель-механика"), "", действие,
                     str(данные.get("причина") or ""),
                     {к: v for к, v in данные.items() if к not in ("кто", "причина")})

        активатор = Активатор(
            режим=lambda: активатор_режим(_конфиг()), журнал=_журнал,
            запуск=lambda: запустить_активатор(активатор_каталог(_конфиг())))
        r.активатор = активатор

        async def _петля() -> None:
            while True:
                await asyncio.sleep(АКТИВАТОР_ШАГ)
                try:
                    л = await asyncio.to_thread(лимиты)
                    await asyncio.to_thread(активатор.шаг, л, list(сессии() or []), time.time())
                except Exception as exc:      # петля не должна ронять панель
                    store.event("killer", "активатор: сбой", {"error": f"{type(exc).__name__}: {exc}"})

        async def _старт() -> None:
            r.петля_активатора = asyncio.create_task(_петля())

        app.on_event("startup")(_старт)     # как у остальных петель server.py

    # --- «поставленные задачи» (§4.2): редактор человека на карте ------------

    async def _проект(путь: str) -> str:
        if парк is None:
            raise HTTPException(status_code=503, detail="парк панели недоступен")
        try:
            проекты = await asyncio.to_thread(парк)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"парк не собран: {exc}")
        свой = проект_парка(путь, проекты)
        if свой is None:
            raise HTTPException(status_code=404, detail=f"проекта нет в парке: {путь}")
        return свой

    def _вид_файла(проект: str) -> dict:
        p = assigned.путь(проект)
        текст, в = assigned.прочитать(p)
        return {"path": проект, "file": str(p), "exists": bool(в),
                "text": текст if в else assigned.ШАБЛОН, "version": в,
                "summary": assigned.сводка(текст)}

    @r.get("/api/assigned", dependencies=охрана)
    async def assigned_get(path: str) -> JSONResponse:
        """Файл «поставленных задач» проекта: текст, версия, сводка.
        Нет файла — шаблон и пустая версия (запись с ней его создаст)."""
        проект = await _проект(path)
        return JSONResponse(await asyncio.to_thread(_вид_файла, проект))

    @r.post("/api/assigned", dependencies=охрана)
    async def assigned_put(req: ПоставленныеЗапрос) -> JSONResponse:
        """
        Записать файл целиком — только если версия на диске та, с которой
        редактор начинал. Иначе 409 и то, что лежит сейчас: редактор
        показывает расхождение, а не затирает чужую правку (§4.2).
        """
        проект = await _проект(req.path)
        p = assigned.путь(проект)
        try:
            новая = await asyncio.to_thread(assigned.записать, p, req.text, req.version)
        except assigned.Конфликт as exc:
            return JSONResponse(status_code=409, content={
                "ok": False, "detail": "файл изменился, пока его правили",
                "text": exc.текст, "version": exc.версия,
                "summary": assigned.сводка(exc.текст)})
        except (ValueError, TimeoutError, OSError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        с = assigned.сводка(req.text)
        store.event("killer", "поставленные", {
            "path": проект, "кто": "человек", "причина": "правка в редакторе",
            "было": req.version, "стало": новая,
            "пунктов": с["всего"], "авто": с["авто"]})
        return JSONResponse({"ok": True, "version": новая, "summary": с})

    app.include_router(r)

    if page is not None:
        @app.get("/killer")
        async def killer_page() -> HTMLResponse:
            """Окно настроек режимов. Токен страница берёт из адреса, как карта."""
            return page("killer.html")

    return r
