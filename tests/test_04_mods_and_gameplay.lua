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

    -- Проверка расписания и роутинга всех 12 потасовок в default_platform_config.lua
    local scheduled = {}
    denv._G.BrawlManager_SetupSchedule = function(list)
        if type(list) == "table" then
            for _, item in ipairs(list) do
                if type(item.gameplay) == "string" then scheduled[item.gameplay] = true end
            end
        end
    end
    -- Перезагружаем default_platform_config.lua для перехвата последнего вызова BrawlManager_SetupSchedule
    mock.reset()
    local denv2 = mock.env()
    denv2._G.BrawlManager_SetupSchedule = function(list)
        if type(list) == "table" then
            scheduled = {}
            for _, item in ipairs(list) do
                if type(item.gameplay) == "string" then scheduled[item.gameplay] = true end
            end
        end
    end
    mock.load_file("cloud/data/default_platform_config.lua")
    denv2.Shard_SetupLeagueForbiddenEquipment = function() end
    denv2._G.Shard_SetupBattlePassActivation = function() end
    local sh_ok, sh_err = pcall(denv2.ConfigureShard)
    check(sh_ok == true, "ConfigureShard упал: " .. tostring(sh_err))
    local all12 = {"gtdm","one_against_all","hunger_games","zombie","three_teams_dm","capture_the_base","sentinel","close_distance","autogen_dm","football","atdm","april_control"}
    for _, bk in ipairs(all12) do
        check(scheduled[bk] == true, "потасовка отсутствует в расписании BrawlManager_SetupSchedule: " .. bk)
        denv2._G.MOD_LIVE_CFG = {
            group = "pvp", bots = 10,
            groups = { brawl = { allyBots = 3, enemyBots = 5, allyAi = "Mod_Smart_T3", enemyAi = "Mod_Nightmare_TX" } }
        }
        denv2.ConfigureDediServerFlags({ [bk] = 1 })
        check(denv2.cvars.sv_botsInTeam1 == 3 and denv2.cvars.sv_botsInTeam2 == 5,
            "inferGroupFromQueueFlags не распознал brawl-флаг: " .. bk)
    end
end)

-- ============================================================================
-- L4 v7.1: Проверка работы меню в бою, фокуса F9/ESC, реальных полей корабля и /brawl
-- ============================================================================
case("L4 v7.1: Battle UI интеграция (uigamefuncs, menuwnd, uipublic, user_bindings, hangarwnd)", function()
    local function readAll(p)
        local f = io.open(p, "rb"); check(f ~= nil, "не открыт файл: " .. p)
        local s = f:read("*a"); f:close(); return s
    end
    local ug = readAll("data/ui/scripts/work/uigamefuncs.lua")
    check(ug:find('"UI.ModPanelWnd"', 1, true) ~= nil, "UI.ModPanelWnd должен быть в UI.overlayWnds")
    check(ug:find("UI.ModPanelWnd:OnGlobalFrame()", 1, true) ~= nil, "UI:Update должен вызывать OnGlobalFrame()")

    local ub = readAll("data/gamedata/user_bindings.lua")
    check(ub:find("OnModPanelToggleBind", 1, true) ~= nil, "user_bindings.lua должен биндить F9 -> OnModPanelToggleBind")

    local mw = readAll("data/ui/scripts/windows/menuwnd.lua")
    check(mw:find('"ModPanel"', 1, true) ~= nil, "MenuWnd должен содержать пункт ModPanel")
    check(mw:find("function UI.MenuWnd:OnModPanel", 1, true) ~= nil, "MenuWnd должен определять OnModPanel")

    local hw = readAll("data/ui/scripts/windows/hangarwnd.lua")
    check(hw:find('"UI.ModPanelWnd"', 1, true) == nil, "UI.ModPanelWnd не должен быть привязан к HangarWnd.def.children")

    local up = readAll("data/ui/scripts/public/uipublic.lua")
    check(up:find("function UI:OnModPanelToggleBind", 1, true) ~= nil, "uipublic.lua должен определять OnModPanelToggleBind")

    local hud = readAll("data/ui/scripts/windows/hudwnd.lua")
    check(hud:find("UI.ModPanelWnd", 1, true) ~= nil, "hudwnd.lua должен учитывать открытую ModPanelWnd")
end)

