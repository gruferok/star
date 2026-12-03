# GODMODE MOD v7.0–v7.2 — архитектура меню, ревью исправлений, карта `.bak` и патч-пакет

## Обзор

В репозитории реализована и доведена до версии **v7.2** система модификаций **GODMODE_MOD_***:

- `GODMODE MOD PANEL v7.0–v7.2` — переработанное безпересеченческое меню (`data/ui/scripts/windows/modpanelwnd.lua`)
- `GODMODE_MOD_CHAT_V3` — расширенные чат-команды с live-синхронизацией (`data/ui/scripts/work/gameobjects/chat.lua`)
- `GODMODE_MOD_SERVER_V7` — серверная синхронизация команд ботов, пресетов ИИ, волн PvE и рейдов (`cloud/data/default_platform_config.lua`, `data/gamedata/mod_server_cfg.lua`)
- `GODMODE_MOD_AI_V1` — пресеты интеллекта ИИ (`data/gamedata/shared/ai_settings.lua`)
- `GODMODE_MOD_LOBBY_V2` — настройки кастомного лобби (`data/ui/scripts/windows/gameplaycustomwnd.lua`)
- `GODMODE_MOD_NAMES_V1` — отображаемые названия ИИ-пресетов (`data/ui/scripts/work/uigamefuncs.lua`)

---

## Сводка модифицированных файлов

| # | Файл | Кодировка | Описание изменений |
|---|------|-----------|--------------------|
| 1 | `data/ui/scripts/windows/modpanelwnd.lua` | UTF-8 | **GODMODE MOD PANEL v7.0–v7.2**: окно 860×674 без пересечений (72 кнопки + 9 заголовков), 6 групп режимов, раздельные союзники/враги/команда, любой PvE и Босс (10 валидных ключей `PvE_Missions`), авто-восстановление `LoadLiveConfig`, исключение ботов/боссов из `ApplyShipStats`, бездрейфовый `waveScale`, гарды отряда/очереди `CheckCanStartQueue`, корректный `universeType` для БЗС/Арены |
| 2 | `data/ui/scripts/work/gameobjects/chat.lua` | UTF-8 | **GODMODE_MOD_CHAT_V3**: исправлен `/ship reset`, резолвер алиасов для `/allyai` `/enemyai` `/teamai`, добавлены `/group`, `/live`, `/ship overdrive`, проверки отряда/активной очереди и `SaveLiveConfig()` для `/custom` |
| 3 | `cloud/data/default_platform_config.lua` | UTF-8 | Удалён дубликат `ReloadModLiveConfig`, добавлена `loadModLiveFile` (захват возврата `dofile` и глобалов), `inferGroupFromQueueFlags` (все 12 потасовок), все 12 потасовок 24/7 в `BrawlManager_SetupSchedule`, `raidQueue.special.botsCount = 7`, бездрейфовая синхронизация `waveScale` и `randomBoss` в `applyModLiveCfg` |
| 4 | `data/gamedata/mod_server_cfg.lua` | UTF-8 | Поля по группам (`pvpAllyBots/EnemyBots/AllyAi/EnemyAi`, `coop*`, `practice*`, `brawl*`, `pveTeam*`, `bossTeam*`) в `_G.MOD_CFG` |
| 5 | `data/ui/scripts/windows/menuwnd.lua` | UTF-8 | Нативный пункт `"ModPanel"` (`GODMODE MOD PANEL [F9]`) в `main`/`Pause`, обработчики `OnModPanel`, `OnEscape`, `F_OnAfterShowOnScreen` / `F_OnAfterHideFromScreen` |
| 6 | `data/ui/scripts/work/uigamefuncs.lua` | UTF-8 | Регистрация `"UI.ModPanelWnd"` в `UI.overlayWnds`, Z-order поверх ангара/HUD/меню (ниже `MsgBoxWnd`), глобальный вызов `UI.ModPanelWnd:OnGlobalFrame()` из `UI:Update`, очистка панели при `F_OnEventStartLevel` и `F_OnEventEndLevel` |
| 7 | `data/ui/scripts/windows/hudwnd.lua` | UTF-8 | Защита от перехвата фокуса (`UpdateKeyboardFocus`) и закрытие панели по `OnEscape` в бою |
| 8 | `data/ui/scripts/windows/hangarwnd.lua` | CP1251 | Отвязка `UI.ModPanelWnd`/`UI.ModBattlePauseBtn` от `HangarWnd.def.children` и чистое `UnlinkFromParent()` для `ModHangarOpenBtn` |
| 9 | `data/ui/scripts/public/uipublic.lua` | CP1251 | `UI:OnModPanelToggleBind()` (вызов из `user_bindings.lua`) и закрытие `ModPanelWnd` в `UI:OnEscapeMenuBind()` |
| 10 | `data/gamedata/user_bindings.lua` | UTF-8 | Глобальный бинд `modTogglePanel` на клавишу `f9` (`CONTROL_MODE_ALL`) |
| 11 | `Mod_Configurator.ps1` | UTF-8 | Консольный конфигуратор синхронизирован со схемой `v7.0–v7.2` (`allyBots/enemyBots/teamBots`) |
| 12 | `tests/test_04_mods_and_gameplay.lua` | UTF-8 | Полный набор L4-тестов `v7.0–v7.2` (`35` проверок): геометрия `860×674`, валидация боссов, боевая интеграция `F9`/`ESC`/фокуса, исключение ботов из бафов игрока, гарды отряда/очереди, `LoadLiveConfig` и бездрейфовый `waveScale` |
| 13 | `patches/` (`GODMODE_MOD_v7.2.patch`, `Apply_Godmode_Patch.ps1`) | UTF-8 | Единый унифицированный патч (по всем `.bak`-парам) и PowerShell-установщик патча вместе с новыми модулями и документацией |

