# GODMODE MOD v7.0 — архитектура меню, ревью исправлений и документация

## Обзор

В репозитории реализована и переработана до версии **v7.0** система модификаций **GODMODE_MOD_***:

- `GODMODE MOD PANEL v7.0` — переработанное безпересеченческое меню (`data/ui/scripts/windows/modpanelwnd.lua`)
- `GODMODE_MOD_CHAT_V3` — расширенные чат-команды с live-синхронизацией (`data/ui/scripts/work/gameobjects/chat.lua`)
- `GODMODE_MOD_SERVER_V7` — серверная синхронизация команд ботов, пресетов ИИ и рейдов (`cloud/data/default_platform_config.lua`, `data/gamedata/mod_server_cfg.lua`)
- `GODMODE_MOD_AI_V1` — пресеты интеллекта ИИ (`data/gamedata/shared/ai_settings.lua`)
- `GODMODE_MOD_LOBBY_V2` — настройки кастомного лобби (`data/ui/scripts/windows/gameplaycustomwnd.lua`)
- `GODMODE_MOD_NAMES_V1` — отображаемые названия ИИ-пресетов (`data/ui/scripts/work/uigamefuncs.lua`)

---

## Сводка модифицированных файлов

| # | Файл | Кодировка | Описание изменений |
|---|------|-----------|--------------------|
| 1 | `data/ui/scripts/windows/modpanelwnd.lua` | UTF-8 | **GODMODE MOD PANEL v7.0**: окно 860×674 без пересечений (72 кнопки + 9 заголовков), 6 групп режимов, раздельные союзники/враги/команда, любой PvE и Босс (10 валидных ключей `PvE_Missions`), Live-применение, God Mode, статы корабля + Overdrive |
| 2 | `data/ui/scripts/work/gameobjects/chat.lua` | UTF-8 | **GODMODE_MOD_CHAT_V3**: исправлен `/ship reset`, резолвер алиасов для `/allyai` `/enemyai` `/teamai`, добавлены `/group`, `/live`, `/ship overdrive`, обновление ботов с live-синхронизацией |
| 3 | `cloud/data/default_platform_config.lua` | UTF-8 | Удалён дубликат `ReloadModLiveConfig`, добавлена `loadModLiveFile` (захват возврата `dofile` и глобалов), `inferGroupFromQueueFlags`, поддержка всех 6 групп и team-specific AI cvars, `raidQueue.special.botsCount = 7` |
| 4 | `data/gamedata/mod_server_cfg.lua` | UTF-8 | Поля по группам (`pvpAllyBots/EnemyBots/AllyAi/EnemyAi`, `coop*`, `practice*`, `brawl*`, `pveTeam*`, `bossTeam*`) в `_G.MOD_CFG` |
| 5 | `Mod_Configurator.ps1` | UTF-8 | Консольный конфигуратор синхронизирован со схемой `v7.0` (`allyBots/enemyBots/teamBots`) |
| 6 | `tests/test_04_mods_and_gameplay.lua` | UTF-8 | Полный набор L4-тестов `v7.0`, включая математическую проверку отсутствия пересечений `860×674`, валидацию всех боссов против `PvE_Missions` и round-trip тест `mod_live_bots.lua` |

---

## Результаты код-ревью v6.0 → v7.0 (исправленные дефекты)

