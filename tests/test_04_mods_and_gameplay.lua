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
-- L4: ГОДМОД-ПАНЕЛЬ v6.0 — тесты data/ui/scripts/windows/modpanelwnd.lua
-- ============================================================================

local panel_ok, panel_err = mock.load_file("ui/scripts/windows/modpanelwnd.lua")

case("L4 v6.0: modpanelwnd.lua загружается без ошибок (окно, кнопки, списки)", function()
    check(panel_ok == true, "modpanelwnd.lua не загрузился: " .. tostring(panel_err))
end)

local expected_btns = {
    "ModBtn_Close","ModBtn_StartPvP","ModBtn_StartCoop","ModBtn_StartPractice",
    "ModBtn_GroupPvp","ModBtn_GroupCoop","ModBtn_GroupPractice","ModBtn_GroupBrawl",
    "ModBtn_GroupPve","ModBtn_GroupBoss","ModBtn_StartMethod",
    "ModBtn_BrawlPrev","ModBtn_BrawlVal","ModBtn_BrawlNext","ModBtn_StartBrawl",
    "ModBtn_AllyBotsDec","ModBtn_AllyBotsVal","ModBtn_AllyBotsInc","ModBtn_AllyAiVal",
    "ModBtn_EnemyBotsDec","ModBtn_EnemyBotsVal","ModBtn_EnemyBotsInc","ModBtn_EnemyAiVal",
    "ModBtn_TeamBotsDec","ModBtn_TeamBotsVal","ModBtn_TeamBotsInc","ModBtn_TeamAiVal",
    "ModBtn_BossPrev","ModBtn_BossVal","ModBtn_BossNext","ModBtn_StartBoss",
    "ModBtn_BossDefiler","ModBtn_BossPlanetoid","ModBtn_BossIce","ModBtn_BossIceTier",
    "ModBtn_StartDread","ModBtn_StartLeague",
    "ModBtn_PvePrev","ModBtn_PveVal","ModBtn_PveNext","ModBtn_StartPvE",
    "ModBtn_BuffAtk","ModBtn_BuffDef",
    "ModBtn_StartInstant","ModBtn_InstMapPrev","ModBtn_InstMapVal","ModBtn_InstModeVal","ModBtn_InstModeNext",
    "ModBtn_GodMode","ModBtn_ShipHullVal","ModBtn_ShipShieldVal","ModBtn_ShipDmgVal",
    "ModBtn_ShipSpeedVal","ModBtn_ShipEnergyVal","ModBtn_ShipReset",
    "ModBtn_StartOW","ModBtn_ShowSrvInfo","ModBtn_ExitBattle",
}

