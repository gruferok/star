# docs/mods-and-patches.md — карта модификаций репозитория (Vanilla vs Modded)

Всего отслеживаемых `.bak`-файлов: **19** (13 в `data/`, 6 в `cloud/data/`).
Изменено **18**, идентично **1** (`data/ui/scripts/windows/hudwnd.lua.bak` —
байт-в-байт совпадение с активной версией).

Кодировки: 3 файла в CP1251, остальные — UTF-8. Сравнение выполнено с учётом
кодировки (см. Этап 2, суб-задание C).

## Таблица всех 19 .bak-файлов

| # | .bak-файл | Кодировка | Статус | Ключевые параметры/блоки, изменённые |
|---|-----------|-----------|--------|--------------------------------------|
| 1 | `cloud/data/aux_limits.xml.bak` | UTF-8 | Изменён | `Setting`, `Mission`, `Period` (расписание рейдов, `forbiddenOnLive` 1→0) |
| 2 | `cloud/data/clan_emblems.xml.bak` | UTF-8 | Изменён | `Clan`, `ClanEmblems`, `Clans`, `Emblem` |
| 3 | `cloud/data/default_platform_config.lua.bak` | UTF-8 | Изменён | `cvars.*`, `InstantiateQueueTemplate`, `queuesConfigLo`, `maxPlayers`, `special` |
| 4 | `cloud/data/stickers.xml.bak` | UTF-8 | Изменён | `Price`, `Sticker` |
| 5 | `cloud/data/titles.xml.bak` | UTF-8 | Изменён | `Title`, `Titles` |
| 6 | `cloud/data/vessel_custom_elements.xml.bak` | UTF-8 | Изменён | `Element`, `Price` (огромное изменение, 55 566 строк) |
| 7 | `data/gamedata/gameplaysettings.lua.bak` | UTF-8 | Изменён | `sys.execscript('gamedata/mod_server_cfg.lua')` (внедрение мода) |
| 8 | `data/gamedata/shared/ai_settings.lua.bak` | UTF-8 | Изменён | `GODMODE_MOD_AI_V1`, `AiPreset.Mod_*`, `dispersion`, `use_in_lobby` |
| 9 | `data/gamedata/shared/pve_missions/base.lua.bak` | CP1251 | Изменён | `sys.execscript('gamedata/mod_server_cfg.lua')` (внедрение мода) |
| 10 | `data/gamedata/shared/vessel_custom_elements.lua.bak` | UTF-8 | Изменён | `VesselCustomElementDurations` |
| 11 | `data/gamedata/shared/vessel_materials.lua.bak` | UTF-8 | Изменён | `cant_be_bought`, `prices`, `CommonPrices` |
| 12 | `data/gamedata/shared/vessel_mpresets.lua.bak` | UTF-8 | Изменён | `cant_be_bought`, `prices`, `CommonPresetPrices` |
| 13 | `data/gamedata/shared/vessel_stickers.lua.bak` | UTF-8 | Изменён | `cant_be_bought`, `prices`, `CommonPrices` |
| 14 | `data/ui/scripts/windows/gameplaycustomwnd.lua.bak` | UTF-8 | Изменён | `GODMODE_MOD_LOBBY_V2`, `damageMultiplier`, `disableInfiniteRespawn`, `respawnTimeMultiplier` |
| 15 | `data/ui/scripts/windows/hangarwnd.lua.bak` | CP1251 | Изменён | `UI.Hangar_CurrentEventInfoWnd`, `UI.Hangar_BundlesBtn` |
| 16 | `data/ui/scripts/windows/hudwnd.lua.bak` | UTF-8 | Идентично | без изменений (байт-в-байт совпадение) |
| 17 | `data/ui/scripts/work/gameobjects/chat.lua.bak` | CP1251 | Изменён | `GODMODE_MOD_CHAT_V2`, `_G.ModCfg`, команды `/ai`/`/bots`/`/dmg`/`/ff` и др. |
| 18 | `data/ui/scripts/work/uigamefuncs.lua.bak` | UTF-8 | Изменён | `GODMODE_MOD_NAMES_V1`, `_modAiNames` (`Mod_Nightmare_TX`, `Mod_Smart_T3/T5`) |
| 19 | `data/ui/uiresources.txt.bak` | UTF-8 | Изменён | подключение `modpanelwnd.lua` (`resourceType "SCRIPT"`, `loadingGroups "APP_START"`) |

