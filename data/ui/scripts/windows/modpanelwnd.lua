-- GODMODE MOD PANEL v6.0
-- Full mod menu: per-team bots, AI presets per group, any PvE/Boss map,
-- live battle settings, God Mode, ship stats modification, chat commands.

_G.ModCfg = _G.ModCfg or {
    bots            = 7,
    ai              = "Mod_Smart_T5",
    currentGroup    = "pvp",        -- pvp | coop | practice | brawl | pve | boss
    startMethod     = "MM_QUEUE",   -- MM_QUEUE | CUSTOM_LOBBY | PRACTICE
    mapIdx          = 1,
    modeIdx         = 1,
    brawlIdx        = 1,
    iceTierIdx      = 3,
    pveMission      = "",
    bossIdx         = 1,
    groups = {
        pvp     = { allyBots=5,  enemyBots=6,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        coop    = { allyBots=0,  enemyBots=7,  allyAi="",              enemyAi="Mod_Smart_T5" },
        practice= { allyBots=0,  enemyBots=7,  allyAi="",              enemyAi="Mod_Smart_T5" },
        brawl   = { allyBots=5,  enemyBots=6,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        pve     = { teamBots=3,  teamAi="Mod_Smart_T5",  enemyAi="Mod_Nightmare_TX" },
        boss    = { teamBots=7,  teamAi="Mod_Smart_T5",  enemyAi="Mod_Nightmare_TX" },
    },
    dmg  = 1.0,
    resp = 1.0,
    ff   = false,
    bal  = false,
    noresp = false,
    map  = "s1338_devilsjaw",
    mode = 4,
    ship = {
        godMode  = false,
        hullMult = 1.0,
        shieldMult = 1.0,
        dmgMult  = 1.0,
        speedMult = 1.0,
        energyMult = 1.0,
    },
}

local AI_PRESETS = {"Mod_Targets","Mod_Smart_T3","Mod_Smart_T5","Mod_Nightmare_TX","BotsPortal_T5","BotsBZS_T5","Easy","Medium","Hard","Harder_AID","Default"}

local function AiPresetValid(name)
    if type(name) ~= "string" or name == "" then return false end
    return type(_G.AiPreset) == "table" and type(_G.AiPreset[name]) == "table"
end

local function CycleList(list, cur, delta)
    if type(list) ~= "table" or #list == 0 then return cur end
    local i = 1
    for k, v in ipairs(list) do if v == cur then i = k; break end end
    i = i + delta
    if i < 1 then i = #list elseif i > #list then i = 1 end
    return list[i]
end

local function Cut(s, n)
    s = tostring(s or ""); local c, i, l = 0, 1, string.len(s)
    while i <= l do
        local b = string.byte(s, i); local st = 1
        if b >= 240 then st = 4 elseif b >= 224 then st = 3 elseif b >= 192 then st = 2 end
        c = c + 1; if c > n then return string.sub(s, 1, i - 1) .. ".." end; i = i + st
    end; return s
end

local function Btn(name, x, y, w, h, bg, hov, txt, tx, ty)
    bg = bg or UI:ARGB(0xff,0x16,0x2e,0x4a); hov = hov or UI:ARGB(0xff,0x28,0x54,0x85)
    tx = tx or 10; ty = ty or math.max(2, math.floor((h - 18) * 0.5))
    local fg = UI:ARGB(0xff,0xff,0xff,0xff); txt = txt or name
    local t = { _x=x,_y=y,_w=w,_h=h,_bg=bg,_hov=hov,_fg=fg,_txt=txt, def={
        className="Wnd", props={name=name, style=UI.WS_UPDATE_IF_VISIBLE, rectAbs=Quat(x,y,w,h)},
        layers={ numLayers=2,
            {layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=bg},
            {layerType=UI.LAYER_TEXT, rect=Quat(tx,ty,math.max(20,w-tx-6),22), formatFlags=FONT.TF_LEFT+FONT.TF_TOP+FONT.TF_SINGLELINE+FONT.TF_NOCLIP, formatInfoSz={1,1}, font={fontName="Small"}, color=fg, text=txt}
        }
    }}
    function t:F_PostLoad() if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end; self:SetPos(self._x,self._y); self:SetWidth(self._w); self:SetHeight(self._h); self:SetColor(self._bg,0); self:SetColor(self._fg,1); self:SetText(tostring(self._txt),1) end
    function t:SetLabel(s) self._txt=tostring(s); self:SetText(self._txt,1) end
    function t:F_OnMouseIn() self:SetColor(self._hov,0); return true end
    function t:F_OnMouseOut() self:SetColor(self._bg,0); return true end
    function t:F_OnMouseLButtonDown() if UI.ModPanelWnd and UI.ModPanelWnd.OnBtnClick then return UI.ModPanelWnd:OnBtnClick(self) end; return true end
    return t
end

local function Lbl(name, x, y, w, h, col, txt, bg)
    local lys = bg and { numLayers=2,
        {layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=bg},
        {layerType=UI.LAYER_TEXT, rect=Quat(10,math.max(2,math.floor((h-18)*0.5)),w-20,h-4), formatFlags=FONT.TF_LEFT+FONT.TF_TOP+FONT.TF_SINGLELINE+FONT.TF_NOCLIP, formatInfoSz={1,1}, font={fontName="Small"}, color=col, text=txt}
    } or { numLayers=1,
        {layerType=UI.LAYER_TEXT, rect=Quat(0,2,w,h), formatFlags=FONT.TF_LEFT+FONT.TF_TOP+FONT.TF_SINGLELINE+FONT.TF_NOCLIP, formatInfoSz={1,1}, font={fontName="Small"}, color=col, text=txt}
    }
    local t = { _x=x,_y=y,_w=w,_h=h,_col=col,_bg=bg,_txt=txt, def={ className="Wnd", props={name=name, style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_NOT_MOUSE_REACT+UI.WS_NOT_KB_REACT, rectAbs=Quat(x,y,w,h)}, layers=lys } }
    function t:F_PostLoad() if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end; self:SetPos(self._x,self._y); self:SetWidth(self._w); self:SetHeight(self._h); if self._bg then self:SetColor(self._bg,0); self:SetColor(self._col,1); self:SetText(self._txt,1) else self:SetColor(self._col,0); self:SetText(self._txt,0) end end
    return t
end

UI.ModHeaderBg = { def={ className="Wnd", props={name="ModHeaderBg", style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_NOT_MOUSE_REACT+UI.WS_NOT_KB_REACT, rectAbs=Quat(0,0,800,48)}, layers={numLayers=1,{layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=UI:ARGB(0xff,0x11,0x22,0x36)}} } }
function UI.ModHeaderBg:F_PostLoad() if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end; self:SetPos(0,0); self:SetWidth(800); self:SetHeight(48); self:SetColor(UI:ARGB(0xff,0x11,0x22,0x36),0) end

local cG,cC,cM,cS = UI:ARGB(0xff,0xff,0xd2,0x4d), UI:ARGB(0xff,0x66,0xd9,0xff), UI:ARGB(0xff,0x7f,0xff,0xb2), UI:ARGB(0xff,0xb8,0xd0,0xe8)
local cR,cRH = UI:ARGB(0xff,0x6e,0x1e,0x26), UI:ARGB(0xff,0xa8,0x2a,0x37)
local cGr,cGrH = UI:ARGB(0xff,0x1e,0x4d,0x38), UI:ARGB(0xff,0x2b,0x70,0x52)
local cBl,cBlH = UI:ARGB(0xff,0x1f,0x57,0x8f), UI:ARGB(0xff,0x2f,0x7c,0xc9)
local cMd,cMdH = UI:ARGB(0xff,0x1d,0x38,0x59), UI:ARGB(0xff,0x2c,0x55,0x87)
local cPr,cPrH = UI:ARGB(0xff,0x4f,0x23,0x6b), UI:ARGB(0xff,0x79,0x36,0xa3)
local cBr,cBrH = UI:ARGB(0xff,0x4a,0x34,0x19), UI:ARGB(0xff,0x70,0x4f,0x26)
local cY,cYH = UI:ARGB(0xff,0xff,0xd2,0x4d), UI:ARGB(0xff,0xff,0xe8,0x8c)

UI.ModLbl_Title   = Lbl("ModLbl_Title",   24, 13, 700, 24, cG, "GODMODE MOD v6.0   |   [F9] Toggle   |   Bots/AI + Live + God Mode + Ship")
UI.ModLbl_InstSec = Lbl("ModLbl_InstSec", 25, 140, 750, 22, cC, "--- INSTANT / CUSTOM BATTLE ---")
UI.ModLbl_BossSec = Lbl("ModLbl_BossSec", 25, 250, 750, 22, cC, "--- BOSS BATTLES (24/7 UNLOCKED) & ARENA ---")
UI.ModLbl_PveSec  = Lbl("ModLbl_PveSec",  25, 350, 750, 22, cC, "--- PvE MISSIONS & UNLIMITED BUFFS ---")
UI.ModLbl_ShipSec = Lbl("ModLbl_ShipSec", 25, 440, 750, 22, cC, "--- SHIP STATS & GOD MODE ---")
UI.ModLbl_SrvInfo = Lbl("ModLbl_SrvInfo", 25, 512, 750, 32, cS, "MM defaults: edit in Nastroyki_Rezhimov_i_Bossov.bat", UI:ARGB(0xff,0x0d,0x1a,0x2b))
UI.ModLbl_Status  = Lbl("ModLbl_Status",  25, 550, 750, 38, cM, "Ready. Set Bots/AI and click START or use / commands.", UI:ARGB(0xff,0x08,0x10,0x1a))

-- Main mode buttons
UI.ModBtn_StartPvP      = Btn("ModBtn_StartPvP",      25,  56,  240, 34, cGr, cGrH, "PLAY PvP (MM)")
UI.ModBtn_StartCoop     = Btn("ModBtn_StartCoop",     280, 56,  240, 34, cGr, cGrH, "PLAY Coop vs AI (MM)")
UI.ModBtn_StartPractice = Btn("ModBtn_StartPractice", 535, 56,  240, 34, cGr, cGrH, "PLAY Practice (MM)")

-- Start method + bots row
UI.ModBtn_StartMethod   = Btn("ModBtn_StartMethod",   25,  98,  120, 34, cMd, cMdH, "Method: MM")
UI.ModBtn_AllyBotsDec   = Btn("ModBtn_AllyBotsDec",   155, 98,  50,  34, cMd, cMdH, "-", 22, 6)
UI.ModBtn_AllyBotsVal   = Btn("ModBtn_AllyBotsVal",   210, 98,  150, 34, cMd, cMdH, "Allies: 5")
UI.ModBtn_AllyBotsInc   = Btn("ModBtn_AllyBotsInc",   370, 98,  50,  34, cMd, cMdH, "+", 22, 6)
UI.ModBtn_EnemyBotsDec  = Btn("ModBtn_EnemyBotsDec",  430, 98,  50,  34, cMd, cMdH, "-", 22, 6)
UI.ModBtn_EnemyBotsVal  = Btn("ModBtn_EnemyBotsVal",  485, 98,  150, 34, cMd, cMdH, "Enemies: 6")
UI.ModBtn_EnemyBotsInc  = Btn("ModBtn_EnemyBotsInc",  645, 98,  50,  34, cMd, cMdH, "+", 22, 6)

-- Instant start
UI.ModBtn_StartInstant  = Btn("ModBtn_StartInstant",  25,  140, 260, 34, cBl, cBlH, "INSTANT START!", 40, 6)

-- Map / Mode row
UI.ModBtn_InstMapPrev   = Btn("ModBtn_InstMapPrev",   300, 140, 95,  34, cMd, cMdH, "< Map")
UI.ModBtn_InstMapVal    = Btn("ModBtn_InstMapVal",    405, 140, 262, 34, cMd, cMdH, "Map: ...")
UI.ModBtn_InstModeVal   = Btn("ModBtn_InstModeVal",   678, 140, 285, 34, cMd, cMdH, "Mode: ...")
UI.ModBtn_InstModeNext  = Btn("ModBtn_InstModeNext",  973, 140, 82,  34, cMd, cMdH, "Mode >")

-- AI row
UI.ModBtn_AllyAiVal     = Btn("ModBtn_AllyAiVal",     25,  182, 240, 34, cMd, cMdH, "Ally AI: ...")
UI.ModBtn_EnemyAiVal    = Btn("ModBtn_EnemyAiVal",    280, 182, 240, 34, cMd, cMdH, "Enemy AI: ...")

-- Boss row
UI.ModBtn_BossPrev      = Btn("ModBtn_BossPrev",      25,  224, 155, 34, cMd, cMdH, "< Prev Boss")
UI.ModBtn_BossVal       = Btn("ModBtn_BossVal",       190, 224, 335, 34, cMd, cMdH, "Boss: ...")
UI.ModBtn_BossNext      = Btn("ModBtn_BossNext",      535, 224, 115, 34, cMd, cMdH, "Next >")
UI.ModBtn_StartBoss     = Btn("ModBtn_StartBoss",     660, 224, 115, 34, cBl, cBlH, "START!")

-- Quick boss buttons
UI.ModBtn_BossDefiler   = Btn("ModBtn_BossDefiler",   25,  266, 240, 34, cPr, cPrH, "BOSS: Defiler (pve_raid)")
UI.ModBtn_BossPlanetoid = Btn("ModBtn_BossPlanetoid", 280, 266, 240, 34, cPr, cPrH, "BOSS: Leviathan (Planetoid)")
UI.ModBtn_BossIce       = Btn("ModBtn_BossIce",       535, 266, 240, 34, cPr, cPrH, "BOSS: Ice Belt (Harvester)")
UI.ModBtn_BossIceTier   = Btn("ModBtn_BossIceTier",   25,  308, 240, 34, cMd, cMdH, "Ice Belt Tier: T5")

-- PvE row
UI.ModBtn_PvePrev       = Btn("ModBtn_PvePrev",       280, 308, 155, 34, cMd, cMdH, "< Prev PvE")
UI.ModBtn_PveVal        = Btn("ModBtn_PveVal",        445, 308, 300, 34, cMd, cMdH, "PvE: ...")
UI.ModBtn_PveNext       = Btn("ModBtn_PveNext",       755, 308, 115, 34, cMd, cMdH, "Next >")
UI.ModBtn_StartPvE      = Btn("ModBtn_StartPvE",      25,  350, 240, 34, cGr, cGrH, "START Selected PvE")

-- Ship stats / God Mode row
UI.ModBtn_GodMode       = Btn("ModBtn_GodMode",       280, 350, 160, 34, cR, cRH, "GOD MODE: OFF", 25, 6)
UI.ModBtn_ShipHullVal   = Btn("ModBtn_ShipHullVal",   450, 350, 120, 34, cMd, cMdH, "Hull: 1.0x")
UI.ModBtn_ShipShieldVal = Btn("ModBtn_ShipShieldVal", 580, 350, 120, 34, cMd, cMdH, "Shield: 1.0x")
UI.ModBtn_ShipDmgVal    = Btn("ModBtn_ShipDmgVal",    710, 350, 120, 34, cMd, cMdH, "Dmg: 1.0x")

UI.ModBtn_ShipSpeedVal  = Btn("ModBtn_ShipSpeedVal",  25,  392, 140, 34, cMd, cMdH, "Speed: 1.0x")
UI.ModBtn_ShipEnergyVal = Btn("ModBtn_ShipEnergyVal", 175, 392, 140, 34, cMd, cMdH, "Energy: 1.0x")
UI.ModBtn_ShipReset     = Btn("ModBtn_ShipReset",     325, 392, 120, 34, cMd, cMdH, "SHIP RESET")

-- Buffs / OW / Server
UI.ModBtn_BuffAtk       = Btn("ModBtn_BuffAtk",       455, 392, 160, 34, cBr, cBrH, "+1 PvE Attack Buff")
UI.ModBtn_BuffDef       = Btn("ModBtn_BuffDef",       625, 392, 160, 34, cBr, cBrH, "+1 PvE Defense Buff")
UI.ModBtn_StartOW       = Btn("ModBtn_StartOW",       25,  434, 160, 34, cGr, cGrH, "OPEN SPACE")
UI.ModBtn_ShowSrvInfo   = Btn("ModBtn_ShowSrvInfo",   195, 434, 240, 34, cMd, cMdH, "Refresh Server Info")
UI.ModBtn_ExitBattle    = Btn("ModBtn_ExitBattle",    445, 434, 240, 34, cR,  cRH,  "EXIT BATTLE -> Hangar")
UI.ModBtn_ApplyLive     = Btn("ModBtn_ApplyLive",     695, 434, 85,  34, cY,  cYH,  "APPLY")

-- Close
UI.ModBtn_Close         = Btn("ModBtn_Close",         750, 9,   36,  30, cR, cRH, "X", 13, 6)

-- Main window
UI.ModPanelWnd = { _allowShow = false }
UI.ModPanelWnd.def = {
    className="Wnd", props={name="ModPanelWnd", style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_REDIRECT_ACTIVATION_TO_CHILDREN, rectAbs=Quat(112,74,800,600), activationOrder=100},
    layers={numLayers=1,{layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=UI:ARGB(0xeb,0x0b,0x14,0x20)}},
    children={
        "UI.ModHeaderBg","UI.ModLbl_Title","UI.ModLbl_InstSec","UI.ModLbl_BossSec","UI.ModLbl_PveSec","UI.ModLbl_ShipSec","UI.ModLbl_SrvInfo","UI.ModLbl_Status","UI.ModBtn_Close",
        "UI.ModBtn_StartPvP","UI.ModBtn_StartCoop","UI.ModBtn_StartPractice",
        "UI.ModBtn_StartMethod","UI.ModBtn_AllyBotsDec","UI.ModBtn_AllyBotsVal","UI.ModBtn_AllyBotsInc",
        "UI.ModBtn_EnemyBotsDec","UI.ModBtn_EnemyBotsVal","UI.ModBtn_EnemyBotsInc",
        "UI.ModBtn_StartInstant",
        "UI.ModBtn_InstMapPrev","UI.ModBtn_InstMapVal","UI.ModBtn_InstModeVal","UI.ModBtn_InstModeNext",
        "UI.ModBtn_AllyAiVal","UI.ModBtn_EnemyAiVal",
        "UI.ModBtn_BossPrev","UI.ModBtn_BossVal","UI.ModBtn_BossNext","UI.ModBtn_StartBoss",
        "UI.ModBtn_BossDefiler","UI.ModBtn_BossPlanetoid","UI.ModBtn_BossIce","UI.ModBtn_BossIceTier",
        "UI.ModBtn_PvePrev","UI.ModBtn_PveVal","UI.ModBtn_PveNext","UI.ModBtn_StartPvE",
        "UI.ModBtn_GodMode","UI.ModBtn_ShipHullVal","UI.ModBtn_ShipShieldVal","UI.ModBtn_ShipDmgVal",
        "UI.ModBtn_ShipSpeedVal","UI.ModBtn_ShipEnergyVal","UI.ModBtn_ShipReset",
        "UI.ModBtn_BuffAtk","UI.ModBtn_BuffDef","UI.ModBtn_StartOW","UI.ModBtn_ShowSrvInfo","UI.ModBtn_ExitBattle","UI.ModBtn_ApplyLive"
    }
}

-- Data lists
UI.ModPanelWnd.instMaps = {"s1338_devilsjaw","s1420_ceres3_northmsite","s1420_ceres3_asteroidcity","s8256_thar_barrierdebris","s1338_pandora_dreadnwreck","s1338_pandora_anomaly","s1347_smallstation","pvp_fed_test_map","s1340_thar_alienruins","s8256_thar_lavastone"}

UI.ModPanelWnd.brawls = {
    {key="gtdm",label="GTDM (x3 Damage)"},{key="one_against_all",label="One Against All (FFA)"},{key="hunger_games",label="Hunger Games (BR)"},
    {key="zombie",label="Zombie / Infection"},{key="three_teams_dm",label="Three Teams DM"},{key="capture_the_base",label="Capture the Base"},
    {key="sentinel",label="Sentinel (Beacon Hunt)"},{key="close_distance",label="Close Distance"},{key="autogen_dm",label="Autogen DM"},
    {key="football",label="Space Football"},{key="atdm",label="Paper Airplanes TDM"},{key="april_control",label="Paper Airplanes Control"}
}

UI.ModPanelWnd.iceTiers = {
    {mission="pve_raid_waterharvest_t3",label="Ice Belt Tier: T3 (Rank 7-9)"},
    {mission="pve_raid_waterharvest_t4",label="Ice Belt Tier: T4 (Rank 10-12)"},
    {mission="pve_raid_waterharvest_t5",label="Ice Belt Tier: T5 (Rank 13-17)"}
}

UI.ModPanelWnd.bossList = {
    {key="pve_raid",                    label="BOSS: Defiler (pve_raid)",                mission="pve_raid"},
    {key="pve_planetoidraid",           label="BOSS: Leviathan (Planetoid)",             mission="pve_planetoidraid"},
    {key="pve_raid_waterharvest_t3",    label="BOSS: Ice Belt T3 (Harvester)",           mission="pve_raid_waterharvest_t3"},
    {key="pve_raid_waterharvest_t4",    label="BOSS: Ice Belt T4 (Harvester)",           mission="pve_raid_waterharvest_t4"},
    {key="pve_raid_waterharvest_t5",    label="BOSS: Ice Belt T5 (Harvester)",           mission="pve_raid_waterharvest_t5"},
    {key="pve_wave_nalnifan_gate_lumen",label="BOSS: Lumen (Nalnifan Gate)",             mission="pve_wave_nalnifan_gate_lumen"},
    {key="pve_wave_planet_war",         label="BOSS: Planet War",                        mission="pve_wave_planet_war"},
    {key="unlim_pve",                   label="BOSS: Unlimited PvE Waves",               mission="unlim_pve"},
}

-- Helpers -----------------------------------------------------------------
function UI.ModPanelWnd:GetGroup()
    return _G.ModCfg and _G.ModCfg.currentGroup or "pvp"
end

function UI.ModPanelWnd:GetGroupCfg()
    local g = self:GetGroup()
    if type(_G.ModCfg)=="table" and type(_G.ModCfg.groups)=="table" then
        return _G.ModCfg.groups[g] or _G.ModCfg.groups.pvp
    end
    return {allyBots=5,enemyBots=6,teamBots=3,allyAi="Mod_Smart_T3",enemyAi="Mod_Smart_T5",teamAi="Mod_Smart_T5"}
end

function UI.ModPanelWnd:GetCurrentAllyBots()
    local c = self:GetGroupCfg()
    if self:GetGroup()=="pve" or self:GetGroup()=="boss" then return c.teamBots or 3 end
    return c.allyBots or 5
end

function UI.ModPanelWnd:GetCurrentEnemyBots()
    if self:GetGroup()=="pve" or self:GetGroup()=="boss" then return 0 end
    local c = self:GetGroupCfg()
    return c.enemyBots or 6
end

function UI.ModPanelWnd:GetCurrentTeamBots()
    local c = self:GetGroupCfg()
    return c.teamBots or 3
end

function UI.ModPanelWnd:GetCurrentTotalBots()
    local g = self:GetGroup()
    if g=="pve" or g=="boss" then return self:GetCurrentTeamBots() end
    return self:GetCurrentAllyBots() + self:GetCurrentEnemyBots()
end

function UI.ModPanelWnd:GetCurrentActiveAi()
    local g = self:GetGroup()
    if g=="pve" or g=="boss" then
        local c = self:GetGroupCfg(); return c.teamAi or "Mod_Smart_T5"
    end
    local c = self:GetGroupCfg(); return c.enemyAi or "Mod_Smart_T5"
end

function UI.ModPanelWnd:GetCurrentTeamAi()
    local c = self:GetGroupCfg(); return c.teamAi or "Mod_Smart_T5"
end

function UI.ModPanelWnd:SetBots(delta, which)
    local g = self:GetGroup()
    local c = self:GetGroupCfg()
    if g=="pve" or g=="boss" then
        c.teamBots = math.max(0, math.min(11, (c.teamBots or 3) + delta))
        _G.ModCfg.bots = c.teamBots
    else
        if which=="ally" then c.allyBots = math.max(0, math.min(15, (c.allyBots or 5) + delta))
        else c.enemyBots = math.max(0, math.min(16, (c.enemyBots or 6) + delta)) end
        _G.ModCfg.bots = (c.allyBots or 0) + (c.enemyBots or 0)
    end
    _G.ModCfg.ai = self:GetCurrentActiveAi()
    self:Refresh()
end

function UI.ModPanelWnd:SetAi(which, name)
    if not AiPresetValid(name) then return false end
    local g = self:GetGroup()
    local c = self:GetGroupCfg()
    if g=="pve" or g=="boss" then
        if which=="team" then c.teamAi = name else c.enemyAi = name end
    else
        if which=="ally" then c.allyAi = name else c.enemyAi = name end
    end
    _G.ModCfg.ai = self:GetCurrentActiveAi()
    self:Refresh()
    return true
end

function UI.ModPanelWnd:GetInstModes()
    local g = (ai and ai.Gameplay) or {}; local l = {}
    for _, c in ipairs({{k="PRACTICE",n="Practice (Skirmish)"},{k="TDM",n="Team Deathmatch"},{k="CONTROL",n="Domination (Control)"},{k="CAPTURE_THE_BASE",n="Capture the Base"},{k="SPACE_BATTLE",n="Beacons (Space Battle)"},{k="KING_OF_THE_HILL",n="King of the Hill"},{k="BOMB_THE_BASE",n="Detonation (Bomb)"}}) do
        if type(g[c.k])=="number" then table.insert(l,{id=g[c.k],label=c.n}) end
    end
    if #l==0 then table.insert(l,{id=5,label="Practice"}) end; return l
end

function UI.ModPanelWnd:IsInBattle()
    if _G.GetCurrentGameMode and ai and ai.Gameplay and ai.Gameplay.NONE then return _G.GetCurrentGameMode() ~= ai.Gameplay.NONE end
    return UI.HudWnd and UI.HudWnd:IsOnScreen() or false
end

function UI.ModPanelWnd:NormalizePveMissionId(name)
    if type(name) ~= "string" then return name end
    if string.sub(name, 1, 4) == "pve." then return name end   -- уже полный id (pve.raid)
    if string.sub(name, 1, 4) == "pve_" then return name end   -- старый формат без точки (pve_raid)
    return "pve." .. name
end

function UI.ModPanelWnd:GetPveMissions()
    local r, s = {}, {}
    if type(_G.PvE_Missions) == "table" then
        for k, _ in pairs(_G.PvE_Missions) do
            if type(k) == "string" and not s[k] then s[k] = true; table.insert(r, k) end
        end
    end
    if type(_G.AvailableLobbySettings) == "table" then
        for _, e in ipairs(_G.AvailableLobbySettings) do
            if type(e.levelName) == "string" and string.sub(e.levelName, 1, 4) == "pve." then
                local m = string.sub(e.levelName, 5)
                if not s[m] then s[m] = true; table.insert(r, m) end
            end
        end
    end
    if #r == 0 then table.insert(r, "bigship_building_2_easy") end
    table.sort(r)
    return r
end

function UI.ModPanelWnd:GetAllMaps()
    local r, s = {}, {}
    for _, m in ipairs(self.instMaps) do if not s[m] then s[m] = true; table.insert(r, m) end end
    if type(_G.AvailableLobbySettings) == "table" then
        for _, e in ipairs(_G.AvailableLobbySettings) do
            if type(e.levelName) == "string" and string.sub(e.levelName, 1, 4) ~= "pve." then
                if not s[e.levelName] then s[e.levelName] = true; table.insert(r, e.levelName) end
            end
        end
    end
    table.sort(r)
    return r
end

-- Live config serialization -----------------------------------------------
local function tableToString(t, indent)
    indent = indent or ""
    local s = "{\n"
    for k, v in pairs(t) do
        local ks = type(k) == "string" and ("[" .. string.format("%q", k) .. "]") or ("[" .. tostring(k) .. "]")
        local vs
        if type(v) == "string" then vs = string.format("%q", v)
        elseif type(v) == "number" or type(v) == "boolean" then vs = tostring(v)
        elseif type(v) == "table" then vs = tableToString(v, indent .. "  ")
        else vs = "nil" end
        s = s .. indent .. "  " .. ks .. " = " .. vs .. ",\n"
    end
    s = s .. indent .. "}"
    return s
end

function UI.ModPanelWnd:SaveLiveBots()
    local data = "_G.MOD_LIVE_BOTS = " .. tostring(self:GetCurrentTotalBots()) .. "\n"
    return self:SaveLiveConfig(data)
end

local function safe_io_open(path, mode)
    if type(io) ~= "table" or type(io.open) ~= "function" then return nil end
    local ok, f = pcall(io.open, path, mode)
    if ok then return f end
    return nil
end

function UI.ModPanelWnd:SaveLiveConfig(extra)
    local cfg = {
        MOD_LIVE_BOTS = self:GetCurrentTotalBots(),
        MOD_LIVE_CFG = {
            group = _G.ModCfg.currentGroup or "pvp",
            startMethod = _G.ModCfg.startMethod or "MM_QUEUE",
            bots = _G.ModCfg.bots,
            ai = _G.ModCfg.ai,
            groups = _G.ModCfg.groups,
            ship = _G.ModCfg.ship,
            dmg = _G.ModCfg.dmg,
            resp = _G.ModCfg.resp,
        },
    }
    local ser = "return " .. tableToString(cfg)
    local f = safe_io_open("data/gamedata/mod_live_bots.lua", "w")
    if f then
        f:write(extra or ""); f:write(ser); f:write("\n"); f:close()
        local app = (os and os.getenv and os.getenv("LOCALAPPDATA")) or ""
        if app ~= "" then
            local f2 = safe_io_open(app .. "\\Targem\\StarConflict\\mod_live_bots.lua", "w")
            if f2 then f2:write(extra or ""); f2:write(ser); f2:write("\n"); f2:close() end
        end
        return true
    end
    return false
end

function UI.ModPanelWnd:ApplyLiveBattleSettings()
    self:SaveLiveConfig()
    if self:IsInBattle() then
        pcall(function()
            if sys and sys.concmd then
                sys.concmd("net_allowCheats 1")
                sys.concmd("sv_botsInTeam1 " .. tostring(self:GetCurrentAllyBots()))
                sys.concmd("sv_botsInTeam2 " .. tostring(self:GetCurrentEnemyBots()))
                sys.concmd("sv_numBots " .. tostring(self:GetCurrentTotalBots()))
                sys.concmd("bot_preset_name " .. tostring(self:GetCurrentActiveAi()))
                sys.concmd("ai_update")
            end
        end)
    end
    self:SetStatus("Live settings applied!")
end

function UI.ModPanelWnd:ApplyGodMode(enabled)
    _G.ModCfg.ship.godMode = enabled
    local s = _G.ModCfg.ship
    pcall(function()
        if enabled then
            if sys and sys.concmd then sys.concmd("net_allowCheats 1") end
            if SetCvarValue then SetCvarValue("sv_selfDamageCoef", "0") end
            if SetCvarValue then SetCvarValue("sv_teammateDamageCoef", "0") end
            if SetUndamageable then SetUndamageable(true) end
            if ActionSetUndamageable then ActionSetUndamageable(true) end
        else
            if SetCvarValue then SetCvarValue("sv_selfDamageCoef", "1") end
            if SetCvarValue then SetCvarValue("sv_teammateDamageCoef", "1") end
            if SetDamageable then SetDamageable(true) end
            if ActionSetDamageable then ActionSetDamageable(true) end
        end
    end)
    self:SaveLiveConfig()
    self:SetStatus("God Mode " .. (enabled and "ON" or "OFF"))
end

function UI.ModPanelWnd:GetSpaceShipList()
    local list = {}
    if type(_G.Def) == "table" then
        for name, def in pairs(_G.Def) do
            if type(def) == "table" and (def.class == "SpaceShip" or def.className == "SpaceShip") then
                table.insert(list, name)
            end
        end
    end
    if #list == 0 then table.insert(list, "SpaceShip_Test") end
    return list
end

function UI.ModPanelWnd:ApplyShipStats(shipDefName)
    local s = _G.ModCfg.ship
    local Def = _G.Def
    if type(Def) ~= "table" or type(shipDefName) ~= "string" then return false end
    local def = Def[shipDefName]
    if type(def) ~= "table" then return false end
    local gM = s.godMode and 1e7 or 1
    if def._orig_health == nil then def._orig_health = def.health end
    if def._orig_hull == nil then def._orig_hull = def.hull end
    if def._orig_max_health == nil then def._orig_max_health = def.max_health end
    if def._orig_hull_regen == nil then def._orig_hull_regen = def.hull_regen end
    if def._orig_shield == nil then def._orig_shield = def.shield end
    if def._orig_max_shield == nil then def._orig_max_shield = def.max_shield end
    if def._orig_shield_regen == nil then def._orig_shield_regen = def.shield_regen end
    if def._orig_max_speed == nil then def._orig_max_speed = def.max_speed end
    if def._orig_speed == nil then def._orig_speed = def.speed end
    if def._orig_energy == nil then def._orig_energy = def.energy end
    if def._orig_max_energy == nil then def._orig_max_energy = def.max_energy end
    if def._orig_energy_regen == nil then def._orig_energy_regen = def.energy_regen end
    local base = function(k) return (def["_orig_" .. k] or def[k]) end
    def.health = base("health") * s.hullMult * gM
    def.hull = base("hull") * s.hullMult * gM
    def.max_health = base("max_health") * s.hullMult * gM
    def.hull_regen = base("hull_regen") * s.hullMult * gM
    def.shield = base("shield") * s.shieldMult * gM
    def.max_shield = base("max_shield") * s.shieldMult * gM
    def.shield_regen = base("shield_regen") * s.shieldMult * gM
    def.max_speed = base("max_speed") * s.speedMult
    def.speed = base("speed") * s.speedMult
    def.energy = base("energy") * s.energyMult
    def.max_energy = base("max_energy") * s.energyMult
    def.energy_regen = base("energy_regen") * s.energyMult
    _G.ModCfg.dmg = s.dmgMult
    if SetCvarValue then SetCvarValue("sv_shipWeaponDamageCoef", tostring(s.dmgMult)) end
    if type(_G.GameplayDef) == "table" then
        for _, g in pairs(_G.GameplayDef) do
            if type(g) == "table" then g.global_damage_coef = s.dmgMult end
        end
    end
    self:SaveLiveConfig()
    self:SetStatus("Ship stats applied (" .. tostring(shipDefName) .. ")")
    return true
end

function UI.ModPanelWnd:ResetShipStats()
    local s = _G.ModCfg.ship
    s.hullMult = 1.0; s.shieldMult = 1.0; s.dmgMult = 1.0; s.speedMult = 1.0; s.energyMult = 1.0; s.godMode = false
    self:ApplyGodMode(false)
    self:Refresh()
    self:SetStatus("Ship stats reset")
end

-- UI refresh --------------------------------------------------------------
function UI.ModPanelWnd:SetStatus(m) if UI.ModLbl_Status then UI.ModLbl_Status:SetText(Cut(tostring(m),78),1) end end

function UI.ModPanelWnd:Refresh()
    local cfg = _G.ModCfg
    local group = cfg.currentGroup or "pvp"
    local g = self:GetGroupCfg()
    local sm = cfg.startMethod or "MM_QUEUE"
    UI.ModBtn_StartMethod:SetLabel("Method: " .. sm)
    if group == "pve" or group == "boss" then
        UI.ModBtn_AllyBotsVal:SetLabel("Team Bots: " .. tostring(g.teamBots or 3))
        UI.ModBtn_EnemyBotsVal:SetLabel("Team Bots: " .. tostring(g.teamBots or 3))
    else
        UI.ModBtn_AllyBotsVal:SetLabel("Allies: " .. tostring(g.allyBots or 5))
        UI.ModBtn_EnemyBotsVal:SetLabel("Enemies: " .. tostring(g.enemyBots or 6))
    end
    UI.ModBtn_AllyAiVal:SetLabel("Ally AI: " .. tostring((group=="pve" or group=="boss") and (g.teamAi or "Mod_Smart_T5") or (g.allyAi or "Mod_Smart_T3")))
    UI.ModBtn_EnemyAiVal:SetLabel("Enemy AI: " .. tostring(g.enemyAi or "Mod_Smart_T5"))
    local br = self.brawls[cfg.brawlIdx] or self.brawls[1]
    local ice = self.iceTiers[cfg.iceTierIdx] or self.iceTiers[3]
    local mn = self.instMaps[cfg.mapIdx] or self.instMaps[1]
    local ms = self:GetInstModes(); if cfg.modeIdx > #ms then cfg.modeIdx = 1 end; local md = ms[cfg.modeIdx] or ms[1]
    local boss = self.bossList[cfg.bossIdx] or self.bossList[1]
    local pves = self:GetPveMissions(); if not cfg.pveMission or cfg.pveMission == "" then cfg.pveMission = pves[1] end
    UI.ModBtn_BossVal:SetLabel("Boss: " .. Cut(boss.label, 30))
    UI.ModBtn_PveVal:SetLabel("PvE: " .. Cut(cfg.pveMission, 34))
    UI.ModBtn_GodMode:SetLabel("GOD MODE: " .. (cfg.ship and cfg.ship.godMode and "ON" or "OFF"))
    UI.ModBtn_ShipHullVal:SetLabel("Hull: " .. tostring((cfg.ship and cfg.ship.hullMult) or 1) .. "x")
    UI.ModBtn_ShipShieldVal:SetLabel("Shield: " .. tostring((cfg.ship and cfg.ship.shieldMult) or 1) .. "x")
    UI.ModBtn_ShipDmgVal:SetLabel("Dmg: " .. tostring((cfg.ship and cfg.ship.dmgMult) or 1) .. "x")
    UI.ModBtn_ShipSpeedVal:SetLabel("Speed: " .. tostring((cfg.ship and cfg.ship.speedMult) or 1) .. "x")
    UI.ModBtn_ShipEnergyVal:SetLabel("Energy: " .. tostring((cfg.ship and cfg.ship.energyMult) or 1) .. "x")
    UI.ModBtn_InstMapVal:SetLabel("Map: " .. Cut(mn, 20)); UI.ModBtn_InstModeVal:SetLabel("Mode: " .. Cut(md.label, 20))
    UI.ModBtn_BossIceTier:SetLabel(ice.label)
    -- button visibility handled by engine wnd styles
    local sc = _G.MOD_CFG
    if type(sc) == "table" and UI.ModLbl_SrvInfo then
        UI.ModLbl_SrvInfo:SetText(Cut(string.format("MM -> PvP:%d (%s, x%.1f) | Coop:%d | Pract:%d | PvE:%d (x%.1f) | Boss HPx%.1f", sc.pvpBots or 11, tostring(sc.pvpModePreset or "ALL"), sc.pvpDamageCoef or 1, sc.coopBots or 7, sc.practiceBots or 7, sc.pveBots or 3, sc.pveWaveScale or 1, sc.bossHpCoef or 1), 80), 1)
    end
end

-- Window lifecycle --------------------------------------------------------
function UI.ModPanelWnd:OpenPanel()
    self._allowShow = true; if self:IsOnScreen() then self:UnlinkFromParent() end
    if UI.Root then UI.Root:AddChild(self) elseif UI.HangarWnd then UI.HangarWnd:AddChild(self) end
    self:SetPos(112,74); self:SetWidth(800); self:SetHeight(600); self:SetColor(UI:ARGB(0xeb,0x0b,0x14,0x20),0); self:Refresh()
end
function UI.ModPanelWnd:ClosePanel() self._allowShow = false; if self:IsOnScreen() then self:UnlinkFromParent() end end
function UI.ModPanelWnd:Toggle(k)
    if self:IsOnScreen() then self:ClosePanel(); if k and self:IsInBattle() and UI.MenuWnd and UI.MenuWnd:IsOnScreen() and UI.MenuWnd.level=="Pause" then UI.MenuWnd:HandleCommand("Continue") end
    else if self:IsInBattle() and UI.MenuWnd and not UI.MenuWnd:IsOnScreen() and UI.ShowMenuInternal then UI:ShowMenuInternal("Pause",{},nil,true) end; self:OpenPanel() end
end
local _bF9 = false
function UI.ModPanelWnd:CheckBattleHotkeys()
    if UI.Keys and UI.Keys.KEY_F9 and _G.Input_IsKeyPressed then local d=_G.Input_IsKeyPressed(UI.Keys.KEY_F9); if d and not _bF9 then self:Toggle(true) end; _bF9=d end
end
function UI.ModPanelWnd:InstallHooks()
    if UI._modHooksV60 then return end; UI._modHooksV60 = true
    if UI.MenuWnd then
        local oS, oH, oE, oF = UI.MenuWnd.F_OnAfterShowOnScreen, UI.MenuWnd.F_OnBeforeHideFromScreen, UI.MenuWnd.OnEscape, UI.MenuWnd.F_OnNewFrame
        UI.MenuWnd.F_OnAfterShowOnScreen = function(m) if oS then oS(m) end; if m.level=="Pause" and UI.ModBattlePauseBtn then m:AddChild(UI.ModBattlePauseBtn); UI.ModBattlePauseBtn:SetPos(412,18); UI.ModBattlePauseBtn:SetWidth(200); UI.ModBattlePauseBtn:SetHeight(30) end; if UI.ModPanelWnd and UI.ModPanelWnd:IsOnScreen() then UI.ModPanelWnd:OpenPanel() end end
        UI.MenuWnd.F_OnBeforeHideFromScreen = function(m) if UI.ModBattlePauseBtn then UI.ModBattlePauseBtn:UnlinkFromParent() end; if UI.ModPanelWnd and UI.ModPanelWnd:IsOnScreen() then UI.ModPanelWnd:ClosePanel() end; if oH then oH(m) end end
        UI.MenuWnd.OnEscape = function(m,k,c1,c2) if UI.ModPanelWnd and UI.ModPanelWnd:IsOnScreen() then UI.ModPanelWnd:ClosePanel(); return true end; if oE then return oE(m,k,c1,c2) end; return true end
        UI.MenuWnd.F_OnNewFrame = function(m,s,ds,dg) if oF then oF(m,s,ds,dg) end; if m.level=="Pause" and UI.ModPanelWnd then UI.ModPanelWnd:CheckBattleHotkeys() end end
    end
    if UI.ShowGameHud then
        local oSH = UI.ShowGameHud
        UI.ShowGameHud = function(u) oSH(u); if UI.HudWnd and not UI._modHudHooked then UI._modHudHooked=true; local oHF=UI.HudWnd.F_OnNewFrame; UI.HudWnd.F_OnNewFrame=function(h,s,ds,dg) if oHF then oHF(h,s,ds,dg) end; if UI.ModPanelWnd then UI.ModPanelWnd:CheckBattleHotkeys() end end end end
    end
end
function UI.ModPanelWnd:F_PostLoad()
    if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end
    self:SetPos(112,74); self:SetWidth(800); self:SetHeight(600); self:SetColor(UI:ARGB(0xeb,0x0b,0x14,0x20),0)
    self:InstallHooks(); self:Refresh(); self._allowShow=false; self:UnlinkFromParent()
end
function UI.ModPanelWnd:F_OnAfterAddToParent() if not self._allowShow then self:UnlinkFromParent() end end
function UI.ModPanelWnd:F_OnKeyboardKeyDown(k) if k==UI.Keys.KEY_ESCAPE then self:ClosePanel(); return true end; return false end

-- Start queue / battle ----------------------------------------------------
function UI.ModPanelWnd:StartQueue(mm)
    if self:IsInBattle() then self:SetStatus("Exit battle first!"); return end
    self:ClosePanel()
    UI.GameplayWnd:SetGameplay({mmParams=mm}); UI.GameplayWnd:StartMatchMaking()
end

function UI.ModPanelWnd:LaunchSelected()
    local group = self:GetGroup()
    local sm = _G.ModCfg.startMethod or "MM_QUEUE"
    local mn, gm, bots
    if group == "pve" or group == "boss" then
        local target
        if group == "boss" then
            local boss = self.bossList[_G.ModCfg.bossIdx] or self.bossList[1]
            target = boss.mission
        else
            target = _G.ModCfg.pveMission
        end
        mn = self:NormalizePveMissionId(target)
        gm = ai and ai.Gameplay.PVE_MISSION or 7
        bots = self:GetCurrentTeamBots()
    else
        mn = self.instMaps[_G.ModCfg.mapIdx] or self.instMaps[1]
        local ms = self:GetInstModes(); gm = (ms[_G.ModCfg.modeIdx] or ms[1]).id or 1
        bots = self:GetCurrentTotalBots()
    end
    if sm == "PRACTICE" then
        self:ClosePanel(); UI:LaunchSinglePractice(true, mn, gm, bots, nil)
    elseif sm == "CUSTOM_LOBBY" then
        self:ClosePanel()
        local settings = {
            name = "MOD Battle", levelName = mn, gameMode = gm, regionPreference = 0,
            withPresetVessels = false, balancePlayers = _G.ModCfg.bal, password = nil,
            rankMask = 0, roleMask = 0, friendlyFire = _G.ModCfg.ff, selfDamage = true,
            botsCount = bots, botPresetName = self:GetCurrentActiveAi(), cyberSport = false,
            firstTeamClanShip = "", secondTeamClanShip = "",
            damageMultiplier = _G.ModCfg.dmg, respawnTimeMultiplier = _G.ModCfg.resp,
            disableInfiniteRespawn = _G.ModCfg.noresp,
        }
        if _G.MasterServer_LobbyCreate then _G.MasterServer_LobbyCreate(settings) end
    else
        self:StartQueue({pve=(group=="pve") and 1 or nil, pve_mission=mn, coop_vs_ai=(group=="coop") and 1 or nil, practice=(group=="practice") and 1 or nil, region=UI:GetGameRegion()})
    end
end

-- OnBtnClick --------------------------------------------------------------
local function Cyc(l, cur, d)
    local i = 1
    for k, v in ipairs(l) do if v == cur then i = k; break end end
    i = i + d
    if i < 1 then i = #l elseif i > #l then i = 1 end
    return l[i]
end

function UI.ModPanelWnd:OnBtnClick(wnd)
    if not wnd then return true end
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end
    local cfg = _G.ModCfg
    local group = self:GetGroup()

    if wnd == UI.ModBtn_Close then self:ClosePanel(); return true
    elseif wnd == UI.ModBtn_ExitBattle then if self:IsInBattle() and UI.MenuWnd and UI.MenuWnd.DoExitFight then self:ClosePanel(); UI.MenuWnd:DoExitFight() else self:SetStatus("Not in battle.") end; return true
    elseif wnd == UI.ModBtn_ApplyLive then self:ApplyLiveBattleSettings(); return true
    elseif wnd == UI.ModBtn_GodMode then self:ApplyGodMode(not (cfg.ship and cfg.ship.godMode)); return true
    elseif wnd == UI.ModBtn_ShipReset then self:ResetShipStats(); return true
    elseif wnd == UI.ModBtn_ShipHullVal then cfg.ship.hullMult = (cfg.ship.hullMult == 10.0) and 1.0 or (cfg.ship.hullMult + 1.0); self:Refresh(); return true
    elseif wnd == UI.ModBtn_ShipShieldVal then cfg.ship.shieldMult = (cfg.ship.shieldMult == 10.0) and 1.0 or (cfg.ship.shieldMult + 1.0); self:Refresh(); return true
    elseif wnd == UI.ModBtn_ShipDmgVal then cfg.ship.dmgMult = (cfg.ship.dmgMult == 50.0) and 1.0 or (cfg.ship.dmgMult + 1.0); self:Refresh(); return true
    elseif wnd == UI.ModBtn_ShipSpeedVal then cfg.ship.speedMult = (cfg.ship.speedMult == 5.0) and 1.0 or (cfg.ship.speedMult + 0.5); self:Refresh(); return true
    elseif wnd == UI.ModBtn_ShipEnergyVal then cfg.ship.energyMult = (cfg.ship.energyMult == 10.0) and 1.0 or (cfg.ship.energyMult + 1.0); self:Refresh(); return true
    elseif wnd == UI.ModBtn_StartMethod then
        cfg.startMethod = CycleList({"MM_QUEUE","CUSTOM_LOBBY","PRACTICE"}, cfg.startMethod or "MM_QUEUE", 1)
        self:Refresh(); return true
    elseif wnd == UI.ModBtn_AllyBotsDec then self:SetBots(-1, "ally"); return true
    elseif wnd == UI.ModBtn_AllyBotsInc then self:SetBots(1, "ally"); return true
    elseif wnd == UI.ModBtn_AllyBotsVal then self:SetBots(4, "ally"); return true
    elseif wnd == UI.ModBtn_EnemyBotsDec then self:SetBots(-1, "enemy"); return true
    elseif wnd == UI.ModBtn_EnemyBotsInc then self:SetBots(1, "enemy"); return true
    elseif wnd == UI.ModBtn_EnemyBotsVal then self:SetBots(4, "enemy"); return true
    elseif wnd == UI.ModBtn_StartInstant then
        if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end
        self:LaunchSelected(); return true
    elseif wnd == UI.ModBtn_InstMapPrev then _G.ModCfg.mapIdx = _G.ModCfg.mapIdx - 1; if _G.ModCfg.mapIdx < 1 then _G.ModCfg.mapIdx = #self.instMaps end
    elseif wnd == UI.ModBtn_InstMapVal then _G.ModCfg.mapIdx = (_G.ModCfg.mapIdx % #self.instMaps) + 1
    elseif wnd == UI.ModBtn_InstModeVal or wnd == UI.ModBtn_InstModeNext then local ms = self:GetInstModes(); _G.ModCfg.modeIdx = (_G.ModCfg.modeIdx % #ms) + 1
    elseif wnd == UI.ModBtn_AllyAiVal then
        local g = self:GetGroupCfg()
        local cur = (group=="pve" or group=="boss") and (g.teamAi or "Mod_Smart_T5") or (g.allyAi or "Mod_Smart_T3")
        local name = CycleList(AI_PRESETS, cur, 1)
        if not AiPresetValid(name) then name = AI_PRESETS[1] end
        self:SetAi("ally", name)
    elseif wnd == UI.ModBtn_EnemyAiVal then
        local g = self:GetGroupCfg()
        local cur = g.enemyAi or "Mod_Smart_T5"
        local name = CycleList(AI_PRESETS, cur, 1)
        if not AiPresetValid(name) then name = AI_PRESETS[1] end
        self:SetAi("enemy", name)
    elseif wnd == UI.ModBtn_BossPrev then _G.ModCfg.bossIdx = _G.ModCfg.bossIdx - 1; if _G.ModCfg.bossIdx < 1 then _G.ModCfg.bossIdx = #self.bossList end
    elseif wnd == UI.ModBtn_BossNext or wnd == UI.ModBtn_BossVal then _G.ModCfg.bossIdx = (_G.ModCfg.bossIdx % #self.bossList) + 1
    elseif wnd == UI.ModBtn_StartBoss then
        if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end
        self:LaunchSelected(); return true
    elseif wnd == UI.ModBtn_BossDefiler then self:StartQueue({pve=1, pve_mission="pve_raid", region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_BossPlanetoid then self:StartQueue({pve=1, pve_mission="pve_planetoidraid", region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_BossIceTier then _G.ModCfg.iceTierIdx = (_G.ModCfg.iceTierIdx % #self.iceTiers) + 1
    elseif wnd == UI.ModBtn_BossIce then local ice = self.iceTiers[_G.ModCfg.iceTierIdx] or self.iceTiers[3]; self:StartQueue({pve=1, pve_mission=ice.mission, region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_PvePrev then _G.ModCfg.pveMission = Cyc(self:GetPveMissions(), _G.ModCfg.pveMission, -1)
    elseif wnd == UI.ModBtn_PveNext or wnd == UI.ModBtn_PveVal then _G.ModCfg.pveMission = Cyc(self:GetPveMissions(), _G.ModCfg.pveMission, 1)
    elseif wnd == UI.ModBtn_StartPvE then
        if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end
        self:LaunchSelected(); return true
    elseif wnd == UI.ModBtn_BuffAtk then _G.MasterServer_UnlimPveUpgradePlayerLevel(1); self:SetStatus("Sent +1 PvE Attack Buff")
    elseif wnd == UI.ModBtn_BuffDef then _G.MasterServer_UnlimPveUpgradePlayerLevel(2); self:SetStatus("Sent +1 PvE Defense Buff")
    elseif wnd == UI.ModBtn_StartOW then if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end; self:ClosePanel(); UI.GameplayWnd:PrepareAndStartFreeSpace(1,-1); return true
    elseif wnd == UI.ModBtn_ShowSrvInfo then self:Refresh(); self:SetStatus("Refreshed! MM defaults in Nastroyki_Rezhimov_i_Bossov.bat"); return true
    elseif wnd == UI.ModBtn_StartPvP then if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end; self:ClosePanel(); UI.GameplayWnd:PrepareAndStartArcade(); return true
    elseif wnd == UI.ModBtn_StartCoop then self:StartQueue({coop_vs_ai=1, region=UI:GetGameRegion()}); return true
    elseif wnd == UI.ModBtn_StartPractice then self:StartQueue({practice=1, region=UI:GetGameRegion()}); return true
    end
    self:Refresh(); return true
end
function UI.ModPanelWnd:F_OnMouseLButtonDown() return true end

-- Hangar / Pause buttons --------------------------------------------------
UI.ModHangarOpenBtn = Btn("ModHangarOpenBtn", 429, 156, 166, 26, UI:ARGB(0xff,0x14,0x30,0x4d), UI:ARGB(0xff,0x22,0x52,0x85), "[F9] GODMODE MOD", 10, 4)
UI.ModHangarOpenBtn._fg = UI:ARGB(0xff,0xff,0xd2,0x4d)
local _mF9 = false
function UI.ModHangarOpenBtn:F_OnMouseLButtonDown() if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end; if UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end; return true end
function UI.ModHangarOpenBtn:F_OnNewFrame() if UI.Keys and UI.Keys.KEY_F9 and _G.Input_IsKeyPressed then local d=_G.Input_IsKeyPressed(UI.Keys.KEY_F9); if d and not _mF9 and UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end; _mF9=d end end

UI.ModBattlePauseBtn = Btn("ModBattlePauseBtn", 412, 18, 200, 30, UI:ARGB(0xff,0x14,0x30,0x4d), UI:ARGB(0xff,0x22,0x52,0x85), "[F9] GODMODE MOD", 18, 6)
UI.ModBattlePauseBtn._fg = UI:ARGB(0xff,0xff,0xd2,0x4d)
local _origBP = UI.ModBattlePauseBtn.F_PostLoad
function UI.ModBattlePauseBtn:F_PostLoad() _origBP(self); self:UnlinkFromParent() end
function UI.ModBattlePauseBtn:F_OnMouseLButtonDown() if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end; if UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end; return true end