| # | Критичность | Дефект в v6.0 | Исправление в v7.0 |
|---|-------------|---------------|--------------------|
| 1 | Critical | В `ModPanelWnd.def.children` присутствовали `ModBtn_StartPvP`, `ModBtn_StartCoop`, `ModBtn_StartPractice`, но сами кнопки никогда не создавались (`nil`) | Все 72 кнопки (`ModBtn_*`) и 9 меток (`ModLbl_*`) реально инстанцированы и зарегистрированы |
| 2 | Critical | Множественные наложения прямоугольников UI (`ModLbl_BotsSec`, `BossPlanetoid` ↔ `BossIce`, `StartInstant` ↔ `Ship*`, `ModLbl_SrvInfo` ↔ футер) | Новая чистая сетка `860×674` (шаг строк 32 px), проверено геометрическим юнит-тестом (0 пересечений) |
| 3 | Critical | `SaveLiveConfig()` писал только `return { ... }` без присваивания `_G.MOD_LIVE_BOTS` / `_G.MOD_LIVE_CFG`, а сервер игнорировал возвращаемое значение `dofile` | `SerializeLiveConfig()` устанавливает и глобалы, и `return { ... }`; `loadModLiveFile()` на сервере принимает оба варианта |
| 4 | High | В `bossList` присутствовали несуществующие ключи (`s8256_pve_raid_planetoid`, `unlim_pve`, `lumen_constructionsite`), а `pve_raid` уходил с флагом `pve=1` вместо `pve_raid=1` | Все 10 записей `bossList` используют реальные ключи `PvE_Missions` + флаг `isRaid` для корректного роутинга `pve_raid=1` / `pve=1` |
| 5 | High | `coop.allyAi` и `practice.allyAi` имели пустую строку `""`; `applyModLiveCfg` игнорировал `coop`/`practice`/`brawl`/`boss` и `allyAi`/`enemyAi`/`teamAi` | Непустые пресеты по умолчанию для всех 6 групп; сервер применяет `sv_botsInTeam1`, `sv_botsInTeam2`, `sv_botPresetAlly/Enemy/Team`, `sv_forceBotTeams = 1` |
| 6 | Medium | Дубликат функции `ReloadModLiveConfig` в `default_platform_config.lua`; в `raidQueue.special` не было `botsCount` | Дубликат удалён; в `raidQueue.special` задан `botsCount = 7` |
| 7 | Medium | В `chat.lua` команда `/ship reset` падала из-за обязательного 3-го аргумента `<mult>`; `/allyai`, `/enemyai`, `/teamai` не резолвили алиасы (`t3`, `nightmare`, `portal`) | `/ship reset` и `/ship overdrive` работают без `<mult>`; добавлен `ResolveAi` для всех команд ИИ, добавлены `/group` и `/live` |
| 8 | Low | Отсутствовали кнопки `ModBtn_ApplyLive`, `ModBtn_LiveAuto`, `<`/`>` для AI-пресетов, `ModBtn_MapCatalog`, `ModBtn_ShipPresetGod` | Все элементы добавлены в панель и протестированы |

---

## Функциональная архитектура GODMODE MOD PANEL v7.0

### 1. Группы режимов, количество ботов и интеллект ИИ

| Группа | Конфигурируемые боты | Лимиты | Пресеты ИИ |
|--------|-----------------------|--------|------------|
| `pvp` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `coop` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `practice` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `brawl` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `pve` | `teamBots` (союзная команда) | Команда `0..11` | `teamAi` (союзники) и `enemyAi` (волны/боты) |
| `boss` | `teamBots` (союзная команда) | Команда `0..11` | `teamAi` (союзники) и `enemyAi` (охрана/волны) |

Доступные ИИ-пресеты (`AI_PRESETS`): `Mod_Targets`, `Mod_Smart_T3`, `Mod_Smart_T5`, `Mod_Nightmare_TX`, `BotsPortal_T5`, `BotsBZS_T3`, `BotsBZS_T4`, `BotsBZS_T5`, `BotsT1..T5`, `BotsTX`, `BotsT5X_H`, `Easy`, `Medium`, `Hard`, `Harder`, `Harder_AID`, `Default`.

### 2. Любые PvE-карты и Боссы (24/7)

- **Каталог PvE**: `GetPveMissions()` динамически собирает все миссии из `_G.PvE_Missions` (исключая `TestMission`) и `AvailableLobbySettings` (`pve.*`).
- **Боссы (`bossList`, 10 миссий)**:
  1. `pve_raid` — Defiler (Raid, `pve_raid=1`)
  2. `pve_planetoidraid` — Leviathan (Planetoid Raid, `pve_raid=1`)
  3. `pve_raid_waterharvest_t3` — Ice Belt T3 (Harvester, `pve_raid=1`)
  4. `pve_raid_waterharvest_t4` — Ice Belt T4 (Harvester, `pve_raid=1`)
  5. `pve_raid_waterharvest_t5` — Ice Belt T5 (Harvester, `pve_raid=1`)
  6. `nalnifan_lumen_waves_T1` — Lumen Waves T1 (Nalnifan, `pve=1`)
  7. `nalnifan_lumen_waves_T5` — Lumen Waves T5 (Nalnifan, `pve=1`)
  8. `planet_war_waves_T1` — Planet War Waves T1 (`pve=1`)
  9. `planet_war_waves_T5` — Planet War Waves T5 (`pve=1`)
  10. `pve_temple_of_last_hope` — Temple of Last Hope (`pve=1`)
- **Карты мгновенного боя**: переключатель `Map Pool: Quick (10) / All (...)` позволяет запускать как 10 быстрых арен, так и полный каталог карт `GetAllMaps()` в любом режиме (`Practice`, `TDM`, `Control`, `Capture the Base`, `Beacons`, `King of the Hill`, `Detonation`) через `MM_QUEUE`, `CUSTOM_LOBBY` или `PRACTICE`.