case("L4 v7.1: жизненный цикл ModPanelWnd в бою, F9 без двойного срабатывания и ESC с дочерней кнопки", function()
    mock.reset()
    mock.load_chain()
    local e = mock.env()
    local saved_io = e.io
    rawset(e, "io", nil)
    e.UI.Keys = { KEY_ESCAPE = 27, KEY_F9 = 120 }
    e.UI.overlayWnds = {}
    function e.UI:AddOverlayWnd(n) table.insert(self.overlayWnds, n) end
    function e.UI:IsEditWndActive() return false end

    local rootChildren = {}
    local hudFocusUpdates, focusValidations, pauseShown = 0, 0, 0
    local function attachWndMethods(w)
        w.SetPos = w.SetPos or function() end
        w.SetWidth = w.SetWidth or function() end
        w.SetHeight = w.SetHeight or function() end
        w.SetColor = w.SetColor or function() end
        w.SetText = w.SetText or function() end
        w.IsChildOf = function(self, parent) return parent == e.UI.Root and rootChildren[self] == true end
        w.IsOnScreen = function(self) return rootChildren[self] == true end
        w.UnlinkFromParent = function(self) rootChildren[self] = nil end
    end

    e.UI.Root = {
        AddChild = function(_, ch) rootChildren[ch] = true end,
        MoveChildBefore = function() end,
        MoveChildToLastPosition = function() end,
    }
    e.UI.ValidateKeyboardFocus = function() focusValidations = focusValidations + 1 end
    e.UI.HudWnd = {
        IsOnScreen = function() return true end,
        UpdateKeyboardFocus = function() hudFocusUpdates = hudFocusUpdates + 1 end,
    }
    e.UI.MenuWnd = {
        level = "Pause",
        IsOnScreen = function() return rootChildren[e.UI.MenuWnd] == true end,
        HandleCommand = function(_, cmd)
            if cmd == "Continue" then rootChildren[e.UI.MenuWnd] = nil end
        end,
    }
    e.UI.ShowMenuInternal = function(_, lvl)
        e.UI.MenuWnd.level = lvl
        rootChildren[e.UI.MenuWnd] = true
        pauseShown = pauseShown + 1
    end
    e.UI.GetGameRegion = function() return "eu" end

    mock.load_file("gamedata/shared/pve_missions/base.lua")
    local pok, perr = mock.load_file("ui/scripts/windows/modpanelwnd.lua")
    check(pok == true, "modpanelwnd reload failed: " .. tostring(perr))
    attachWndMethods(e.UI.ModPanelWnd)
    for k, v in pairs(e.UI) do
        if type(v) == "table" and k:sub(1, 7) == "ModBtn_" then attachWndMethods(v) end
        if type(v) == "table" and k:sub(1, 7) == "ModLbl_" then attachWndMethods(v) end
    end

    e.UI.ModPanelWnd:InstallHooks()
    local regOk = false
    for _, n in ipairs(e.UI.overlayWnds) do if n == "UI.ModPanelWnd" then regOk = true end end
    check(regOk, "EnsureOverlayRegistered не добавил UI.ModPanelWnd в overlayWnds")
    check(e.UI.ModPanelWnd.def.props.activationOrder == 0, "activationOrder должен быть 0")

    -- 1. Проверка блокировки на LoginWnd
    e.UI.LoginWnd = { IsOnScreen = function() return true end }
    check(e.UI.ModPanelWnd:Toggle(true) == false, "ModPanelWnd не должен открываться поверх LoginWnd")
    e.UI.LoginWnd = { IsOnScreen = function() return false end }

    -- 2. Эмуляция нажатия F9 через OnModPanelToggleBind + OnGlobalFrame в тот же кадр -> ровно ОДНО открытие
    e._G.Input_IsKeyPressed = function(k) return k == e.UI.Keys.KEY_F9 end
    e.UI.ModPanelWnd._handledByBindThisFrame = true
    e.UI.ModPanelWnd:Toggle(true)
    e.UI.ModPanelWnd:OnGlobalFrame()
    check(e.UI.ModPanelWnd:IsOnScreen() == true, "панель должна оставаться открытой (без двойного переключения)")
    check(pauseShown == 1 and e.UI.MenuWnd:IsOnScreen() == true, "Pause MenuWnd должен открываться в бою")

    -- 3. ESC с дочерней кнопки закрывает панель и возвращает фокус в бой
    e.UI.ModBtn_Close:F_OnKeyboardKeyDown(e.UI.Keys.KEY_ESCAPE)
    check(e.UI.ModPanelWnd:IsOnScreen() == false, "ESC с дочерней кнопки не закрыл ModPanelWnd")
    check(e.UI.MenuWnd:IsOnScreen() == false, "авто-Pause должен закрываться вместе с панелью")
    check(hudFocusUpdates >= 1 and focusValidations >= 1, "должен обновляться фокус HUD после закрытия")

    -- 4. Fallback F9 через OnGlobalFrame при отпускании и новом нажатии
    e._G.Input_IsKeyPressed = function() return false end
    e.UI.ModPanelWnd:OnGlobalFrame()
    e._G.Input_IsKeyPressed = function(k) return k == e.UI.Keys.KEY_F9 end
    e.UI.ModPanelWnd:OnGlobalFrame()
    check(e.UI.ModPanelWnd:IsOnScreen() == true, "OnGlobalFrame fallback F9 должен открывать панель в бою")
    e.UI.ModPanelWnd:F_OnKeyboardKeyDown(e.UI.Keys.KEY_F9)
    check(e.UI.ModPanelWnd:IsOnScreen() == false, "F9 в F_OnKeyboardKeyDown должен закрывать панель")
    rawset(e, "io", saved_io)
end)

