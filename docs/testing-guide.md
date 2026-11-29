# docs/testing-guide.md — руководство по юнит-тестированию и отладке

## Архитектура тестового стенда

Тесты запускаются под собранным LuaJIT 2.x (`tools/luajit/luajit`) без пересборки.
Движковый мок (`tests/harness/engine_mock.lua`) воспроизводит поверхность C++-
движка, которой требуют игровые скрипты, не модифицируя файлы репозитория.

```
tools/luajit/luajit  ←  tests/run_all.lua  ←  tests/test_0*.lua  (L1-L4)
                          ↑
                  tests/harness/engine_mock.lua  (мок движка)
```

## Мок движка (tests/harness/engine_mock.lua)

Основные компоненты мока:

| Компонент | Назначение |
|-----------|------------|
| `stub_mt` | Единая метатаблица для всех стабов (`__lt`, `__le`, `__eq`, `__index` и т.д.). LuaJIT вызывает `__lt`/`__le` только когда оба операнда имеют **один и тот же объект** метатаблицы — поэтому все стабы используют `stub_mt`. |
| `sub_stub(parent, key)` | Стабильные per-key стабы: `ai.Gameplay.SPACE_BATTLE ~= ai.Gameplay.CAPTURE_THE_BASE`, но повторное обращение к ключу возвращает тот же стаб. |
| `leaf` | Общий стаб-лист, любой отсутствующий ключ ведёт к самому себе — цепочки индексирования ограничены (нет бесконечной рекурсии). |
| `sys.execscript(path)` | Загрузка с защитой от рекурсивных циклов (файл помечается загруженным до выполнения чанка). |
| `ai.FixupEntityDefs(tabName, extName)` | Разрешение наследования (`inherit`) + применение `DefExtension`/`SpellExtension`. |
| `env.__index` | Возвращает `nil` для отсутствующих глобалов (корректная семантика `x or y`, `if x then`). |
| `Def/Spell/GameplayDef/AccountAura` | Имеют `stub_mt` — доступ к отсутствующему дефу не падает. |

Особенности LuaJIT 2.1, учтённые в моке:
- Единая метатаблица для `__lt`/`__le` (иначе сравнение разных стабов падает с "attempt to compare two table values").
- Кеширование `execscript` по абсолютному пути (разрыв циклов загрузки).
- Стабильные ключи энумов `ai.*` (чтобы ключи `GameplayDef` не схлопывались).
- CP1251 — файлы читаются как сырые байты; ключевые слова Lua — ASCII.

## Тестовые уровни L1–L4

| Уровень | Файл | Проверяется |
|---------|------|-------------|
| L1 — Syntax & Encoding | `tests/test_01_syntax.lua` | Парсинг всех 924 `.lua`-файлов (`data/`, `sys_data/`, `cloud/`), кодировки UTF-8/CP1251 |
| L2 — Def Graph & Data Integrity | `tests/test_02_defs_and_inheritance.lua` | Полная загрузка `main.lua → designersdefs.lua` (0 ошибок; `Def > 25000`, `Spell > 7000`, `GameplayDef >= 30`, `AccountAura > 350`); `ai.FixupEntityDefs` (наследование кораблей); ссылочная целостность `default_modules`; процедурная генерация модулей; `def_ids.lua` |
| L3 — Server & Matchmaking Configs | `tests/test_03_server_and_mm.lua` | Загрузка `cloud/data/default_platform_config.lua`; `InstantiateQueueTemplate`; `ConfigureMatchmaker()`/`ConfigureHub()`/`ConfigureDediServer()`; ключевые `cvars` |
| L4 — Gameplay Settings & Mod Overrides | `tests/test_04_mods_and_gameplay.lua` | Структура `GameplayDef`; оверрайды `mod_server_cfg.lua` (длительность боя, боты, награды); наличие `.bak` для всех модифицированных файлов |

Ожидаемые результаты (эталон Этапа 2):
- `Def = 26 140`, `Spell = 7 660`, `GameplayDef = 30`, `AccountAura = 397`
- 0 ошибок загрузки (RUNERR)

## Запуск тестов

```bash
# Все тесты L1-L4 через LuaJIT
./tools/luajit/luajit tests/run_all.lua

# Все тесты через pytest
python3 -m pytest tests/test_suite.py

# Отдельный уровень
./tools/luajit/luajit tests/run_all.lua test_01_syntax
./tools/luajit/luajit tests/run_all.lua test_02_defs_and_inheritance
./tools/luajit/luajit tests/run_all.lua test_03_server_and_mm
./tools/luajit/luajit tests/run_all.lua test_04_mods_and_gameplay
```

## Шаблон написания нового юнит-теста

```lua
-- tests/test_NN_имя.lua (уровень Lx)
local mock = require("tests.harness.engine_mock")

-- (при необходимости) изолированное окружение:
-- mock.reset()
-- local ok, err = mock.load_file("cloud/data/default_platform_config.lua")
-- local env = mock.env()

case("Lx: описание проверки", function()
    check(условие, "сообщение об ошибке")
end)

print("  Lx info: дополнительная отладочная информация")
```

Правила:
1. Регистрируйте проверки через `case("имя", function() check(...) end)`.
2. Используйте `check(условие, "сообщение")` вместо стандартного `assert`.
3. Добавьте файл в список `test_files` в `tests/run_all.lua`.
4. Убедитесь, что `./tools/luajit/luajit tests/run_all.lua` проходит на 100%.

## Отладка

- Если цепочка загрузки падает — проверьте `mock.stats().loadlog` на записи,
  отличные от `"OK"` (MISSING / LOADERR / RUNERR).
- `scripts/*.lua` — виртуальные стабы (`MISSING` — ожидаемо, не ошибка).
- Для CLI-инспектирования используйте `tools/inspect_def.lua`:
  `stats | get <DefName> | search <pattern> | deps <lua_path>`.
