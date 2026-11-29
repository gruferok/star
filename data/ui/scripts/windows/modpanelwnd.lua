-- GODMODE MOD PANEL v6.0
-- Full mod menu: per-team bots, AI presets per group, any PvE/Boss map,
-- live battle settings, God Mode, ship stats modification, chat commands.

_G.ModCfg = _G.ModCfg or {
    bots            = 7,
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

local function Cut(s, n)
    s = tostring(s or ""); local c, i, l = 0, 1, string.len(s)
    while i <= l do
        local b = string.byte(s, i); local st = 1
        if b >= 240 then st = 4 elseif b >= 224 then st = 3 elseif b >= 192 then st = 2 end
        c = c + 1; if c > n then return string.sub(s, 1, i - 1) .. ".." end; i = i + st
    end; return s
end

local function tableToString(t, indent)
    indent = indent or ""
    local s = "{\n"
    for k, v in pairs(t) do
        local ks = type(k) == "string" and k or "[" .. tostring(k) .. "]"
        local vs
        if type(v) == "table" then vs = tableToString(v, indent .. "  ")
        elseif type(v) == "string" then vs = string.format("%q", v)
        elseif type(v) == "number" or type(v) == "boolean" then vs = tostring(v)
        elseif type(v) == "table" then vs = tableToString(v, indent .. "  ")
        else vs = "nil" end
        s = s .. indent .. "  " .. ks .. " = " .. vs .. ",\n"
    end
    s = s .. indent .. "}"
    return s
end

local function CycleList(list, cur, delta)
    if type(list) ~= "table" or #list == 0 then return cur end
    local i = 1
    for k, v in ipairs(list) do if v == cur then i = k; break end end
    i = i + delta
    if i < 1 then i = #list elseif i > #list then i = 1 end
    return list[i]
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

-- Цвета ---------------------------------------------------------------
local cG  = UI:ARGB(0xff,0xff,0xd2,0x4d)
local cC  = UI:ARGB(0xff,0x66,0xd9,0xff)
local cS  = UI:ARGB(0xff,0xb8,0xd0,0xe8)
local cR  = UI:ARGB(0xff,0x6e,0x1e,0x26); local cRH = UI:ARGB(0xff,0xa8,0x2a,0x37)
local cGr = UI:ARGB(0xff,0x1e,0x4d,0x38); local cGrH = UI:ARGB(0xff,0x2b,0x70,0x52)
local cBl = UI:ARGB(0xff,0x1f,0x57,0x8f); local cBlH = UI:ARGB(0xff,0x2f,0x7c,0xc9)
local cMd = UI:ARGB(0xff,0x1d,0x38,0x59); local cMdH = UI:ARGB(0xff,0x2c,0x55,0x87)
local cPr = UI:ARGB(0xff,0x4f,0x23,0x6b); local cPrH = UI:ARGB(0xff,0x79,0x36,0xa3)
local cBr = UI:ARGB(0xff,0x4a,0x34,0x19); local cBrH = UI:ARGB(0xff,0x70,0x4f,0x26)

-- Статические элементы окна ------------------------------------------
UI.ModHeaderBg = { def={ className="Wnd", props={name="ModHeaderBg", style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_NOT_MOUSE_REACT+UI.WS_NOT_KB_REACT, rectAbs=Quat(0,0,800,48)}, layers={numLayers=1,{layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=UI:ARGB(0xff,0x11,0x22,0x36)}} } }
function UI.ModHeaderBg:F_PostLoad() if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end; self:SetPos(0,0); self:SetWidth(800); self:SetHeight(48); self:SetColor(UI:ARGB(0xff,0x11,0x22,0x36),0) end

UI.ModLbl_Title   = Lbl("ModLbl_Title",   24, 10, 752, 24, cG, "GODMODE MOD v6.0   |   [F9] Toggle   |   Per-team bots + AI + any PvE/Boss")
UI.ModLbl_GroupSec= Lbl("ModLbl_GroupSec",25, 52, 750, 20, cC, "--- GROUP: PvP / Coop / Practice / Brawl / PvE / Boss   ---")
UI.ModLbl_BotsSec = Lbl("ModLbl_BotsSec", 25, 182, 750, 20, cC, "--- BOTS / AI (current group)   ---")
UI.ModLbl_BossSec = Lbl("ModLbl_BossSec", 25, 282, 750, 20, cC, "--- BOSS BATTLES (24/7 UNLOCKED) & ARENA   ---")
UI.ModLbl_PveSec  = Lbl("ModLbl_PveSec",  25, 362, 750, 20, cC, "--- PvE MISSIONS & UNLIMITED BUFFS   ---")
UI.ModLbl_ShipSec = Lbl("ModLbl_ShipSec", 25, 442, 750, 20, cC, "--- GOD MODE & SHIP STATS   ---")
UI.ModLbl_SrvInfo = Lbl("ModLbl_SrvInfo", 25, 542, 750, 30, cS, "MM defaults: edit in Nastroyki_Rezhimov_i_Bossov.bat", UI:ARGB(0xff,0x0d,0x1a,0x2b))
UI.ModLbl_Status  = Lbl("ModLbl_Status",  25, 572, 750, 26, UI:ARGB(0xff,0x8e,0xcc,0x66), "Ready.", UI:ARGB(0xff,0x08,0x10,0x1a))

-- Кнопки групп --------------------------------------------------------
UI.ModBtn_GroupPvp    = Btn("ModBtn_GroupPvp",    25,  72,  100, 30, cGr, cGrH, "PvP", 28, 6)
UI.ModBtn_GroupCoop   = Btn("ModBtn_GroupCoop",   135, 72,  100, 30, cGr, cGrH, "Coop", 32, 6)
UI.ModBtn_GroupPractice =Btn("ModBtn_GroupPractice",245, 72, 110, 30, cGr, cGrH, "Practice", 32, 6)
UI.ModBtn_GroupBrawl  = Btn("ModBtn_GroupBrawl",  365, 72,  95, 30, cGr, cGrH, "Brawl", 30, 6)
UI.ModBtn_GroupPve    = Btn("ModBtn_GroupPve",    470, 72,  80, 30, cPr, cPrH, "PvE", 28, 6)
UI.ModBtn_GroupBoss   = Btn("ModBtn_GroupBoss",   560, 72,  90, 30, cPr, cPrH, "Boss", 28, 6)
UI.ModBtn_StartMethod = Btn("ModBtn_StartMethod", 660, 72, 115, 30, cMd, cMdH, "Method: MM", 22, 6)

-- Кнопки потасовок ----------------------------------------------------
UI.ModBtn_BrawlPrev   = Btn("ModBtn_BrawlPrev",   25,  112, 140, 30, cMd, cMdH, "< Prev Brawl")
UI.ModBtn_BrawlVal    = Btn("ModBtn_BrawlVal",    175, 112, 310, 30, cMd, cMdH, "Brawl: GTDM (x3 Dmg)")
UI.ModBtn_BrawlNext   = Btn("ModBtn_BrawlNext",   495, 112, 100, 30, cMd, cMdH, "Next >")
UI.ModBtn_StartBrawl  = Btn("ModBtn_StartBrawl",  605, 112, 170, 30, cBl, cBlH, "START!")

-- Кнопки ботов/ИИ (союзники) ------------------------------------------
UI.ModBtn_AllyBotsDec = Btn("ModBtn_AllyBotsDec", 25,  152, 55, 30, cMd, cMdH, "-", 22, 6)
UI.ModBtn_AllyBotsVal = Btn("ModBtn_AllyBotsVal", 90,  152, 170, 30, cMd, cMdH, "Allies: 5")
UI.ModBtn_AllyBotsInc = Btn("ModBtn_AllyBotsInc", 270, 152, 55, 30, cMd, cMdH, "+", 22, 6)
UI.ModBtn_AllyAiVal   = Btn("ModBtn_AllyAiVal",   335, 152, 210, 30, cMd, cMdH, "Ally AI: ...")

-- Кнопки ботов/ИИ (враги) ---------------------------------------------
UI.ModBtn_EnemyBotsDec = Btn("ModBtn_EnemyBotsDec", 25,  192, 55, 30, cMd, cMdH, "-", 22, 6)
UI.ModBtn_EnemyBotsVal = Btn("ModBtn_EnemyBotsVal", 90,  192, 170, 30, cMd, cMdH, "Enemies: 6")
UI.ModBtn_EnemyBotsInc = Btn("ModBtn_EnemyBotsInc", 270, 192, 55, 30, cMd, cMdH, "+", 22, 6)
UI.ModBtn_EnemyAiVal   = Btn("ModBtn_EnemyAiVal",   335, 192, 210, 30, cMd, cMdH, "Enemy AI: ...")

-- Кнопки ботов/ИИ (команда PvE/Boss) ----------------------------------
UI.ModBtn_TeamBotsDec = Btn("ModBtn_TeamBotsDec", 25,  232, 55, 30, cMd, cMdH, "-", 22, 6)
UI.ModBtn_TeamBotsVal = Btn("ModBtn_TeamBotsVal", 90,  232, 170, 30, cMd, cMdH, "Team: 3")
UI.ModBtn_TeamBotsInc = Btn("ModBtn_TeamBotsInc", 270, 232, 55, 30, cMd, cMdH, "+", 22, 6)
UI.ModBtn_TeamAiVal   = Btn("ModBtn_TeamAiVal",   335, 232, 210, 30, cMd, cMdH, "Team AI: ...")

-- Кнопки боссов -------------------------------------------------------
UI.ModBtn_BossPrev    = Btn("ModBtn_BossPrev",    25,  272, 140, 30, cMd, cMdH, "< Prev Boss")
UI.ModBtn_BossVal     = Btn("ModBtn_BossVal",     175, 272, 310, 30, cMd, cMdH, "Boss: ...")
UI.ModBtn_BossNext    = Btn("ModBtn_BossNext",    495, 272, 100, 30, cMd, cMdH, "Next >")
UI.ModBtn_StartBoss   = Btn("ModBtn_StartBoss",   605, 272, 170, 30, cBl, cBlH, "START!")
UI.ModBtn_BossDefiler = Btn("ModBtn_BossDefiler", 25,  312, 250, 34, cPr, cPrH, "BOSS: Defiler (pve_raid)")
UI.ModBtn_BossPlanetoid=Btn("ModBtn_BossPlanetoid",285, 312, 250, 34, cPr, cPrH, "BOSS: Leviathan (Planetoid)")
UI.ModBtn_BossIce     = Btn("ModBtn_BossIce",     525, 312, 250, 34, cPr, cPrH, "BOSS: Ice Belt (Harvester)")
UI.ModBtn_BossIceTier = Btn("ModBtn_BossIceTier", 25,  352, 250, 34, cMd, cMdH, "Ice Belt Tier: T5")
UI.ModBtn_StartDread  = Btn("ModBtn_StartDread",  285, 352, 240, 34, cPr, cPrH, "BOSS: Dreadnoughts (BZS)")
UI.ModBtn_StartLeague = Btn("ModBtn_StartLeague", 535, 352, 240, 34, cBl, cBlH, "ARENA: League")

-- Кнопки PvE ----------------------------------------------------------
UI.ModBtn_PvePrev   = Btn("ModBtn_PvePrev",   25,  392, 140, 30, cMd, cMdH, "< Prev PvE")
UI.ModBtn_PveVal    = Btn("ModBtn_PveVal",    175, 392, 310, 30, cMd, cMdH, "PvE: ...")
UI.ModBtn_PveNext   = Btn("ModBtn_PveNext",   495, 392, 100, 30, cMd, cMdH, "Next >")
UI.ModBtn_StartPvE  = Btn("ModBtn_StartPvE",  605, 392, 170, 34, cGr, cGrH, "START Selected PvE")
UI.ModBtn_BuffAtk   = Btn("ModBtn_BuffAtk",   25,  432, 240, 34, cBr, cBrH, "+1 PvE Attack Buff")
UI.ModBtn_BuffDef   = Btn("ModBtn_BuffDef",   280, 432, 240, 34, cBr, cBrH, "+1 PvE Defense Buff")

-- Кнопки Instant / карт / режимов -------------------------------------
UI.ModBtn_StartInstant=Btn("ModBtn_StartInstant", 25,  472, 150, 34, cBl, cBlH, "INSTANT START!")
UI.ModBtn_InstMapPrev = Btn("ModBtn_InstMapPrev", 185, 472, 80, 34, cMd, cMdH, "< Map")
UI.ModBtn_InstMapVal  = Btn("ModBtn_InstMapVal",  275, 472, 240, 34, cMd, cMdH, "Map: ...")
UI.ModBtn_InstModeVal = Btn("ModBtn_InstModeVal", 525, 472, 180, 34, cMd, cMdH, "Mode: ...")
UI.ModBtn_InstModeNext= Btn("ModBtn_InstModeNext",715, 472, 80, 34, cMd, cMdH, "Mode >")

-- Кнопки корабля / God Mode -------------------------------------------
UI.ModBtn_GodMode    = Btn("ModBtn_GodMode",    25,  462, 150, 32, cR, cRH, "GOD MODE: OFF", 18, 6)
UI.ModBtn_ShipHullVal= Btn("ModBtn_ShipHullVal",185, 462, 140, 30, cMd, cMdH, "Hull: 1.0x")
UI.ModBtn_ShipShieldVal=Btn("ModBtn_ShipShieldVal",335, 462, 140, 30, cMd, cMdH, "Shield: 1.0x")
UI.ModBtn_ShipDmgVal = Btn("ModBtn_ShipDmgVal", 485, 462, 140, 30, cMd, cMdH, "Dmg: 1.0x")
UI.ModBtn_ShipSpeedVal=Btn("ModBtn_ShipSpeedVal",25, 502, 140, 30, cMd, cMdH, "Speed: 1.0x")
UI.ModBtn_ShipEnergyVal=Btn("ModBtn_ShipEnergyVal",175, 502, 140, 30, cMd, cMdH, "Energy: 1.0x")
UI.ModBtn_ShipReset  = Btn("ModBtn_ShipReset",  325, 502, 140, 30, cMd, cMdH, "SHIP RESET")

-- Кнопки сервера / OW / закрыть ---------------------------------------
UI.ModBtn_StartOW     = Btn("ModBtn_StartOW",     25,  542, 190, 34, cGr, cGrH, "OPEN SPACE")
UI.ModBtn_ShowSrvInfo = Btn("ModBtn_ShowSrvInfo", 225, 542, 190, 34, cMd, cMdH, "Refresh Server Info")
UI.ModBtn_ExitBattle  = Btn("ModBtn_ExitBattle",  425, 542, 190, 34, cR, cRH, "EXIT BATTLE -> Hangar")
UI.ModBtn_Close       = Btn("ModBtn_Close",       625, 542, 150, 34, cR, cRH, "CLOSE")

-- Окно панели ---------------------------------------------------------
UI.ModPanelWnd = { _allowShow = false }
UI.ModPanelWnd.def = {
    className="Wnd", props={name="ModPanelWnd", style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_REDIRECT_ACTIVATION_TO_CHILDREN, rectAbs=Quat(112,74,800,600), activationOrder=100},
    layers={numLayers=1,{layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=UI:ARGB(0xeb,0x0b,0x14,0x20)}},
    children={
        "UI.ModHeaderBg","UI.ModLbl_Title","UI.ModLbl_GroupSec","UI.ModLbl_BotsSec","UI.ModLbl_BossSec","UI.ModLbl_PveSec","UI.ModLbl_ShipSec","UI.ModLbl_SrvInfo","UI.ModLbl_Status","UI.ModBtn_Close",
        "UI.ModBtn_StartPvP","UI.ModBtn_StartCoop","UI.ModBtn_StartPractice",
        "UI.ModBtn_GroupPvp","UI.ModBtn_GroupCoop","UI.ModBtn_GroupPractice","UI.ModBtn_GroupBrawl","UI.ModBtn_GroupPve","UI.ModBtn_GroupBoss","UI.ModBtn_StartMethod",
        "UI.ModBtn_BrawlPrev","UI.ModBtn_BrawlVal","UI.ModBtn_BrawlNext","UI.ModBtn_StartBrawl",
        "UI.ModBtn_AllyBotsDec","UI.ModBtn_AllyBotsVal","UI.ModBtn_AllyBotsInc","UI.ModBtn_AllyAiVal",
        "UI.ModBtn_EnemyBotsDec","UI.ModBtn_EnemyBotsVal","UI.ModBtn_EnemyBotsInc","UI.ModBtn_EnemyAiVal",
        "UI.ModBtn_TeamBotsDec","UI.ModBtn_TeamBotsVal","UI.ModBtn_TeamBotsInc","UI.ModBtn_TeamAiVal",
        "UI.ModBtn_BossPrev","UI.ModBtn_BossVal","UI.ModBtn_BossNext","UI.ModBtn_StartBoss",
        "UI.ModBtn_BossDefiler","UI.ModBtn_BossPlanetoid","UI.ModBtn_BossIce","UI.ModBtn_BossIceTier",
        "UI.ModBtn_StartDread","UI.ModBtn_StartLeague",
        "UI.ModBtn_PvePrev","UI.ModBtn_PveVal","UI.ModBtn_PveNext","UI.ModBtn_StartPvE",
        "UI.ModBtn_BuffAtk","UI.ModBtn_BuffDef",
        "UI.ModBtn_StartInstant","UI.ModBtn_InstMapPrev","UI.ModBtn_InstMapVal","UI.ModBtn_InstModeVal","UI.ModBtn_InstModeNext",
        "UI.ModBtn_GodMode","UI.ModBtn_ShipHullVal","UI.ModBtn_ShipShieldVal","UI.ModBtn_ShipDmgVal","UI.ModBtn_ShipSpeedVal","UI.ModBtn_ShipEnergyVal","UI.ModBtn_ShipReset",
        "UI.ModBtn_StartOW","UI.ModBtn_ShowSrvInfo","UI.ModBtn_ExitBattle"
    }
}

UI.ModPanelWnd.instMaps = {
    "s1338_devilsjaw","s1420_ceres3_northmsite","s1420_ceres3_asteroidcity","s8256_thar_barrierdebris",
    "s1338_pandora_dreadnwreck","s1338_pandora_anomaly","s1347_smallstation","pvp_fed_test_map",
    "s1340_thar_alienruins","s8256_thar_lavastone"
}

UI.ModPanelWnd.brawls = {
    {key="gtdm",label="GTDM (x3 Damage)"},{key="one_against_all",label="One Against All (FFA)"},
    {key="hunger_games",label="Hunger Games (BR)"},{key="zombie",label="Zombie / Infection"},
    {key="three_teams_dm",label="Three Teams DM"},{key="capture_the_base",label="Capture the Base"},
    {key="sentinel",label="Sentinel (Beacon Hunt)"},{key="close_distance",label="Close Distance"},
    {key="autogen_dm",label="Autogen DM"},{key="football",label="Space Football"},
    {key="atdm",label="Paper Airplanes TDM"},{key="april_control",label="Paper Airplanes Control"}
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
    {key="s8256_pve_raid_planetoid",    label="BOSS: Planet War (Planetoid)",            mission="s8256_pve_raid_planetoid"},
    {key="unlim_pve",                   label="BOSS: Unlimited",                         mission="unlim_pve"},
    {key="lumen_constructionsite",      label="BOSS: Lumen (Construction Site)",         mission="lumen_constructionsite"}
}

-- ---------------------------------------------------------------------
-- Группа / настройка ботов и ИИ
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:GetGroup()
    return _G.ModCfg and _G.ModCfg.currentGroup or "pvp"
end

function UI.ModPanelWnd:SetGroup(group)
    if type(group) ~= "string" then return end
    local groups = _G.ModCfg and _G.ModCfg.groups
    if type(groups) ~= "table" or not groups[group] then return end
    _G.ModCfg.currentGroup = group
    _G.ModCfg.bots = self:GetCurrentTotalBots()
    self:Refresh()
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

local function AiPresetValid(name)
    if type(name) ~= "string" or name == "" then return false end
    return type(_G.AiPreset) == "table" and type(_G.AiPreset[name]) == "table"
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

-- ---------------------------------------------------------------------
-- Списки данных
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:GetInstModes()
    local g = (ai and ai.Gameplay) or {}; local l = {}
    for _, c in ipairs({
        {k="PRACTICE",n="Practice (Skirmish)"},{k="TDM",n="Team Deathmatch"},
        {k="CONTROL",n="Domination (Control)"},{k="CAPTURE_THE_BASE",n="Capture the Base"},
        {k="SPACE_BATTLE",n="Beacons (Space Battle)"},{k="KING_OF_THE_HILL",n="King of the Hill"},
        {k="BOMB_THE_BASE",n="Detonation (Bomb)"}
    }) do
        if type(g[c.k])=="number" then table.insert(l,{id=g[c.k],label=c.n}) end
    end
    if #l==0 then table.insert(l,{id=5,label="Practice"}) end; return l
end

function UI.ModPanelWnd:NormalizePveMissionId(name)
    if type(name) ~= "string" then return name end
    if string.sub(name, 1, 4) == "pve." then return name end
    if string.sub(name, 1, 4) == "pve_" then return name end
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
            if type(e.levelName) == "string" and not s[e.levelName] then
                s[e.levelName] = true; table.insert(r, e.levelName)
            end
        end
    end
    table.sort(r)
    return r
end

-- ---------------------------------------------------------------------
-- Live config / God Mode / Ship stats
-- ---------------------------------------------------------------------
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

function UI.ModPanelWnd:SaveLiveBots()
    local data = "_G.MOD_LIVE_BOTS = " .. tostring(self:GetCurrentTotalBots()) .. "\n"
    return self:SaveLiveConfig(data)
end

function UI.ModPanelWnd:ApplyLiveBattleSettings()
    self:SaveLiveConfig()
    if self:IsInBattle() then
        pcall(function()
            if ReloadModLiveConfig then ReloadModLiveConfig() end
        end)
    end
    self:SetStatus("Live battle settings applied")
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
    if type(_G.Def) == "table" and type(_G.Def.Ship_Base) == "table" then
        local found = false
        for _, n in ipairs(list) do if n == "Ship_Base" then found = true end end
        if not found then table.insert(list, "Ship_Base") end
    end
    if #list == 0 then table.insert(list, "SpaceShip_Test") end
    return list
end

function UI.ModPanelWnd:ApplyShipStats(shipDefName)
    local s = _G.ModCfg and _G.ModCfg.ship or { hullMult=1, shieldMult=1, dmgMult=1, speedMult=1, energyMult=1, godMode=false }
    local Def = _G.Def
    local targets = {}
    if type(shipDefName) == "string" then
        if type(Def) == "table" and type(Def[shipDefName]) == "table" then
            targets[shipDefName] = Def[shipDefName]
        end
    else
        -- без аргумента: применить ко всем кораблям
        if type(Def) == "table" then
            for name, def in pairs(Def) do
                if type(def) == "table" and (def.class == "SpaceShip" or def.className == "SpaceShip") then
                    targets[name] = def
                end
            end
            if type(Def.Ship_Base) == "table" then targets["Ship_Base"] = Def.Ship_Base end
        end
        if next(targets) == nil then
            targets["Ship_Base"] = { health=1000, hull=1000, max_health=1000, hull_regen=10, shield=500, max_shield=500, shield_regen=5, max_speed=200, speed=200, energy=300, max_energy=300, energy_regen=15 }
        end
    end
    local gM = s.godMode and 1e7 or 1
    for _, def in pairs(targets) do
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
        local base = function(k) return (def["_orig_" .. k] or def[k] or 1) end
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
    end
    _G.ModCfg.dmg = s.dmgMult
    if SetCvarValue then SetCvarValue("sv_shipWeaponDamageCoef", tostring(s.dmgMult)) end
    if type(_G.GameplayDef) == "table" then
        for _, g in pairs(_G.GameplayDef) do
            if type(g) == "table" then g.global_damage_coef = s.dmgMult end
        end
    end
    self:SaveLiveConfig()
    self:SetStatus("Ship stats applied (" .. tostring(next(targets) and "all ships" or shipDefName) .. ")")
    return true
end

function UI.ModPanelWnd:ResetShipStats()
    local s = _G.ModCfg and _G.ModCfg.ship or { hullMult=1, shieldMult=1, dmgMult=1, speedMult=1, energyMult=1, godMode=false }
    s.hullMult = 1.0; s.shieldMult = 1.0; s.dmgMult = 1.0; s.speedMult = 1.0; s.energyMult = 1.0; s.godMode = false
    self:ApplyGodMode(false)
    self:ApplyShipStats()
    self:Refresh()
    self:SetStatus("Ship stats reset")
end

-- ---------------------------------------------------------------------
-- Запуск режимов
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:IsInBattle()
    if _G.GetCurrentGameMode and ai and ai.Gameplay and ai.Gameplay.NONE then return _G.GetCurrentGameMode() ~= ai.Gameplay.NONE end
    return UI.HudWnd and UI.HudWnd:IsOnScreen() or false
end

function UI.ModPanelWnd:StartQueue(mm)
    if self:IsInBattle() then self:SetStatus("Exit battle first!"); return end
    self:ClosePanel()
    UI.GameplayWnd:SetGameplay({mmParams=mm})
    UI.GameplayWnd:StartMatchMaking()
end

function UI.ModPanelWnd:SetStatus(msg)
    if UI.ModLbl_Status then UI.ModLbl_Status:SetText(tostring(msg), 1) end
end

function UI.ModPanelWnd:Refresh()
    local pves = self:GetPveMissions()
    if not _G.ModCfg.pveMission or _G.ModCfg.pveMission=="" then _G.ModCfg.pveMission = pves[1] end
    local br = self.brawls[_G.ModCfg.brawlIdx] or self.brawls[1]
    local ice = self.iceTiers[_G.ModCfg.iceTierIdx] or self.iceTiers[3]
    local mn = self.instMaps[_G.ModCfg.mapIdx] or self.instMaps[1]
    local ms = self:GetInstModes(); if _G.ModCfg.modeIdx > #ms then _G.ModCfg.modeIdx = 1 end; local md = ms[_G.ModCfg.modeIdx] or ms[1]
    local g = self:GetGroup()
    local c = self:GetGroupCfg()
    local ab, eb, tb = self:GetCurrentAllyBots(), self:GetCurrentEnemyBots(), self:GetCurrentTeamBots()
    local aai, eai, tai = c.allyAi or "-", c.enemyAi or "-", c.teamAi or "-"
    UI.ModBtn_AllyBotsVal:SetLabel("Allies: " .. tostring(ab))
    UI.ModBtn_EnemyBotsVal:SetLabel("Enemies: " .. tostring(eb))
    UI.ModBtn_TeamBotsVal:SetLabel("Team: " .. tostring(tb))
    UI.ModBtn_AllyAiVal:SetLabel("Ally AI: " .. tostring(aai))
    UI.ModBtn_EnemyAiVal:SetLabel("Enemy AI: " .. tostring(eai))
    UI.ModBtn_TeamAiVal:SetLabel("Team AI: " .. tostring(tai))
    UI.ModBtn_BrawlVal:SetLabel("Brawl: " .. br.label)
    UI.ModBtn_BossIceTier:SetLabel(ice.label)
    UI.ModBtn_PveVal:SetLabel("PvE: " .. Cut(_G.ModCfg.pveMission, 34))
    UI.ModBtn_InstMapVal:SetLabel("Map: " .. Cut(mn, 20))
    UI.ModBtn_InstModeVal:SetLabel("Mode: " .. Cut(md.label, 20))
    UI.ModBtn_GodMode:SetLabel("GOD MODE: " .. ((_G.ModCfg.ship and _G.ModCfg.ship.godMode) and "ON" or "OFF"))
    UI.ModBtn_ShipHullVal:SetLabel("Hull: " .. tostring((_G.ModCfg.ship and _G.ModCfg.ship.hullMult) or 1) .. "x")
    UI.ModBtn_ShipShieldVal:SetLabel("Shield: " .. tostring((_G.ModCfg.ship and _G.ModCfg.ship.shieldMult) or 1) .. "x")
    UI.ModBtn_ShipDmgVal:SetLabel("Dmg: " .. tostring((_G.ModCfg.ship and _G.ModCfg.ship.dmgMult) or 1) .. "x")
    UI.ModBtn_ShipSpeedVal:SetLabel("Speed: " .. tostring((_G.ModCfg.ship and _G.ModCfg.ship.speedMult) or 1) .. "x")
    UI.ModBtn_ShipEnergyVal:SetLabel("Energy: " .. tostring((_G.ModCfg.ship and _G.ModCfg.ship.energyMult) or 1) .. "x")
    local sc = _G.MOD_CFG
    if type(sc) == "table" and UI.ModLbl_SrvInfo then
        UI.ModLbl_SrvInfo:SetText(Cut(string.format("MM -> PvP:%d (%s, x%.1f) | Coop:%d | Pract:%d | PvE:%d (x%.1f) | Boss HPx%.1f", sc.pvpBots or 11, tostring(sc.pvpModePreset or "ALL"), sc.pvpDamageCoef or 1, sc.coopBots or 7, sc.practiceBots or 7, sc.pveBots or 3, sc.pveWaveScale or 1, sc.bossHpCoef or 1), 80), 1)
    end
end

-- ---------------------------------------------------------------------
-- Жизненный цикл окна / хуки
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:OpenPanel()
    self._allowShow = true
    if self:IsOnScreen() then self:UnlinkFromParent() end
    if UI.Root then UI.Root:AddChild(self) elseif UI.HangarWnd then UI.HangarWnd:AddChild(self) end
    self:SetPos(112, 74); self:SetWidth(800); self:SetHeight(600)
    self:SetColor(UI:ARGB(0xeb,0x0b,0x14,0x20), 0)
    self:Refresh()
end
function UI.ModPanelWnd:ClosePanel()
    self._allowShow = false
    if self:IsOnScreen() then self:UnlinkFromParent() end
end
function UI.ModPanelWnd:Toggle(k)
    if self:IsOnScreen() then
        self:ClosePanel()
        if k and self:IsInBattle() and UI.MenuWnd and UI.MenuWnd:IsOnScreen() and UI.MenuWnd.level == "Pause" then
            UI.MenuWnd:HandleCommand("Continue")
        end
    else
        if self:IsInBattle() and UI.MenuWnd and not UI.MenuWnd:IsOnScreen() and UI.ShowMenuInternal then
            UI:ShowMenuInternal("Pause", {}, nil, true)
        end
        self:OpenPanel()
    end
end
local _bF9 = false
function UI.ModPanelWnd:CheckBattleHotkeys()
    if UI.Keys and UI.Keys.KEY_F9 and _G.Input_IsKeyPressed then
        local d = _G.Input_IsKeyPressed(UI.Keys.KEY_F9)
        if d and not _bF9 then self:Toggle(true) end
        _bF9 = d
    end
end
function UI.ModPanelWnd:InstallHooks()
    if UI._modHooksV60 then return end
    UI._modHooksV60 = true
    if UI.MenuWnd then
        local oS, oH, oE, oF = UI.MenuWnd.F_OnAfterShowOnScreen, UI.MenuWnd.F_OnBeforeHideFromScreen, UI.MenuWnd.OnEscape, UI.MenuWnd.F_OnNewFrame
        UI.MenuWnd.F_OnAfterShowOnScreen = function(m)
            if oS then oS(m) end
            if m.level == "Pause" and UI.ModBattlePauseBtn then m:AddChild(UI.ModBattlePauseBtn); UI.ModBattlePauseBtn:SetPos(412,18); UI.ModBattlePauseBtn:SetWidth(200); UI.ModBattlePauseBtn:SetHeight(30) end
            if UI.ModPanelWnd and UI.ModPanelWnd:IsOnScreen() then UI.ModPanelWnd:OpenPanel() end
        end
        UI.MenuWnd.F_OnBeforeHideFromScreen = function(m)
            if UI.ModBattlePauseBtn then UI.ModBattlePauseBtn:UnlinkFromParent() end
            if UI.ModPanelWnd and UI.ModPanelWnd:IsOnScreen() then UI.ModPanelWnd:ClosePanel() end
            if oH then oH(m) end
        end
        UI.MenuWnd.OnEscape = function(m,k,c1,c2)
            if UI.ModPanelWnd and UI.ModPanelWnd:IsOnScreen() then UI.ModPanelWnd:ClosePanel(); return true end
            if oE then return oE(m,k,c1,c2) end; return true
        end
        UI.MenuWnd.F_OnNewFrame = function(m,s,ds,dg)
            if oF then oF(m,s,ds,dg) end
            if m.level == "Pause" and UI.ModPanelWnd then UI.ModPanelWnd:CheckBattleHotkeys() end
        end
    end
    if UI.ShowGameHud then
        local oSH = UI.ShowGameHud
        UI.ShowGameHud = function(u)
            oSH(u)
            if UI.HudWnd and not UI._modHudHooked then
                UI._modHudHooked = true
                local oHF = UI.HudWnd.F_OnNewFrame
                UI.HudWnd.F_OnNewFrame = function(h,s,ds,dg)
                    if oHF then oHF(h,s,ds,dg) end
                    if UI.ModPanelWnd then UI.ModPanelWnd:CheckBattleHotkeys() end
                end
            end
        end
    end
end
function UI.ModPanelWnd:F_PostLoad()
    if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end
    self:SetPos(112,74); self:SetWidth(800); self:SetHeight(600); self:SetColor(UI:ARGB(0xeb,0x0b,0x14,0x20),0)
    self:InstallHooks(); self:Refresh(); self._allowShow=false; self:UnlinkFromParent()
end
function UI.ModPanelWnd:F_OnAfterAddToParent()
    if not self._allowShow then self:UnlinkFromParent() end
end
function UI.ModPanelWnd:F_OnKeyboardKeyDown(k)
    if k == UI.Keys.KEY_ESCAPE then self:ClosePanel(); return true end
    return false
end

-- ---------------------------------------------------------------------
-- OnBtnClick
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:OnBtnClick(wnd)
    if not wnd then return true end
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end

    -- Выбор группы
    if wnd == UI.ModBtn_GroupPvp    then self:SetGroup("pvp"); return true end
    if wnd == UI.ModBtn_GroupCoop   then self:SetGroup("coop"); return true end
    if wnd == UI.ModBtn_GroupPractice then self:SetGroup("practice"); return true end
    if wnd == UI.ModBtn_GroupBrawl  then self:SetGroup("brawl"); return true end
    if wnd == UI.ModBtn_GroupPve    then self:SetGroup("pve"); return true end
    if wnd == UI.ModBtn_GroupBoss   then self:SetGroup("boss"); return true end

    if wnd == UI.ModBtn_Close then self:ClosePanel(); return true
    elseif wnd == UI.ModBtn_ExitBattle then
        if self:IsInBattle() and UI.MenuWnd and UI.MenuWnd.DoExitFight then self:ClosePanel(); UI.MenuWnd:DoExitFight() else self:SetStatus("Not in battle.") end; return true
    elseif wnd == UI.ModBtn_StartMethod then
        local m = _G.ModCfg.startMethod
        if m == "MM_QUEUE" then m = "CUSTOM_LOBBY" elseif m == "CUSTOM_LOBBY" then m = "PRACTICE" else m = "MM_QUEUE" end
        _G.ModCfg.startMethod = m
        UI.ModBtn_StartMethod:SetLabel("Method: " .. m)
        self:SetStatus("Start method: " .. m)
        return true
    -- Боты / союзники
    elseif wnd == UI.ModBtn_AllyBotsDec then self:SetBots(-1, "ally")
    elseif wnd == UI.ModBtn_AllyBotsInc then self:SetBots(1, "ally")
    elseif wnd == UI.ModBtn_AllyBotsVal then self:SetBots(0, "ally")
    elseif wnd == UI.ModBtn_AllyAiVal then
        local g = self:GetGroup()
        local cur = (g=="pve" or g=="boss") and (self:GetGroupCfg().teamAi or "Mod_Smart_T5") or (self:GetGroupCfg().allyAi or "Mod_Smart_T3")
        local name = CycleList(AI_PRESETS, cur, 1)
        if not AiPresetValid(name) then name = AI_PRESETS[1] end
        self:SetAi("ally", name)
    -- Боты / враги
    elseif wnd == UI.ModBtn_EnemyBotsDec then self:SetBots(-1, "enemy")
    elseif wnd == UI.ModBtn_EnemyBotsInc then self:SetBots(1, "enemy")
    elseif wnd == UI.ModBtn_EnemyBotsVal then self:SetBots(0, "enemy")
    elseif wnd == UI.ModBtn_EnemyAiVal then
        local g = self:GetGroup()
        local cur = self:GetGroupCfg().enemyAi or "Mod_Smart_T5"
        local name = CycleList(AI_PRESETS, cur, 1)
        if not AiPresetValid(name) then name = AI_PRESETS[1] end
        self:SetAi("enemy", name)
    -- Боты / команда (PvE/Boss)
    elseif wnd == UI.ModBtn_TeamBotsDec then self:SetBots(-1, "team")
    elseif wnd == UI.ModBtn_TeamBotsInc then self:SetBots(1, "team")
    elseif wnd == UI.ModBtn_TeamBotsVal then self:SetBots(0, "team")
    elseif wnd == UI.ModBtn_TeamAiVal then
        local cur = self:GetGroupCfg().teamAi or "Mod_Smart_T5"
        local name = CycleList(AI_PRESETS, cur, 1)
        if not AiPresetValid(name) then name = AI_PRESETS[1] end
        self:SetAi("team", name)
    -- Потасовки
    elseif wnd == UI.ModBtn_BrawlPrev then _G.ModCfg.brawlIdx = _G.ModCfg.brawlIdx - 1; if _G.ModCfg.brawlIdx < 1 then _G.ModCfg.brawlIdx = #self.brawls end
    elseif wnd == UI.ModBtn_BrawlNext or wnd == UI.ModBtn_BrawlVal then _G.ModCfg.brawlIdx = (_G.ModCfg.brawlIdx % #self.brawls) + 1
    elseif wnd == UI.ModBtn_StartBrawl then
        local br = self.brawls[_G.ModCfg.brawlIdx] or self.brawls[1]
        local p = { region = UI:GetGameRegion() }
        p[br.key] = 1
        self:StartQueue(p); return true
    -- Боссы
    elseif wnd == UI.ModBtn_BossPrev then _G.ModCfg.bossIdx = _G.ModCfg.bossIdx - 1; if _G.ModCfg.bossIdx < 1 then _G.ModCfg.bossIdx = #self.bossList end
    elseif wnd == UI.ModBtn_BossNext or wnd == UI.ModBtn_BossVal then _G.ModCfg.bossIdx = (_G.ModCfg.bossIdx % #self.bossList) + 1
    elseif wnd == UI.ModBtn_StartBoss then
        local b = self.bossList[_G.ModCfg.bossIdx] or self.bossList[1]
        self:StartQueue({pve=1, pve_mission=b.mission, region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_BossIceTier then _G.ModCfg.iceTierIdx = (_G.ModCfg.iceTierIdx % #self.iceTiers) + 1
    elseif wnd == UI.ModBtn_BossDefiler then self:StartQueue({pve=1, pve_mission="pve_raid", region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_BossPlanetoid then self:StartQueue({pve=1, pve_mission="pve_planetoidraid", region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_BossIce then
        local ice = self.iceTiers[_G.ModCfg.iceTierIdx] or self.iceTiers[3]
        self:StartQueue({pve=1, pve_mission=ice.mission, region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_StartDread then self:StartQueue({universe=1, universe_bfs=1, region=UI:GetGameRegion()}); return true
    elseif wnd == UI.ModBtn_StartLeague then self:StartQueue({universe=1, universe_arena=1, region=UI:GetGameRegion()}); return true
    -- PvE
    elseif wnd == UI.ModBtn_PvePrev then _G.ModCfg.pveMission = CycleList(self:GetPveMissions(), _G.ModCfg.pveMission, -1)
    elseif wnd == UI.ModBtn_PveNext or wnd == UI.ModBtn_PveVal then _G.ModCfg.pveMission = CycleList(self:GetPveMissions(), _G.ModCfg.pveMission, 1)
    elseif wnd == UI.ModBtn_StartPvE then
        self:StartQueue({pve=1, pve_mission=_G.ModCfg.pveMission, region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd == UI.ModBtn_BuffAtk then _G.MasterServer_UnlimPveUpgradePlayerLevel(1); self:SetStatus("Sent +1 PvE Attack Buff")
    elseif wnd == UI.ModBtn_BuffDef then _G.MasterServer_UnlimPveUpgradePlayerLevel(2); self:SetStatus("Sent +1 PvE Defense Buff")
    -- Instant / карты / режимы
    elseif wnd == UI.ModBtn_StartInstant then
        if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end
        local mn = self.instMaps[_G.ModCfg.mapIdx] or self.instMaps[1]
        local ms = self:GetInstModes(); local md = ms[_G.ModCfg.modeIdx] or ms[1]
        self:ClosePanel()
        UI:LaunchSinglePractice(true, mn, md.id, _G.ModCfg.bots, nil); return true
    elseif wnd == UI.ModBtn_InstMapPrev then _G.ModCfg.mapIdx = _G.ModCfg.mapIdx - 1; if _G.ModCfg.mapIdx < 1 then _G.ModCfg.mapIdx = #self.instMaps end
    elseif wnd == UI.ModBtn_InstMapVal then _G.ModCfg.mapIdx = (_G.ModCfg.mapIdx % #self.instMaps) + 1
    elseif wnd == UI.ModBtn_InstModeVal or wnd == UI.ModBtn_InstModeNext then
        local ms = self:GetInstModes(); _G.ModCfg.modeIdx = (_G.ModCfg.modeIdx % #ms) + 1
    -- Корабль / God Mode
    elseif wnd == UI.ModBtn_GodMode then
        local en = not (_G.ModCfg.ship and _G.ModCfg.ship.godMode)
        self:ApplyGodMode(en)
    elseif wnd == UI.ModBtn_ShipHullVal then
        local s = _G.ModCfg.ship; local v = s.hullMult or 1
        if v < 1.5 then v = 2.0 elseif v < 3.0 then v = 3.0 elseif v < 5.0 then v = 5.0 else v = 1.0 end
        s.hullMult = v; self:ApplyShipStats()
    elseif wnd == UI.ModBtn_ShipShieldVal then
        local s = _G.ModCfg.ship; local v = s.shieldMult or 1
        if v < 1.5 then v = 2.0 elseif v < 3.0 then v = 3.0 elseif v < 5.0 then v = 5.0 else v = 1.0 end
        s.shieldMult = v; self:ApplyShipStats()
    elseif wnd == UI.ModBtn_ShipDmgVal then
        local s = _G.ModCfg.ship; local v = s.dmgMult or 1
        if v < 1.5 then v = 2.0 elseif v < 3.0 then v = 3.0 elseif v < 5.0 then v = 5.0 else v = 1.0 end
        s.dmgMult = v; self:ApplyShipStats()
    elseif wnd == UI.ModBtn_ShipSpeedVal then
        local s = _G.ModCfg.ship; local v = s.speedMult or 1
        if v < 1.5 then v = 2.0 elseif v < 3.0 then v = 3.0 elseif v < 5.0 then v = 5.0 else v = 1.0 end
        s.speedMult = v; self:ApplyShipStats()
    elseif wnd == UI.ModBtn_ShipEnergyVal then
        local s = _G.ModCfg.ship; local v = s.energyMult or 1
        if v < 1.5 then v = 2.0 elseif v < 3.0 then v = 3.0 elseif v < 5.0 then v = 5.0 else v = 1.0 end
        s.energyMult = v; self:ApplyShipStats()
    elseif wnd == UI.ModBtn_ShipReset then self:ResetShipStats()
    -- Сервер / инфо / OW
    elseif wnd == UI.ModBtn_ShowSrvInfo then self:Refresh(); self:SetStatus("Refreshed! MM defaults in Nastroyki_Rezhimov_i_Bossov.bat"); return true
    elseif wnd == UI.ModBtn_StartOW then
        if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end
        self:ClosePanel(); UI.GameplayWnd:PrepareAndStartFreeSpace(1, -1); return true
    elseif wnd == UI.ModBtn_StartPvP then
        if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end
        self:ClosePanel(); UI.GameplayWnd:PrepareAndStartArcade(); return true
    elseif wnd == UI.ModBtn_StartCoop then self:StartQueue({coop_vs_ai=1, region=UI:GetGameRegion()}); return true
    elseif wnd == UI.ModBtn_StartPractice then self:StartQueue({practice=1, region=UI:GetGameRegion()}); return true
    end
    self:Refresh(); return true
end

function UI.ModPanelWnd:F_OnMouseLButtonDown() return true end

-- Hangar / Pause buttons ----------------------------------------------
UI.ModHangarOpenBtn = Btn("ModHangarOpenBtn", 429, 156, 166, 26, UI:ARGB(0xff,0x14,0x30,0x4d), UI:ARGB(0xff,0x22,0x52,0x85), "[F9] GODMODE MOD", 10, 4)
UI.ModHangarOpenBtn._fg = UI:ARGB(0xff,0xff,0xd2,0x4d)
local _mF9 = false
function UI.ModHangarOpenBtn:F_OnMouseLButtonDown()
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end
    if UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end; return true
end
function UI.ModHangarOpenBtn:F_OnNewFrame()
    if UI.Keys and UI.Keys.KEY_F9 and _G.Input_IsKeyPressed then
        local d = _G.Input_IsKeyPressed(UI.Keys.KEY_F9)
        if d and not _mF9 and UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end
        _mF9 = d
    end
end

UI.ModBattlePauseBtn = Btn("ModBattlePauseBtn", 412, 18, 200, 30, UI:ARGB(0xff,0x14,0x30,0x4d), UI:ARGB(0xff,0x22,0x52,0x85), "[F9] GODMODE MOD", 18, 6)
UI.ModBattlePauseBtn._fg = UI:ARGB(0xff,0xff,0xd2,0x4d)
local _origBP = UI.ModBattlePauseBtn.F_PostLoad
function UI.ModBattlePauseBtn:F_PostLoad() _origBP(self); self:UnlinkFromParent() end
function UI.ModBattlePauseBtn:F_OnMouseLButtonDown()
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end
    if UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end; return true
end