---

## Полная карта `19` резервных копий `.bak` и оверрайдов базы

Помимо UI-панели и серверной синхронизации (`v7.0–v7.2`), в репозитории присутствуют `19` пар `файл` + `файл.bak` (проверяются в `test_04_mods_and_gameplay.lua`):

| Категория | Файлы с `.bak` | Внесённые изменения относительно `.bak` |
|-----------|----------------|----------------------------------------|
| **Подключение `mod_server_cfg.lua`** | `data/gamedata/gameplaysettings.lua`, `data/gamedata/shared/pve_missions/base.lua` | Добавлен `sys.execscript('gamedata/mod_server_cfg.lua')` для применения параметров боя и PvE/рейдов |
| **ИИ ботов и серверные очереди** | `data/gamedata/shared/ai_settings.lua`, `cloud/data/default_platform_config.lua` | Добавлены пресеты `Mod_*`, `mm_botsCount = 11`, потасовки 24/7, `raidQueue.botsCount = 7`, `ReloadModLiveConfig` и `applyModLiveCfg` |
| **Лобби и допуск рейдов** | `data/ui/scripts/windows/gameplaycustomwnd.lua`, `cloud/data/aux_limits.xml` | Сняты запреты `forbiddenOnLive` для PvE-рейдов (`pve_raid*`, `pve_planetoidraid`, `pve_temple_of_last_hope`), расширен выбор ботов `0..31` |
| **Интерфейс, чат и ресурсы** | `data/ui/scripts/windows/hangarwnd.lua`, `hudwnd.lua`, `data/ui/scripts/work/gameobjects/chat.lua`, `uigamefuncs.lua`, `data/ui/uiresources.txt` | Интеграция `ModPanelWnd`, кнопка ангара, фокус/ESC в бою, `GODMODE_MOD_CHAT_V3`, `UI.overlayWnds` |
| **Разблокировка косметики и титулов** | `data/gamedata/shared/vessel_custom_elements.lua`, `vessel_materials.lua`, `vessel_mpresets.lua`, `vessel_stickers.lua`, `cloud/data/vessel_custom_elements.xml`, `clan_emblems.xml`, `stickers.xml`, `titles.xml` | Открыта покупка/использование декора, покрасок, наклеек, эмблем и бессрочных титулов (`cant_be_bought = false`, `goldCost = 0`, `durationInHours = 0`) |

---

## Результаты код-ревью v6.0 → v7.2 (исправленные дефекты)

