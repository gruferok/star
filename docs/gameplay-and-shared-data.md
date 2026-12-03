# docs/gameplay-and-shared-data.md — геймплейные режимы и shared-модули

## Устройство data/gamedata/gameplaysettings.lua

Файл заполняет таблицу `GameplayDef` — настройки геймплейных режимов, индексируемые
по энумам `ai.Gameplay.*` (`SPACE_BATTLE`, `CAPTURE_THE_BASE`, `CONTROL`,
`KING_OF_THE_HILL`, `SENTINEL`, `BOMB_THE_BASE`, `TDM` и т.д.).

Пример блока режима (`data/gamedata/gameplaysettings.lua:206`):

```lua
GameplayDef = {}

GameplayDef[ ai.Gameplay.SPACE_BATTLE ] = {
    special_loot_tables_coop = { "RareRanks_7_8", ... },
    special_loot_tables      = { "RareRanks_7_8", ... },
    rank_scale_spells        = BuffByRank,
    noob_scale_spells        = NoobScaleSpells,
    consider_battle_rank_to_choose_talents = true,
    ...
    game_duration            = 720,
    spawn_time_penalty_per_death = 3,
    exp_reward_kill          = 65,
    exp_reward_drone_kill    = 13,
    exp_reward_win           = 650,
    ...
}
```

После загрузки `GameplayDef` содержит ровно 30 режимов (проверяется в L2/L4-тестах).

Оверрайды мода применяются из `data/gamedata/mod_server_cfg.lua`:
- `game_duration` = `pvpDuration` (по умолчанию `720` сек);
- `spawn_time_penalty_per_death` = `pvpRespawnSec` (по умолчанию `3` сек);
- `add_bots_delay_arcade = 1`, опциональные `global_damage_coef` и смещение сложности ботов `botAiRankOffs`;
- PvE и рейды (`PvE_Missions`): `disabled = false`, `min_players = 1`, `allowed_ranks = { 1, 17 }`,
  `pveLives`, `pveDifficulty`, `pveWaveScale`, `pveRandomBoss`, `bossUnlock247`, `bossHpCoef`,
  `bossDmgCoef`, `bossWaveScale`, `bossLives`, `bossDiff`, а также круглосуточное `RaidSchedule`.

Связанные энумы и таблицы:
- `ai.Gameplay.*` — режимы боя;
- `ai.WeaponClass.*` — классы оружия (`LASER` и т.д.);
- `ai.SpaceShipModuleSlot.*` — слоты модулей корабля;
- `ai.MunitionBayType.*` — типы ammo-блоков;
- `ai.AIShipWeaponType.*` — типы оружия кораблей ИИ;
- `RankBuff` — баффы ранга;
- `ai_settings.lua` — настройки ИИ (дисперсия, агрессия, задержки модулей, пресеты `AiPreset.*`).

## Карта модулей `data/gamedata/shared/` (`53` корневых + `27` в `pve_missions/`)

Общая игровая логика:

| Модули | Назначение |
|--------|------------|
| `account_auras.lua`, `account_rank.lua` | Аккаунтовые ауры (`AccountAura`) и ранги аккаунта |
| `ai_settings.lua`, `bot_preset_exclusion_list.lua` | Профили ИИ ботов (`AiPreset.*`, включая `Mod_*`) и исключения |
| `adventures.lua`, `adventure_stages.lua` | Приключения и этапы |
| `autogen.lua`, `green_nodes_price.lua` | Процедурные модули и узлы зелёных кораблей |
| `battle_pass.lua`, `login_rewards.lua`, `rank_rewards.lua` | Баттл-пасс и награды |
| `clan_emblems.lua`, `clan_quests.lua`, `clan_ship.lua`, `clan_upgrades.lua` | Кланы, клановые квесты и дредноуты |
| `def_ids.lua`, `entity_tags.lua`, `item_subtypes.lua`, `destr_presets.lua` | `DefId`, теги, подтипы, пресеты разрушений |
| `faction_rep.lua`, `reputation.lua`, `karma.lua` | Фракции, репутация и карма |
| `league_equipment_lists.lua`, `lobby_settings.lua` | Запреты лиги и настройки кастомного лобби (`AvailableLobbySettings`) |
| `loot_tables.lua`, `starter_pack.lua` | Таблицы лута и стартовый пакет |
| `module_presets.lua`, `module_upgrade_chain.lua`, `ship_craft_ext.lua` | Пресеты и крафт/апгрейд модулей и кораблей |
| `quests_base.lua`, `quests.lua`, `quests_resource.lua`, `quests_ship.lua` | Квесты и контракты |
| `referrals.lua`, `sc_achievements.lua`, `talents.lua`, `teaching.lua`, `titles.lua` | Рефералы, достижения, таланты, обучение, титулы |
| `secret_document_schedule.lua`, `situations.lua`, `situation_scripts.lua` | Расписание документов и ситуации открытого космоса |
| `tournaments.lua`, `tutorials.lua`, `unlim_pve.lua` | Турниры, обучение и бесконечное PvE |
| `universe.lua`, `war.lua`, `zones.lua` | Сектора Вселенной, война фракций (БЗС) и зоны |
| `vessel_custom_elements.lua`, `vessel_grades_progression.lua`, `vessel_materials.lua`, `vessel_mpresets.lua`, `vessel_stickers.lua`, `vessel_tree.lua` | Кастомизация кораблей (декор, покраски, наклейки), прогрессия и дерево развития |
| `pve_missions/*.lua` (`27` файлов, точка входа `base.lua`) | Определения `PvE_Missions.*` (миссии, волны, рейды, боссы, баффы агро) |

## Карты и миссии (`data/levels/`)

Карты и список уровней (`data/levels/active_maps.list`) расположены в `data/levels/` (и `sys_data/levels/`).
Ссылки на уровни содержатся в `levelsDesc` конфигураций очередей матчмейкера (`cloud/data/default_platform_config.lua`).

## Механизм синхронизации `data/gamedata/shared/*.lua` ↔ `cloud/data/*.xml`

Общие игровые данные дублируются в двух форматах (`18` пар с общим базовым именем):
- `data/gamedata/shared/*.lua` — для клиента и игровых серверов (Lua);
- `cloud/data/*.xml` — для облачной платформы (XML).

Парные файлы (основные):

| Lua (`data/gamedata/shared/`) | XML (`cloud/data/`) |
|-------------------------------|---------------------|
| `account_auras.lua` | `account_auras.xml` |
| `autogen.lua` | `autogen.xml` |
| `battle_pass.lua` | `battle_pass.xml` |
| `clan_emblems.lua`, `clan_quests.lua`, `clan_ship.lua` | `clan_emblems.xml`, `clan_quests.xml`, `clan_ship.xml` |
| `faction_rep.lua`, `karma.lua`, `loot_tables.lua` | `faction_rep.xml`, `karma.xml`, `loot_tables.xml` |
| `league_equipment_lists.lua`, `quests.lua`, `starter_pack.lua` | `league_equipment_lists.xml`, `quests.xml`, `starter_pack.xml` |
| `titles.lua`, `tournaments.lua`, `universe.lua` | `titles.xml`, `tournaments.xml`, `universe.xml` |
| `vessel_custom_elements.lua`, `war.lua`, `zones.lua` | `vessel_custom_elements.xml`, `war.xml`, `zones.xml` |

При изменении Lua-файла соответствующий XML в `cloud/data/` должен быть
актуализирован вручную (автоматической синхронизации нет).