case("L4 v7.1: ApplyShipStats на реальных полях корабля (hull_health, shield_max, energy_max, damage_mul, undying)", function()
    mock.reset()
    mock.load_chain()
    local e = mock.env()
    local real_io_saved = e.io
    rawset(e, "io", nil)

    local concmds = {}
    e.sys.concmd = function(c) table.insert(concmds, c) end
    e.UI.HudWnd = { IsOnScreen = function() return true end }

    mock.load_file("gamedata/shared/pve_missions/base.lua")
    mock.load_file("ui/scripts/windows/modpanelwnd.lua")

    e.Def.Ship_Real_Test = {
        class = "SpaceShip",
        damageable = true,
        hull_health = 3480,
        hull_regen = 0,
        shield_max = 2110,
        shield_regen = 82.8,
        energy_max = 250,
        energy_regen = 2.125,
        max_speed = 32,
        damage_mul = 0.07,
    }

    e._G.ModCfg.ship.hullMult = 2.0
    e._G.ModCfg.ship.shieldMult = 3.0
    e._G.ModCfg.ship.energyMult = 4.0
    e._G.ModCfg.ship.speedMult = 1.5
    e._G.ModCfg.ship.dmgMult = 5.0
    e.UI.ModPanelWnd:ApplyGodMode(true)

    local sh = e.Def.Ship_Real_Test
    check(sh.damageable == false, "damageable должен быть false при God Mode")
    check(sh.hull_health == 3480 * 2.0 * 1e7, "hull_health не масштабирован: " .. tostring(sh.hull_health))
    check(sh.shield_max == 2110 * 3.0 * 1e7, "shield_max не масштабирован: " .. tostring(sh.shield_max))
    check(sh.energy_max == 250 * 4.0, "energy_max не масштабирован: " .. tostring(sh.energy_max))
    check(sh.max_speed == 48, "max_speed != 48: " .. tostring(sh.max_speed))
    check(math.abs(sh.damage_mul - 0.35) < 1e-6, "damage_mul != 0.35: " .. tostring(sh.damage_mul))

    local undyingCount = 0
    for _, c in ipairs(concmds) do if c == "undying" then undyingCount = undyingCount + 1 end end
    check(undyingCount == 1, "sys.concmd('undying') должен быть вызван 1 раз при включении")

    e.UI.ModPanelWnd:ResetShipStats()
    check(sh.damageable == true, "Reset должен вернуть damageable=true")
    check(sh.hull_health == 3480 and sh.shield_max == 2110 and sh.energy_max == 250, "Reset не восстановил реальные статы")
    check(math.abs(sh.damage_mul - 0.07) < 1e-6, "Reset не восстановил damage_mul")

    -- Проверка /brawl и ModBtn_StartBrawl mmParams (в ангаре)
    e.UI.HudWnd = { IsOnScreen = function() return false end }
    local lastQueue = nil
    e.UI.GetGameRegion = function() return "eu" end
    e.UI.GameplayWnd = {
        SetGameplay = function(_, cfg) lastQueue = cfg end,
        StartMatchMaking = function() end,
    }
    e._G.ModCfg.brawlIdx = 10 -- football
    e.UI.ModPanelWnd:OnBtnClick(e.UI.ModBtn_StartBrawl)
    check(lastQueue and lastQueue.mmParams.brawl == 1 and lastQueue.mmParams.football == 1,
        "ModBtn_StartBrawl должен передавать brawl=1 и ключ потасовки")

    rawset(e, "UI", e.UI)
    rawset(e.UI, "Chat", false)
    local cOk = mock.load_file("ui/scripts/work/gameobjects/chat.lua")
    check(cOk == true, "chat.lua reload failed")
    local chatSpy = { AddSystemMessage = function() end }
    e.UI.Mod:HandleCommand(chatSpy, "/brawl zombie")
    check(lastQueue and lastQueue.mmParams.brawl == 1 and lastQueue.mmParams.zombie == 1,
        "/brawl zombie должен передавать brawl=1 и zombie=1")

    rawset(e, "io", real_io_saved)
end)

