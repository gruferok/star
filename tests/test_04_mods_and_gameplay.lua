--[[
================================================================================
tests/test_04_mods_and_gameplay.lua  (L4 — Gameplay Settings & Mod Overrides)
================================================================================
Проверка структуры GameplayDef (gameplaysettings.lua) и применения оверрайдов
из mod_server_cfg.lua, а также полного набора тестов GODMODE MOD PANEL v6.0.

Требует: tests/harness/engine_mock.lua (LuaJIT)
================================================================================
--]]

local mock = require("tests.harness.engine_mock")
local ROOT = "./"

local ok, err = mock.load_chain()
local env = mock.env()

case("L4: цепочка загружена (GameplayDef доступен)", function()
    check(ok == true, "загрузка цепочки не удалась: " .. tostring(err))
end)

case("L4: GameplayDef содержит режим SPACE_BATTLE", function()
    local g = env.GameplayDef[env.ai.Gameplay.SPACE_BATTLE]
    check(type(g) == "table", "GameplayDef[SPACE_BATTLE] не таблица")
    check(type(g.exp_reward_win) == "number", "exp_reward_win не число: " .. tostring(g.exp_reward_win))
end)

case("L4: GameplayDef содержит несколько режимов (ai.Gameplay.* distinct)", function()
    local count = 0
    for _ in pairs(env.GameplayDef) do count = count + 1 end
    check(count >= 30, "GameplayDef режимов: " .. count)
end)

-- Применение оверрайдов mod_server_cfg.lua.
rawset(env._G, "MOD_CFG", nil)
rawset(env._G, "_modCfgAppliedGameplay", nil)
rawset(env._G, "_modCfgAppliedPve", nil)
local mod_ok, mod_err = mock.load_file("gamedata/mod_server_cfg.lua")

case("L4: mod_server_cfg.lua загружается без ошибок", function()
    check(mod_ok == true, "mod_server_cfg.lua не загрузился: " .. tostring(mod_err))
end)

case("L4: оверрайд длительности боя (pvpDuration = 720)", function()
    local g = env.GameplayDef[env.ai.Gameplay.SPACE_BATTLE]
    check(g.game_duration == 720, "game_duration = " .. tostring(g.game_duration) .. ", ожидалось 720")
end)

case("L4: оверрайд времени респауна (pvpRespawnSec = 3)", function()
    local g = env.GameplayDef[env.ai.Gameplay.SPACE_BATTLE]
    check(g.spawn_time_penalty_per_death == 3, "spawn_time_penalty_per_death = " .. tostring(g.spawn_time_penalty_per_death))
end)

case("L4: оверрайд ботов (add_bots_delay_arcade = 1 применён к режимам)", function()
    local g = env.GameplayDef[env.ai.Gameplay.SPACE_BATTLE]
    check(g.add_bots_delay_arcade == 1, "add_bots_delay_arcade = " .. tostring(g.add_bots_delay_arcade))
end)

-- Наличие .bak-файлов для модифицированных файлов.
local bak_files = {
    "data/gamedata/gameplaysettings.lua.bak",
    "data/gamedata/shared/ai_settings.lua.bak",
    "data/gamedata/shared/pve_missions/base.lua.bak",
    "data/gamedata/shared/vessel_custom_elements.lua.bak",
    "data/gamedata/shared/vessel_materials.lua.bak",
    "data/gamedata/shared/vessel_mpresets.lua.bak",
    "data/gamedata/shared/vessel_stickers.lua.bak",
    "data/ui/scripts/windows/gameplaycustomwnd.lua.bak",
    "data/ui/scripts/windows/hangarwnd.lua.bak",
    "data/ui/scripts/windows/hudwnd.lua.bak",
    "data/ui/scripts/work/gameobjects/chat.lua.bak",
    "data/ui/scripts/work/uigamefuncs.lua.bak",
    "data/ui/uiresources.txt.bak",
    "cloud/data/aux_limits.xml.bak",
    "cloud/data/clan_emblems.xml.bak",
    "cloud/data/default_platform_config.lua.bak",
    "cloud/data/stickers.xml.bak",
    "cloud/data/titles.xml.bak",
    "cloud/data/vessel_custom_elements.xml.bak",
}