local children_ok, missing_children = false, {}
do
    local def = env.UI.ModPanelWnd and env.UI.ModPanelWnd.def
    local ch = def and def.children
    local names = {}
    if type(ch) == "table" then for _, n in ipairs(ch) do table.insert(names, n) end end
    local found = 0
    for _, e in ipairs(expected_btns) do
        for _, c in ipairs(names) do if c:gsub("^UI%.", "") == e then found = found + 1; break end end
    end
    children_ok = (found == #expected_btns)
    if not children_ok then
        local have = {}
        for _, c in ipairs(names) do have[c] = true end
        for _, e in ipairs(expected_btns) do if not have[e] then table.insert(missing_children, e) end end
    end
end

case("L4 v6.0: UI.ModPanelWnd — таблица окна меню (def + все 55 кнопок в children)", function()
    check(type(env.UI.ModPanelWnd) == "table", "UI.ModPanelWnd не таблица")
    check(type(env.UI.ModPanelWnd.def) == "table", "UI.ModPanelWnd.def не таблица")
    check(children_ok, "в children окна нет кнопок: " .. table.concat(missing_children, ", "))
end)

local btns_ok, missing_btns = true, {}
for _, bn in ipairs(expected_btns) do
    local b = env.UI[bn]
    if type(b) ~= "table" then btns_ok = false; table.insert(missing_btns, bn) end
end

case("L4 v6.0: все 55 кнопок UI.ModBtn_* — реальные таблицы (с def/методами)", function()
    check(btns_ok, "отсутствуют или не таблицы: " .. table.concat(missing_btns, ", "))
end)

-- патчим отсутствующие в моке методы окон/меток
for _, bn in ipairs(expected_btns) do
    local b = env.UI[bn]
    if type(b) == "table" then
        b.SetText = b.SetText or function() end
        b.SetColor = b.SetColor or function() end
        b.SetWidth = b.SetWidth or function() end
        b.SetHeight = b.SetHeight or function() end
        b.SetPos = b.SetPos or function() end
        b.SetLabel = b.SetLabel or function() end
    end
end
for _, ln in ipairs({"ModLbl_Title","ModLbl_GroupSec","ModLbl_BotsSec","ModLbl_BossSec","ModLbl_PveSec","ModLbl_ShipSec","ModLbl_SrvInfo","ModLbl_Status"}) do
    local l = env.UI[ln]
    if type(l) == "table" then l.SetText = l.SetText or function() end end
end
env.UI.ModPanelWnd.IsOnScreen = env.UI.ModPanelWnd.IsOnScreen or function() return false end
env.UI.ModPanelWnd.UnlinkFromParent = env.UI.ModPanelWnd.UnlinkFromParent or function() end
env.UI.ModPanelWnd.SetText = env.UI.ModPanelWnd.SetText or function() end

local inst_maps_ok = (type(env.UI.ModPanelWnd.instMaps) == "table" and #env.UI.ModPanelWnd.instMaps == 10)
local inst_maps_all_str = inst_maps_ok
if inst_maps_all_str then
    for _, m in ipairs(env.UI.ModPanelWnd.instMaps) do if type(m) ~= "string" then inst_maps_all_str = false end end
end

case("L4 v6.0: instMaps — 10 карт (строки)", function()
    check(inst_maps_ok and inst_maps_all_str, "instMaps = " .. tostring(#(env.UI.ModPanelWnd.instMaps or {})))
end)

local brawls_ok = (type(env.UI.ModPanelWnd.brawls) == "table" and #env.UI.ModPanelWnd.brawls == 12)
if brawls_ok then
    for _, b in ipairs(env.UI.ModPanelWnd.brawls) do
        if type(b) ~= "table" or type(b.key) ~= "string" or type(b.label) ~= "string" then brawls_ok = false end
    end
end

case("L4 v6.0: brawls — 12 режимов потасовки (таблицы с key/label)", function()
    check(brawls_ok, "brawls = " .. tostring(#(env.UI.ModPanelWnd.brawls or {})))
end)

local ice_ok = (type(env.UI.ModPanelWnd.iceTiers) == "table" and #env.UI.ModPanelWnd.iceTiers == 3)
if ice_ok then
    for _, t in ipairs(env.UI.ModPanelWnd.iceTiers) do
        if type(t) ~= "table" or type(t.mission) ~= "string" or type(t.label) ~= "string" then ice_ok = false end
    end
end

case("L4 v6.0: iceTiers — 3 уровня Ice Belt (таблицы с mission/label)", function()
    check(ice_ok, "iceTiers = " .. tostring(#(env.UI.ModPanelWnd.iceTiers or {})))
end)

local boss_ok = (type(env.UI.ModPanelWnd.bossList) == "table" and #env.UI.ModPanelWnd.bossList == 8)
if boss_ok then
    for _, b in ipairs(env.UI.ModPanelWnd.bossList) do
        if type(b) ~= "table" or type(b.key) ~= "string" or type(b.label) ~= "string" or type(b.mission) ~= "string" then boss_ok = false end
    end
end

case("L4 v6.0: bossList — 8 боссов (таблицы с key/label/mission)", function()
    check(boss_ok, "bossList = " .. tostring(#(env.UI.ModPanelWnd.bossList or {})))
end)

case("L4 v6.0: GetInstModes() — непустой список режимов боя", function()
    local ms = env.UI.ModPanelWnd:GetInstModes()
    check(type(ms) == "table" and #ms >= 1, "GetInstModes() пустой")
    check(type(ms[1] and ms[1].label) == "string", "label режима не строка")
end)

case("L4 v6.0: GetPveMissions() — непустой каталог PvE", function()
    local pves = env.UI.ModPanelWnd:GetPveMissions()
    check(type(pves) == "table" and #pves >= 1, "GetPveMissions() пустой")
end)

case("L4 v6.0: GetAllMaps() — непустой каталог карт", function()
    local maps = env.UI.ModPanelWnd:GetAllMaps()
    check(type(maps) == "table" and #maps >= 1, "GetAllMaps() пустой")
end)

case("L4 v6.0: NormalizePveMissionId — дополняет префикс pve.", function()
    local p = env.UI.ModPanelWnd:NormalizePveMissionId("pve_raid")
    check(p == "pve_raid", "NormalizePveMissionId(pve_raid) = " .. tostring(p))
    local p2 = env.UI.ModPanelWnd:NormalizePveMissionId("raid_waterharvest_T3")
    check(p2 == "pve.raid_waterharvest_T3", "NormalizePveMissionId(raid_...) = " .. tostring(p2))
    local p3 = env.UI.ModPanelWnd:NormalizePveMissionId("pve.raid")
    check(p3 == "pve.raid", "NormalizePveMissionId(pve.raid) = " .. tostring(p3))
end)

case("L4 v6.0: IsInBattle() — boolean (вне боя false в моке)", function()
    local r = env.UI.ModPanelWnd:IsInBattle()
    check(r == false or r == true, "IsInBattle() не boolean: " .. type(r))
end)

-- Тесты OnBtnClick / SetBots / SetAi требуют отключённой реальной io
local real_io = env.io
rawset(env, "io", nil)

-- Инициализация ModCfg для тестов
env._G.ModCfg = env._G.ModCfg or {
    bots = 7, currentGroup = "pvp", startMethod = "MM_QUEUE",
    groups = {
        pvp = { allyBots=5, enemyBots=6, allyAi="Mod_Smart_T3", enemyAi="Mod_Smart_T5" },
        coop = { allyBots=0, enemyBots=7, allyAi="", enemyAi="Mod_Smart_T5" },
        practice = { allyBots=0, enemyBots=7, allyAi="", enemyAi="Mod_Smart_T5" },
        brawl = { allyBots=5, enemyBots=6, allyAi="Mod_Smart_T3", enemyAi="Mod_Smart_T5" },
        pve = { teamBots=3, teamAi="Mod_Smart_T5", enemyAi="Mod_Nightmare_TX" },
        boss = { teamBots=7, teamAi="Mod_Smart_T5", enemyAi="Mod_Nightmare_TX" },
    },
    dmg = 1.0, resp = 1.0, ff = false, bal = false, noresp = false,
    map = "s1338_devilsjaw", mode = 4,
    ship = { godMode=false, hullMult=1.0, shieldMult=1.0, dmgMult=1.0, speedMult=1.0, energyMult=1.0 },
}
env._G.AiPreset = env._G.AiPreset or {
    Mod_Targets={}, Mod_Smart_T3={}, Mod_Smart_T5={}, Mod_Nightmare_TX={},
    BotsPortal_T5={}, BotsBZS_T5={}, Easy={}, Medium={}, Hard={}, Harder_AID={}, Default={},
}

case("L4 v6.0: SetGroup(pvp) — ally/enemy кнопки активны", function()
    env.UI.ModPanelWnd:SetGroup("pvp")
    check(env._G.ModCfg.currentGroup == "pvp", "currentGroup = " .. tostring(env._G.ModCfg.currentGroup))
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    check(g.allyBots == 5 and g.enemyBots == 6, "pvp defaults: ally=" .. tostring(g.allyBots) .. " enemy=" .. tostring(g.enemyBots))
end)

case("L4 v6.0: SetGroup(pve) — team кнопки активны", function()
    env.UI.ModPanelWnd:SetGroup("pve")
    check(env._G.ModCfg.currentGroup == "pve", "currentGroup = " .. tostring(env._G.ModCfg.currentGroup))
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    check(g.teamBots == 3 and g.teamAi == "Mod_Smart_T5", "pve defaults: teamBots=" .. tostring(g.teamBots) .. " teamAi=" .. tostring(g.teamAi))
end)

case("L4 v6.0: SetGroup(boss) — team кнопки активны", function()
    env.UI.ModPanelWnd:SetGroup("boss")
    check(env._G.ModCfg.currentGroup == "boss", "currentGroup = " .. tostring(env._G.ModCfg.currentGroup))
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    check(g.teamBots == 7 and g.enemyAi == "Mod_Nightmare_TX", "boss defaults: teamBots=" .. tostring(g.teamBots) .. " enemyAi=" .. tostring(g.enemyAi))
end)

case("L4 v6.0: SetBots(ally, +1) увеличивает allyBots в pvp", function()
    env.UI.ModPanelWnd:SetGroup("pvp")
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    g.allyBots = 0; g.enemyBots = 0
    env.UI.ModPanelWnd:SetBots(1, "ally")
    local g2 = env.UI.ModPanelWnd:GetGroupCfg()
    check(g2.allyBots == 1, "allyBots = " .. tostring(g2 and g2.allyBots))
    env.UI.ModPanelWnd:SetBots(-1, "ally")
end)

case("L4 v6.0: SetBots(enemy, +2) увеличивает enemyBots в pvp", function()
    env.UI.ModPanelWnd:SetGroup("pvp")
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    g.allyBots = 0; g.enemyBots = 0
    env.UI.ModPanelWnd:SetBots(2, "enemy")
    local g2 = env.UI.ModPanelWnd:GetGroupCfg()
    check(g2.enemyBots == 2, "enemyBots = " .. tostring(g2 and g2.enemyBots))
    env.UI.ModPanelWnd:SetBots(-2, "enemy")
end)

case("L4 v6.0: SetBots(team, +3) увеличивает teamBots в pve", function()
    env.UI.ModPanelWnd:SetGroup("pve")
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    g.teamBots = 0
    env.UI.ModPanelWnd:SetBots(3, "team")
    local g2 = env.UI.ModPanelWnd:GetGroupCfg()
    check(g2.teamBots == 3, "teamBots = " .. tostring(g2 and g2.teamBots))
    env.UI.ModPanelWnd:SetBots(-3, "team")
end)

case("L4 v6.0: GetCurrentTotalBots — сумма ally+enemy (pvp)", function()
    env.UI.ModPanelWnd:SetGroup("pvp")
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    g.allyBots = 0; g.enemyBots = 0
    env.UI.ModPanelWnd:SetBots(4, "ally")
    env.UI.ModPanelWnd:SetBots(5, "enemy")
    local total = env.UI.ModPanelWnd:GetCurrentTotalBots()
    check(total == 9, "totalBots = " .. tostring(total) .. ", ожидалось 9")
    env.UI.ModPanelWnd:SetBots(-4, "ally")
    env.UI.ModPanelWnd:SetBots(-5, "enemy")
end)

case("L4 v6.0: GetCurrentTotalBots — teamBots (pve)", function()
    env.UI.ModPanelWnd:SetGroup("pve")
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    g.teamBots = 0
    env.UI.ModPanelWnd:SetBots(7, "team")
    local total = env.UI.ModPanelWnd:GetCurrentTotalBots()
    check(total == 7, "totalBots (pve) = " .. tostring(total) .. ", ожидалось 7")
    env.UI.ModPanelWnd:SetBots(-7, "team")
end)

case("L4 v6.0: SetAi(ally) и SetAi(enemy) меняют ai-пресеты в pvp", function()
    env.UI.ModPanelWnd:SetGroup("pvp")
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    g.allyAi = "Mod_Smart_T3"; g.enemyAi = "Mod_Smart_T5"
    env.UI.ModPanelWnd:SetAi("ally", "Mod_Nightmare_TX")
    local g2 = env.UI.ModPanelWnd:GetGroupCfg()
    check(g2.allyAi == "Mod_Nightmare_TX", "allyAi = " .. tostring(g2 and g2.allyAi))
    env.UI.ModPanelWnd:SetAi("enemy", "Mod_Smart_T3")
    check(g2.enemyAi == "Mod_Smart_T3", "enemyAi = " .. tostring(g2 and g2.enemyAi))
    env.UI.ModPanelWnd:SetAi("ally", "Mod_Smart_T3")
    env.UI.ModPanelWnd:SetAi("enemy", "Mod_Smart_T5")
end)

case("L4 v6.0: SetAi(team) и SetAi(enemy) меняют ai-пресеты в pve/boss", function()
    env.UI.ModPanelWnd:SetGroup("pve")
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    g.teamAi = "Mod_Smart_T5"; g.enemyAi = "Mod_Nightmare_TX"
    env.UI.ModPanelWnd:SetAi("team", "Mod_Nightmare_TX")
    local g2 = env.UI.ModPanelWnd:GetGroupCfg()
    check(g2.teamAi == "Mod_Nightmare_TX", "teamAi = " .. tostring(g2 and g2.teamAi))
    env.UI.ModPanelWnd:SetAi("enemy", "Mod_Smart_T3")
    check(g2.enemyAi == "Mod_Smart_T3", "enemyAi = " .. tostring(g2 and g2.enemyAi))
    env.UI.ModPanelWnd:SetAi("team", "Mod_Smart_T5")
    env.UI.ModPanelWnd:SetAi("enemy", "Mod_Nightmare_TX")
end)

case("L4 v6.0: ApplyGodMode включает/выключает бессмертие", function()
    local ok = pcall(function() env.UI.ModPanelWnd:ApplyGodMode(true) end)
    check(ok == true, "ApplyGodMode(true) упал")
    check(env._G.ModCfg.ship.godMode == true, "godMode не установлен: " .. tostring(env._G.ModCfg.ship and env._G.ModCfg.ship.godMode))
    local ok2 = pcall(function() env.UI.ModPanelWnd:ApplyGodMode(false) end)
    check(ok2 == true, "ApplyGodMode(false) упал")
end)

case("L4 v6.0: ApplyShipStats применяет множители ко всем кораблям (без аргумента)", function()
    env._G.ModCfg.ship.hullMult = 2
    env._G.ModCfg.ship.dmgMult = 3
    local ok = pcall(function() env.UI.ModPanelWnd:ApplyShipStats() end)
    check(ok == true, "ApplyShipStats() без аргумента упал")
    local Def = env.Def
    local found_ship = false
    if type(Def) == "table" then
        for name, def in pairs(Def) do
            if type(def) == "table" and (def.class == "SpaceShip" or def.className == "SpaceShip") then
                if def.hull == 2000 then found_ship = true; break end
            end
        end
    end
    check(found_ship or type(env.Def.SpaceShip_Test) == "table", "ApplyShipStats не применил множители к кораблям")
    check(env._G.ModCfg.dmg == 3, "ModCfg.dmg = " .. tostring(env._G.ModCfg.dmg))
    env.UI.ModPanelWnd:ResetShipStats()
end)

case("L4 v6.0: ApplyShipStats с именем дефа применяет к конкретному кораблю", function()
    env.Def.SpaceShip_Test = { class="SpaceShip", health=1000, hull=1000, max_health=1000, hull_regen=10,
        shield=500, max_shield=500, shield_regen=5, max_speed=200, speed=200, energy=300, max_energy=300, energy_regen=15 }
    env._G.ModCfg.ship.hullMult = 2
    env._G.ModCfg.ship.dmgMult = 3
    local ok = pcall(function() env.UI.ModPanelWnd:ApplyShipStats("SpaceShip_Test") end)
    check(ok == true, "ApplyShipStats(SpaceShip_Test) упал")
    local d = env.Def.SpaceShip_Test
    check(d.hull == 2000, "hull после ApplyShipStats = " .. tostring(d and d.hull) .. ", ожидалось 2000")
    env.UI.ModPanelWnd:ResetShipStats()
end)

case("L4 v6.0: ApplyLiveBattleSettings работает без ошибок", function()
    local ok = pcall(function() env.UI.ModPanelWnd:ApplyLiveBattleSettings() end)
    check(ok == true, "ApplyLiveBattleSettings() упал")
end)

case("L4 v6.0: ResetShipStats сбрасывает все множители в 1", function()
    env._G.ModCfg.ship.hullMult = 5; env._G.ModCfg.ship.shieldMult = 5
    env._G.ModCfg.ship.dmgMult = 5; env._G.ModCfg.ship.speedMult = 5; env._G.ModCfg.ship.energyMult = 5
    env.UI.ModPanelWnd:ResetShipStats()
    local s = env._G.ModCfg.ship
    check(s.hullMult == 1 and s.shieldMult == 1 and s.dmgMult == 1 and s.speedMult == 1 and s.energyMult == 1 and s.godMode == false,
        "множители не сброшены: hull=" .. tostring(s.hullMult) .. " shield=" .. tostring(s.shieldMult) .. " dmg=" .. tostring(s.dmgMult) .. " god=" .. tostring(s.godMode))
end)

case("L4 v6.0: OnBtnClick(GroupBoss) переключает на boss и меняет teamBots", function()
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_GroupBoss)
    check(env._G.ModCfg.currentGroup == "boss", "currentGroup после GroupBoss = " .. tostring(env._G.ModCfg.currentGroup))
    local g = env.UI.ModPanelWnd:GetGroupCfg()
    check(g.teamBots == 7, "boss teamBots = " .. tostring(g.teamBots))
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_GroupPvp)
end)

case("L4 v6.0: OnBtnClick(StartBoss) запускает выбранного босса", function()
    local ok = pcall(function()
        env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_StartBoss)
    end)
    check(ok == true, "OnBtnClick(StartBoss) упал")
end)

case("L4 v6.0: OnBtnClick(StartPvE) запускает выбранную PvE", function()
    local ok = pcall(function()
        env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_StartPvE)
    end)
    check(ok == true, "OnBtnClick(StartPvE) упал")
end)

case("L4 v6.0: OnBtnClick(StartInstant) запускает мгновенный бой", function()
    local ok = pcall(function()
        env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_StartInstant)
    end)
    check(ok == true, "OnBtnClick(StartInstant) упал")
end)

case("L4 v6.0: OnBtnClick(StartBrawl) запускает потасовку", function()
    local ok = pcall(function()
        env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_StartBrawl)
    end)
    check(ok == true, "OnBtnClick(StartBrawl) упал")
end)

case("L4 v6.0: OnBtnClick(GodMode) переключает God Mode", function()
    local before = env._G.ModCfg.ship.godMode
    local ok = pcall(function() env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_GodMode) end)
    check(ok == true, "OnBtnClick(GodMode) упал")
    check(env._G.ModCfg.ship.godMode ~= before, "God Mode не переключился: было " .. tostring(before) .. " стало " .. tostring(env._G.ModCfg.ship.godMode))
end)

case("L4 v6.0: OnBtnClick(ShipReset) сбрасывает характеристики корабля", function()
    env._G.ModCfg.ship.hullMult = 5
    local ok = pcall(function() env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_ShipReset) end)
    check(ok == true, "OnBtnClick(ShipReset) упал")
    check(env._G.ModCfg.ship.hullMult == 1, "hullMult после сброса = " .. tostring(env._G.ModCfg.ship.hullMult))
end)

case("L4 v6.0: OnBtnClick(Close) вызывает ClosePanel без ошибок", function()
    local ok = pcall(function() env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_Close) end)
    check(ok == true, "OnBtnClick(Close) упал")
end)

case("L4 v6.0: Refresh() работает без ошибок", function()
    local ok = pcall(function() env.UI.ModPanelWnd:Refresh() end)
    check(ok == true, "Refresh() упал")
end)

case("L4 v6.0: SaveLiveBots() без io не пишет на диск (возвращает false)", function()
    local res = env.UI.ModPanelWnd:SaveLiveBots()
    check(res == false, "SaveLiveBots() вернул " .. tostring(res))
end)

rawset(env, "io", real_io)

print(string.format("  L4 panel info: instMaps=%d bossList=%d pveMissions=%d allMaps=%d",
    #(env.UI.ModPanelWnd.instMaps or {}), #(env.UI.ModPanelWnd.bossList or {}),
    #(env.UI.ModPanelWnd:GetPveMissions()), #(env.UI.ModPanelWnd:GetAllMaps())))
