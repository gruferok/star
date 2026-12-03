# docs/architecture-overview.md — архитектура и механизмы связи файлов

Описание контуров игровых данных, виртуальной файловой системы, работы
`sys.execscript` и пошагового графа инициализации от
`sys_data/gamedata/def/main.lua` до `data/gamedata/def/designersdefs.lua`.

## Контуры игровых данных

| Контур | Путь | Назначение |
|--------|------|------------|
| `sys_data/` | `sys_data/gamedata/def/` | Движковые базовые определения (`base_defs.lua`, `main.lua`, `logic.lua`) и скрипты интерфейса |
| `data/` | `data/gamedata/`, `data/ui/`, `data/levels/` | Игровые данные клиента: определения сущностей, интерфейс, карты |
| `cloud/` | `cloud/`, `cloud/data/` | Серверный кластер (`20` демонов `*.exe`), `default_platform_config.lua`, `39` `*.xml`, `14` `*.cfg` |
| `win64/` | `win64/` | Конфиги локального запуска: `local_server.xml`, `datasources.txt`, `launch_server_and_db.bat` |

## Виртуальная файловая система и `sys.execscript`

Каталог `scripts/` (в т.ч. `scripts/system.lua`,
`scripts/general/constants|events|quests|missions`, `hangar.lua`,
`dummymenuadv.lua`, `open_space/pvp_vitalpoints.lua`) лежит внутри
`.pak`-архивов и **не представлен в репозитории**. В тестовом моке
(`tests/harness/engine_mock.lua`) они заменены виртуальными стабами — обращение
к ним возвращает `MISSING`, это не ошибка.

`datasources.txt` (в `cloud/`, `win64/`) задаёт корни поиска файлов:

```
# cloud/datasources.txt          # win64/datasources.txt
.\data                           ..\data
..\data                          ..\sys_data
..\sys_data
..\local_data
```

Механизм загрузки — `sys.execscript(path)`:

1. Путь резолвится по корням: `ROOT`, `data/`, `sys_data/`, `cloud/data/`.
2. Файл читается как сырые байты с удалением UTF-8 BOM. Ключевые слова Lua —
   ASCII, поэтому источник парсится корректно независимо от кодировки
   (UTF-8 или CP1251).
3. Файл помечается загруженным **до** выполнения чанка (по абсолютному пути) —
   семантика `require`, разрывающая рекурсивные циклы.
4. Чанк выполняется в окружении `env` (`setfenv(chunk, env)`).

Отсутствующие глобальные таблицы движка
(`InfluenceTypeColor`, `GameStore`, `MasterServer`, `cvars` и т.д.) заменены
стабами с единой метатаблицей `stub_mt`, поэтому доступ к отсутствующему полю
не падает.

## Пошаговый граф инициализации