local missing_bak = {}
for _, bak in ipairs(bak_files) do
    local f = io.open(ROOT .. bak, "r")
    if not f then missing_bak[#missing_bak + 1] = bak else f:close() end
end

case("L4: все 19 .bak-файлов присутствуют на диске", function()
    check(#missing_bak == 0, "отсутствуют .bak: " .. table.concat(missing_bak, ", "))
end)

print(string.format("  L4 info: GameplayDef modes=%d mod_loaded=%s missing_bak=%d",
    mock.count(env.GameplayDef), tostring(mod_ok), #missing_bak))

-- ============================================================================
-- L4: ГОДМОД-ПАНЕЛЬ v7.0 — комплексные тесты modpanelwnd.lua, chat.lua, server sync
-- ============================================================================

-- Загружаем реальную базу PvE-миссий для валидации bossList и GetPveMissions()
mock.load_file("gamedata/shared/pve_missions/base.lua")
local panel_ok, panel_err = mock.load_file("ui/scripts/windows/modpanelwnd.lua")

case("L4 v7.0: modpanelwnd.lua загружается без ошибок", function()
    check(panel_ok == true, "modpanelwnd.lua не загрузился: " .. tostring(panel_err))
end)

local expected_btns = {
    "ModBtn_Close","ModBtn_StartPvP","ModBtn_StartCoop","ModBtn_StartPractice",
    "ModBtn_GroupPvp","ModBtn_GroupCoop","ModBtn_GroupPractice","ModBtn_GroupBrawl",
    "ModBtn_GroupPve","ModBtn_GroupBoss","ModBtn_StartMethod","ModBtn_StartGroup",
    "ModBtn_ApplyLive","ModBtn_LiveAuto",
    "ModBtn_AllyBotsDec","ModBtn_AllyBotsVal","ModBtn_AllyBotsInc",
    "ModBtn_AllyAiPrev","ModBtn_AllyAiVal","ModBtn_AllyAiNext",
    "ModBtn_EnemyBotsDec","ModBtn_EnemyBotsVal","ModBtn_EnemyBotsInc",
    "ModBtn_EnemyAiPrev","ModBtn_EnemyAiVal","ModBtn_EnemyAiNext",
    "ModBtn_TeamBotsDec","ModBtn_TeamBotsVal","ModBtn_TeamBotsInc",
    "ModBtn_TeamAiPrev","ModBtn_TeamAiVal","ModBtn_TeamAiNext",
    "ModBtn_WaveScale","ModBtn_RandomBoss",
    "ModBtn_BrawlPrev","ModBtn_BrawlVal","ModBtn_BrawlNext","ModBtn_StartBrawl",
    "ModBtn_InstMapPrev","ModBtn_InstMapVal","ModBtn_InstMapNext",
    "ModBtn_InstModeVal","ModBtn_InstModeNext","ModBtn_StartInstant",
    "ModBtn_BossPrev","ModBtn_BossVal","ModBtn_BossNext","ModBtn_StartBoss",
    "ModBtn_BossDefiler","ModBtn_BossPlanetoid","ModBtn_BossIce","ModBtn_BossIceTier",
    "ModBtn_StartDread","ModBtn_StartLeague","ModBtn_MapCatalog",
    "ModBtn_PvePrev","ModBtn_PveVal","ModBtn_PveNext","ModBtn_StartPvE",
    "ModBtn_BuffAtk","ModBtn_BuffDef",
    "ModBtn_GodMode","ModBtn_ShipHullVal","ModBtn_ShipShieldVal","ModBtn_ShipDmgVal",
    "ModBtn_ShipSpeedVal","ModBtn_ShipEnergyVal","ModBtn_ShipPresetGod","ModBtn_ShipReset",
    "ModBtn_StartOW","ModBtn_ShowSrvInfo","ModBtn_ExitBattle",
}

local expected_lbls = {
    "ModLbl_Title","ModLbl_GroupSec","ModLbl_BotsSec","ModLbl_BrawlMapSec",
    "ModLbl_BossSec","ModLbl_PveSec","ModLbl_ShipSec","ModLbl_SrvInfo","ModLbl_Status"
}

local children_ok, missing_children = false, {}
do
    local def = env.UI.ModPanelWnd and env.UI.ModPanelWnd.def
    local ch = def and def.children
    local have = {}
    if type(ch) == "table" then
        for _, n in ipairs(ch) do
            have[n:gsub("^UI%.", "")] = true
        end
    end
    for _, e in ipairs(expected_btns) do
        if not have[e] then table.insert(missing_children, e) end
    end
    for _, l in ipairs(expected_lbls) do
        if not have[l] then table.insert(missing_children, l) end
    end
    children_ok = (#missing_children == 0)
end

case("L4 v7.0: UI.ModPanelWnd.def содержит все кнопки (" .. #expected_btns .. ") и заголовки (" .. #expected_lbls .. ")", function()
    check(type(env.UI.ModPanelWnd) == "table", "UI.ModPanelWnd не таблица")
    check(type(env.UI.ModPanelWnd.def) == "table", "UI.ModPanelWnd.def не таблица")
    check(children_ok, "в children окна нет элементов: " .. table.concat(missing_children, ", "))
end)

local btns_ok, missing_btns = true, {}
for _, bn in ipairs(expected_btns) do
    local b = env.UI[bn]
    if type(b) ~= "table" then btns_ok = false; table.insert(missing_btns, bn) end
end

case("L4 v7.0: все " .. #expected_btns .. " кнопок UI.ModBtn_* реально инстанцированы", function()
    check(btns_ok, "отсутствуют или не таблицы: " .. table.concat(missing_btns, ", "))
end)

case("L4 v7.0: геометрия UI (860x674) — нет пересечений (overlaps) и выхода за границы", function()
    local W, H = 860, 674
    local rects = {}
    local function add_rect(name, obj)
        if type(obj) == "table" and type(obj._x) == "number" and type(obj._y) == "number"
           and type(obj._w) == "number" and type(obj._h) == "number" then
            table.insert(rects, { name = name, x = obj._x, y = obj._y, w = obj._w, h = obj._h })
        end
    end
    for _, bn in ipairs(expected_btns) do add_rect(bn, env.UI[bn]) end
    for _, ln in ipairs(expected_lbls) do add_rect(ln, env.UI[ln]) end

    check(#rects == #expected_btns + #expected_lbls, "проверено прямоугольников: " .. #rects)
    for _, r in ipairs(rects) do
        check(r.x >= 0 and r.y >= 0 and (r.x + r.w) <= W and (r.y + r.h) <= H,
            string.format("%s (%d,%d,%d,%d) выходит за границы %dx%d", r.name, r.x, r.y, r.w, r.h, W, H))
    end
    for i = 1, #rects do
        for j = i + 1, #rects do
            local a, b = rects[i], rects[j]
            local ix = (a.x < b.x + b.w) and (a.x + a.w > b.x)
            local iy = (a.y < b.y + b.h) and (a.y + a.h > b.y)
            check(not (ix and iy),
                string.format("ПЕРЕСЕЧЕНИЕ %s (%d,%d,%dx%d) и %s (%d,%d,%dx%d)",
                    a.name, a.x, a.y, a.w, a.h, b.name, b.x, b.y, b.w, b.h))
        end
    end
end)

-- патчим отсутствующие в моке методы окон/меток и UI-заглушки запуска
for _, bn in ipairs(expected_btns) do
    local b = env.UI[bn]
    if type(b) == "table" then
        b.SetText = b.SetText or function() end
        b.SetColor = b.SetColor or function() end
        b.SetBgColor = b.SetBgColor or function() end
        b.SetWidth = b.SetWidth or function() end
        b.SetHeight = b.SetHeight or function() end
        b.SetPos = b.SetPos or function() end
        b.SetLabel = b.SetLabel or function() end
    end
end
for _, ln in ipairs(expected_lbls) do
    local l = env.UI[ln]
    if type(l) == "table" then l.SetText = l.SetText or function() end end
end
env.UI.ModPanelWnd.IsOnScreen = env.UI.ModPanelWnd.IsOnScreen or function() return false end
env.UI.ModPanelWnd.UnlinkFromParent = env.UI.ModPanelWnd.UnlinkFromParent or function() end
env.UI.ModPanelWnd.SetText = env.UI.ModPanelWnd.SetText or function() end

local lastQueueCall, lastPracticeCall, lastLobbyCall = nil, nil, nil
env.UI.GetGameRegion = function() return "eu" end
env.UI.GameplayWnd = env.UI.GameplayWnd or {}
env.UI.GameplayWnd.SetGameplay = function(_, cfg) lastQueueCall = cfg end
env.UI.GameplayWnd.StartMatchMaking = function() end
env.UI.GameplayWnd.PrepareAndStartArcade = function() lastQueueCall = { mmParams = { arcade = 1 } } end
env.UI.GameplayWnd.PrepareAndStartFreeSpace = function() lastQueueCall = { mmParams = { openspace = 1 } } end
env.UI.LaunchSinglePractice = function(_, flag, mapName, modeId, bots)
    lastPracticeCall = { flag = flag, map = mapName, mode = modeId, bots = bots }
end
env._G.MasterServer_LobbyCreate = function(settings)
    lastLobbyCall = settings
    return 101
end

case("L4 v7.0: instMaps (10), brawls (12), iceTiers (3) валидны", function()
    check(type(env.UI.ModPanelWnd.instMaps) == "table" and #env.UI.ModPanelWnd.instMaps == 10, "instMaps != 10")
    check(type(env.UI.ModPanelWnd.brawls) == "table" and #env.UI.ModPanelWnd.brawls == 12, "brawls != 12")
    check(type(env.UI.ModPanelWnd.iceTiers) == "table" and #env.UI.ModPanelWnd.iceTiers == 3, "iceTiers != 3")
end)

case("L4 v7.0: bossList (10 боссов) — КАЖДЫЙ mission существует в реальном PvE_Missions", function()
    local bl = env.UI.ModPanelWnd.bossList
    check(type(bl) == "table" and #bl == 10, "ожидалось 10 боссов, получено " .. tostring(bl and #bl))
    check(type(env._G.PvE_Missions) == "table", "PvE_Missions не загружена")
    for _, b in ipairs(bl) do
        check(type(b.key) == "string" and type(b.label) == "string" and type(b.mission) == "string",
            "некорректная запись bossList")
        check(type(env._G.PvE_Missions[b.mission]) == "table",
            "НЕСУЩЕСТВУЮЩАЯ миссия босса: " .. tostring(b.mission))
    end
end)

case("L4 v7.0: GetPveMissions() и GetAllMaps() возвращают полный каталог", function()
    local pves = env.UI.ModPanelWnd:GetPveMissions()
    local maps = env.UI.ModPanelWnd:GetAllMaps()
    check(type(pves) == "table" and #pves >= 10, "GetPveMissions() слишком мал: " .. tostring(#pves))
    check(type(maps) == "table" and #maps >= 10, "GetAllMaps() слишком мал: " .. tostring(#maps))
end)

-- Тесты OnBtnClick / SetBots / SetAi с отключённой io (чтобы не оставлять артефактов)
local real_io = env.io
rawset(env, "io", nil)

env._G.AiPreset = env._G.AiPreset or {
    Mod_Targets={}, Mod_Smart_T3={}, Mod_Smart_T5={}, Mod_Nightmare_TX={},
    BotsPortal_T5={}, BotsBZS_T3={}, BotsBZS_T4={}, BotsBZS_T5={},
    BotsT1={}, BotsT2={}, BotsT3={}, BotsT4={}, BotsT5={}, BotsTX={}, BotsT5X_H={},
    Easy={}, Medium={}, Hard={}, Harder={}, Harder_AID={}, Default={},
}

case("L4 v7.0: все 6 групп имеют непустые AI пресеты и корректные дефолты ботов", function()
    for _, gk in ipairs({"pvp","coop","practice","brawl"}) do
        local g = env.UI.ModPanelWnd:GetGroupCfg(gk)
        check(type(g.allyBots) == "number" and type(g.enemyBots) == "number", gk .. ": нет allyBots/enemyBots")
        check(type(g.allyAi) == "string" and g.allyAi ~= "", gk .. ": пустой allyAi")
        check(type(g.enemyAi) == "string" and g.enemyAi ~= "", gk .. ": пустой enemyAi")
    end
    for _, gk in ipairs({"pve","boss"}) do
        local g = env.UI.ModPanelWnd:GetGroupCfg(gk)
        check(type(g.teamBots) == "number", gk .. ": нет teamBots")
        check(type(g.teamAi) == "string" and g.teamAi ~= "", gk .. ": пустой teamAi")
        check(type(g.enemyAi) == "string" and g.enemyAi ~= "", gk .. ": пустой enemyAi")
    end
end)

case("L4 v7.0: раздельные боты и ИИ в pvp, coop, practice, brawl + клампинг границ", function()
    for _, gk in ipairs({"pvp","coop","practice","brawl"}) do
        env.UI.ModPanelWnd:SetGroup(gk)
        local g = env.UI.ModPanelWnd:GetGroupCfg()
        g.allyBots = 0; g.enemyBots = 0
        env.UI.ModPanelWnd:SetBots(3, "ally")
        env.UI.ModPanelWnd:SetBots(9, "enemy")
        check(g.allyBots == 3 and g.enemyBots == 9, gk .. " bots mismatch")
        check(env.UI.ModPanelWnd:GetCurrentTotalBots() == 12, gk .. " total mismatch")
        env.UI.ModPanelWnd:SetBots(100, "ally")
        check(g.allyBots == 15, gk .. " ally clamp max 15 failed")
        env.UI.ModPanelWnd:SetBots(-100, "ally")
        check(g.allyBots == 0, gk .. " ally clamp min 0 failed")
        env.UI.ModPanelWnd:SetBots(100, "enemy")
        check(g.enemyBots == 16, gk .. " enemy clamp max 16 failed")
        env.UI.ModPanelWnd:SetAi("ally", "Mod_Targets")
        env.UI.ModPanelWnd:SetAi("enemy", "Mod_Nightmare_TX")
        check(g.allyAi == "Mod_Targets" and g.enemyAi == "Mod_Nightmare_TX", gk .. " AI set failed")
    end
end)

case("L4 v7.0: боты команды (0..11) и ИИ команды/врагов в pve и boss", function()
    for _, gk in ipairs({"pve","boss"}) do
        env.UI.ModPanelWnd:SetGroup(gk)
        local g = env.UI.ModPanelWnd:GetGroupCfg()
        g.teamBots = 2
        env.UI.ModPanelWnd:SetBots(5, "team")
        check(g.teamBots == 7, gk .. " teamBots = " .. tostring(g.teamBots))
        env.UI.ModPanelWnd:SetBots(50, "team")
        check(g.teamBots == 11, gk .. " team clamp max 11 failed")
        env.UI.ModPanelWnd:SetBots(-50, "team")
        check(g.teamBots == 0, gk .. " team clamp min 0 failed")
        env.UI.ModPanelWnd:SetAi("team", "BotsPortal_T5")
        env.UI.ModPanelWnd:SetAi("enemy", "Harder_AID")
        check(g.teamAi == "BotsPortal_T5" and g.enemyAi == "Harder_AID", gk .. " team/enemy AI failed")
    end
end)

case("L4 v7.0: CycleAi циклично переключает пресеты для ally, enemy, team", function()
    env.UI.ModPanelWnd:SetGroup("pvp")
    local before = env.UI.ModPanelWnd:GetGroupCfg().allyAi
    env.UI.ModPanelWnd:CycleAi("ally", 1)
    local after = env.UI.ModPanelWnd:GetGroupCfg().allyAi
    check(after ~= before, "CycleAi(ally, 1) не изменил пресет")
    env.UI.ModPanelWnd:CycleAi("ally", -1)
    check(env.UI.ModPanelWnd:GetGroupCfg().allyAi == before, "CycleAi(ally, -1) не вернул пресет")
end)

case("L4 v7.0: LaunchBossMission корректно различает Raid (pve_raid=1) и Wave (pve=1)", function()
    local raidBoss = env.UI.ModPanelWnd.bossList[1] -- pve_raid (isRaid=true)
    local waveBoss = env.UI.ModPanelWnd.bossList[6] -- nalnifan_lumen_waves_T1 (isRaid=false)
    env.UI.ModPanelWnd:LaunchBossMission(raidBoss)
    check(lastQueueCall and lastQueueCall.mmParams.pve_raid == 1 and lastQueueCall.mmParams.pve_mission == raidBoss.mission,
        "Raid boss должен отправлять pve_raid=1")
    env.UI.ModPanelWnd:LaunchBossMission(waveBoss)
    check(lastQueueCall and lastQueueCall.mmParams.pve == 1 and lastQueueCall.mmParams.pve_mission == waveBoss.mission,
        "Wave boss должен отправлять pve=1")
end)

case("L4 v7.0: LaunchPveMission и LaunchCustomMap (CUSTOM_LOBBY / PRACTICE) работают корректно", function()
    env.UI.ModPanelWnd:LaunchPveMission("bigship_building_2_normal")
    check(lastQueueCall and lastQueueCall.mmParams.pve == 1 and lastQueueCall.mmParams.pve_mission == "bigship_building_2_normal",
        "LaunchPveMission не сформировал mmParams")
    env._G.ModCfg.startMethod = "CUSTOM_LOBBY"
    env.UI.ModPanelWnd:LaunchCustomMap("s1338_devilsjaw", 4)
    check(lastLobbyCall and lastLobbyCall.levelName == "s1338_devilsjaw", "CUSTOM_LOBBY не вызвал MasterServer_LobbyCreate")
    env._G.ModCfg.startMethod = "PRACTICE"
    env.UI.ModPanelWnd:LaunchCustomMap("s1338_devilsjaw", 4)
    check(lastPracticeCall and lastPracticeCall.map == "s1338_devilsjaw", "PRACTICE не вызвал LaunchSinglePractice")
    env._G.ModCfg.startMethod = "MM_QUEUE"
end)

case("L4 v7.0: SerializeLiveConfig валидный Lua и задаёт глобалы + return", function()
    env.UI.ModPanelWnd:SetGroup("pvp")
    env.UI.ModPanelWnd:GetGroupCfg().allyBots = 4
    env.UI.ModPanelWnd:GetGroupCfg().enemyBots = 8
    env.UI.ModPanelWnd:SetAi("ally", "Mod_Targets")
    env.UI.ModPanelWnd:SetAi("enemy", "Mod_Nightmare_TX")
    local code = env.UI.ModPanelWnd:SerializeLiveConfig()
    local fn, lerr = loadstring(code)
    check(fn ~= nil, "SerializeLiveConfig невалидный Lua: " .. tostring(lerr))
    local sandbox = { _G = {} }
    sandbox._G = sandbox
    setfenv(fn, sandbox)
    local ret = fn()
    check(sandbox.MOD_LIVE_BOTS == 12, "global MOD_LIVE_BOTS != 12")
    check(type(sandbox.MOD_LIVE_CFG) == "table" and sandbox.MOD_LIVE_CFG.allyBots == 4 and sandbox.MOD_LIVE_CFG.enemyBots == 8,
        "global MOD_LIVE_CFG неверен")
    check(type(ret) == "table" and ret.MOD_LIVE_CFG.allyAi == "Mod_Targets" and ret.MOD_LIVE_CFG.enemyAi == "Mod_Nightmare_TX",
        "return table неверен")
end)

case("L4 v7.0: ApplyLiveBattleSettings синхронизирует cvars, sys.concmd и ReloadModLiveConfig", function()
    local cvarLog, concmdLog, reloaded = {}, {}, false
    env._G.SetCvarValue = function(k, v) cvarLog[k] = v end
    env.sys.concmd = function(cmd) table.insert(concmdLog, cmd) end
    env._G.ReloadModLiveConfig = function() reloaded = true end

    env.UI.ModPanelWnd:SetGroup("coop")
    env.UI.ModPanelWnd:GetGroupCfg().allyBots = 2
    env.UI.ModPanelWnd:GetGroupCfg().enemyBots = 6
    env.UI.ModPanelWnd:ApplyLiveBattleSettings()

    check(cvarLog["sv_numBots"] == "8", "sv_numBots != 8: " .. tostring(cvarLog["sv_numBots"]))
    check(cvarLog["sv_botsInTeam1"] == "2", "sv_botsInTeam1 != 2")
    check(cvarLog["sv_botsInTeam2"] == "6", "sv_botsInTeam2 != 6")
    check(cvarLog["sv_forceBotTeams"] == "1", "sv_forceBotTeams != 1")
    check(#concmdLog >= 4, "sys.concmd не вызван")
    check(reloaded == true, "ReloadModLiveConfig не вызван")
end)

case("L4 v7.0: God Mode и ApplyShipStats (без накопления ошибки) + Overdrive + Reset", function()
    env.Def.SpaceShip_Test = {
        class="SpaceShip", health=1000, hull=1000, max_health=1000, hull_regen=10,
        shield=500, max_shield=500, shield_regen=5, max_speed=200, speed=200,
        energy=300, max_energy=300, energy_regen=15
    }
    local undmgFlag = nil
    env._G.ActionSetUndamageable = function(v) undmgFlag = v end

    env.UI.ModPanelWnd:ApplyGodMode(true)
    check(env._G.ModCfg.ship.godMode == true and undmgFlag == true, "God Mode не включился")
    check(env.Def.SpaceShip_Test.hull == 1000 * 1e7, "God Mode hull != 1e10")

    env._G.ModCfg.ship.hullMult = 2
    env._G.ModCfg.ship.speedMult = 3
    env.UI.ModPanelWnd:ApplyShipStats("SpaceShip_Test")
    -- Повторный вызов не должен умножать заново
    env.UI.ModPanelWnd:ApplyShipStats("SpaceShip_Test")
    check(env.Def.SpaceShip_Test.speed == 600, "speed не должен накапливаться: " .. tostring(env.Def.SpaceShip_Test.speed))

    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_ShipPresetGod)
    check(env._G.ModCfg.ship.godMode == true and env._G.ModCfg.ship.dmgMult == 5.0, "Overdrive preset не применился")

    env.UI.ModPanelWnd:ResetShipStats()
    check(env._G.ModCfg.ship.godMode == false and undmgFlag == false, "Reset не выключил God Mode")
    check(env.Def.SpaceShip_Test.hull == 1000 and env.Def.SpaceShip_Test.speed == 200,
        "Reset не вернул исходные статы: hull=" .. tostring(env.Def.SpaceShip_Test.hull))
end)

case("L4 v7.0: LaunchCurrentGroup запускает все 6 групп без ошибок", function()
    for _, gk in ipairs({"pvp","coop","practice","brawl","pve","boss"}) do
        env.UI.ModPanelWnd:SetGroup(gk)
        local ok_g = env.UI.ModPanelWnd:LaunchCurrentGroup()
        check(ok_g == true, "LaunchCurrentGroup(" .. gk .. ") вернул false")
    end
end)

-- Тест чат-команд GODMODE_MOD_CHAT_V3
rawset(env.UI, "Chat", false)
local chatMsgs = {}
local chatMock = { AddSystemMessage = function(_, s) table.insert(chatMsgs, s) end }
local chat_ok, chat_err = mock.load_file("ui/scripts/work/gameobjects/chat.lua")

case("L4 v7.0: chat.lua (GODMODE_MOD_CHAT_V3) загружается и обрабатывает все команды", function()
    check(chat_ok == true, "chat.lua не загрузился: " .. tostring(chat_err))
    check(env.UI.Mod:HandleCommand(chatMock, "/group boss") == true, "/group boss failed")
    check(env._G.ModCfg.currentGroup == "boss", "currentGroup != boss")
    check(env.UI.Mod:HandleCommand(chatMock, "/teambots 5") == true, "/teambots 5 failed")
    check(env.UI.ModPanelWnd:GetGroupCfg("boss").teamBots == 5, "boss teamBots != 5")
    check(env.UI.Mod:HandleCommand(chatMock, "/teamai portal") == true, "/teamai portal failed")
    check(env.UI.ModPanelWnd:GetGroupCfg("boss").teamAi == "BotsPortal_T5", "teamAi alias portal failed")
    check(env.UI.Mod:HandleCommand(chatMock, "/group pvp") == true, "/group pvp failed")
    check(env.UI.Mod:HandleCommand(chatMock, "/allybots 4") == true, "/allybots 4 failed")
    check(env.UI.Mod:HandleCommand(chatMock, "/enemybots 9") == true, "/enemybots 9 failed")
    check(env.UI.Mod:HandleCommand(chatMock, "/allyai t3") == true, "/allyai t3 failed")
    check(env.UI.Mod:HandleCommand(chatMock, "/enemyai nightmare") == true, "/enemyai nightmare failed")
    check(env.UI.ModPanelWnd:GetGroupCfg("pvp").allyAi == "Mod_Smart_T3", "allyAi alias t3 failed")
    check(env.UI.ModPanelWnd:GetGroupCfg("pvp").enemyAi == "Mod_Nightmare_TX", "enemyAi alias nightmare failed")
    check(env.UI.Mod:HandleCommand(chatMock, "/live") == true, "/live failed")
    check(env.UI.Mod:HandleCommand(chatMock, "/god 1") == true, "/god 1 failed")
    check(env._G.ModCfg.ship.godMode == true, "/god 1 didn't enable godMode")
    check(env.UI.Mod:HandleCommand(chatMock, "/ship hull 3") == true, "/ship hull 3 failed")
    check(env._G.ModCfg.ship.hullMult == 3, "/ship hull 3 didn't set hullMult")
    check(env.UI.Mod:HandleCommand(chatMock, "/ship reset") == true, "/ship reset without <mult> failed!")
    check(env._G.ModCfg.ship.hullMult == 1 and env._G.ModCfg.ship.godMode == false, "/ship reset didn't reset")
    check(env.UI.Mod:HandleCommand(chatMock, "/boss 2") == true, "/boss 2 failed")
    check(env._G.ModCfg.bossIdx == 2, "/boss 2 didn't set bossIdx=2")
    check(env.UI.Mod:HandleCommand(chatMock, "/startboss 1") == true, "/startboss 1 failed")
end)

case("L4 v7.0: быстрые кнопки боссов, IceTier, Dread/League, WaveScale, RandomBoss, MapCatalog, BuffAtk/Def", function()
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BossDefiler)
    check(lastQueueCall and lastQueueCall.mmParams.pve_raid == 1 and lastQueueCall.mmParams.pve_mission == "pve_raid", "BossDefiler failed")
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BossPlanetoid)
    check(lastQueueCall and lastQueueCall.mmParams.pve_raid == 1 and lastQueueCall.mmParams.pve_mission == "pve_planetoidraid", "BossPlanetoid failed")
    local tBefore = env._G.ModCfg.iceTierIdx
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BossIceTier)
    check(env._G.ModCfg.iceTierIdx ~= tBefore, "BossIceTier did not cycle")
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BossIce)
    check(lastQueueCall and lastQueueCall.mmParams.pve_raid == 1 and string.find(lastQueueCall.mmParams.pve_mission, "pve_raid_waterharvest", 1, true), "BossIce failed")
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_StartDread)
    check(lastQueueCall and lastQueueCall.mmParams.universe_bfs == 1, "StartDread failed")
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_StartLeague)
    check(lastQueueCall and lastQueueCall.mmParams.universe_arena == 1, "StartLeague failed")

    local wBefore = env._G.ModCfg.waveScale
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_WaveScale)
    check(env._G.ModCfg.waveScale ~= wBefore, "WaveScale did not change")
    local rbBefore = env._G.ModCfg.randomBoss
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_RandomBoss)
    check(env._G.ModCfg.randomBoss ~= rbBefore, "RandomBoss did not toggle")
    local mcBefore = env._G.ModCfg.allMapsMode
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_MapCatalog)
    check(env._G.ModCfg.allMapsMode ~= mcBefore, "MapCatalog did not toggle")

    local buffCalls = {}
    env._G.MasterServer_UnlimPveUpgradePlayerLevel = function(lvl) table.insert(buffCalls, lvl); return lvl end
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BuffAtk)
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BuffDef)
    check(buffCalls[1] == 1 and buffCalls[2] == 2, "BuffAtk/BuffDef failed")
end)

case("L4 v7.0: SaveLiveBots() без io безопасно возвращает false", function()
    local res = env.UI.ModPanelWnd:SaveLiveBots()
    check(res == false, "SaveLiveBots() вернул " .. tostring(res))
end)

rawset(env, "io", real_io)

-- Проверка server-side applyModLiveCfg + real mod_live_bots.lua round-trip на default_platform_config.lua
case("L4 v7.0: default_platform_config.lua ReloadModLiveConfig + round-trip mod_live_bots.lua", function()
    local liveCode = env.UI.ModPanelWnd:SerializeLiveConfig()
    mock.reset()
    local d_ok, d_err = mock.load_file("cloud/data/default_platform_config.lua")
    check(d_ok == true, "default_platform_config.lua failed: " .. tostring(d_err))
    local denv = mock.env()
    check(type(denv.ReloadModLiveConfig) == "function", "ReloadModLiveConfig отсутствует")

    -- Записываем временный mod_live_bots.lua на диск, перечитываем через ReloadModLiveConfig() и удаляем
    local f = io.open("data/gamedata/mod_live_bots.lua", "w")
    check(f ~= nil, "не удалось записать временный data/gamedata/mod_live_bots.lua")
    f:write(liveCode); f:close()

    local r_ok, r_err = pcall(function() denv.ReloadModLiveConfig() end)
    os.remove("data/gamedata/mod_live_bots.lua")
    check(r_ok == true, "ReloadModLiveConfig упал: " .. tostring(r_err))
    check(type(denv._G.MOD_LIVE_CFG) == "table", "ReloadModLiveConfig не загрузил MOD_LIVE_CFG")
    check(type(denv.cvars.sv_numBots) == "number", "ReloadModLiveConfig не обновил cvars.sv_numBots")

    -- Имитируем live-конфиг от панели для pvp
    denv._G.MOD_LIVE_CFG = {
        group = "pvp", bots = 12, allyBots = 4, enemyBots = 8,
        allyAi = "Mod_Targets", enemyAi = "Mod_Nightmare_TX",
        groups = {
            coop = { allyBots = 2, enemyBots = 6, allyAi = "Mod_Smart_T3", enemyAi = "Mod_Smart_T5" },
            boss = { teamBots = 5, teamAi = "BotsPortal_T5", enemyAi = "Mod_Nightmare_TX" },
        }
    }
    denv.ConfigureDediServerFlags({ arcade = 1 })
    check(denv.cvars.sv_botsInTeam1 == 4, "sv_botsInTeam1 != 4: " .. tostring(denv.cvars.sv_botsInTeam1))
    check(denv.cvars.sv_botsInTeam2 == 8, "sv_botsInTeam2 != 8: " .. tostring(denv.cvars.sv_botsInTeam2))
    check(denv.cvars.sv_botPresetAlly == "Mod_Targets", "sv_botPresetAlly mismatch")
    check(denv.cvars.sv_botPresetEnemy == "Mod_Nightmare_TX", "sv_botPresetEnemy mismatch")
    -- Имитируем Boss raid queue
    denv.ConfigureDediServerFlags({ pve_raid = 1 })
    check(denv.cvars.sv_botsInTeam1 == 5, "boss teamBots != 5: " .. tostring(denv.cvars.sv_botsInTeam1))
    check(denv.cvars.sv_botPresetTeam == "BotsPortal_T5", "boss teamAi mismatch")
end)

print(string.format("  L4 v7.0 info: instMaps=%d bossList=%d buttons=%d", 10, 10, #expected_btns))
