"""
Движки, которыми поднимаются сессии, и то, где каждый держит своё состояние.

Раскладка у них одинаковая и различается ровно корнем:

    <корень>/sessions/<pid>.json          — кто сейчас жив
    <корень>/projects/<slug>/<sid>.jsonl  — переписка
    <корень>/projects/<slug>/memory/*.md  — постоянная память каталога

Поэтому поддержка второго движка — это ещё один корень, а не второй обход.
Раньше этот факт был записан только в live.py, а остальные слои ходили прямо
в ~/.claude. Из-за этого openclaude работал, писал транскрипты и память, но
для приложения его сессий не существовало: архив был пуст, а кнопка «поднять»
звала claude с чужим идентификатором и получала «нет такой сессии».

Здесь же лежит правило слага: оно должно быть одно на всё приложение.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

HOME = Path(os.path.expanduser("~"))

# Порядок важен: openclaude проверяется первым, потому что он опознаётся по
# подстроке, а claude — по имени исполняемого файла. Обратный порядок сработал
# бы неверно, если движок однажды начнут звать через свой claude.exe.
ENGINES: dict[str, dict] = {
    "openclaude": {
        "name": "openclaude",
        "home": HOME / ".openclaude",
        # Запускается скриптом через node, своего exe у него нет.
        "mark": "openclaude",
        "skip": "",
        "registry": HOME / ".openclaude.json",
    },
    "claude": {
        "name": "claude",
        "home": HOME / ".claude",
        "mark": "claude.exe",
        # Десктопное приложение лежит в WindowsApps и сессией проекта не является.
        "skip": "windowsapps",
        "registry": HOME / ".claude.json",
    },
}

DEFAULT = "claude"
NAMES = list(ENGINES)


def get(name: str | None) -> dict:
    """Описание движка. Неизвестное имя сводится к умолчанию, а не падает:
    имя приходит из настроек и из адресной строки, и опечатка в нём не должна
    ронять сборку снимка состояния."""
    return ENGINES.get(name or "", ENGINES[DEFAULT])


def resolve(name: str | None) -> str:
    return get(name)["name"]


def home(name: str | None) -> Path:
    return get(name)["home"]


def projects_dir(name: str | None) -> Path:
    return get(name)["home"] / "projects"


def sessions_dir(name: str | None) -> Path:
    return get(name)["home"] / "sessions"


def slug_for(path: str) -> str:
    """
    Имя каталога транскриптов, как его образуют оба движка.

    Заменяется КАЖДЫЙ символ вне [a-zA-Z0-9], а не только разделители пути:
    "F:\\Работа 3\\site" превращается в "F---------3-site". Пока правило было
    неполным, проекты с пробелами и кириллицей молча показывались как
    неактивные — активность искалась в несуществующем каталоге.
    """
    return re.sub(r"[^a-zA-Z0-9]", "-", str(Path(path).resolve()))


def detect(cmdline: str) -> str | None:
    """
    Чей это процесс. Строка команды передаётся целиком и в нижнем регистре.

    Возвращает None для всего постороннего — в том числе для десктопного
    приложения Claude, которое называется так же, но сессией не является.
    """
    for eng in ENGINES.values():
        if eng["mark"] not in cmdline:
            continue
        if eng["skip"] and eng["skip"] in cmdline:
            return None
        return eng["name"]
    return None


def roots() -> list[tuple[str, Path]]:
    """Пары «движок — корень состояния» для обходов по всем движкам сразу."""
    return [(name, eng["home"]) for name, eng in ENGINES.items()]


def active_profile(name: str | None) -> dict:
    """
    Профиль провайдера, на котором движок сейчас работает.

    Нужен затем, что модель движку задаётся не флагом. У openclaude выбранный
    профиль перекрывает и `--model`, и `OPENAI_MODEL` из окружения, и даже
    `--settings`: всё окружение провайдера он собирает из профиля заново. Так
    что закрепить модель можно, только повторив профиль целиком и подменив в
    нём одно поле — а для этого профиль надо прочитать.

    Пустой словарь означает «профиля нет»: движок не настроен, настройки битые
    или это claude, у которого своя авторизация. Все три случая для вызывающего
    одинаковы — закреплять нечего, работать по-старому.
    """
    reg = get(name).get("registry")
    if not reg or not Path(reg).is_file():
        return {}
    try:
        import json
        # utf-8-sig, а не utf-8: BOM в начале файла ломает JSON.parse у Node,
        # но встречается — стоит один раз записать файл из PowerShell.
        data = json.loads(Path(reg).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    profiles = data.get("providerProfiles") or []
    active = data.get("activeProviderProfileId")
    for p in profiles:
        if isinstance(p, dict) and p.get("id") == active:
            return p
    return {}