-- ============================================================================
-- L4 v7.2: Исключение ботов из ApplyShipStats, universeType, гарды очереди,
--          персистентность LoadLiveConfig, бездрейфовый waveScale и очистка уровня
-- ============================================================================
case("L4 v7.2: ApplyShipStats не трогает ботов/боссов и корректно обрабатывает hull_regen=0", function()
    mock.reset()
    mock.load_chain()
    local e = mock.env()
    local saved_io = e.io
    rawset(e, "io", nil)

    e.UI.HudWnd = { IsOnScreen = function() return false end }
    mock.load_file("gamedata/shared/pve_missions/base.lua")
    mock.load_file("ui/scripts/windows/modpanelwnd.lua")

    e.Def.Ship_Player_T5 = {
        class = "SpaceShip", damageable = true,
        hull_health = 4000, hull_regen = 0, shield_max = 2000, max_speed = 100, damage_mul = 0.1
    }
    e.Def.Ship_Bot1_Enemy = {
        class = "SpaceShip", ship4bot = true, damageable = true,
        hull_health = 5000, hull_regen = 0, shield_max = 3000, max_speed = 80, damage_mul = 1.0
    }
    e.Def.Ship_PresetE_Boss = {
        class = "SpaceShip", pve_ship_level = 3, damageable = true,
        hull_health = 50000, hull_regen = 50, shield_max = 20000, max_speed = 40, damage_mul = 2.0
    }

    e._G.ModCfg.ship.dmgMult = 4.0
    e._G.ModCfg.ship.speedMult = 2.0
    e.UI.ModPanelWnd:ApplyGodMode(true)

    -- Игрок получил бессмертие и буст, включая ненулевой временный hull_regen
    check(e.Def.Ship_Player_T5.damageable == false, "игрок должен иметь damageable=false")
    check(e.Def.Ship_Player_T5.hull_health == 4000 * 1e7, "игрок должен получить God Mode hull")
    check(e.Def.Ship_Player_T5.hull_regen == 100000, "при hull_regen=0 в God Mode должен ставиться временный реген")
    check(e.Def.Ship_Player_T5.max_speed == 200, "игрок должен получить x2 speed")

    -- Боты и боссы НЕ затронуты!
    check(e.Def.Ship_Bot1_Enemy.damageable == true, "бот НЕ должен получать damageable=false")
    check(e.Def.Ship_Bot1_Enemy.hull_health == 5000, "бот НЕ должен получать God Mode hull")
    check(e.Def.Ship_Bot1_Enemy.max_speed == 80, "бот НЕ должен получать буст скорости")
    check(e.Def.Ship_PresetE_Boss.damageable == true, "PvE босс НЕ должен получать damageable=false")
    check(e.Def.Ship_PresetE_Boss.hull_health == 50000, "PvE босс НЕ должен получать буст корпуса")

    -- GetSpaceShipList исключает ботов и боссов
    local list = e.UI.ModPanelWnd:GetSpaceShipList()
    local hasPlayer, hasBot, hasBoss = false, false, false
    for _, n in ipairs(list) do
        if n == "Ship_Player_T5" then hasPlayer = true end
        if n == "Ship_Bot1_Enemy" then hasBot = true end
        if n == "Ship_PresetE_Boss" then hasBoss = true end
    end
    check(hasPlayer and not hasBot and not hasBoss, "GetSpaceShipList должен фильтровать ботов/боссов")

    -- Reset возвращает исходный hull_regen = 0
    e.UI.ModPanelWnd:ResetShipStats()
    check(e.Def.Ship_Player_T5.hull_regen == 0, "Reset должен вернуть hull_regen=0: " .. tostring(e.Def.Ship_Player_T5.hull_regen))
    check(e.Def.Ship_Player_T5.damageable == true, "Reset должен вернуть damageable=true")
    rawset(e, "io", saved_io)
end)