| # | Критичность | Дефект | Исправление |
|---|-------------|--------|-------------|
| 1 | Critical | В `ModPanelWnd.def.children` присутствовали `ModBtn_StartPvP`, `ModBtn_StartCoop`, `ModBtn_StartPractice`, но сами кнопки никогда не создавались (`nil`) | Все 72 кнопки (`ModBtn_*`) и 9 меток (`ModLbl_*`) реально инстанцированы и зарегистрированы |
| 2 | Critical | Множественные наложения прямоугольников UI (`ModLbl_BotsSec`, `BossPlanetoid` ↔ `BossIce`, `StartInstant` ↔ `Ship*`, `ModLbl_SrvInfo` ↔ футер) | Новая чистая сетка `860×674` (шаг строк 32 px), проверено геометрическим юнит-тестом (0 пересечений) |
| 3 | Critical | Панель была привязана к `HangarWnd.def.children`, поздние monkey-patch хуки на `HudWnd:F_OnNewFrame` и несуществующий `MenuWnd:F_OnBeforeHideFromScreen` не срабатывали в бою | Независимая регистрация на `UI.Root` и в `UI.overlayWnds`, глобальный бинд `f9` (`CONTROL_MODE_ALL`) + `UI:Update -> OnGlobalFrame()`, нативный пункт `ModPanel` в `UI.MenuWnd`, правильный `F_OnAfterHideFromScreen` |
| 4 | Critical | Нерабочий `ESC` и потеря фокуса в бою: `WS_REDIRECT_ACTIVATION_TO_CHILDREN` отдавал фокус кнопкам без `F_OnKeyboardKeyDown`, а `HudWnd` мог забирать фокус/курсор | Прямой фокус на `ModPanelWnd` (`activationOrder=0`), проброс `F_OnKeyboardKeyDown` на дочерних `Btn`, закрытие через `OnEscapeMenuBind` / `HudWnd:OnEscape` / `MenuWnd:OnEscape` и восстановление `HudWnd:UpdateKeyboardFocus()` |
| 5 | Critical | `ApplyShipStats` не изменял реальные поля `SpaceShip` (`hull_health`, `shield_max`, `energy_max`, `damage_mul`), а `ApplyGodMode` не вызывал консольную команду `undying` | Масштабируются реальные поля дефов (`hull_health`, `shield_max`, `energy_max`, `max_speed`, `damage_mul`, `damageable`), при входе/активации в бою безопасно переключается `sys.concmd("undying")` |
| 6 | Critical | `SaveLiveConfig()` писал только `return { ... }` без присваивания `_G.MOD_LIVE_BOTS` / `_G.MOD_LIVE_CFG`, а сервер игнорировал возврат `dofile` | `SerializeLiveConfig()` устанавливает и глобалы, и `return { ... }`; `loadModLiveFile()` на сервере принимает оба варианта |
| 7 | High | В `bossList` присутствовали несуществующие ключи, а 6 из 12 потасовок не были включены в `BrawlManager_SetupSchedule`, `inferGroupFromQueueFlags` и `/brawl` | Все 10 записей `bossList` используют реальные ключи `PvE_Missions` + `isRaid`; все 12 потасовок открыты 24/7 и передаются с `{ brawl = 1, [br.key] = 1 }` |
| 8 | High | `coop.allyAi` и `practice.allyAi` имели пустую строку `""`; `applyModLiveCfg` игнорировал `coop`/`practice`/`brawl`/`boss` и `allyAi`/`enemyAi`/`teamAi` | Непустые пресеты по умолчанию для всех 6 групп; сервер применяет `sv_botsInTeam1`, `sv_botsInTeam2`, `sv_botPresetAlly/Enemy/Team`, `sv_forceBotTeams = 1` |
| 9 | Medium | Дубликат `ReloadModLiveConfig` в `default_platform_config.lua`; `/ship reset` в `chat.lua` требовал `<mult>`, `/allyai` не резолвил алиасы | Дубликат удалён; `/ship reset` и `/ship overdrive` работают напрямую; `ResolveAi` работает для всех команд ИИ |
| 10 | Critical | `ApplyShipStats()` применял бессмертие и множители ко ВСЕМ таблицам `SpaceShip`, включая вражеских ботов (`ship4bot = true`) и PvE-боссов (`pve_ship_level`), а `Ship_Base.hull_regen = 0` оставался `0` в God Mode | Добавлен фильтр `IsBotShipDef(name, def)` в `GetSpaceShipList` и `ApplyShipStats`; при активном God Mode кораблям с `hull_regen = 0` выдаётся временный реген `100000` с точным откатом до `0` при сбросе |
| 11 | High | `ModBtn_StartDread` и `ModBtn_StartLeague` не передавали `universeType` (`UT_BFS`/`UT_ARENA`), из-за чего `HangarWnd`/`DebriefingWnd` путали Арену с БЗС; отсутствовала проверка роли лидера отряда и активной очереди ММ | Передаются `universe = true`, `universeType = UT_BFS / UT_ARENA`, `universe_bfs = 1` / `universe_arena = 1`; `CheckCanStartQueue()` защищает запуски в `ModPanelWnd` и `chat.lua` |
| 12 | High | Настройки `mod_live_bots.lua` не восстанавливались при перезапуске клиента, `waveScale` и `randomBoss` не синхронизировались в серверном `applyModLiveCfg` и могли дрейфовать | Добавлена песочница `LoadLiveConfig()` / `LoadLiveConfigFromString()` при загрузке `ModPanelWnd`, автоприменение не-God множителей в `OnGlobalFrame()`, бездрейфовое масштабирование волн PvE (`_orig_count`) на клиенте и сервере, а также очистка панели в `F_OnEventStartLevel` / `F_OnEventEndLevel` |

