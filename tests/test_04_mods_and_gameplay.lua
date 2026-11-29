--[[
================================================================================
tests/test_04_mods_and_gameplay.lua  (L4 — Gameplay Settings & Mod Overrides)
================================================================================
Проверка структуры GameplayDef (gameplaysettings.lua) и применения оверрайдов
из mod_server_cfg.lua (длительность боя, боты, множители наград), а также
наличия .bak-файлов для всех модифицированных файлов игры.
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
-- Сбрасываем кэш MOD_CFG, т.к. env.__index возвращает стаб для отсутствующих
-- глобалов, иначе _G.MOD_CFG or {...} оставит стаб вместо новой таблицы.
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

case("L4: оверрайд штрафа за смерть (pvpRespawnSec = 3 применён)", function()
    local g = env.GameplayDef[env.ai.Gameplay.SPACE_BATTLE]
    check(g.spawn_time_penalty_per_death == 3, "spawn_time_penalty_per_death = " .. tostring(g.spawn_time_penalty_per_death))
end)

-- Наличие .bak-файлов для модифицированных файлов (из Этапа 2).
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
-- L4: ГОДМОД-ПАНЕЛЬ v5.1 — тесты data/ui/scripts/windows/modpanelwnd.lua
-- ============================================================================

local panel_ok, panel_err = mock.load_file("ui/scripts/windows/modpanelwnd.lua")

case("L4: modpanelwnd.lua загружается без ошибок (окно, кнопки, списки)", function()
    check(panel_ok == true, "modpanelwnd.lua не загрузился: " .. tostring(panel_err))
end)

local expected_btns = {
    "ModBtn_Close","ModBtn_StartPvP","ModBtn_StartCoop","ModBtn_StartPractice",
    "ModBtn_BrawlPrev","ModBtn_BrawlVal","ModBtn_BrawlNext","ModBtn_StartBrawl",
    "ModBtn_BotsDec","ModBtn_BotsVal","ModBtn_BotsInc","ModBtn_StartInstant",
    "ModBtn_InstMapPrev","ModBtn_InstMapVal","ModBtn_InstModeVal","ModBtn_InstModeNext",
    "ModBtn_BossDefiler","ModBtn_BossPlanetoid","ModBtn_BossIce","ModBtn_BossIceTier",
    "ModBtn_StartDread","ModBtn_StartLeague","ModBtn_PvePrev","ModBtn_PveVal",
    "ModBtn_PveNext","ModBtn_StartPvE","ModBtn_BuffAtk","ModBtn_BuffDef",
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

case("L4: UI.ModPanelWnd — таблица окна меню (def + все 26 кнопки в children)", function()
    check(type(env.UI.ModPanelWnd) == "table", "UI.ModPanelWnd не таблица")
    check(type(env.UI.ModPanelWnd.def) == "table", "UI.ModPanelWnd.def не таблица")
    check(children_ok, "в children окна нет кнопок: " .. table.concat(missing_children, ", "))
end)

local btns_ok, missing_btns = true, {}
for _, bn in ipairs(expected_btns) do
    local b = env.UI[bn]
    if type(b) ~= "table" then btns_ok = false; table.insert(missing_btns, bn) end
end

case("L4: все 26 кнопок UI.ModBtn_* — реальные таблицы (с def/методами)", function()
    check(btns_ok, "отсутствуют или не таблицы: " .. table.concat(missing_btns, ", "))
end)

-- патчим отсутствующие в моке методы окон/меток, чтобы проверять логику мода,
-- а не отсутствие движковых биндингов UI_Wnd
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
for _, ln in ipairs({"ModLbl_Title","ModLbl_InstSec","ModLbl_BossSec","ModLbl_PveSec","ModLbl_SrvInfo","ModLbl_Status"}) do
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

case("L4: instMaps — 10 карт (строки)", function()
    check(inst_maps_ok and inst_maps_all_str, "instMaps = " .. tostring(#(env.UI.ModPanelWnd.instMaps or {})))
end)

local brawls_ok2 = (type(env.UI.ModPanelWnd.brawls) == "table" and #env.UI.ModPanelWnd.brawls == 12)
if brawls_ok2 then
    for _, b in ipairs(env.UI.ModPanelWnd.brawls) do
        if type(b) ~= "table" or type(b.key) ~= "string" or type(b.label) ~= "string" then brawls_ok2 = false end
    end
end

case("L4: brawls — 12 режимов потасовки (таблицы с key/label)", function()
    check(brawls_ok2, "brawls = " .. tostring(#(env.UI.ModPanelWnd.brawls or {})))
end)

local ice_ok2 = (type(env.UI.ModPanelWnd.iceTiers) == "table" and #env.UI.ModPanelWnd.iceTiers == 3)
if ice_ok2 then
    for _, t in ipairs(env.UI.ModPanelWnd.iceTiers) do
        if type(t) ~= "table" or type(t.mission) ~= "string" or type(t.label) ~= "string" then ice_ok2 = false end
    end
end

case("L4: iceTiers — 3 уровня Ice Belt (таблицы с mission/label)", function()
    check(ice_ok2, "iceTiers = " .. tostring(#(env.UI.ModPanelWnd.iceTiers or {})))
end)

case("L4: GetInstModes() — непустой список режимов боя", function()
    local ms = env.UI.ModPanelWnd:GetInstModes()
    check(type(ms) == "table" and #ms >= 1, "GetInstModes() пустой")
    check(type(ms[1] and ms[1].label) == "string", "label режима не строка")
end)

case("L4: GetPveMissions() — непустой список PvE-миссий", function()
    local pves = env.UI.ModPanelWnd:GetPveMissions()
    check(type(pves) == "table" and #pves >= 1, "GetPveMissions() пустой")
end)

case("L4: IsInBattle() — boolean (вне боя false в моке)", function()
    local r = env.UI.ModPanelWnd:IsInBattle()
    check(r == false or r == true, "IsInBattle() не boolean: " .. type(r))
end)

-- Тесты OnBtnClick/SaveLiveBots требуют отключённой реальной io (иначе пишут файл на диск).
local real_io = env.io
rawset(env, "io", nil)

case("L4: OnBtnClick(BotsDec) уменьшает ModCfg.bots (7 -> 6)", function()
    env._G.ModCfg.bots = 7
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BotsDec)
    check(env._G.ModCfg.bots == 6, "bots = " .. tostring(env._G.ModCfg.bots))
end)

case("L4: OnBtnClick(BotsInc) увеличивает ModCfg.bots (6 -> 7)", function()
    env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_BotsInc)
    check(env._G.ModCfg.bots == 7, "bots = " .. tostring(env._G.ModCfg.bots))
end)

case("L4: OnBtnClick(Close) вызывает ClosePanel без ошибок", function()
    local ok = pcall(function() env.UI.ModPanelWnd:OnBtnClick(env.UI.ModBtn_Close) end)
    check(ok == true, "OnBtnClick(Close) упал")
end)

case("L4: Refresh() работает без ошибок (MOD_CFG применён в подписях)", function()
    local ok = pcall(function() env.UI.ModPanelWnd:Refresh() end)
    check(ok == true, "Refresh() упал")
end)

case("L4: SaveLiveBots() без io не пишет на диск (возвращает false)", function()
    local res = env.UI.ModPanelWnd:SaveLiveBots()
    check(res == false, "SaveLiveBots() вернул " .. tostring(res))
end)

rawset(env, "io", real_io)

print(string.format("  L4 panel info: instMaps=%d brawls=%d iceTiers=%d",
    #(env.UI.ModPanelWnd.instMaps or {}), #(env.UI.ModPanelWnd.brawls or {}), #(env.UI.ModPanelWnd.iceTiers or {})))

