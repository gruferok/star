# Star Conflict — база знаний, тестовый фреймворк и инструменты навигации

Репозиторий содержит игровые данные Star Conflict (клиент/сервер/геймдата),
движковый мок для тестирования, CLI-утилиту навигации и структурированную базу
знаний для ИИ-агентов.

## Структура проекта

```
star/
├── data/                 # Игровые данные клиента (геймдата, UI, уровни)
├── sys_data/             # Движковые данные и базовые определения
├── cloud/                # Серверный кластер (20 exe) и конфигурация платформы
├── win64/                # Локальные конфиги запуска (local_server.xml, datasources.txt, .bat)
├── patches/              # Патч-пакет GODMODE_MOD_v7.2 (.patch + Apply_Godmode_Patch.ps1)
├── tools/luajit/         # Собранный LuaJIT 2.x + модули jit/
├── tools/inspect_def.lua # CLI-навигатор (stats, get, search, deps)
├── tests/                # Юнит-тестовый фреймворк (L1-L4, 56 проверок)
│   ├── harness/engine_mock.lua   # Движковый мок
│   ├── run_all.lua               # Тестовый раннер на Lua
│   ├── test_suite.py             # Обёртка для pytest / прямого запуска python3
│   └── test_0*.lua               # Уровни покрытия L1-L4
├── server.ts, src/       # Веб-конфигуратор и инспектор мода (порт 3000)
├── Mod_Configurator.ps1  # Консольный PowerShell-конфигуратор (Windows)
├── docs/                 # База знаний (9 технических документов .md)
├── AGENTS.md             # Навигатор для ИИ-агентов
└── README.md             # Этот файл
```

## Быстрый старт

### 1. Запуск юнит-тестов

Через LuaJIT (рекомендуется):
```bash
./tools/luajit/luajit tests/run_all.lua
```

Через pytest (или напрямую `python3 tests/test_suite.py`):
```bash
python3 -m pytest tests/test_suite.py
```

Все 56 проверок уровней L1–L4 (по 4, 10, 7 и 35 в `test_01`–`test_04`) должны проходить на 100%.

### 2. Использование CLI-навигатора

```bash
./tools/luajit/luajit tools/inspect_def.lua stats
./tools/luajit/luajit tools/inspect_def.lua get Ship_Base
./tools/luajit/luajit tools/inspect_def.lua search Plasmagun
./tools/luajit/luajit tools/inspect_def.lua deps sys_data/gamedata/def/main.lua
```

### 3. Запуск локального сервера и веб-конфигуратора

- Локальный сервер Star Conflict (Windows): `win64/launch_server_and_db.bat` (поднимает `cloud/mongodb/launch.bat` и `cloud/Hub.exe`).
- Веб-конфигуратор мода (Linux/Windows, порт `3000`): `npm run dev` (точка входа `server.ts`).
- Применение готового патч-пакета GODMODE MOD v7.2 (Windows): `patches/Apply_Godmode_Patch.ps1` (подробнее — в `docs/mods-and-patches.md`).

## База знаний

Полное описание архитектуры, системы определений, геймплея, UI, сервера,
модификаций и тестирования находится в `docs/INDEX.md` (оглавление базы знаний).

Навигатор для ИИ-агентов — `AGENTS.md`.

## Правила безопасности

При запуске во внешней среде песочницы не трогайте в корне репозитория
служебные файлы: `state.db*`, `panel.stdout.log`, `consult.stdout.log`,
`config.json`, `shells.json`. Каталог `docs/` содержит `docs/matchmaking.md` и
`8` технических справочников базы знаний (всего `9` `.md`-файлов).