```
sys_data/gamedata/def/main.lua
  ├─ Def = {}, AccountAura = {}, Spell = {}
  ├─ sys.execscript('gamedata/def/designersdefs.lua')
  │     ├─ scripts/system.lua                        → виртуальный стаб (MISSING)
  │     ├─ gamedata/preparedvessels.lua
  │     ├─ gamedata/gameplaysettings.lua             → GameplayDef (ai.Gameplay.*)
  │     │     └─ gamedata/def/ex/rank_buffs.lua
  │     │     └─ gamedata/mod_server_cfg.lua         → оверрайды мода (бой, боты, PvE/рейды)
  │     ├─ gamedata/trade.lua
  │     ├─ gamedata/misc_settings.lua
  │     ├─ gamedata/music_states.lua
  │     ├─ gamedata/shared/reputation.lua
  │     ├─ gamedata/shared/item_subtypes.lua
  │     ├─ gamedata/shared/zones.lua
  │     │     └─ gamedata/def/ex/zones.lua
  │     ├─ gamedata/shared/secret_document_schedule.lua
  │     ├─ gamedata/shared/titles.lua
  │     ├─ gamedata/shared/unlim_pve.lua
  │     ├─ gamedata/shared/autogen.lua
  │     │     └─ gamedata/def/ex/autogen_*.lua         (процедурная генерация)
  │     ├─ gamedata/shared/battle_pass.lua
  │     ├─ gamedata/shared/league_equipment_lists.lua
  │     ├─ gamedata/shared/bot_preset_exclusion_list.lua
  │     ├─ gamedata/shared/def_ids.lua                 → DefId
  │     ├─ gamedata/shared/quests_base.lua
  │     ├─ gamedata/shared/quests.lua
  │     ├─ gamedata/shared/quests_resource.lua
  │     ├─ gamedata/shared/quests_ship.lua
  │     ├─ (quests_alert, quests_checklist, quests_event, quests_ow — закомментированы)
  │     ├─ gamedata/shared/entity_tags.lua
  │     ├─ gamedata/shared/situations.lua
  │     ├─ gamedata/shared/situation_scripts.lua
  │     ├─ gamedata/shared/adventures.lua
  │     ├─ gamedata/shared/adventure_stages.lua
  │     ├─ gamedata/def/objects/adventure_objects.lua
  │     ├─ gamedata/shared/clan_quests.lua
  │     ├─ gamedata/shared/sc_achievements.lua
  │     ├─ gamedata/shared/talents.lua
  │     ├─ gamedata/shared/starter_pack.lua
  │     ├─ gamedata/shared/vessel_grades_progression.lua
  │     ├─ gamedata/shared/account_auras.lua           → AccountAura
  │     ├─ gamedata/shared/universe.lua
  │     ├─ gamedata/shared/war.lua
  │     ├─ gamedata/shared/lobby_settings.lua
  │     ├─ gamedata/shared/vessel_custom_elements.lua
  │     ├─ gamedata/shared/teaching.lua
  │     ├─ gamedata/shared/rank_rewards.lua
  │     ├─ gamedata/shared/login_rewards.lua
  │     ├─ VesselTree = {}  → gamedata/shared/vessel_tree.lua
  │     └─ ModulePresets = {}
  ├─ sys.execscript('gamedata/def/logic.lua')
  ├─ sys.execscript('gamedata/def/joints.lua')
  ├─ sys.execscript('gamedata/def/filters.lua')
  ├─ sys.execscript('gamedata/def/base_defs.lua')      → Def.BaseEntity, Def.ModelEntity, Def.EffectEntity и т.д.
  ├─ sys.execscript('gamedata/def/sounds.lua')
  ├─ sys.execscript('gamedata/spell/spell.lua')         → Spell
  ├─ sys.execscript('gamedata/developer.lua')
  ├─ ai.FixupEntityDefs("Def", "DefExtension")         → наследование (inherit) + DefExtension
  ├─ ai.FixupEntityDefs("Spell", "SpellExtension")
  └─ CheckUniqueField("Titles", "id", "id")
```

## Реконструкция контракта отсутствующего каталога scripts/*.lua

Каталог `scripts/` не распакован в репозитории (содержимое в `.pak`). На основе
точек вызова `sys.execscript('scripts/...')` восстановлен ожидаемый контракт:

| Скрипт | Точка вызова | Ожидаемые глобалы/функции |
|--------|--------------|---------------------------|
| `scripts/system.lua` | `designersdefs.lua:1` | базовые системные функции (`sys.*`, `ai.*`) |
| `scripts/general/constants.lua` | не вызывается в `designersdefs.lua` (подключается клиентом/сервером из `.pak`) | игровые константы |
| `scripts/general/events.lua` | не вызывается в `designersdefs.lua` (подключается из `.pak`) | события игры |
| `scripts/general/quests.lua` | не вызывается в `designersdefs.lua` (подключается из `.pak`) | логика квестов |
| `scripts/hangar.lua` | — | интерфейс ангара |
| `scripts/dummymenuadv.lua` | — | заставка/меню |
| `scripts/open_space/pvp_vitalpoints.lua` | — | очки vital в открытом космосе (PvP) |

Все эти скрипты доступны в моке как виртуальные стабы (`MISSING`). При
переносе реального содержимого `scripts/` из `.pak` достаточно положить файлы
в `data/scripts/` (или `sys_data/scripts/`) — `sys.execscript` подхватит их
автоматически.
