# AGENTS.md — главный навигатор для ИИ-агентов (Star Conflict)

Репозиторий содержит игровые данные, клиентские и серверные скрипты, конфигурацию
платформы, движковый мок для тестирования, CLI-утилиту навигации и базу знаний.
Все новые документы пишутся на русском языке в едином строгом техническом стиле
(как `docs/matchmaking.md`: таблицы, реальные имена файлов и переменных в бэктиках,
схемы цепочек, практические рецепты и чеклисты).

## Быстрая карта репозитория («Где что лежит»)

| Путь | Содержание |
|------|------------|
| `data/gamedata/def/` | Определения игровых сущностей: корабли, модули, оружие, взрывы, снаряды (`Def`, `Spell`) |
| `data/gamedata/shared/` | Общая игровая логика: репутация, квесты, баттл-пасс, приключения, таланты, PvE-миссии (`53` корневых `.lua` + `27` в `pve_missions/`) |
| `data/gamedata/gameplaysettings.lua` | Геймплейные режимы (`GameplayDef`, энумы `ai.Gameplay.*`) |
| `data/gamedata/mod_server_cfg.lua` | Оверрайды мода: длительность боя, респаун, команды ботов, пресеты ИИ, масштаб волн PvE и рейдов |
| `data/ui/` | Интерфейс: окна, скрипты, локализация (`data/ui/locale/` — 12 языков) |
| `data/levels/` | Карты и миссии (`active_maps.list` + уровни) |
| `sys_data/gamedata/def/` | Движковые базовые определения (`base_defs.lua`, `main.lua`, `logic.lua`) |
| `sys_data/gamedata/def/main.lua` | Точка загрузки: `Def = {}`, `Spell = {}`, `AccountAura = {}`, `ai.FixupEntityDefs(...)` |
| `sys_data/ui/scripts/` | Движковые скрипты интерфейса |
| `cloud/` и `cloud/data/` | Серверный кластер (`20` демонов `*.exe`), `default_platform_config.lua`, `*.xml` (`39`), `*.cfg` (`14`) |
| `cloud/data/default_platform_config.lua` | cvars, очереди матчмейкера, функции `Configure*()`, live-синхронизация мода (`ReloadModLiveConfig`) |
| `win64/` | Конфиги локального запуска: `local_server.xml`, `datasources.txt`, `launch_server_and_db.bat` |
| `tools/luajit/` | Собранный LuaJIT 2.x + модули `jit/` (тесты работают из коробки) |
| `tests/harness/engine_mock.lua` | Движковый мок: стабы, `sys.execscript`, `ai.FixupEntityDefs` |
| `tests/run_all.lua` | Лёгкий тестовый раннер на Lua (`56` проверок L1–L4) |
| `tests/test_suite.py` | Обёртка для `pytest` / прямого запуска `python3` |
| `tools/inspect_def.lua` | CLI-навигатор: `stats`, `get`, `search`, `deps` |
| `Mod_Configurator.ps1` / `patches/` | Консольный конфигуратор Windows и патч-пакет `GODMODE_MOD_v7.2` (`Apply_Godmode_Patch.ps1`, `.patch`) |
| `server.ts`, `src/` | Веб-конфигуратор и инспектор мода (Express + Vite/React на порту `3000`) |
| `docs/` | Структурированная база знаний (`9` документов `.md`) |

\* `state.db*`, `panel.stdout.log`, `consult.stdout.log`, `config.json`, `shells.json`
в корне (при наличии в внешней песочнице) — **не трогать**.

## Таблица «Какой файл открывать для задачи X»

| Задача | Файл |
|--------|------|
| Понять, как загружаются определения игры | `sys_data/gamedata/def/main.lua` |
| Добавить/изменить корабль | `data/gamedata/def/objects/ships.lua`, `docs/def-system-and-entities.md` |
| Добавить/изменить модуль или оружие | `data/gamedata/def/objects/modules_*.lua`, `data/gamedata/def/ex/*.lua` |
| Изменить геймплейный режим | `data/gamedata/gameplaysettings.lua` |
| Настроить матчмейкер | `cloud/data/default_platform_config.lua`, `docs/matchmaking.md` |
| Оверрайды мода (бой, боты, PvE/рейды) | `data/gamedata/mod_server_cfg.lua` |
| Посмотреть структуру UI-окна | `data/ui/scripts/windows/*.lua`, `docs/ui-and-localization.md` |
| Локализация строк и текстур | `data/ui/locale/*/uiresources.txt`, `docs/ui-and-localization.md` |
| Серверная конфигурация платформы | `cloud/data/*.cfg`, `docs/server-and-cloud.md` |
| Карта всех модификаций (`.bak` и `v7.0–v7.2`) | `docs/mods-and-patches.md` |
| Написать новый юнит-тест | `docs/testing-guide.md`, `tests/test_0*.lua` |
| Инспектировать Def/Spell из CLI | `tools/inspect_def.lua` |

