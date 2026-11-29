# GODMODE MOD — серия правок и патчей (Star Conflict)

## Обзор

В репозитории реализована серия модовых правок под общим маркером **GODMODE_MOD_*:
- `GODMODE_MOD_AI_V1` — баланс и пресеты ИИ (`ai_settings.lua`)
- `GODMODE_MOD_LOBBY_V2` — настройки кастомного лобби (`gameplaycustomwnd.lua`)
- `GODMODE_MOD_CHAT_V2` — чат-команды мода (`chat.lua`)
- `GODMODE_MOD_NAMES_V1` — дружественные имена ИИ (`uigamefuncs.lua`)
- `GODMODE MOD PANEL v6.0` — полная система меню мода (`modpanelwnd.lua`)

Ниже приведён перечень модифицированных файлов с описанием изменений.

| # | Файл | Кодировка | Статус | Описание изменений |
|---|------|-----------|--------|--------------------|
| 1 | `data/gamedata/shared/ai_settings.lua` | UTF-8 | Изменён | `GODMODE_MOD_AI_V1`: `AiPreset.Mod_*`, `dispersion`, `use_in_lobby` |
| 2 | `data/gamedata/shared/pve_missions/` | UTF-8 | Изменён | PvE-миссии и рейды (boss, is_raid, wave scaling) |
| 3 | `data/gamedata/mod_server_cfg.lua` | UTF-8 | Изменён | `MOD_CFG`: оверрайды GameplayDef, `PvE_Missions` (`disabled=false`, `min_players=1`, `allowed_ranks={1,17}`), параметры боссов |
| 4 | `data/gamedata/shared/lobby_settings.lua` | UTF-8 | Изменён | `AvailableLobbySettings`: сняты блокировки `forbiddenOnLive` для PvE-рейдов |
| 5 | `cloud/data/default_platform_config.lua` | UTF-8 | Изменён | `ReloadModLiveConfig()`, cvars `sv_botsInTeam1/2`, `bot_preset_name`, `applyModLiveCfg` |
| 6 | `data/ui/scripts/windows/modpanelwnd.lua` | UTF-8 | Изменён | **GODMODE MOD PANEL v6.0** — главное окно меню мода |
| 7 | `data/ui/scripts/windows/hangarwnd.lua` | UTF-8 | Изменён | Кнопка `UI.ModHangarOpenBtn` (`[F9] GODMODE MOD`) в ангаре |
| 8 | `data/ui/scripts/windows/gameplaycustomwnd.lua` | UTF-8 | Изменён | `GODMODE_MOD_LOBBY_V2`: настройки кастомного лобби |
| 9 | `data/ui/scripts/work/gameobjects/chat.lua` | CP1251 | Изменён | `GODMODE_MOD_CHAT_V2`: `_G.ModCfg`, команды `/god`, `/ship`, `/allybots`, `/enemybots`, `/teambots`, `/allyai`, `/enemyai`, `/teamai`, `/boss`, `/startboss` и др. |
| 10 | `data/ui/scripts/work/uigamefuncs.lua` | UTF-8 | Изменён | `GODMODE_MOD_NAMES_V1`: `_modAiNames`, `UI:AiPreset2Str` |
| 11 | `data/ui/uiresources.txt` | UTF-8 | Изменён | Регистрация `modpanelwnd.lua` (`resourceType "SCRIPT"`, `loadingGroups "APP_START"`) |

---

### 1. `ai_settings.lua` (`GODMODE_MOD_AI_V1`)

Баланс ИИ: добавлены пресеты `Mod_Targets`, `Mod_Smart_T3`, `Mod_Smart_T5`, `Mod_Nightmare_TX`, `BotsPortal_T5`, `BotsBZS_T5` и флаг `use_in_lobby` для использования в лобби.

---

### 2. `pve_missions/` — PvE-миссии и рейды

Каталог PvE-миссий: `pve_raid`, `pve_raid_waterharvest` (T3/T4/T5), `s8256_pve_raid_planetoid`, `unlim_pve`, `pve_frozen_station`, `pve_desttown`, `pve_stealth`, `pve_transit_emp_rock_frontier` и др. Рейдовые миссии помечены `is_boss`/`is_raid`.

