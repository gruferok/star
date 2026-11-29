# docs/ui-and-localization.md — система UI, скрипты интерфейса и локализация

## Манифест data/ui/uiresources.txt

`data/ui/uiresources.txt` — манифест ресурсов интерфейса. Структура записи:

```
resourceType "SCRIPT"
loadingGroups "APP_START"
} ; Item ; { ; fileName "ui\scripts\windows\modpanelwnd.lua" ; ...
```

| Поле | Описание |
|------|----------|
| `resourceType` | Тип ресурса (например, `"SCRIPT"`) |
| `loadingGroups` | Группа загрузки (`APP_START`, `FIRST_LEVEL` и т.д.) |
| `fileName` | Путь к скрипту/ресурсу |

Группы загрузки определяют момент подгрузки ресурса при старте клиента.

## Прототипное наследование окон

Окна интерфейса строятся на прототипном наследовании:
- База: `sys_data/ui/scripts/wnd.lua`, `uimanager.lua`.
- Объявление окна: `UI.<WndName>.def = { className="Wnd", prototype="..." }`.
- `UI_Wnd` — базовый класс окон.

Окна объявляются в `data/ui/scripts/windows/*.lua` (например,
`hangarwnd.lua`, `hudwnd.lua`, `gameplaycustomwnd.lua`).

## Карта основных экранов в data/ui/scripts/

| Директория | Содержание |
|------------|------------|
| `data/ui/scripts/windows/` | Окна интерфейса (ангар, HUD, настройки и т.д.) |
| `data/ui/scripts/work/` | Рабочая логика UI (чат, игровые функции, игровые объекты) |
| `data/ui/scripts/windows/gameplaycustomwnd.lua` | Настройки кастомного боя |
| `data/ui/scripts/work/gameobjects/chat.lua` | Чат (в т.ч. модовые команды `/ai`, `/bots`, `/dmg` и др.) |

## C++-биндинги

Интерфейс взаимодействует с движком через C++-биндинги:

| Группа биндингов | Примеры |
|------------------|---------|
| `UI:*` | `UI:GetStringByName`, `UI.Wnd` |
| `UI_Wnd_*` | Базовые методы окон |
| `MasterServer_*` | Взаимодействие с мастер-сервером |
| `CL_*` | Клиентские вызовы |
| `SV_*` | Серверные вызовы |
| `GameStore_*` | Магазин/товарообмен |
| `client_lua_rpc.lua` | RPC между клиентом и сервером |

## Локализация

| Элемент | Описание |
|--------|----------|
| `locale.lua` | Точка доступа к локализованным строкам |
| `UI:GetStringByName` | Получение строки по имени ключа |
| `data/ui/locale/` | 13 локалей интерфейса |

Все пользовательские строки интерфейса должны passare через
`UI:GetStringByName` с ключом из соответствующей локали.


## Мод-меню GODMODE MOD PANEL v6.0 (data/ui/scripts/windows/modpanelwnd.lua)

В репозитории найдена кастомная система игрового меню — мод **«GODMODE MOD PANEL v6.0»**, подключаемая через `data/ui/uiresources.txt` как ресурс `SCRIPT` с группой загрузки `APP_START`.

### Головное окно меню — `UI.ModPanelWnd`

Окно (800x600, позиция 112,74) переключается клавишей **[F9]** и содержит секции:

| Секция | Содержание |
|--------|------------|
| **INSTANT BATTLE** | Мгновенный бой: метод запуска (MM_QUEUE / CUSTOM_LOBBY / PRACTICE), карта, режим, кнопка `INSTANT START!` |
| **PER-TEAM BOTS & AI PRESETS** | Раздельное число ботов (союзники/враги/команда) и AI-пресеты по группам (pvp/coop/practice/brawl/pve/boss) |
| **BOSS BATTLES (24/7 UNLOCKED) & ANY PvE MAP** | Любой босс/миссия PvE из полного каталога (`AvailableLobbySettings`), 8 боссов в списке |
| **LIVE BATTLE SETTINGS** | Применение настроек во время боя: `ReloadModLiveConfig`, `sv_botsInTeam1/2`, `bot_preset_name` |
| **GOD MODE & SHIP STATS** | Бессмертие (`SetUndamageable`, `sv_selfDamageCoef=0`), множители hull/shield/dmg/speed/energy |
| **PvE MISSIONS & UNLIMITED BUFFS** | PvE-миссии, баффы атаки/защиты (+1 PvE Attack/Defense Buff), Open Space |

### Кнопки меню (`UI.ModBtn_*`)