---

## Функциональная архитектура GODMODE MOD PANEL v7.0–v7.2

### 1. Интеграция в ангаре и в бою

1. **Глобальный вызов `[F9]`**: привязан в `data/gamedata/user_bindings.lua` (`modTogglePanel`, `CONTROL_MODE_ALL` → `UI:OnModPanelToggleBind()` в `uipublic.lua`), а также дублируется опросом `UI.ModPanelWnd:OnGlobalFrame()` из `UI:Update` (`uigamefuncs.lua`) с защитой `_handledByBindThisFrame` от двойного переключения в одном кадре. Блокируется на экранах `LoginWnd` и `LoadingScreen_*`.
2. **Работа в бою (`Toggle` / `OpenPanel` / `ClosePanel`)**:
   - При нажатии `F9` в полёте (`UI.HudWnd:IsOnScreen()`) панель автоматически открывает пауз-бэкдроп `UI.MenuWnd("Pause")` (для гарантированной разблокировки курсора мыши и паузы ввода) и поднимает `UI.ModPanelWnd` поверх него через `UI.Root:MoveChildBefore(..., firstMsgBox)` / `MoveChildToLastPosition`.
   - В меню паузы (`ESC`) также доступны нативный пункт списка **`GODMODE MOD PANEL [F9]`** (`UI.MenuWnd.items.Pause` → `OnModPanel()`) и верхняя кнопка `UI.ModBattlePauseBtn`.
   - При закрытии (`CLOSE [ESC]`, `ESC` с панели или любой кнопки, `F9` или `UI:OnEscapeMenuBind()`) панель отвязывается, закрывает автоматически открытую паузу (если открывалась через `F9` в полёте) и вызывает `UI.HudWnd:UpdateKeyboardFocus()` + `UI:ValidateKeyboardFocus()`.
3. **Z-order и фокус**: `"UI.ModPanelWnd"` включён в `UI.overlayWnds`, поэтому при открытии автоматически останавливает ввод в чат (`UI.Chat:StopInput()`) и держится поверх `HudWnd`, `HangarWnd`, `DebriefingWnd` и `MenuWnd`, но ниже `MsgBoxWnd`. `UI.HudWnd:UpdateKeyboardFocus()` пропускает захват фокуса на HUD, пока `ModPanelWnd` открыта.

### 2. Группы режимов, количество ботов и интеллект ИИ

| Группа | Конфигурируемые боты | Лимиты | Пресеты ИИ |
|--------|-----------------------|--------|------------|
| `pvp` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `coop` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `practice` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `brawl` | `allyBots` + `enemyBots` | Союзники `0..15`, Враги `0..16` | `allyAi` и `enemyAi` |
| `pve` | `teamBots` (союзная команда) | Команда `0..11` | `teamAi` (союзники) и `enemyAi` (волны/боты) |
| `boss` | `teamBots` (союзная команда) | Команда `0..11` | `teamAi` (союзники) и `enemyAi` (охрана/волны) |