case("L4 v7.2: Dread/League передают universeType (UT_BFS/UT_ARENA), гарды отряда и очереди", function()
    mock.reset()
    mock.load_chain()
    local e = mock.env()
    local saved_io = e.io
    rawset(e, "io", nil)

    e._G.MasterServer = { UniverseType = { UT_BFS = 1, UT_ARENA = 2 } }
    e._G.MasterServer_GetLocalUserId = function() return 1001 end
    local lastQueue = nil
    e.UI.GetGameRegion = function() return "eu" end
    e.UI.GameplayWnd = {
        SetGameplay = function(_, cfg) lastQueue = cfg end,
        StartMatchMaking = function() end,
        PrepareAndStartArcade = function() lastQueue = { mmParams = { arcade = 1 } } end,
    }
    e.UI.Squad = {
        IsInSquad = function() return false end,
        IsLeader = function() return true end,
        GetLeaderUid = function() return 1001 end,
    }
    e.UI.HangarWnd = {
        prepareStates = { NONE = 0, MATCHMAKING_WAIT = 1 },
        _state = 0,
        GetPrepareState = function(s) return s._state end,
    }

    mock.load_file("gamedata/shared/pve_missions/base.lua")
    mock.load_file("ui/scripts/windows/modpanelwnd.lua")

    e.UI.ModPanelWnd:OnBtnClick(e.UI.ModBtn_StartDread)
    check(lastQueue and lastQueue.mmParams.universe == true
          and lastQueue.mmParams.universeType == 1
          and lastQueue.mmParams.universe_bfs == 1,
        "ModBtn_StartDread должен передавать universe=true, universeType=UT_BFS и universe_bfs=1")

    e.UI.ModPanelWnd:OnBtnClick(e.UI.ModBtn_StartLeague)
    check(lastQueue and lastQueue.mmParams.universe == true
          and lastQueue.mmParams.universeType == 2
          and lastQueue.mmParams.universe_arena == 1,
        "ModBtn_StartLeague должен передавать universe=true, universeType=UT_ARENA и universe_arena=1")

    -- Не-лидер отряда не может запустить очередь
    lastQueue = nil
    e.UI.Squad.IsInSquad = function() return true end
    e.UI.Squad.IsLeader = function() return false end
    local resSquad = e.UI.ModPanelWnd:StartQueue({ coop_vs_ai = 1 })
    check(resSquad == false and lastQueue == nil, "не-лидер отряда должен блокироваться CheckCanStartQueue")

    -- Активная очередь (prepareState ~= NONE) блокирует повторный запуск
    e.UI.Squad.IsInSquad = function() return false end
    e.UI.HangarWnd._state = 1
    local resBusy = e.UI.ModPanelWnd:StartQueue({ coop_vs_ai = 1 })
    check(resBusy == false and lastQueue == nil, "повторный запуск при активной очереди должен блокироваться")

    -- chat.lua также уважает CheckCanStartQueue
    rawset(e.UI, "Chat", false)
    mock.load_file("ui/scripts/work/gameobjects/chat.lua")
    local msgs = {}
    local spy = { AddSystemMessage = function(_, m) table.insert(msgs, m) end }
    e.UI.Mod:HandleCommand(spy, "/pvp")
    check(lastQueue == nil and #msgs >= 1, "/pvp при активной очереди должен блокироваться с сообщением")

    rawset(e, "io", saved_io)
end)

case("L4 v7.2: LoadLiveConfigFromString round-trip + бездрейфовый waveScale на клиенте и сервере", function()
    mock.reset()
    mock.load_chain()
    local e = mock.env()
    local saved_io = e.io
    rawset(e, "io", nil)

    e.UI.HudWnd = { IsOnScreen = function() return false end }
    mock.load_file("gamedata/shared/pve_missions/base.lua")
    mock.load_file("ui/scripts/windows/modpanelwnd.lua")

    -- Настраиваем состояние, сериализуем, сбрасываем ModCfg и загружаем обратно
    e.UI.ModPanelWnd:SetGroup("boss")
    e._G.ModCfg.startMethod = "CUSTOM_LOBBY"
    e._G.ModCfg.waveScale = 2.5
    e._G.ModCfg.randomBoss = true
    e._G.ModCfg.groups.boss.teamBots = 9
    e._G.ModCfg.groups.boss.teamAi = "BotsPortal_T5"
    e._G.ModCfg.ship.godMode = true
    e._G.ModCfg.ship.hullMult = 3.0
    e._G.ModCfg.ship.speedMult = 2.0
    local serialized = e.UI.ModPanelWnd:SerializeLiveConfig()

    -- Сброс к значениям по умолчанию
    e.UI.ModPanelWnd:SetGroup("pvp")
    e._G.ModCfg.startMethod = "MM_QUEUE"
    e._G.ModCfg.waveScale = 1.0
    e._G.ModCfg.randomBoss = false
    e._G.ModCfg.groups.boss.teamBots = 1
    e._G.ModCfg.ship.godMode = false
    e._G.ModCfg.ship.hullMult = 1.0
    e._G.ModCfg.ship.speedMult = 1.0

    local lOk = e.UI.ModPanelWnd:LoadLiveConfigFromString(serialized)
    check(lOk == true, "LoadLiveConfigFromString вернул false")
    check(e._G.ModCfg.currentGroup == "boss", "group не восстановилась")
    check(e._G.ModCfg.startMethod == "CUSTOM_LOBBY", "startMethod не восстановился")
    check(e._G.ModCfg.waveScale == 2.5 and e._G.ModCfg.randomBoss == true, "waveScale/randomBoss не восстановились")
    check(e._G.ModCfg.groups.boss.teamBots == 9 and e._G.ModCfg.groups.boss.teamAi == "BotsPortal_T5", "boss group не восстановилась")
    check(e._G.ModCfg.ship.godMode == true and e._G.ModCfg.ship.hullMult == 3.0 and e._G.ModCfg.ship.speedMult == 2.0,
        "ship настройки не восстановились")

    -- Тест бездрейфового масштабирования волн в PvE_Missions
    e._G.PvE_Missions.test_pve_wave = {
        is_boss = false,
        rounds = {
            {
                waves = {
                    { max_agents_at_same_time = 10, { count = 4 }, { count = 6 } }
                },
                phases = {
                    { bRandomBoss = false }
                }
            }
        }
    }
    e.UI.ModPanelWnd:ApplyLiveCfgToPveMissions({ waveScale = 2.0, randomBoss = true })
    local wv = e._G.PvE_Missions.test_pve_wave.rounds[1].waves[1]
    check(wv.max_agents_at_same_time == 20 and wv[1].count == 8 and wv[2].count == 12,
        "waveScale 2.0 не применился корректно")
    check(e._G.PvE_Missions.test_pve_wave.rounds[1].phases[1].bRandomBoss == true,
        "randomBoss=true не применился")

    -- Повторное применение 1.0x должно вернуть точные исходные значения
    e.UI.ModPanelWnd:ApplyLiveCfgToPveMissions({ waveScale = 1.0, randomBoss = false })
    check(wv.max_agents_at_same_time == 10 and wv[1].count == 4 and wv[2].count == 6,
        "waveScale 1.0 после 2.0 дал дрейф значений")
    check(e._G.PvE_Missions.test_pve_wave.rounds[1].phases[1].bRandomBoss == false,
        "randomBoss=false не восстановился")

    -- То же самое в серверном applyModLiveCfg (default_platform_config.lua)
    mock.reset()
    mock.load_file("cloud/data/default_platform_config.lua")
    local denv = mock.env()
    denv._G.PvE_Missions = {
        test_srv_pve = {
            rounds = { { waves = { { max_agents_at_same_time = 8, { count = 5 } } }, phases = { { bRandomBoss = false } } } }
        }
    }
    denv.applyModLiveCfg({ group = "pve", bots = 3, waveScale = 2.0, randomBoss = true }, { pve = 1 })
    local swv = denv._G.PvE_Missions.test_srv_pve.rounds[1].waves[1]
    check(swv.max_agents_at_same_time == 16 and swv[1].count == 10
          and denv._G.PvE_Missions.test_srv_pve.rounds[1].phases[1].bRandomBoss == true,
        "серверный applyModLiveCfg не синхронизировал waveScale/randomBoss")
    denv.applyModLiveCfg({ group = "pve", bots = 3, waveScale = 1.0, randomBoss = false }, { pve = 1 })
    check(swv.max_agents_at_same_time == 8 and swv[1].count == 5
          and denv._G.PvE_Missions.test_srv_pve.rounds[1].phases[1].bRandomBoss == false,
        "серверный applyModLiveCfg не откатил waveScale к 1.0 без дрейфа")

    -- Проверка хуков очистки в uigamefuncs.lua
    rawset(e, "io", saved_io)
    local f = io.open("data/ui/scripts/work/uigamefuncs.lua", "rb")
    check(f ~= nil, "не открыт uigamefuncs.lua")
    local ugSrc = f:read("*a"); f:close()
    local _, closeCount = ugSrc:gsub("UI%.ModPanelWnd:ClosePanel%(%s*true%s*%)", "")
    check(closeCount >= 2, "F_OnEventStartLevel и F_OnEventEndLevel должны очищать UI.ModPanelWnd")
end)

print(string.format("  L4 v7.2 info: instMaps=%d bossList=%d buttons=%d", 10, 10, #expected_btns))