| Кнопка | Назначение |
|--------|------------|
| `StartPvP` / `StartCoop` / `StartPractice` | Запуск PvP / Coop vs AI / Practice через матчмейкер |
| `StartInstant` | Мгновенный старт боя с выбранными параметрами |
| `StartMethod` | Переключение метода запуска (MM/CUSTOM/PRACTICE) |
| `StartBoss` | Запуск выбранного босса (PvE миссия) |
| `StartPvE` | Запуск выбранной PvE-миссии |
| `ApplyLive` | Применить live-настройки боя (сохранить mod_live_bots.lua) |
| `AllyBotsDec` / `AllyBotsVal` / `AllyBotsInc` | Число ботов союзников 0..15 (PvP) |
| `EnemyBotsDec` / `EnemyBotsVal` / `EnemyBotsInc` | Число ботов врагов 0..16 (PvP) |
| `TeamBotsDec` / `TeamBotsVal` / `TeamBotsInc` | Число ботов команды 0..11 (PvE/Boss) |
| `AllyAiVal` / `EnemyAiVal` / `TeamAiVal` | AI-пресет союзников / врагов / команды |
| `InstMapPrev` / `InstMapVal` / `InstModeVal` / `InstModeNext` | Выбор карты и режима для мгновенного боя |
| `BossDefiler` / `BossPlanetoid` / `BossIce` / `BossIceTier` / `BossPrev` / `BossVal` / `BossNext` | Выбор и запуск босса |
| `PvePrev` / `PveVal` / `PveNext` | Выбор PvE-миссии из каталога |
| `GodMode` | God Mode вкл/выкл |
| `ShipHullVal` / `ShipShieldVal` / `ShipDmgVal` / `ShipSpeedVal` / `ShipEnergyVal` / `ShipReset` | Множители характеристик корабля и сброс |
| `BuffAtk` / `BuffDef` | +1 бафф атаки / защиты PvE через `MasterServer_UnlimPveUpgradePlayerLevel` |
| `StartOW` | Открытый космос (`PrepareAndStartFreeSpace`) |
| `ShowSrvInfo` | Обновление серверной инфо (параметры MM) |
| `ExitBattle` | Выход из боя в ангару (`DoExitFight`) |
| `Close` | Закрыть панель |

### Списки данных меню

| Список | Содержание |
|--------|------------|
| `instMaps` | 10 карт мгновенного боя |
| `bossList` | 8 боссов: Defiler (pve_raid), Leviathan (pve_planetoidraid), Ice T3/T4/T5, Lumen, Planet War, Unlimited и др. |
| `iceTiers` | 3 уровня: Ice Belt Tier T3 (Rank 7-9), T4 (Rank 10-12), T5 (Rank 13-17) |
| `GetPveMissions()` | Полный каталог PvE (`PvE_Missions` + `AvailableLobbySettings`) |
| `GetAllMaps()` | Все доступные карты |
| `GetInstModes()` | Режимы боя: Practice (Skirmish), Team Deathmatch, Domination (Control), Capture the Base, Beacons (Space Battle), King of the Hill, Detonation (Bomb) |

### Интеграция с существующим UI

- **`hangarwnd.lua`**: кнопка `UI.ModHangarOpenBtn` (`[F9] GODMODE MOD`, позиция 429,156) добавляется в ангаре при показе превью корабля
- **`UI.MenuWnd` (пауза)**: `InstallHooks()` добавляет `UI.ModBattlePauseBtn` в пауз-меню, синхронизирует открытие/закрытие панели
- **`UI.HudWnd`**: хук на `F_OnNewFrame` отслеживает клавишу **F9** в бою (overlay панели поверх боя)
- **`SaveLiveConfig()` / `SaveLiveBots()`**: сохраняет live-конфиг в `data/gamedata/mod_live_bots.lua` (и `%LOCALAPPDATA%\Targem\StarConflict\mod_live_bots.lua`)
- **`cloud/data/default_platform_config.lua`**: `ReloadModLiveConfig()` перечитывает `mod_live_bots.lua` во время боя; cvars `sv_botsInTeam1/2`, `bot_preset_name`

### Связанные мод-разделы UI

| Файл | Маркер | Описание |
|--------|--------|----------|
| `data/ui/scripts/windows/gameplaycustomwnd.lua` | `GODMODE_MOD_LOBBY_V2` | Убран запрет на отключённые PvE-миссии, расширен комбобокс ботов (0..31), `GetCurrentSettings` применяет `_G.ModCfg` (dmg, resp, noresp) |
| `data/ui/scripts/work/gameobjects/chat.lua` | `GODMODE_MOD_CHAT_V2` | Чат-команды: `/ui`/`/panel` (открыть меню), `/god`, `/ship`, `/allybots`, `/enemybots`, `/teambots`, `/allyai`, `/enemyai`, `/teamai`, `/boss`, `/startboss`, `/pvp`, `/coop`, `/pve`, `/custom`, `/bots`, `/ai`, `/dmg`, `/resp`, `/ff`, `/bal`, `/noresp`, `/buff`, `/maps`, `/status` |
| `data/ui/scripts/work/uigamefuncs.lua` | `GODMODE_MOD_NAMES_V1` | `_modAiNames` — дружественные имена ИИ-пресетов для UI, переопределена `UI:AiPreset2Str` |
| `data/ui/uiresources.txt` | — | Ресурс `modpanelwnd.lua`, `resourceType "SCRIPT"`, `loadingGroups "APP_START"` |
| `data/gamedata/def/designersdefs.lua` | — | Строка 546: `sys.execscript('scripts/dummymenuadv.lua')` — ссылка на виртуальный скрипт меню |
| `cloud/data/default_platform_config.lua` | — | `ReloadModLiveConfig()`, cvars `sv_botsInTeam1/2`, `bot_preset_name` |
| `data/gamedata/mod_server_cfg.lua` | — | `PvE_Missions` (`disabled=false`, `min_players=1`, `allowed_ranks={1,17}`), `bossUnlock247`, оверрайды GameplayDef |
| `data/gamedata/shared/lobby_settings.lua` | — | `AvailableLobbySettings`: сняты блокировки `forbiddenOnLive` для PvE-рейдов |