Доступные ИИ-пресеты (`AI_PRESETS`): `Mod_Targets`, `Mod_Smart_T3`, `Mod_Smart_T5`, `Mod_Nightmare_TX`, `BotsPortal_T5`, `BotsBZS_T3`, `BotsBZS_T4`, `BotsBZS_T5`, `BotsT1..T5`, `BotsTX`, `BotsT5X_H`, `Easy`, `Medium`, `Hard`, `Harder`, `Harder_AID`, `Default`.

### 3. Любые PvE-карты, Потасовки и Боссы (24/7)

- **Каталог PvE**: `GetPveMissions()` динамически собирает все миссии из `_G.PvE_Missions` (исключая `TestMission`) и `AvailableLobbySettings` (`pve.*`).
- **Потасовки (12 режимов)**: все 12 режимов (`gtdm`, `one_against_all`, `hunger_games`, `zombie`, `three_teams_dm`, `capture_the_base`, `sentinel`, `close_distance`, `autogen_dm`, `football`, `atdm`, `april_control`) разблокированы 24/7 в `BrawlManager_SetupSchedule`, распознаются в `inferGroupFromQueueFlags` и запускаются из UI и `/brawl` с `{ brawl = 1, [key] = 1 }`.
- **Боссы (`bossList`, 10 миссий)**: `pve_raid`, `pve_planetoidraid`, `pve_raid_waterharvest_t3/t4/t5`, `nalnifan_lumen_waves_T1/T5`, `planet_war_waves_T1/T5`, `pve_temple_of_last_hope` с маршрутизацией `pve_raid=1` / `pve=1`.
- **Карты мгновенного боя**: переключатель `Map Pool: Quick (10) / All (...)` позволяет запускать как 10 быстрых арен, так и полный каталог карт `GetAllMaps()` через `MM_QUEUE`, `CUSTOM_LOBBY` или `PRACTICE`.

### 4. Live-режим во время боя

1. Кнопка **APPLY LIVE NOW** (`ModBtn_ApplyLive`), чат-команда `/live`, либо автоматическое применение при **Auto Live: ON** и при входе в бой (`OnGlobalFrame`).
2. `ApplyLiveBattleSettings()`:
   - Записывает `data/gamedata/mod_live_bots.lua` и `%LOCALAPPDATA%\Targem\StarConflict\mod_live_bots.lua` с `_G.MOD_LIVE_BOTS`, `_G.MOD_LIVE_CFG` и `return { ... }`.
   - Устанавливает консольные переменные движка через `SetCvarValue` и `sys.concmd`: `sv_numBots`, `sv_botsInTeam1`, `sv_botsInTeam2`, `sv_forceBotTeams`, `bot_preset_name`, `sv_shipWeaponDamageCoef`.
   - Вызывает `_G.ReloadModLiveConfig()`, которая на сервере читает файл через `loadModLiveFile` и распределяет команды/пресеты через `applyModLiveCfg(cfg, queueFlags)`.
   - Обновляет `bRandomBoss` в `PvE_Missions` в памяти.

### 5. Бессмертие (God Mode) и характеристики корабля

- **God Mode (`ApplyGodMode`)**: выставляет `net_allowCheats 1`, `sv_selfDamageCoef = 0`, `sv_teammateDamageCoef = 0`, переключает движковую команду `sys.concmd("undying")` в бою (с защитой `_undyingConCmdActive`), выставляет `damageable = false` в дефах кораблей, вызывает `SetUndamageable(true)` / `ActionSetUndamageable(true)` и масштабирует корпус/щит в `_G.Def` на `1e7`. Если God Mode включён в ангаре, `OnGlobalFrame()` автоматически активирует его при входе в бой.
- **Множители корабля (`ApplyShipStats`)**: `Hull`, `Shield`, `Dmg`, `Speed`, `Energy` (`0.5x .. 10.0x`) масштабируют реальные поля дефов `SpaceShip` (`hull_health`, `hull_regen`, `shield_max`, `shield_regen`, `energy_max`, `energy_regen`, `max_speed`, `acceleration`, `max_rearspeed`, `max_xspeed`, `max_yspeed`, `damage_mul`, плюс совместимые поля `health`/`hull`/`shield`/`speed`/`energy`), хранят исходные базовые значения в `_orig_*` (без дрейфа при повторных вызовах), а также обновляют `sv_shipWeaponDamageCoef`, `sv_moduleDamageCoef` и `GameplayDef[*].global_damage_coef`.
- **Быстрый пресет `OVERDRIVE (x5 ALL)`** и полный сброс **`SHIP RESET (1.0x)`** (`ResetShipStats`).