## Детальное описание изменений

### 1. Внедрение мода mod_server_cfg (2 файла)
- `data/gamedata/gameplaysettings.lua.bak` — добавлен
  `sys.execscript('gamedata/mod_server_cfg.lua')`.
- `data/gamedata/shared/pve_missions/base.lua.bak` (CP1251) — то же внедрение мода
  для PusЕ-миссий.

### 2. Серия правок GODMODE_MOD_* (4 файла)
- `ai_settings.lua.bak` (`GODMODE_MOD_AI_V1`) — баланс ИИ:
  `AiPreset.Mod_*`, `dispersion`, `use_in_lobby` и параметры распыления.
- `gameplaycustomwnd.lua.bak` (`GODMODE_MOD_LOBBY_V2`) — настройки лобби:
  `damageMultiplier`, `disableInfiniteRespawn`, `respawnTimeMultiplier`.
- `chat.lua.bak` (`GODMODE_MOD_CHAT_V2`) — `_G.ModCfg` и модовые команды чата:
  `/ai`, `/bots`, `/dmg`, `/ff`, `/noresp`, `/buff`, `/mod`, `/ui`, `/panel`,
  `/pvp`, `/coop`, `/train` и др.
- `uigamefuncs.lua.bak` (`GODMODE_MOD_NAMES_V1`) — `_modAiNames`:
  `Mod_Nightmare_TX`, `Mod_Smart_T3`, `Mod_Smart_T5`, `Mod_Targets`.

### 3. Цены и доступность техники (3 файла)
- `vessel_materials.lua.bak`, `vessel_mpresets.lua.bak`,
  `vessel_stickers.lua.bak` — `cant_be_bought`, `prices`, ссылки на
  `CommonPrices` / `CommonPresetPrices`.

### 4. cloud/data (6 файлов)
- `aux_limits.xml.bak` — расписание рейдов: `forbiddenOnLive` с `1` на `0` для
  ряда миссий (рейды стали доступны).
- `clan_emblems.xml.bak` — эмблемы кланов.
- `stickers.xml.bak` — стикеры и цены.
- `titles.xml.bak` — звания.
- `vessel_custom_elements.xml.bak` — кастомные элементы и цены (55 566 строк,
  наибольшее изменение).
- `default_platform_config.lua.bak` — серверные `cvars`, шаблоны очередей,
  подключение `mod_live_bots`.

## Устройство mod_server_cfg.lua

`data/gamedata/mod_server_cfg.lua` — конфиг мода «Сервер и боссы». Структура:

```lua
_G.MOD_CFG = _G.MOD_CFG or {
    pvpBots       = 11,   coopBots      = 7,   practiceBots  = 7,
    pveBots       = 3,    brawlBots     = 7,
    pvpModePreset = "ALL",
    pvpDuration   = 720,  pvpDamageCoef = 1,   pvpRespawnSec = 3,
    botAiRankOffs = 0,    pveWaveScale  = 1,
    pveLives      = 3,    pveDifficulty = 1,
    pveRandomBoss = false,
    bossUnlock247 = true, bossHpCoef    = 1,   bossDmgCoef   = 1,
    bossWaveScale = 1,    bossLives     = 5,   bossDiff      = 2,
}
```

Оверрайды применяются к `GameplayDef` (все PvP-режимы: `game_duration`,
`spawn_time_penalty_per_death`, `add_bots_delay_arcade`) и к `PvE_Missions`
(`resurrection_attempts`, `bot_difficulty`, здоровье/урон турелей босса,
волны босса).

См. также: `Mod_Configurator.ps1` и `Настройки_Режимов_и_Боссов.bat` в корне.

### 5. Система меню-мода GODMODE MOD PANEL v6.0 (UI)

В репозитории найдена полноценная система кастомного игрового меню — мод **«GODMODE MOD PANEL v6.0»**, реализованная через следующие файлы:

