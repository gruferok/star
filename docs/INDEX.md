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
| `docs/mods-and-patches.md` | Карта модификаций (.bak-файлы) |
| `docs/testing-guide.md` | Руководство по юнит-тестированию и отладке |
| `AGENTS.md` | Навигатор для ИИ-агентов |
| `README.md` | Обзор проекта |

Игровые мануалы: `docs/User manual_ENG.pdf`, `docs/User manual_RU.pdf`.

## Глоссарий ключевых сущностей движка

| Сущность | Описание |
|----------|----------|
| `Def` | Главная таблица игровых определений (сущности, корабли, модули, взрывы и т.д.). Заполняется в `data/gamedata/def/designersdefs.lua` и базовых файлах `sys_data/gamedata/def/`. |
| `Spell` | Таблица заклинаний/эффектов. Заполняется через `data/gamedata/spell/spell.lua` и `def/ex/*.lua`. |
| `GameplayDef` | Геймплейные режимы (`ai.Gameplay.SPACE_BATTLE`, `CAPTURE_THE_BASE` и т.д.). Заполняется в `data/gamedata/gameplaysettings.lua`. |
| `AccountAura` | Аккаунтовые ауры (бонусы аккаунта). Заполняется в `data/gamedata/shared/account_auras.lua`. |
| `DefExtension` | Оверрайды определений по иерархии имён (разделитель `_`). Применяется `ai.FixupEntityDefs("Def", "DefExtension")`. |
| `cvars` | Серверные консольные переменные в `cloud/data/default_platform_config.lua`. |
| `UI.Wnd` | Базовый класс окон интерфейса; прототипное наследование окон. |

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
| Какие файлы модифицированы (.bak) | `docs/mods-and-patches.md` |

## Схема инициализации (кратко)

```
sys_data/gamedata/def/main.lua
  ├─ Def = {}, Spell = {}, AccountAura = {}
  ├─ sys.execscript('gamedata/def/designersdefs.lua')
  │     ├─ sys.execscript('scripts/system.lua')        (виртуальный стаб)
  │     ├─ sys.execscript('gamedata/gameplaysettings.lua')  → GameplayDef
  │     ├─ sys.execscript('gamedata/shared/def_ids.lua')
  │     ├─ sys.execscript('gamedata/shared/*.lua')     (репутация, квесты, …)
  │     └─ ModulePresets = {}
  ├─ sys.execscript('gamedata/def/logic.lua')
  ├─ sys.execscript('gamedata/def/base_defs.lua')      → Def.Ship_Base и т.д.
  ├─ sys.execscript('gamedata/spell/spell.lua')         → Spell
  ├─ ai.FixupEntityDefs("Def", "DefExtension")         → наследование + оверрайды
  ├─ ai.FixupEntityDefs("Spell", "SpellExtension")
  └─ CheckUniqueField("Titles", "id", "id")
```

Полный пошаговый граф — в `docs/architecture-overview.md`.