### 6. Чат-команды (`GODMODE_MOD_CHAT_V3`)

| Команда | Назначение |
|---------|------------|
| `/ui` или `/panel` | Открыть/закрыть окно меню `[F9]` (в ангаре и в бою) |
| `/group <pvp\|coop\|practice\|brawl\|pve\|boss>` | Выбрать активную группу режимов |
| `/allybots <0..15>`, `/enemybots <0..16>`, `/teambots <0..11>` | Настроить число ботов по командам + Live sync |
| `/allyai <preset>`, `/enemyai <preset>`, `/teamai <preset>` | Настроить пресет ИИ (поддерживает алиасы `targets`, `t3`, `t5`, `nightmare`, `portal`, `bzs5`) |
| `/live` | Применить текущие настройки ботов и ИИ в активном бою |
| `/god [0\|1]` | Включить/выключить или переключить бессмертие |
| `/ship <hull\|shield\|dmg\|speed\|energy\|overdrive\|reset> [mult]` | Изменить множители корабля или сбросить их |
| `/boss <list\|num\|name>`, `/startboss [num\|name]` | Показать/выбрать/запустить любого босса |
| `/brawl [num\|name]`, `/pve [list\|num\|name]`, `/pvp`, `/coop`, `/ow`, `/custom` | Быстрый запуск режимов (для `/brawl` — любого из 12 режимов) |
| `/buff <1\|2>`, `/status`, `/maps`, `/modhelp` | Баффы PvE, статус и справка |

---

## Патч-пакет и инструменты настройки

- **Единый патч**: `patches/GODMODE_MOD_v7.2.patch` — унифицированный diff изменений (из `.bak` в актуальную версию, плюс оверлейные файлы и актуальная документация `docs/`). Доступен также для скачивания через веб-конфигуратор (`/api/export/patch`).
- **Установщик для Windows**: `patches/Apply_Godmode_Patch.ps1` — создаёт отсутствующие `.bak`-бэкапы и накатывает файлы мода, конфигурации, тесты и документацию в целевую папку игры (`-TargetRoot`), а также запускает `Mod_Configurator.ps1 -ApplyOnly`.
- **Веб-конфигуратор**: `server.ts` + `src/components/ModConfigView.tsx` (порт `3000`) — редактирует `data/gamedata/mod_server_cfg.lua`, синхронизирует `cloud/data/default_platform_config.lua` и позволяет выгружать конфиги и `.patch`.

---

## Проверка юнит-тестами

```bash
./tools/luajit/luajit tests/run_all.lua
```

Набор тестов L1–L4 (`56` проверок) проверяет:
- парсинг и кодировки всех `924` `.lua`-файлов (`655` UTF-8, `269` CP1251, `test_01_syntax.lua`);
- целостность `26 140` `Def`, `7 660` `Spell`, `30` `GameplayDef`, `397` `AccountAura` (`test_02_defs_and_inheritance.lua`);
- серверную конфигурацию `default_platform_config.lua` и очереди ММ (`73` `cvars`, `test_03_server_and_mm.lua`);
- все функции `ModPanelWnd v7.0–v7.2`, `19` резервных копий `.bak`, геометрию `860×674` (0 наложений), интеграцию в бой/Pause/F9/ESC/фокус, фильтрацию ботов/боссов в `ApplyShipStats`, гарды отряда и очереди, `LoadLiveConfig` round-trip, бездрейфовый `waveScale`, `12` потасовок и `10` боссов (`test_04_mods_and_gameplay.lua`).