| Файл | Роль в системе меню |
|------|---------------------|
| `data/ui/scripts/windows/modpanelwnd.lua` | Главное окно меню мода (800x600, вызов по клавише **F9**) |
| `data/ui/scripts/windows/hangarwnd.lua` | Кнопка `UI.ModHangarOpenBtn` (`[F9] GODMODE MOD`) в ангаре |
| `data/ui/scripts/windows/gameplaycustomwnd.lua` | Оверрайд настроек кастомного лобби (`GODMODE_MOD_LOBBY_V2`) |
| `data/ui/scripts/work/gameobjects/chat.lua` | Чат-команды мода (`GODMODE_MOD_CHAT_V2`, `/ui`, `/panel`, `/god`, `/ship`, `/allybots`, `/enemybots`, `/teambots`, `/allyai`, `/enemyai`, `/teamai`, `/boss`, `/startboss`, `/pvp`, `/pve`, `/custom` и др.) |
| `data/ui/scripts/work/uigamefuncs.lua` | Дружественные имена пресетов ИИ (`GODMODE_MOD_NAMES_V1`, `_modAiNames`) |
| `data/ui/uiresources.txt` | Регистрация `modpanelwnd.lua` (`resourceType "SCRIPT"`, `loadingGroups "APP_START"`) |
| `data/gamedata/def/designersdefs.lua` | Ссылка на виртуальный скрипт `scripts/dummymenuadv.lua` (строка 546) |
| `Mod_Configurator.ps1` / `Настройки_Режимов_и_Боссов.bat` | Внешнее текстовое меню конфигуратора режимов и боссов |

#### `modpanelwnd.lua` — главная панель меню

Окно `UI.ModPanelWnd` (прямоугольник 112,74, 800x600) содержит секции:
- **INSTANT BATTLE** — мгновенный бой (PvP/Coop/Practice/Instant) с методом запуска (MM_QUEUE / CUSTOM_LOBBY / PRACTICE)
- **PER-TEAM BOTS & AI PRESETS** — раздельное число ботов и AI-пресеты для союзников/врагов/команды по группам (pvp/coop/practice/brawl/pve/boss)
- **BOSS BATTLES (24/7 UNLOCKED) & ANY PvE MAP** — любой босс/миссия PvE из полного каталога (`AvailableLobbySettings`)
- **LIVE BATTLE SETTINGS** — применение настроек во время боя (`ReloadModLiveConfig`, `sv_botsInTeam1/2`, `bot_preset_name`)
- **GOD MODE & SHIP STATS** — бессмертие (`SetUndamageable`, `sv_selfDamageCoef=0`), множители hull/shield/dmg/speed/energy
- **PvE MISSIONS & UNLIMITED BUFFS** — PvE-миссии и баффы атаки/защиты

**Кнопки меню (`UI.ModBtn_*`):** `StartPvP`, `StartCoop`, `StartPractice`, `StartInstant`, `StartMethod`, `StartBoss`, `StartPvE`, `ApplyLive`, `AllyBotsDec/Val/Inc`, `EnemyBotsDec/Val/Inc`, `TeamBotsDec/Val/Inc`, `AllyAiVal`, `EnemyAiVal`, `TeamAiVal`, `InstMapPrev/Val`, `InstModeVal/Next`, `BossDefiler`, `BossPlanetoid`, `BossIce`, `BossIceTier`, `BossPrev/Val/Next`, `PvePrev/Val/Next`, `GodMode`, `ShipHullVal`, `ShipShieldVal`, `ShipDmgVal`, `ShipSpeedVal`, `ShipEnergyVal`, `ShipReset`, `BuffAtk`, `BuffDef`, `StartOW`, `ShowSrvInfo`, `ExitBattle`, `Close`.

**Списки данных меню:**
- `instMaps` — 10 карт мгновенного боя
- `bossList` — 8 боссов (Defiler, Leviathan, Ice T3/T4/T5, Lumen, Planet War, Unlimited и др.)
- `iceTiers` — 3 уровня Ice Belt (T3/T4/T5)
- `GetPveMissions()` — полный каталог PvE (`PvE_Missions` + `AvailableLobbySettings`)
- `GetAllMaps()` — все доступные карты
- `GetInstModes()` — режимы мгновенного боя из `ai.Gameplay`

**Интеграция с существующим меню:**
- `InstallHooks()` цепляется за `UI.MenuWnd` (пауза), `UI.HangarWnd`, `UI.HudWnd.F_OnNewFrame` (overlay в бою), отслеживает клавишу **F9**
- `UI.ModHangarOpenBtn` — кнопка в ангаре, открывает панель по F9
- `SaveLiveConfig()` / `SaveLiveBots()` — сохраняет live-конфиг в `data/gamedata/mod_live_bots.lua` (и `%LOCALAPPDATA%\Targem\StarConflict\mod_live_bots.lua`)
- `cloud/data/default_platform_config.lua` — `ReloadModLiveConfig()` (перечитывает `mod_live_bots.lua` во время боя), cvars `sv_botsInTeam1/2`, `bot_preset_name`