---

### 3. `mod_server_cfg.lua` — серверная конфигурация мода

`_G.MOD_CFG` с полями: `pvpBots`, `coopBots`, `practiceBots`, `pveBots`, `brawlBots`, `pvpModePreset`, `pvpDuration`, `pvpDamageCoef`, `pvpRespawnSec`, `botAiRankOffs`, `pveWaveScale`, `pveLives`, `pveDifficulty`, `bossUnlock247`, `bossHpCoef`, `bossDmgCoef`, `bossWaveScale`, `bossLives`, `bossDiff`.

Применяет оверрайды к `GameplayDef` (PvP-режимы: `game_duration`, `spawn_time_penalty_per_death`, `add_bots_delay_arcade`, `global_damage_coef`, `ai_difficulty_*_item_lvl`) и к `PvE_Missions` (все миссии: `disabled=false`, `min_players=1`, `allowed_ranks={1,17}`; босс-миссии: `turret_health_coef`, `turret_damage_coef`, `resurrection_attempts`, `bot_difficulty`).

---

### 4. `lobby_settings.lua` — доступные настройки лобби

`AvailableLobbySettings` — список уровней с игровыми режимами. Сняты блокировки `forbiddenOnLive` для PvE-рейдов:
- `pve.pve_raid_waterharvest_t3` / `_t4` / `_t5`
- `pve.pve_raid`
- `pve.pve_planetoidraid`
- `pve.pve_temple_of_last_hope`

---

### 5. `default_platform_config.lua` — платформная конфигурация

- `applyModLiveCfg(cfg)` — применяет `sv_botsInTeam1`, `sv_botsInTeam2`, `bot_preset_name` из `MOD_LIVE_CFG`
- `ConfigureDediServerFlags(queueFlags)` — читает `mod_live_bots.lua`, устанавливает `sv_numBots`, `sv_botsInTeam1/2`, `bot_preset_name`
- `ReloadModLiveConfig()` — перечитывает `mod_live_bots.lua` и применяет live-настройки (во время боя)
- `cvars.mm_botsCount = 11`, `raidQueue` (pve_raid, gameMode=7)

---

### 6. `modpanelwnd.lua` — GODMODE MOD PANEL v6.0 (UI)

Главное окно меню мода `UI.ModPanelWnd` (800×600, вызов по клавише **F9**).

**Секции:**
- **INSTANT BATTLE** — мгновенный бой с методом запуска (MM_QUEUE / CUSTOM_LOBBY / PRACTICE)
- **PER-TEAM BOTS & AI PRESETS** — раздельное число ботов и AI-пресеты по группам (pvp/coop/practice/brawl/pve/boss)
- **BOSS BATTLES (24/7 UNLOCKED) & ANY PvE MAP** — любой босс/миссия PvE из полного каталога
- **LIVE BATTLE SETTINGS** — применение настроек во время боя (`ReloadModLiveConfig`, `sv_botsInTeam1/2`, `bot_preset_name`)
- **GOD MODE & SHIP STATS** — бессмертие (`SetUndamageable`, `sv_selfDamageCoef=0`), множители hull/shield/dmg/speed/energy
- **PvE MISSIONS & UNLIMITED BUFFS** — PvE-миссии и баффы атаки/защиты

**Кнопки меню (`UI.ModBtn_*`):**
`StartPvP`, `StartCoop`, `StartPractice`, `StartInstant`, `StartMethod`, `StartBoss`, `StartPvE`, `ApplyLive`, `AllyBotsDec/Val/Inc`, `EnemyBotsDec/Val/Inc`, `TeamBotsDec/Val/Inc`, `AllyAiVal`, `EnemyAiVal`, `TeamAiVal`, `BrawlPrev/Val/Next`, `StartBrawl`, `InstMapPrev/Val`, `InstModeVal/Next`, `BossDefiler`, `BossPlanetoid`, `BossIce`, `BossIceTier`, `BossPrev/Val/Next`, `PvePrev/Val/Next`, `GodMode`, `ShipHullVal`, `ShipShieldVal`, `ShipDmgVal`, `ShipSpeedVal`, `ShipEnergyVal`, `ShipReset`, `BuffAtk`, `BuffDef`, `StartOW`, `ShowSrvInfo`, `ExitBattle`, `Close`.