### 3. Live-режим во время боя

1. Кнопка **APPLY LIVE NOW** (`ModBtn_ApplyLive`), чат-команда `/live`, либо автоматическое применение при **Auto Live: ON** (`ModBtn_LiveAuto`).
2. `ApplyLiveBattleSettings()`:
   - Записывает `data/gamedata/mod_live_bots.lua` и `%LOCALAPPDATA%\Targem\StarConflict\mod_live_bots.lua` с `_G.MOD_LIVE_BOTS`, `_G.MOD_LIVE_CFG` и `return { ... }`.
   - Устанавливает консольные переменные движка через `SetCvarValue` и `sys.concmd`: `sv_numBots`, `sv_botsInTeam1`, `sv_botsInTeam2`, `sv_forceBotTeams`, `bot_preset_name`, `sv_shipWeaponDamageCoef`.
   - Вызывает `_G.ReloadModLiveConfig()`, которая на сервере читает файл через `loadModLiveFile` и распределяет команды/пресеты через `applyModLiveCfg(cfg, queueFlags)`.
   - Обновляет `bRandomBoss` в `PvE_Missions` в памяти.

### 4. Бессмертие (God Mode) и характеристики корабля

- **God Mode (`ApplyGodMode`)**: выставляет `net_allowCheats 1`, `sv_selfDamageCoef = 0`, `sv_teammateDamageCoef = 0`, вызывает `SetUndamageable(true)` / `ActionSetUndamageable(true)` и масштабирует корпус/щит в `_G.Def` на `1e7`.
- **Множители корабля (`ApplyShipStats`)**: `Hull`, `Shield`, `Dmg`, `Speed`, `Energy` (`0.5x .. 10.0x`), хранит исходные базовые значения в `_orig_*` полях дефа (не накапливает ошибку при повторных нажатиях), обновляет `sv_shipWeaponDamageCoef`, `sv_moduleDamageCoef` и `GameplayDef[*].global_damage_coef`.
- **Быстрый пресет `OVERDRIVE (x5 ALL)`** и полный сброс **`SHIP RESET (1.0x)`** (`ResetShipStats`).

### 5. Чат-команды (`GODMODE_MOD_CHAT_V3`)

| Команда | Назначение |
|---------|------------|
| `/ui` или `/panel` | Открыть/закрыть окно меню `[F9]` |
| `/group <pvp\|coop\|practice\|brawl\|pve\|boss>` | Выбрать активную группу режимов |
| `/allybots <0..15>`, `/enemybots <0..16>`, `/teambots <0..11>` | Настроить число ботов по командам + Live sync |
| `/allyai <preset>`, `/enemyai <preset>`, `/teamai <preset>` | Настроить пресет ИИ (поддерживает алиасы `targets`, `t3`, `t5`, `nightmare`, `portal`, `bzs5`) |
| `/live` | Применить текущие настройки ботов и ИИ в активном бою |
| `/god [0\|1]` | Включить/выключить или переключить бессмертие |
| `/ship <hull\|shield\|dmg\|speed\|energy\|overdrive\|reset> [mult]` | Изменить множители корабля или сбросить их |
| `/boss <list\|num\|name>`, `/startboss [num\|name]` | Показать/выбрать/запустить любого босса |
| `/pve [list\|num\|name]`, `/pvp`, `/coop`, `/brawl`, `/ow`, `/custom` | Быстрый запуск режимов |
| `/buff <1\|2>`, `/status`, `/maps`, `/modhelp` | Баффы PvE, статус и справка |

---

## Проверка юнит-тестами

```bash
./tools/luajit/luajit tests/run_all.lua
```

Набор тестов L1–L4 проверяет:
- парсинг и кодировки всех 924 `.lua`-файлов (`test_01_syntax.lua`);
- целостность 26 140 `Def`, 7 660 `Spell`, 30 `GameplayDef`, 397 `AccountAura` (`test_02_defs_and_inheritance.lua`);
- серверную конфигурацию `default_platform_config.lua` и очереди ММ (`test_03_server_and_mm.lua`);
- все функции `ModPanelWnd v7.0`, геометрию `860×674` (0 наложений), валидацию всех 10 боссов против `PvE_Missions`, 6 групп ботов/ИИ, чат-команды `v3`, God Mode, характеристики корабля и полный round-trip live-конфига (`test_04_mods_and_gameplay.lua`).
