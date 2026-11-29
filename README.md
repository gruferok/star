# Star Conflict — база знаний, тестовый фреймворк и инструменты навигации

Репозиторий содержит игровые данные Star Conflict (клиент/сервер/геймдата),
движковый мок для тестирования, CLI-утилиту навигации и структурированную базу
знаний для ИИ-агентов.

## Структура проекта

```
star/
├── data/                 # Игровые данные клиента (гемдата, UI, уровни)
├── sys_data/             # Движковые данные и базовые определения
├── cloud/                # Серверный кластер и конфигурация платформы
├── win64/                # Клиентский бинарник и локальные конфиги сервера
├── tools/luajit/         # Собранный LuaJIT 2.x + модули jit/
├── tools/inspect_def.lua # CLI-навигатор (stats, get, search, deps)
├── tests/                # Юнит-тестовый фреймворк (L1-L4)
│   ├── harness/engine_mock.lua   # Движковый мок
│   ├── run_all.lua               # Тестовый раннер на Lua
│   ├── test_suite.py             # Обёртка для pytest
│   └── test_0*.lua               # Уровни покрытия L1-L4
├── docs/                 # База знаний (руководства + новые документы)
├── AGENTS.md             # Навигатор для ИИ-агентов
└── README.md             # Этот файл
```

## Быстрый старт

### 1. Запуск юнит-тестов

Через LuaJIT (рекомендуется):
```bash
./tools/luajit/luajit tests/run_all.lua
```

Через pytest:
```bash
python3 -m pytest tests/test_suite.py
```

Все 30 тестов уровней L1-L4 должны проходить на 100%.

### 2. Использование CLI-навигатора

```bash
./tools/luajit/luajit tools/inspect_def.lua stats
./tools/luajit/luajit tools/inspect_def.lua get Ship_Base
./tools/luajit/luajit tools/inspect_def.lua search Plasmagun
./tools/luajit/luajit tools/inspect_def.lua deps sys_data/gamedata/def/main.lua
```

### 3. Запуск локального сервера

```bash
win64/launch_server_and_db.bat
```

## База знаний

Полное описание архитектуры, системы определений, геймплея, UI, сервера,
модификаций и тестирования находится в `docs/INDEX.md` (оглавление базы знаний).

Навигатор для ИИ-агентов — `AGENTS.md`.

## Правила безопасности

Не трогайте в корне репозитория: `state.db*`, `panel.stdout.log`,
`consult.stdout.log`, `config.json`, `shells.json` (база может использоваться
внешней средой песочницы). Каталог `docs/` содержит только игровые мануалы
(`User manual_*.pdf`), `docs/matchmaking.md` и новые документы базы знаний.