**Списки данных:**
- `instMaps` — 10 карт мгновенного боя
- `bossList` — 8 боссов (Defiler, Leviathan, Ice T3/T4/T5, Lumen, Planet War, Unlimited и др.)
- `iceTiers` — 3 уровня Ice Belt (T3/T4/T5)
- `GetPveMissions()` — полный каталог PvE (`PvE_Missions` + `AvailableLobbySettings`)
- `GetAllMaps()` — все доступные карты
- `GetInstModes()` — режимы мгновенного боя из `ai.Gameplay`

**Интеграция:**
- `InstallHooks()` — `UI.MenuWnd` (пауза), `UI.HangarWnd`, `UI.HudWnd.F_OnNewFrame` (overlay в бою), клавиша **F9**
- `UI.ModHangarOpenBtn` — кнопка в ангаре
- `SaveLiveConfig()` / `SaveLiveBots()` — сохраняет `data/gamedata/mod_live_bots.lua` и `%LOCALAPPDATA%\\Targem\\StarConflict\\mod_live_bots.lua`

---

### 7. `chat.lua` — чат-команды мода (`GODMODE_MOD_CHAT_V2`)

`_G.ModCfg` (bots, ai, dmg, resp, ff, bal, noresp, map, mode, ship, groups) и таблица `UI.Mod` с командами:

| Команда | Описание |
|---------|----------|
| `/ui` или `/panel` | Открыть главное меню мода (`UI.ModPanelWnd:Toggle()`) |
| `/pvp`, `/coop`, `/train`, `/brawl`, `/pve`, `/ow` | Быстрый запуск режимов |
| `/god <0\|1>` | God Mode (бессмертие) вкл/выкл |
| `/ship <hull\|shield\|dmg\|speed\|energy\|reset> <mult>` | Характеристики корабля (множители) |
| `/allybots <0..15>` | Число ботов союзников (PvP) |
| `/enemybots <0..16>` | Число ботов врагов (PvP) |
| `/teambots <0..11>` | Число ботов команды (PvE/Boss) |
| `/allyai <preset>` | AI-пресет союзников |
| `/enemyai <preset>` | AI-пресет врагов |
| `/teamai <preset>` | AI-пресет команды (PvE/Boss) |
| `/boss <list\|name>` | Показать/выбрать босса из списка |
| `/startboss` | Запустить выбранного босса |
| `/custom [bots] [ai] [map]` | Создание кастомного лобби |
| `/bots <0..31>`, `/ai <preset>`, `/dmg <0.1..100>`, `/resp <0..10>` | Настройки боя |
| `/ff`, `/bal`, `/noresp`, `/buff <1\|2>`, `/maps`, `/status` | Правила и инфо |

Перехвачен `UI.Chat:HandleInput` — команды, начинающиеся с `/`, обрабатываются модом.

---

### 8. `uigamefuncs.lua` — имена ИИ-пресетов (`GODMODE_MOD_NAMES_V1`)

Таблица `_modAiNames` с дружественными именами: `[MOD] 1. Targets`, `[MOD] 2. Smart T3`, `[MOD] 3. Elite T5`, `[MOD] 4. Nightmare TX`, `[AI] Portal T5`, `[AI] Sector Conquest T3/T4/T5` и др. Переопределена `UI:AiPreset2Str(presetName)`.

---

### 9. `uiresources.txt` — регистрация скрипта меню

Добавлен ресурс с `fileName "ui\\scripts\\windows\\modpanelwnd.lua"`, `resourceType "SCRIPT"`, `loadingGroups "APP_START"` — загружается при старте клиента.

---

### 10. Юнит-тесты

`tests/test_04_mods_and_gameplay.lua` — L4-тесты: загрузка цепочки, GameplayDef, оверрайды mod_server_cfg, .bak-файлы, а также 30+ тестов modpanelwnd.lua v6.0 (кнопки, списки, переключение групп, боты/ИИ, God Mode, характеристики корабля,ライブ-настройки, чат-команды).

Все тесты проходят 100% (57 passed / 0 failed).
