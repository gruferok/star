# UI и локализация (Star Conflict)

## Мод-меню GODMODE MOD PANEL v7.0–v7.2 (`data/ui/scripts/windows/modpanelwnd.lua`)

В репозитории реализована система игрового меню **GODMODE MOD PANEL v7.0–v7.2** (актуальное окно `860×674`, позиция `82, 47`, `72` кнопки и `9` заголовков без пересечений), подключаемая через `data/ui/uiresources.txt` как ресурс `SCRIPT` с группой загрузки `APP_START`.

### Головное окно меню — `UI.ModPanelWnd`

Окно переключается клавишей **[F9]** (как в ангаре, так и в бою/открытом космосе) и содержит 6 секций + футер:

| Секция | Содержание |
|--------|------------|
| **1. MODE GROUP & LAUNCH METHOD** | Выбор активной группы (`PvP`, `Coop`, `Practice`, `Brawl`, `PvE`, `Boss`), метод (`MM_QUEUE` / `CUSTOM_LOBBY` / `PRACTICE`), кнопка `START GROUP` |
| **2. PER-GROUP BOTS & AI PRESETS** | Раздельное число ботов (`Allies 0..15`, `Enemies 0..16`, `Team 0..11`), перебор пресетов ИИ (`Ally`/`Enemy`/`Team AI`), `APPLY LIVE NOW`, `Auto Live`, быстрые старты, бездрейфовый `Wave Scale`, `Random Boss` |
| **3. BRAWLS & CUSTOM / INSTANT MAPS** | `12` режимов потасовок + выбор карты (`Quick 10` / `All`) и режима боя (`Start Map`) |
| **4. BOSS BATTLES (24/7 UNLOCKED) & ARENA** | `10` валидных боссов и волновых рейдов (`pve_raid`, `pve_planetoidraid`, `Ice Belt T3..T5`, `Lumen`, `Planet War`, `Temple of Last Hope`), `Dreadnoughts (BZS)` (`UT_BFS`), `League` (`UT_ARENA`) |
| **5. ANY PvE MISSION & UNLIMITED BUFFS** | Полный каталог PvE (`GetPveMissions()`), бесконечные баффы атаки/защиты (+1 PvE Attack/Defense Buff) |
| **6. GOD MODE & SHIP CHARACTERISTICS** | Бессмертие только для кораблей игрока (`IsBotShipDef` фильтрует ботов/боссов; `undying`, `damageable=false`, `SetUndamageable`, временный `hull_regen=100000`, `sv_selfDamageCoef=0`) и множители (`hull_health`, `shield_max`, `energy_max`, `max_speed`, `damage_mul`, `OVERDRIVE x5`, `SHIP RESET`) |
| **FOOTER** | Живая сводка серверных дефолтов и группы, статус, `OPEN SPACE`, `Refresh Server Info`, `EXIT BATTLE -> Hangar` |

### Интеграция с существующим UI, работа в бою и поведение v7.2

- **Независимость от ангара (`UI.Root` + `UI.overlayWnds`)**: `UI.ModPanelWnd` не привязана к `HangarWnd.def.children`, зарегистрирована в `UI.overlayWnds` (`data/ui/scripts/work/uigamefuncs.lua`) и удерживается в Z-order выше `HudWnd`, `HangarWnd`, `DebriefingWnd` и `MenuWnd` (ниже `MsgBoxWnd`). При открытии чат прекращает захват ввода (`UI.Chat:StopInput()`). При входе и выходе с уровня (`F_OnEventStartLevel` / `F_OnEventEndLevel`) панель аккуратно отвязывается и сбрасывает авто-паузу.
- **Глобальная клавиша `[F9]`**: привязана в `data/gamedata/user_bindings.lua` (`modTogglePanel`, `controlMode = CONTROL_MODE_ALL` → `UI:OnModPanelToggleBind()` в `data/ui/scripts/public/uipublic.lua`), а также подстрахована в `UI:Update()` (`uigamefuncs.lua` → `UI.ModPanelWnd:OnGlobalFrame()`) с защитой от двойного срабатывания `_handledByBindThisFrame`. На `LoginWnd` и экранах загрузки открытие блокируется.
- **Пауза и фокус в бою**:
  - `UI.MenuWnd` (`data/ui/scripts/windows/menuwnd.lua`) содержит нативный пункт `"ModPanel"` (`GODMODE MOD PANEL [F9]`) в списках `main` и `Pause`, а также верхнюю кнопку `UI.ModBattlePauseBtn` в пауз-меню.
  - При вызове `F9` в полёте (`UI.HudWnd:IsOnScreen()`) автоматически открывается пауз-бэкдроп `Pause` для разблокировки курсора и ввода, а поверх него выводится `UI.ModPanelWnd`.
  - При закрытии (`CLOSE [ESC]`, `ESC`, `F9` или `UI:OnEscapeMenuBind()` / `UI.HudWnd:OnEscape()`) закрывается как сама панель (включая проброс `F_OnKeyboardKeyDown` от дочерних `Btn`), так и автоматически открытая пауза, после чего вызываются `UI.HudWnd:UpdateKeyboardFocus()` и `UI:ValidateKeyboardFocus()`. Пока панель открыта, `HudWnd:UpdateKeyboardFocus()` не перехватывает фокус.
