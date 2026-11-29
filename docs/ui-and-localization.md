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


## Мод-меню GODMODE MOD PANEL v5.1 (data/ui/scripts/windows/modpanelwnd.lua)

В репозитории найдена кастомная система игрового меню — мод **«GODMODE MOD PANEL v5.1»**, подключаемая через `data/ui/uiresources.txt` как ресурс `SCRIPT` с группой загрузки `APP_START`.

### Головное окно меню — `UI.ModPanelWnd`

Окно (800x600, позиция 112,74) переключается клавишей **[F9]** и содержит три секции:

| Секция | Содержание |
|--------|------------|
| **INSTANT BATTLE** | Мгновенный бой: выбор карты, режима, числа ботов (0..31), кнопка `INSTANT START!` |
| **BOSS BATTLES (24/7 UNLOCKED) & ARENA** | Бои с боссами: Defiler (pve_raid), Leviathan (pve_planetoidraid), Ice Belt (Harvester, уровни T3/T4/T5), Dreadnoughts BZS, ARENA League |
| **PvE MISSIONS & UNLIMITED BUFFS** | PvE-миссии из списка, баффы атаки/защиты (+1 PvE Attack/Defense Buff), Open Space |

### Кнопки меню (`UI.ModBtn_*`)

| Кнопка | Назначение |
|--------|------------|
| `StartPvP` / `StartCoop` / `StartPractice` | Запуск PvP / Coop vs AI / Practice через матчмейкер |
| `BrawlPrev` / `BrawlVal` / `BrawlNext` / `StartBrawl` | Выбор и запуск режима потасовки |
| `BotsDec` / `BotsVal` / `BotsInc` | Счетчик ботов 0..31 |
| `StartInstant` | Мгновенный старт боя с выбранными параметрами |
| `InstMapPrev` / `InstMapVal` / `InstModeVal` / `InstModeNext` | Выбор карты и режима для мгновенного боя |
| `BossDefiler` / `BossPlanetoid` / `BossIce` / `BossIceTier` / `StartDread` / `StartLeague` | Запуск босс-боев и арены |
| `PvePrev` / `PveVal` / `PveNext` / `StartPvE` | Выбор и запуск PvE-миссии |
| `BuffAtk` / `BuffDef` | +1 бафф атаки / защиты PvE через `MasterServer_UnlimPveUpgradePlayerLevel` |
| `StartOW` | Открытый космос (`PrepareAndStartFreeSpace`) |
| `ShowSrvInfo` | Обновление серверной инфо (параметры MM) |
| `ExitBattle` | Выход из боя в ангару (`DoExitFight`) |
| `Close` | Закрыть панель |

### Списки данных меню

| Список | Содержание |
|--------|------------|
| `instMaps` | 10 карт: s1338_devilsjaw, s1420_ceres3_northmsite, s1420_ceres3_asteroidcity, s8256_thar_barrierdebris, s1338_pandora_dreadnwreck, s1338_pandora_anomaly, s1347_smallstation, pvp_fed_test_map, s1340_thar_alienruins, s8256_thar_lavastone |
| `brawls` | 12 режимов: GTDM (x3 Dmg), One Against All (FFA), Hunger Games (BR), Zombie/Infection, Three Teams DM, Capture the Base, Sentinel (Beacon Hunt), Close Distance, Autogen DM, Space Football, Paper Airplanes TDM, Paper Airplanes Control |
| `iceTiers` | 3 уровня: Ice Belt Tier T3 (Rank 7-9), T4 (Rank 10-12), T5 (Rank 13-17) |
| `GetInstModes()` | Режимы боя: Practice (Skirmish), Team Deathmatch, Domination (Control), Capture the Base, Beacons (Space Battle), King of the Hill, Detonation (Bomb) |

### Интеграция с существующим UI

- **`hangarwnd.lua`**: кнопка `UI.ModHangarOpenBtn` (`[F9] GODMODE MOD`, позиция 429,156) добавляется в ангаре при показе превью корабля
- **`UI.MenuWnd` (пауза)**: `InstallHooks()` добавляет `UI.ModBattlePauseBtn` в пауз-меню, синхронизирует открытие/закрытие панели
- **`UI.HudWnd`**: хук на `F_OnNewFrame` отслеживает клавишу **F9** в бою
- **`SaveLiveBots()`**: сохраняет число ботов в `data/gamedata/mod_live_bots.lua` (и `%LOCALAPPDATA%\Targem\StarConflict\mod_live_bots.lua`)

### Связанные мод-разделы UI

| Файл | Маркер | Описание |
|--------|--------|----------|
| `data/ui/scripts/windows/gameplaycustomwnd.lua` | `GODMODE_MOD_LOBBY_V2` | Убран запрет на отключённые PvE-миссии, расширен комбобокс ботов (0..31), `GetCurrentSettings` применяет `_G.ModCfg` (dmg, resp, noresp) |
| `data/ui/scripts/work/gameobjects/chat.lua` | `GODMODE_MOD_CHAT_V2` | Чат-команды: `/ui`/`/panel` (открыть меню), `/pvp`, `/coop`, `/pve`, `/custom`, `/bots`, `/ai`, `/dmg`, `/resp`, `/ff`, `/bal`, `/noresp`, `/buff`, `/maps`, `/status` |
| `data/ui/scripts/work/uigamefuncs.lua` | `GODMODE_MOD_NAMES_V1` | `_modAiNames` — дружественные имена ИИ-пресетов для UI, переопределена `UI:AiPreset2Str` |
| `data/ui/uiresources.txt` | — | Ресурс `modpanelwnd.lua`, `resourceType "SCRIPT"`, `loadingGroups "APP_START"` |
| `data/gamedata/def/designersdefs.lua` | — | Строка 546: `sys.execscript('scripts/dummymenuadv.lua')` — ссылка на виртуальный скрипт меню |