## Золотые правила кодовой базы

1. **LuaJIT 2.1 / Lua 5.1.** Весь игровой скриптовый код — Lua 5.1. Тесты запускаются
   под собранным LuaJIT (`tools/luajit/luajit`). `require` в игровых скриптах не
   используется — загрузка только через `sys.execscript()`.
2. **Смешанная кодировка UTF-8 и CP1251.** В репозитории `655` `.lua`-файлов в UTF-8
   и `269` в CP1251 (проверяется L1-тестом `test_01_syntax.lua`). Среди UI-скриптов
   в CP1251 остаются `data/ui/scripts/windows/hangarwnd.lua` и
   `data/ui/scripts/public/uipublic.lua`; модифицированные `data/gamedata/shared/pve_missions/base.lua`
   и `data/ui/scripts/work/gameobjects/chat.lua` сохранены в UTF-8 без BOM. При чтении
   файлов в моке/инструментах определение кодировки автоматическое (UTF-8 строго,
   иначе CP1251); ключевые слова Lua — ASCII, поэтому сырой источник парсится
   корректно независимо от кодировки.
3. **Загрузка только через `sys.execscript`, никаких `require`.** Файл помечается
   загруженным до выполнения чанка (семантика `require`), что разрывает рекурсивные
   циклы (`main.lua → designersdefs.lua → gameplaysettings.lua → …`).
4. **Отсутствие распакованного `scripts/`.** Каталог `scripts/` (в т.ч.
   `scripts/system.lua`, `scripts/general/constants|events|quests|missions`,
   `hangar.lua`, `dummymenuadv.lua`, `open_space/pvp_vitalpoints.lua`) лежит внутри
   `.pak`-архивов и не представлен в репозитории. В моке они заменены виртуальными
   стабами (`MISSING` — не ошибка).
5. **Зеркалирование `data/gamedata/shared/*.lua` ↔ `cloud/data/*.xml`.**
   Общие игровые данные дублируются: Lua-раздел для клиента/сервера и XML-раздел
   для облачной платформы (например, `vessel_custom_elements.lua` ↔
   `vessel_custom_elements.xml`).

## Быстрые команды для агента

```bash
# Запуск всех юнит-тестов L1-L4 через LuaJIT
./tools/luajit/luajit tests/run_all.lua

# Тесты через pytest
python3 -m pytest tests/test_suite.py

# Отдельный уровень покрытия
./tools/luajit/luajit tests/run_all.lua test_01_syntax
./tools/luajit/luajit tests/run_all.lua test_02_defs_and_inheritance
./tools/luajit/luajit tests/run_all.lua test_03_server_and_mm
./tools/luajit/luajit tests/run_all.lua test_04_mods_and_gameplay

# CLI-навигатор
./tools/luajit/luajit tools/inspect_def.lua stats
./tools/luajit/luajit tools/inspect_def.lua get Ship_Base
./tools/luajit/luajit tools/inspect_def.lua search Plasmagun
./tools/luajit/luajit tools/inspect_def.lua deps sys_data/gamedata/def/main.lua
```

## Как написать новый юнит-тест

1. Создайте `tests/test_NN_имя.lua` по шаблону из `tests/test_01_syntax.lua`.
2. Регистрируйте проверки через `case("имя", function() check(условие, "сообщение") end)`.
3. Добавьте файл в список `test_files` в `tests/run_all.lua`.
4. Убедитесь, что `./tools/luajit/luajit tests/run_all.lua` проходит на 100%.

## Ссылки на все документы в docs/

- `docs/INDEX.md` — оглавление базы знаний и глоссарий
- `docs/architecture-overview.md` — архитектура и механизмы связи файлов
- `docs/def-system-and-entities.md` — система определений (Def, Spell, корабли, модули)
- `docs/gameplay-and-shared-data.md` — геймплейные режимы и shared-модули
- `docs/ui-and-localization.md` — система UI, интерфейс и локализация
- `docs/server-and-cloud.md` — серверный кластер и конфигурация платформы
- `docs/mods-and-patches.md` — карта модификаций (`.bak` и система GODMODE MOD v7.0–v7.2)
- `docs/testing-guide.md` — руководство по юнит-тестированию и отладке
- `docs/matchmaking.md` — руководство по настройке матчмейкера (сохранено)