- **`hangarwnd.lua`**: кнопка `UI.ModHangarOpenBtn` (`[F9] GODMODE MOD`, позиция `429,156`) показывается на рабочих вкладках ангара и корректно скрывается через `UnlinkFromParent()` на экранах предпросмотра.
- **Гарды запуска, персистентность и маршрутизация Арены/БЗС (v7.2)**:
  - `CheckCanStartQueue()` проверяет, что игрок не состоит в чужом отряде не-лидером (`Squad_IsInSquad()` / `Squad_IsLeader()`) и не находится в активной очереди ММ (`Queue_IsInQueue()`), защищая запуски и из панели, и из `chat.lua`.
  - `ModBtn_StartDread` и `ModBtn_StartLeague` передают `universe = true`, `universeType = UT_BFS / UT_ARENA`, `universe_bfs = 1 / universe_arena = 1`.
  - `LoadLiveConfig()` / `LoadLiveConfigFromString()` восстанавливает настройки `mod_live_bots.lua` при запуске клиента; `OnGlobalFrame()` автоматически применяет как `godMode`, так и неединичные множители характеристик корабля при старте боя.
  - `SaveLiveConfig()` записывает `data/gamedata/mod_live_bots.lua` (и `%LOCALAPPDATA%\Targem\StarConflict\mod_live_bots.lua`), а `cloud/data/default_platform_config.lua` (`ReloadModLiveConfig` / `ConfigureDediServerFlags`) применяет `sv_botsInTeam1/2`, `sv_botPresetAlly/Enemy/Team`, бездрейфовый `waveScale` и `randomBoss`.

### Связанные мод-разделы UI

| Файл | Маркер / Роль | Описание |
|------|---------------|----------|
| `data/ui/scripts/windows/gameplaycustomwnd.lua` | `GODMODE_MOD_LOBBY_V2` | Убран запрет на отключённые PvE-миссии, расширен комбобокс ботов (`0..31`), `GetCurrentSettings` применяет `_G.ModCfg` |
| `data/ui/scripts/work/gameobjects/chat.lua` | `GODMODE_MOD_CHAT_V3` | Чат-команды `/ui`, `/panel`, `/group`, `/live`, `/god`, `/ship`, `/allybots`, `/enemybots`, `/teambots`, `/allyai`, `/enemyai`, `/teamai`, `/boss`, `/startboss`, `/brawl`, `/pvp`, `/coop`, `/pve`, `/ow`, `/custom` (с `SaveLiveConfig()`), `/buff`, `/maps`, `/status`; гарды отряда/очереди |
| `data/ui/scripts/work/uigamefuncs.lua` | `GODMODE_MOD_NAMES_V1` | Дружественные имена ИИ-пресетов (`UI:AiPreset2Str`), `UI.overlayWnds`, Z-order, `UI:Update -> OnGlobalFrame()` и очистка на `StartLevel`/`EndLevel` |
| `data/ui/scripts/windows/menuwnd.lua` | — | Пункт `ModPanel` в `main`/`Pause`, `OnModPanel`, `F_OnAfterShowOnScreen` / `F_OnAfterHideFromScreen` |
| `data/ui/scripts/windows/hudwnd.lua` | — | Блокировка захвата фокуса HUD при открытой `ModPanelWnd`, обработка `ESC` |
| `data/gamedata/user_bindings.lua` | — | Глобальный бинд `modTogglePanel` на `f9` (`CONTROL_MODE_ALL`) |
| `data/ui/uiresources.txt` | — | Ресурс `modpanelwnd.lua`, `resourceType "SCRIPT"`, `loadingGroups "APP_START"` |
| `data/gamedata/mod_server_cfg.lua` | — | `PvE_Missions` (`disabled=false`, `min_players=1`, `allowed_ranks={1,17}`), `bossUnlock247`, оверрайды `GameplayDef` |
| `data/gamedata/shared/lobby_settings.lua` | — | `AvailableLobbySettings`: сняты блокировки `forbiddenOnLive = false` для PvE-рейдов (`pve_raid*`, `pve_planetoidraid`, `pve_temple_of_last_hope`) |

## Локализация

- **Ресурсы локалей (`data/ui/locale/`)**: каталог содержит `12` языковых директорий (`chinese`, `czech`, `english`, `french`, `german`, `hungarian`, `polish`, `portuguese`, `russian`, `spanish`, `turkish`, `ukrainian`); в каждой находятся `uiresources.txt` и `textures/textures.txt` с соответствующей группой загрузки (например, `"RUSSIAN"`, `"ENGLISH"`).
- **Системная локализация по умолчанию**: `sys_data/gamedata/locale_default.lua`.
- **Строки мода**: основные элементы `ModPanelWnd` имеют читаемый англоязычный/технический интерфейс в скрипте, а пункт главного/паузного меню использует `ItemName2Localized("ModPanel")` с фолбэком `"GODMODE MOD PANEL [F9]"` при отсутствии ключа `menu_ModPanel`; системные строки UI загружаются через `localize()` / `UI:GetStringForPlatform()`.