#### `hangarwnd.lua` — интеграция в ангар

В активной версии (по сравнению с `.bak`) добавлены элементы `UI.ModHangarOpenBtn`, `UI.ModBattlePauseBtn`, `UI.ModPanelWnd` в список дочерних окон ангара. Кнопка `[F9] GODMODE MOD` позиционируется при показе предварительного просмотра корабля.

#### `gameplaycustomwnd.lua` — кастомное лобби (`GODMODE_MOD_LOBBY_V2`)

- Убраны проверки `UI:IsPveMissionDisabled(missionName)` — все PvE-миссии отображаются в списке
- Расширен комбобокс ботов: с шага 4 (8,12,16,20,24) на полный набор 0..31
- `UI.GameplayCustom_AdvOptionsWnd:GetCurrentSettings(fair)` применяет настройки из `_G.ModCfg`: `damageMultiplier` (dmg), `respawnTimeMultiplier` (resp), `disableInfiniteRespawn` (noresp)

#### `chat.lua` — чат-команды мода (`GODMODE_MOD_CHAT_V2`)

`_G.ModCfg` (bots=24, ai="Mod_Smart_T5", dmg=1.0, resp=1.0 и др.) и таблица `UI.Mod` с командами:
- `/ui` или `/panel` — открыть главное меню мода (`UI.ModPanelWnd:Toggle()`)
- `/pvp`, `/coop`, `/train`, `/brawl`, `/pve`, `/ow` — быстрый запуск режимов
- `/god <0|1>` — God Mode (бессмертие) вкл/выкл
- `/ship <hull|shield|dmg|speed|energy|reset> <mult>` — характеристики корабля
- `/allybots <0..15>`, `/enemybots <0..16>`, `/teambots <0..11>` — раздельное число ботов по командам
- `/allyai <preset>`, `/enemyai <preset>`, `/teamai <preset>` — AI-пресеты по группам
- `/boss <list|name>`, `/startboss` — выбор и запуск любого босса/PvE-карты
- `/custom [bots] [ai] [map]` — создание кастомного лобби с настройками мода
- `/bots <0..31>`, `/ai <preset>`, `/dmg <0.1..100>`, `/resp <0..10>`, `/ff`, `/bal`, `/noresp`, `/buff <1|2>`, `/maps`, `/status`

Перехвачен `UI.Chat:HandleInput` — команды, начинающиеся с `/`, обрабатываются модом.

#### `uigamefuncs.lua` — имена ИИ-пресетов (`GODMODE_MOD_NAMES_V1`)

Таблица `_modAiNames` с дружественными именами: `[MOD] 1. Targets`, `[MOD] 2. Smart T3`, `[MOD] 3. Elite T5`, `[MOD] 4. Nightmare TX`, `[AI] Portal T5`, `[AI] Sector Conquest T3/T4/T5` и др. Переопределена `UI:AiPreset2Str(presetName)`.

#### `uiresources.txt` — регистрация скрипта меню

Добавлен ресурс с `fileName "ui\\scripts\\windows\\modpanelwnd.lua"`, `resourceType "SCRIPT"`, `loadingGroups "APP_START"` — загружается при старте клиента.

#### `Mod_Configurator.ps1` — внешнее меню конфигуратора

`Настройки_Режимов_и_Боссов.bat` запускает PowerShell-скрипт `Mod_Configurator.ps1` с интерактивным текстовым меню:
- 15 пунктов настройки (боты PvP/Coop/Training/Brawl/PvE, режим PvP, множитель урона, время боя, параметры босса)
- Presets P1–P4 (Дуэль, Малый бой, Соло-Босс, Стандарт)
- Действия: Сохранить, Сохранить и перезапустить Hub.exe, Выход
- Модифицирует `data/gamedata/mod_server_cfg.lua` (`_G.MOD_CFG`) и `cloud/data/default_platform_config.lua` (cvars, очереди матчмейкера, хук `mod_live_bots.lua` в `ConfigureDediServerFlags`)

