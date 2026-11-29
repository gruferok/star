# docs/gameplay-and-shared-data.md — геймплейные режимы и shared-модули

## Устройство data/gamedata/gameplaysettings.lua

Файл заполняет таблицу `GameplayDef` — настройки геймплейных режимов, ключевые
по энумам `ai.Gameplay.*` (`SPACE_BATTLE`, `CAPTURE_THE_BASE`, `CONTROL`,
`KING_OF_THE_HILL`, `SENTINEL`, `BOMB_THE_BASE`, `TDM` и т.д.).

Пример блока режима (`data/gamedata/gameplaysettings.lua:208`):

```lua
GameplayDef = {}

GameplayDef[ ai.Gameplay.SPACE_BATTLE ] = {
    special_loot_tables        = { "RareRanks_7_8", ... },
    special_loot_tables_coop   = { ... },
    rank_scale_spells          = BuffByRank,
    noob_scale_spells          = NoobScaleSpells,
    consider_battle_rank_to_choose_talents = true,
    ...
    exp_reward_win             = 1000,
    exp_reward_loss            = 200,
    exp_reward_drone_kill      = GameplayDef[ ai.Gameplay.SPACE_BATTLE ].exp_reward_drone_kill / 2 * 1.3,
    ...
}
```

После загрузки `GameplayDef` содержит не менее 30 режимов (проверяется в L2-тесте).

Оверрайды мода применяются из `data/gamedata/mod_server_cfg.lua`:
- `game_duration` = `pvpDuration` (по умолчанию 720 сек),
- `spawn_time_penalty_per_death` = `pvpRespawnSec` (по умолчанию 3 сек),
- `add_bots_delay_arcade` = 1,
- боты PvE: `pveLives`, `pveDifficulty`, `bossUnlock247`, `bossHpCoef` и т.д.

Связанные энумы и таблицы:
- `ai.Gameplay.*` — режимы боя;
- `ai.WeaponClass.*` — классы оружия (`LASER`, и т.д.);
- `ai.SpaceShipModuleSlot.*` — слоты модулей корабля;
- `ai.MunitionBayType.*` — типы ammo-блоков;
- `ai.AIShipWeaponType.*` — типы оружия кораблей ИИ;
- `RankBuff` — баффы ранга;
- `ai_settings.lua` — настройки ИИ (дисперсия, агрессия, задержки модулей).

## Карта 53 модулей data/gamedata/shared/

Общая игровая логика (загружается из `designersdefs.lua`):

| Модуль | Назначение |
|--------|------------|
| `reputation.lua` | Система репутации фракций |
| `item_subtypes.lua` | Подтипы предметов |
| `zones.lua` | Зоны игры |
| `titles.lua` | Звания/титулы |
| `unlim_pve.lua` | Неограниченный ПуВЕ |
| `autogen.lua` | Автогенерация |
| `battle_pass.lua` | Баттл-пасс |
| `league_equipment_lists.lua` | Лиговое оборудование |
| `bot_preset_exclusion_list.lua` | Исключения preset'ов ботов |
| `def_ids.lua` | Числовые ID определений |
| `quests_base.lua`, `quests.lua`, `quests_resource.lua`, `quests_ship.lua` | Квесты и контракты |
| `entity_tags.lua` | Теги сущностей |
| `situations.lua`, `situation_scripts.lua` | Ситуации и скрипты ситуаций |
| `adventures.lua`, `adventure_stages.lua` | Приключения |
| `adventure_objects.lua` | Объекты приключений |
| `clan_quests.lua` | Кланы/квест-кланы |
| `sc_achievements.lua` | Достижения |
| `talents.lua` | Таланты |
| `starter_pack.lua` | Стартовый пакет |
| `vessel_grades_progression.lua` | Прогрессия тиров кораблей |
| `account_auras.lua` | Аккаунтовые ауры (`AccountAura`) |
| `universe.lua` | Вселенная |
| `war.lua` | Война фракций |
| `lobby_settings.lua` | Настройки лобби |
| `vessel_custom_elements.lua` | Кастомные элементы кораблей |
| `teaching.lua` | Обучение |
| `rank_rewards.lua` | Награды за ранг |
| `login_rewards.lua` | Награды за вход |
| `vessel_tree.lua` | Дерево кораблей |
| `lobby_settings.lua` | Настройки лобби |

## Карты и миссии (data/levels/)

Карты и миссии расположены в `data/levels/` (и `sys_data/levels/`). Ссылки на
уровни содержатся в `levelsDesc` конфигураций очередей матчмейкера
(`cloud/data/default_platform_config.lua`).

## Механизм синхронизации data/gamedata/shared/*.lua ↔ cloud/data/*.xml

Общие игровые данные дублируются в двух форматах:
- `data/gamedata/shared/*.lua` — для клиента и игровых серверов (Lua);
- `cloud/data/*.xml` — для облачной платформы (XML).

Примеры пар:
| Lua | XML |
|-----|-----|
| `vessel_custom_elements.lua` | `vessel_custom_elements.xml` |
| `def_ids.lua` | — |
| `titles.lua` | `titles.xml` |
| `battle_pass.lua` | `battle_pass.xml` |

При изменении Lua-файла соответствующий XML в `cloud/data/` должен быть
актуализирован вручную (автоматической синхронизации нет).
