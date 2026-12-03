# docs/INDEX.md — оглавление базы знаний Star Conflict

Структурированная техническая документация по игровым данным, архитектуре,
юнит-тестированию и навигации для ИИ-агентов. Все документы на русском языке в
едином строгом техническом стиле (таблицы, реальные имена файлов и переменных в
бэктиках, схемы цепочек, практические рецепты и чеклисты).

## Карта документов

| Документ | Содержание |
|----------|------------|
| `docs/matchmaking.md` | Руководство по настройке матчмейкера (сохранённый документ) |
| `docs/architecture-overview.md` | Архитектура и механизмы связи файлов |
| `docs/def-system-and-entities.md` | Система определений: Def, Spell, корабли, модули, предметы |
| `docs/gameplay-and-shared-data.md` | Геймплейные режимы и shared-модули |
| `docs/ui-and-localization.md` | Система UI, скрипты интерфейса и локализация |
| `docs/server-and-cloud.md` | Серверный кластер и конфигурация платформы |
| `docs/mods-and-patches.md` | Карта модификаций (`.bak` и `GODMODE_MOD_v7.0–v7.2`) |
| `docs/testing-guide.md` | Руководство по юнит-тестированию и отладке |
| `AGENTS.md` | Навигатор для ИИ-агентов |
| `README.md` | Обзор проекта |

В репозитории представлена только техническая база знаний в `docs/` (`9` `.md`-файлов; внешние PDF-мануалы отсутствуют).

## Глоссарий ключевых сущностей движка

| Сущность | Описание |
|----------|----------|
| `Def` | Главная таблица игровых определений (сущности, корабли, модули, взрывы и т.д.). Заполняется в `data/gamedata/def/designersdefs.lua` (включая `data/gamedata/def/objects/ships.lua`), `data/gamedata/def/ex/*.lua` и `sys_data/gamedata/def/base_defs.lua`. |
| `Spell` | Таблица заклинаний/эффектов. Заполняется через `data/gamedata/spell/spell.lua` и `def/ex/*_spell*.lua`. |
| `GameplayDef` | Геймплейные режимы (`ai.Gameplay.SPACE_BATTLE`, `CAPTURE_THE_BASE` и т.д.). Заполняется в `data/gamedata/gameplaysettings.lua`. |
| `AccountAura` | Аккаунтовые ауры (бонусы аккаунта). Заполняется в `data/gamedata/shared/account_auras.lua`. |
| `DefExtension` | Оверрайды определений по иерархии имён (разделитель `_`). Применяется `ai.FixupEntityDefs("Def", "DefExtension")`. |
| `cvars` | Серверные консольные переменные в `cloud/data/default_platform_config.lua`. |
| `UI.Wnd` | Базовый класс окон интерфейса (`sys_data/ui/scripts/wnd.lua`); прототипное наследование окон. |

## Рецепты по типовым задачам

| Задача | Куда смотреть |
|--------|---------------|
| Как загружаются определения игры | `docs/architecture-overview.md` → граф инициализации |
| Как проинспектировать Def/Spell | `tools/inspect_def.lua stats | get | search` |
| Как добавить корабль/модуль/оружие | `docs/def-system-and-entities.md` → практические рецепты |
| Как настроить матчмейкер | `docs/matchmaking.md`, `docs/server-and-cloud.md` |
| Как изменить геймплейный режим | `docs/gameplay-and-shared-data.md` |
| Как работать с UI и локализацией | `docs/ui-and-localization.md` |
| Как запустить тесты | `docs/testing-guide.md`, `AGENTS.md` → быстрые команды |
| Какие файлы модифицированы (`.bak` и мод) | `docs/mods-and-patches.md` |

## Схема инициализации (кратко)

```
sys_data/gamedata/def/main.lua
  ├─ Def = {}, Spell = {}, AccountAura = {}
  ├─ sys.execscript('gamedata/def/designersdefs.lua')
  │     ├─ sys.execscript('scripts/system.lua')              (виртуальный стаб)
  │     ├─ sys.execscript('gamedata/gameplaysettings.lua') → GameplayDef (+ mod_server_cfg.lua)
  │     ├─ sys.execscript('gamedata/shared/def_ids.lua')
  │     ├─ sys.execscript('gamedata/shared/*.lua')           (репутация, квесты, PvE и т.д.)
  │     └─ ModulePresets = {}, sys.execscript('gamedata/def/objects/ships.lua') → Def.Ship_*
  ├─ sys.execscript('gamedata/def/logic.lua')
  ├─ sys.execscript('gamedata/def/base_defs.lua')            → Def.BaseEntity, Def.ModelEntity и т.д.
  ├─ sys.execscript('gamedata/spell/spell.lua')              → Spell
  ├─ ai.FixupEntityDefs("Def", "DefExtension")               → наследование + оверрайды
  ├─ ai.FixupEntityDefs("Spell", "SpellExtension")
  └─ CheckUniqueField("Titles", "id", "id")
```

Полный пошаговый граф — в `docs/architecture-overview.md`.
