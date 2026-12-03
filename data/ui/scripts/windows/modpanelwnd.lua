-- GODMODE MOD PANEL v7.0
-- Full reworked mod menu:
--   1. Per-group Ally/Enemy bots & AI (PvP, Coop, Practice, Brawl) + Team bots & Team/Enemy AI (PvE, Boss)
--   2. Full catalog of PvE missions & 24/7 Boss battles (valid PvE_Missions keys + raid/pve dispatch)
--   3. Live battle settings sync (ModCfg + mod_live_bots.lua globals/return + ReloadModLiveConfig + cvars)
--   4. God Mode (immortality) & Ship stats multipliers (Hull, Shield, Dmg, Speed, Energy, God Preset, Reset)
--   5. Zero-overlap 860x674 layout verified by automated bounding-box unit tests

_G.ModCfg = _G.ModCfg or {
    bots            = 11,
    ai              = "Mod_Smart_T5",
    currentGroup    = "pvp",        -- pvp | coop | practice | brawl | pve | boss
    startMethod     = "MM_QUEUE",   -- MM_QUEUE | CUSTOM_LOBBY | PRACTICE
    liveAuto        = true,
    allMapsMode     = false,        -- false = 10 instMaps, true = full GetAllMaps() catalog
    mapIdx          = 1,
    modeIdx         = 1,
    brawlIdx        = 1,
    iceTierIdx      = 3,
    pveMission      = "",
    bossIdx         = 1,
    waveScale       = 1.0,
    randomBoss      = false,
    groups = {
        pvp      = { allyBots=5,  enemyBots=6,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        coop     = { allyBots=0,  enemyBots=7,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        practice = { allyBots=0,  enemyBots=7,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        brawl    = { allyBots=5,  enemyBots=6,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        pve      = { teamBots=3,  teamAi="Mod_Smart_T5",  enemyAi="Mod_Nightmare_TX" },
        boss     = { teamBots=7,  teamAi="Mod_Smart_T5",  enemyAi="Mod_Nightmare_TX" },
    },
    dmg  = 1.0,
    resp = 1.0,
    ff   = false,
    bal  = false,
    noresp = false,
    map  = "s1338_devilsjaw",
    mode = 4,
    ship = {
        godMode    = false,
        hullMult   = 1.0,
        shieldMult = 1.0,
        dmgMult    = 1.0,
        speedMult  = 1.0,
        energyMult = 1.0,
    },
}

-- Ensure group defaults exist even if ModCfg was pre-created by chat.lua
do
    local defaults = {
        pvp      = { allyBots=5,  enemyBots=6,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        coop     = { allyBots=0,  enemyBots=7,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        practice = { allyBots=0,  enemyBots=7,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        brawl    = { allyBots=5,  enemyBots=6,  allyAi="Mod_Smart_T3",  enemyAi="Mod_Smart_T5" },
        pve      = { teamBots=3,  teamAi="Mod_Smart_T5",  enemyAi="Mod_Nightmare_TX" },
        boss     = { teamBots=7,  teamAi="Mod_Smart_T5",  enemyAi="Mod_Nightmare_TX" },
    }
    _G.ModCfg.currentGroup = _G.ModCfg.currentGroup or "pvp"
    _G.ModCfg.startMethod  = _G.ModCfg.startMethod or "MM_QUEUE"
    if _G.ModCfg.liveAuto == nil then _G.ModCfg.liveAuto = true end
    if _G.ModCfg.allMapsMode == nil then _G.ModCfg.allMapsMode = false end
    _G.ModCfg.mapIdx     = _G.ModCfg.mapIdx or 1
    _G.ModCfg.modeIdx    = _G.ModCfg.modeIdx or 1
    _G.ModCfg.brawlIdx   = _G.ModCfg.brawlIdx or 1
    _G.ModCfg.iceTierIdx = _G.ModCfg.iceTierIdx or 3
    _G.ModCfg.pveMission = _G.ModCfg.pveMission or ""
    _G.ModCfg.bossIdx    = _G.ModCfg.bossIdx or 1
    _G.ModCfg.waveScale  = _G.ModCfg.waveScale or 1.0
    if _G.ModCfg.randomBoss == nil then _G.ModCfg.randomBoss = false end
    _G.ModCfg.groups = _G.ModCfg.groups or {}
    for gk, gd in pairs(defaults) do
        if type(_G.ModCfg.groups[gk]) ~= "table" then
            _G.ModCfg.groups[gk] = {}
        end
        local g = _G.ModCfg.groups[gk]
        for fk, fv in pairs(gd) do
            if g[fk] == nil or g[fk] == "" then g[fk] = fv end
        end
    end
    _G.ModCfg.ship = _G.ModCfg.ship or {
        godMode = false, hullMult = 1.0, shieldMult = 1.0, dmgMult = 1.0, speedMult = 1.0, energyMult = 1.0
    }
end

local AI_PRESETS = {
    "Mod_Targets", "Mod_Smart_T3", "Mod_Smart_T5", "Mod_Nightmare_TX",
    "BotsPortal_T5", "BotsBZS_T3", "BotsBZS_T4", "BotsBZS_T5",
    "BotsT1", "BotsT2", "BotsT3", "BotsT4", "BotsT5", "BotsTX", "BotsT5X_H",
    "Easy", "Medium", "Hard", "Harder", "Harder_AID", "Default"
}

local STAT_STEPS = { 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 0.5 }

local function NextStatMult(cur)
    local c = tonumber(cur) or 1.0
    for idx, v in ipairs(STAT_STEPS) do
        if math.abs(c - v) < 0.05 then
            return STAT_STEPS[(idx % #STAT_STEPS) + 1]
        end
    end
    return 1.0
end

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
    local keys = {}
    for k in pairs(t) do table.insert(keys, k) end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    local s = "{\n"
    for _, k in ipairs(keys) do
        local v = t[k]
        local ks = (type(k) == "string" and string.match(k, "^[A-Za-z_][A-Za-z0-9_]*$")) and k or ("[" .. string.format("%q", tostring(k)) .. "]")
        local vs
        if type(v) == "table" then vs = tableToString(v, indent .. "  ")
        elseif type(v) == "string" then vs = string.format("%q", v)
        elseif type(v) == "number" or type(v) == "boolean" then vs = tostring(v)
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

local function ShortAiLabel(name)
    if type(UI.AiPreset2Str) == "function" then
        local ok, res = pcall(function() return UI:AiPreset2Str(name) end)
        if ok and type(res) == "string" and res ~= "" then
            return Cut(res, 24)
        end
    end
    return Cut(tostring(name), 24)
end

local function Btn(name, x, y, w, h, bg, hov, txt, tx, ty)
    bg = bg or UI:ARGB(0xff,0x16,0x2e,0x4a); hov = hov or UI:ARGB(0xff,0x28,0x54,0x85)
    tx = tx or 8; ty = ty or math.max(2, math.floor((h - 18) * 0.5))
    local fg = UI:ARGB(0xff,0xff,0xff,0xff); txt = txt or name
    local t = { _x=x,_y=y,_w=w,_h=h,_bg=bg,_hov=hov,_fg=fg,_txt=txt, def={
        className="Wnd", props={name=name, style=UI.WS_UPDATE_IF_VISIBLE, rectAbs=Quat(x,y,w,h)},
        layers={ numLayers=2,
            {layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=bg},
            {layerType=UI.LAYER_TEXT, rect=Quat(tx,ty,math.max(16,w-tx-4),20), formatFlags=FONT.TF_LEFT+FONT.TF_TOP+FONT.TF_SINGLELINE+FONT.TF_NOCLIP, formatInfoSz={1,1}, font={fontName="Small"}, color=fg, text=txt}
        }
    }}
    function t:F_PostLoad()
        if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end
        if self.SetPos then self:SetPos(self._x,self._y) end
        if self.SetWidth then self:SetWidth(self._w) end
        if self.SetHeight then self:SetHeight(self._h) end
        if self.SetColor then self:SetColor(self._bg,0); self:SetColor(self._fg,1) end
        if self.SetText then self:SetText(tostring(self._txt),1) end
    end
    function t:SetLabel(s) self._txt=tostring(s); if self.SetText then self:SetText(self._txt,1) end end
    function t:SetBgColor(col) self._bg = col; if self.SetColor then self:SetColor(col, 0) end end
    function t:F_OnMouseIn() if self.SetColor then self:SetColor(self._hov,0) end; return true end
    function t:F_OnMouseOut() if self.SetColor then self:SetColor(self._bg,0) end; return true end
    function t:F_OnMouseLButtonDown() if UI.ModPanelWnd and UI.ModPanelWnd.OnBtnClick then return UI.ModPanelWnd:OnBtnClick(self) end; return true end
    function t:F_OnKeyboardKeyDown(key)
        if UI.ModPanelWnd and UI.ModPanelWnd.F_OnKeyboardKeyDown then
            return UI.ModPanelWnd:F_OnKeyboardKeyDown(key)
        end
        return false
    end
    return t
end

local function Lbl(name, x, y, w, h, col, txt, bg)
    local lys = bg and { numLayers=2,
        {layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=bg},
        {layerType=UI.LAYER_TEXT, rect=Quat(8,math.max(1,math.floor((h-16)*0.5)),w-16,h-2), formatFlags=FONT.TF_LEFT+FONT.TF_TOP+FONT.TF_SINGLELINE+FONT.TF_NOCLIP, formatInfoSz={1,1}, font={fontName="Small"}, color=col, text=txt}
    } or { numLayers=1,
        {layerType=UI.LAYER_TEXT, rect=Quat(0,1,w,h), formatFlags=FONT.TF_LEFT+FONT.TF_TOP+FONT.TF_SINGLELINE+FONT.TF_NOCLIP, formatInfoSz={1,1}, font={fontName="Small"}, color=col, text=txt}
    }
    local t = { _x=x,_y=y,_w=w,_h=h,_col=col,_bg=bg,_txt=txt, def={ className="Wnd", props={name=name, style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_NOT_MOUSE_REACT+UI.WS_NOT_KB_REACT, rectAbs=Quat(x,y,w,h)}, layers=lys } }
    function t:F_PostLoad()
        if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end
        if self.SetPos then self:SetPos(self._x,self._y) end
        if self.SetWidth then self:SetWidth(self._w) end
        if self.SetHeight then self:SetHeight(self._h) end
        if self._bg then
            if self.SetColor then self:SetColor(self._bg,0); self:SetColor(self._col,1) end
            if self.SetText then self:SetText(self._txt,1) end
        else
            if self.SetColor then self:SetColor(self._col,0) end
            if self.SetText then self:SetText(self._txt,0) end
        end
    end
    return t
end

-- Palette ------------------------------------------------------------------
local cG   = UI:ARGB(0xff,0xff,0xd2,0x4d)
local cC   = UI:ARGB(0xff,0x66,0xd9,0xff)
local cS   = UI:ARGB(0xff,0xb8,0xd0,0xe8)
local cR   = UI:ARGB(0xff,0x6e,0x1e,0x26); local cRH  = UI:ARGB(0xff,0xa8,0x2a,0x37)
local cGr  = UI:ARGB(0xff,0x1e,0x4d,0x38); local cGrH = UI:ARGB(0xff,0x2b,0x70,0x52)
local cGrA = UI:ARGB(0xff,0x2e,0x7a,0x55) -- active green highlight
local cBl  = UI:ARGB(0xff,0x1f,0x57,0x8f); local cBlH = UI:ARGB(0xff,0x2f,0x7c,0xc9)
local cMd  = UI:ARGB(0xff,0x1d,0x38,0x59); local cMdH = UI:ARGB(0xff,0x2c,0x55,0x87)
local cDim = UI:ARGB(0xff,0x13,0x20,0x30) -- dimmed inactive row
local cPr  = UI:ARGB(0xff,0x4f,0x23,0x6b); local cPrH = UI:ARGB(0xff,0x79,0x36,0xa3)
local cPrA = UI:ARGB(0xff,0x75,0x34,0x9e) -- active purple highlight
local cBr  = UI:ARGB(0xff,0x4a,0x34,0x19); local cBrH = UI:ARGB(0xff,0x70,0x4f,0x26)
local cCy  = UI:ARGB(0xff,0x12,0x52,0x63); local cCyH = UI:ARGB(0xff,0x1b,0x77,0x8f)

-- Header (y=0..42) ---------------------------------------------------------
UI.ModHeaderBg   = { def={ className="Wnd", props={name="ModHeaderBg", style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_NOT_MOUSE_REACT+UI.WS_NOT_KB_REACT, rectAbs=Quat(0,0,860,42)}, layers={numLayers=1,{layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=UI:ARGB(0xff,0x11,0x22,0x36)}} } }
function UI.ModHeaderBg:F_PostLoad()
    if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end
    if self.SetPos then self:SetPos(0,0) end
    if self.SetWidth then self:SetWidth(860) end
    if self.SetHeight then self:SetHeight(42) end
    if self.SetColor then self:SetColor(UI:ARGB(0xff,0x11,0x22,0x36),0) end
end

UI.ModLbl_Title  = Lbl("ModLbl_Title",  20,  9, 710, 24, cG, "GODMODE MOD PANEL v7.0  |  [F9] Toggle  |  Live Bots & AI, Any PvE/Boss, God Mode & Ship")
UI.ModBtn_Close  = Btn("ModBtn_Close", 740,  7, 100, 28, cR, cRH, "CLOSE [ESC]", 12, 5)

-- Section 1: Mode Group & Method (y=46..94) --------------------------------
UI.ModLbl_GroupSec     = Lbl("ModLbl_GroupSec", 20, 46, 820, 18, cC, "1. MODE GROUP & LAUNCH METHOD")
UI.ModBtn_GroupPvp     = Btn("ModBtn_GroupPvp",     20,  66,  85, 28, cGrA,cGrH, "PvP", 28, 5)
UI.ModBtn_GroupCoop    = Btn("ModBtn_GroupCoop",   111,  66,  85, 28, cGr, cGrH, "Coop", 26, 5)
UI.ModBtn_GroupPractice= Btn("ModBtn_GroupPractice",202, 66,  95, 28, cGr, cGrH, "Practice", 18, 5)
UI.ModBtn_GroupBrawl   = Btn("ModBtn_GroupBrawl",  303,  66,  85, 28, cGr, cGrH, "Brawl", 24, 5)
UI.ModBtn_GroupPve     = Btn("ModBtn_GroupPve",    394,  66,  80, 28, cPr, cPrH, "PvE", 26, 5)
UI.ModBtn_GroupBoss    = Btn("ModBtn_GroupBoss",   480,  66,  80, 28, cPr, cPrH, "Boss", 24, 5)
UI.ModBtn_StartMethod  = Btn("ModBtn_StartMethod", 570,  66, 150, 28, cMd, cMdH, "Method: MM_QUEUE")
UI.ModBtn_StartGroup   = Btn("ModBtn_StartGroup",  728,  66, 112, 28, cBl, cBlH, "START GROUP")

-- Section 2: Bots, AI & Live Battle Controls (y=98..210) -------------------
UI.ModLbl_BotsSec = Lbl("ModLbl_BotsSec", 20, 98, 820, 18, cC, "2. PER-GROUP BOTS & AI PRESETS  (PvP/Coop/Pract/Brawl: Ally + Enemy | PvE/Boss: Team + Enemy AI)")

-- Row 2A (y=118..146): Ally Bots + Ally AI + Live Battle Apply
UI.ModBtn_AllyBotsDec  = Btn("ModBtn_AllyBotsDec",  20, 118,  38, 28, cMd, cMdH, "-", 14, 5)
UI.ModBtn_AllyBotsVal  = Btn("ModBtn_AllyBotsVal",  62, 118, 116, 28, cMd, cMdH, "Allies: 5")
UI.ModBtn_AllyBotsInc  = Btn("ModBtn_AllyBotsInc", 182, 118,  38, 28, cMd, cMdH, "+", 14, 5)
UI.ModBtn_AllyAiPrev   = Btn("ModBtn_AllyAiPrev",  226, 118,  34, 28, cMd, cMdH, "<", 12, 5)
UI.ModBtn_AllyAiVal    = Btn("ModBtn_AllyAiVal",   264, 118, 240, 28, cMd, cMdH, "Ally AI: ...")
UI.ModBtn_AllyAiNext   = Btn("ModBtn_AllyAiNext",  508, 118,  34, 28, cMd, cMdH, ">", 12, 5)
UI.ModBtn_ApplyLive    = Btn("ModBtn_ApplyLive",   554, 118, 150, 28, cCy, cCyH, "APPLY LIVE NOW")
UI.ModBtn_LiveAuto     = Btn("ModBtn_LiveAuto",    710, 118, 130, 28, cGr, cGrH, "Auto Live: ON")

-- Row 2B (y=150..178): Enemy Bots + Enemy AI + Quick Mode Launchers
UI.ModBtn_EnemyBotsDec = Btn("ModBtn_EnemyBotsDec", 20, 150,  38, 28, cMd, cMdH, "-", 14, 5)
UI.ModBtn_EnemyBotsVal = Btn("ModBtn_EnemyBotsVal", 62, 150, 116, 28, cMd, cMdH, "Enemies: 6")
UI.ModBtn_EnemyBotsInc = Btn("ModBtn_EnemyBotsInc",182, 150,  38, 28, cMd, cMdH, "+", 14, 5)
UI.ModBtn_EnemyAiPrev  = Btn("ModBtn_EnemyAiPrev", 226, 150,  34, 28, cMd, cMdH, "<", 12, 5)
UI.ModBtn_EnemyAiVal   = Btn("ModBtn_EnemyAiVal",  264, 150, 240, 28, cMd, cMdH, "Enemy AI: ...")
UI.ModBtn_EnemyAiNext  = Btn("ModBtn_EnemyAiNext", 508, 150,  34, 28, cMd, cMdH, ">", 12, 5)
UI.ModBtn_StartPvP     = Btn("ModBtn_StartPvP",    554, 150,  92, 28, cBl, cBlH, "Start PvP")
UI.ModBtn_StartCoop    = Btn("ModBtn_StartCoop",   650, 150,  92, 28, cBl, cBlH, "Start Coop")
UI.ModBtn_StartPractice= Btn("ModBtn_StartPractice",746,150,  94, 28, cBl, cBlH, "Start Pract")

-- Row 2C (y=182..210): Team Bots (PvE/Boss) + Team AI + Wave Scale / Random Boss
UI.ModBtn_TeamBotsDec  = Btn("ModBtn_TeamBotsDec",  20, 182,  38, 28, cMd, cMdH, "-", 14, 5)
UI.ModBtn_TeamBotsVal  = Btn("ModBtn_TeamBotsVal",  62, 182, 116, 28, cMd, cMdH, "Team: 3")
UI.ModBtn_TeamBotsInc  = Btn("ModBtn_TeamBotsInc", 182, 182,  38, 28, cMd, cMdH, "+", 14, 5)
UI.ModBtn_TeamAiPrev   = Btn("ModBtn_TeamAiPrev",  226, 182,  34, 28, cMd, cMdH, "<", 12, 5)
UI.ModBtn_TeamAiVal    = Btn("ModBtn_TeamAiVal",   264, 182, 240, 28, cMd, cMdH, "Team AI: ...")
UI.ModBtn_TeamAiNext   = Btn("ModBtn_TeamAiNext",  508, 182,  34, 28, cMd, cMdH, ">", 12, 5)
UI.ModBtn_WaveScale    = Btn("ModBtn_WaveScale",   554, 182, 138, 28, cBr, cBrH, "Waves: x1.0")
UI.ModBtn_RandomBoss   = Btn("ModBtn_RandomBoss",  698, 182, 142, 28, cBr, cBrH, "Rnd Boss: OFF")

-- Section 3: Brawls & Instant / Custom Maps (y=216..296) ----------------
UI.ModLbl_BrawlMapSec  = Lbl("ModLbl_BrawlMapSec", 20, 216, 820, 18, cC, "3. BRAWLS (12 Modes) & CUSTOM / INSTANT MAPS (All Maps & Modes)")
UI.ModBtn_BrawlPrev    = Btn("ModBtn_BrawlPrev",   20, 236,  95, 28, cMd, cMdH, "< Prev Brawl")
UI.ModBtn_BrawlVal     = Btn("ModBtn_BrawlVal",   121, 236, 460, 28, cMd, cMdH, "Brawl: GTDM (x3 Damage)")
UI.ModBtn_BrawlNext    = Btn("ModBtn_BrawlNext",  587, 236,  95, 28, cMd, cMdH, "Next Brawl >")
UI.ModBtn_StartBrawl   = Btn("ModBtn_StartBrawl", 690, 236, 150, 28, cBl, cBlH, "START BRAWL")

UI.ModBtn_InstMapPrev  = Btn("ModBtn_InstMapPrev", 20, 268,  70, 28, cMd, cMdH, "< Map")
UI.ModBtn_InstMapVal   = Btn("ModBtn_InstMapVal",  96, 268, 250, 28, cMd, cMdH, "Map: ...")
UI.ModBtn_InstMapNext  = Btn("ModBtn_InstMapNext",352, 268,  70, 28, cMd, cMdH, "Map >")
UI.ModBtn_InstModeVal  = Btn("ModBtn_InstModeVal",428, 268, 180, 28, cMd, cMdH, "Mode: ...")
UI.ModBtn_InstModeNext = Btn("ModBtn_InstModeNext",614,268,  70, 28, cMd, cMdH, "Mode >")
UI.ModBtn_StartInstant = Btn("ModBtn_StartInstant",690,268, 150, 28, cBl, cBlH, "START MAP")

-- Section 4: Boss Battles 24/7 & Arena (y=302..414) ------------------------
UI.ModLbl_BossSec      = Lbl("ModLbl_BossSec",     20, 302, 820, 18, cC, "4. BOSS BATTLES (24/7 UNLOCKED) & ARENA")
UI.ModBtn_BossPrev     = Btn("ModBtn_BossPrev",    20, 322,  95, 28, cMd, cMdH, "< Prev Boss")
UI.ModBtn_BossVal      = Btn("ModBtn_BossVal",    121, 322, 460, 28, cMd, cMdH, "Boss: ...")
UI.ModBtn_BossNext     = Btn("ModBtn_BossNext",   587, 322,  95, 28, cMd, cMdH, "Next Boss >")
UI.ModBtn_StartBoss    = Btn("ModBtn_StartBoss",  690, 322, 150, 28, cPr, cPrH, "START BOSS")

UI.ModBtn_BossDefiler  = Btn("ModBtn_BossDefiler",  20, 354, 200, 28, cPr, cPrH, "BOSS: Defiler (Raid)")
UI.ModBtn_BossPlanetoid= Btn("ModBtn_BossPlanetoid",226,354, 200, 28, cPr, cPrH, "BOSS: Leviathan")
UI.ModBtn_BossIce      = Btn("ModBtn_BossIce",     432, 354, 200, 28, cPr, cPrH, "BOSS: Ice Belt")
UI.ModBtn_BossIceTier  = Btn("ModBtn_BossIceTier", 638, 354, 202, 28, cMd, cMdH, "Ice Tier: T5")

UI.ModBtn_StartDread   = Btn("ModBtn_StartDread",   20, 386, 266, 28, cPr, cPrH, "BOSS: Dreadnoughts (BZS)")
UI.ModBtn_StartLeague  = Btn("ModBtn_StartLeague", 294, 386, 266, 28, cBl, cBlH, "ARENA: League")
UI.ModBtn_MapCatalog   = Btn("ModBtn_MapCatalog",  568, 386, 272, 28, cMd, cMdH, "Map Pool: Quick (10)")

-- Section 5: Any PvE Mission & Buffs (y=420..500) --------------------------
UI.ModLbl_PveSec       = Lbl("ModLbl_PveSec",      20, 420, 820, 18, cC, "5. ANY PvE MISSION (Full Catalog) & UNLIMITED BUFFS")
UI.ModBtn_PvePrev      = Btn("ModBtn_PvePrev",     20, 440,  95, 28, cMd, cMdH, "< Prev PvE")
UI.ModBtn_PveVal       = Btn("ModBtn_PveVal",     121, 440, 460, 28, cMd, cMdH, "PvE: ...")
UI.ModBtn_PveNext      = Btn("ModBtn_PveNext",    587, 440,  95, 28, cMd, cMdH, "Next PvE >")
UI.ModBtn_StartPvE     = Btn("ModBtn_StartPvE",   690, 440, 150, 28, cGr, cGrH, "START PvE")
UI.ModBtn_BuffAtk      = Btn("ModBtn_BuffAtk",     20, 472, 404, 28, cBr, cBrH, "+1 PvE Attack Buff")
UI.ModBtn_BuffDef      = Btn("ModBtn_BuffDef",    436, 472, 404, 28, cBr, cBrH, "+1 PvE Defense Buff")

-- Section 6: God Mode & Ship Characteristics (y=506..586) ------------------
UI.ModLbl_ShipSec      = Lbl("ModLbl_ShipSec",     20, 506, 820, 18, cC, "6. GOD MODE (IMMORTALITY IN BATTLE) & SHIP CHARACTERISTICS")
UI.ModBtn_GodMode      = Btn("ModBtn_GodMode",     20, 526, 200, 28, cR,  cRH,  "GOD MODE: OFF")
UI.ModBtn_ShipHullVal  = Btn("ModBtn_ShipHullVal", 226,526, 200, 28, cMd, cMdH, "Hull: 1.0x")
UI.ModBtn_ShipShieldVal= Btn("ModBtn_ShipShieldVal",432,526,200, 28, cMd, cMdH, "Shield: 1.0x")
UI.ModBtn_ShipDmgVal   = Btn("ModBtn_ShipDmgVal",  638,526, 202, 28, cMd, cMdH, "Dmg: 1.0x")

UI.ModBtn_ShipSpeedVal = Btn("ModBtn_ShipSpeedVal", 20,558, 200, 28, cMd, cMdH, "Speed: 1.0x")
UI.ModBtn_ShipEnergyVal= Btn("ModBtn_ShipEnergyVal",226,558,200, 28, cMd, cMdH, "Energy: 1.0x")
UI.ModBtn_ShipPresetGod= Btn("ModBtn_ShipPresetGod",432,558,200, 28, cPr, cPrH, "OVERDRIVE (x5 ALL)")
UI.ModBtn_ShipReset    = Btn("ModBtn_ShipReset",   638,558, 202, 28, cR,  cRH,  "SHIP RESET (1.0x)")

-- Footer Telemetry & Actions (y=592..662) ----------------------------------
UI.ModLbl_SrvInfo      = Lbl("ModLbl_SrvInfo",     20, 592, 820, 18, cS, "MM defaults: ...", UI:ARGB(0xff,0x0d,0x1a,0x2b))
UI.ModLbl_Status       = Lbl("ModLbl_Status",      20, 612, 820, 18, UI:ARGB(0xff,0x8e,0xcc,0x66), "Ready.", UI:ARGB(0xff,0x08,0x10,0x1a))
UI.ModBtn_StartOW      = Btn("ModBtn_StartOW",     20, 634, 260, 28, cGr, cGrH, "OPEN SPACE")
UI.ModBtn_ShowSrvInfo  = Btn("ModBtn_ShowSrvInfo",290, 634, 260, 28, cMd, cMdH, "Refresh Server Info")
UI.ModBtn_ExitBattle   = Btn("ModBtn_ExitBattle", 560, 634, 280, 28, cR,  cRH,  "EXIT BATTLE -> Hangar")

-- Main Window Definition (860x674) -----------------------------------------
UI.ModPanelWnd = {
    _allowShow = false,
    _openedPauseForMod = false,
    _handledByBindThisFrame = false,
    _undyingConCmdActive = false,
    _wasInBattle = false,
}
UI.ModPanelWnd.def = {
    className="Wnd", props={name="ModPanelWnd", style=UI.WS_UPDATE_IF_VISIBLE, rectAbs=Quat(82,47,860,674), activationOrder=0},
    layers={numLayers=1,{layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=UI:ARGB(0xeb,0x0b,0x14,0x20)}},
    children={
        "UI.ModHeaderBg","UI.ModLbl_Title","UI.ModBtn_Close",
        "UI.ModLbl_GroupSec","UI.ModLbl_BotsSec","UI.ModLbl_BrawlMapSec","UI.ModLbl_BossSec","UI.ModLbl_PveSec","UI.ModLbl_ShipSec","UI.ModLbl_SrvInfo","UI.ModLbl_Status",
        "UI.ModBtn_GroupPvp","UI.ModBtn_GroupCoop","UI.ModBtn_GroupPractice","UI.ModBtn_GroupBrawl","UI.ModBtn_GroupPve","UI.ModBtn_GroupBoss","UI.ModBtn_StartMethod","UI.ModBtn_StartGroup",
        "UI.ModBtn_AllyBotsDec","UI.ModBtn_AllyBotsVal","UI.ModBtn_AllyBotsInc","UI.ModBtn_AllyAiPrev","UI.ModBtn_AllyAiVal","UI.ModBtn_AllyAiNext","UI.ModBtn_ApplyLive","UI.ModBtn_LiveAuto",
        "UI.ModBtn_EnemyBotsDec","UI.ModBtn_EnemyBotsVal","UI.ModBtn_EnemyBotsInc","UI.ModBtn_EnemyAiPrev","UI.ModBtn_EnemyAiVal","UI.ModBtn_EnemyAiNext","UI.ModBtn_StartPvP","UI.ModBtn_StartCoop","UI.ModBtn_StartPractice",
        "UI.ModBtn_TeamBotsDec","UI.ModBtn_TeamBotsVal","UI.ModBtn_TeamBotsInc","UI.ModBtn_TeamAiPrev","UI.ModBtn_TeamAiVal","UI.ModBtn_TeamAiNext","UI.ModBtn_WaveScale","UI.ModBtn_RandomBoss",
        "UI.ModBtn_BrawlPrev","UI.ModBtn_BrawlVal","UI.ModBtn_BrawlNext","UI.ModBtn_StartBrawl",
        "UI.ModBtn_InstMapPrev","UI.ModBtn_InstMapVal","UI.ModBtn_InstMapNext","UI.ModBtn_InstModeVal","UI.ModBtn_InstModeNext","UI.ModBtn_StartInstant",
        "UI.ModBtn_BossPrev","UI.ModBtn_BossVal","UI.ModBtn_BossNext","UI.ModBtn_StartBoss",
        "UI.ModBtn_BossDefiler","UI.ModBtn_BossPlanetoid","UI.ModBtn_BossIce","UI.ModBtn_BossIceTier",
        "UI.ModBtn_StartDread","UI.ModBtn_StartLeague","UI.ModBtn_MapCatalog",
        "UI.ModBtn_PvePrev","UI.ModBtn_PveVal","UI.ModBtn_PveNext","UI.ModBtn_StartPvE","UI.ModBtn_BuffAtk","UI.ModBtn_BuffDef",
        "UI.ModBtn_GodMode","UI.ModBtn_ShipHullVal","UI.ModBtn_ShipShieldVal","UI.ModBtn_ShipDmgVal",
        "UI.ModBtn_ShipSpeedVal","UI.ModBtn_ShipEnergyVal","UI.ModBtn_ShipPresetGod","UI.ModBtn_ShipReset",
        "UI.ModBtn_StartOW","UI.ModBtn_ShowSrvInfo","UI.ModBtn_ExitBattle"
    }
}

-- Data Catalogs ------------------------------------------------------------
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
    {mission="pve_raid_waterharvest_t3",label="Ice Tier: T3 (Rank 7-9)"},
    {mission="pve_raid_waterharvest_t4",label="Ice Tier: T4 (Rank 10-12)"},
    {mission="pve_raid_waterharvest_t5",label="Ice Tier: T5 (Rank 13-17)"}
}

-- All valid boss & wave-boss missions matching real PvE_Missions keys
UI.ModPanelWnd.bossList = {
    {key="pve_raid",                 label="BOSS: Defiler (pve_raid)",              mission="pve_raid",                 isRaid=true},
    {key="pve_planetoidraid",        label="BOSS: Leviathan (Planetoid Raid)",      mission="pve_planetoidraid",        isRaid=true},
    {key="pve_raid_waterharvest_t3", label="BOSS: Ice Belt T3 (Harvester)",         mission="pve_raid_waterharvest_t3", isRaid=true},
    {key="pve_raid_waterharvest_t4", label="BOSS: Ice Belt T4 (Harvester)",         mission="pve_raid_waterharvest_t4", isRaid=true},
    {key="pve_raid_waterharvest_t5", label="BOSS: Ice Belt T5 (Harvester)",         mission="pve_raid_waterharvest_t5", isRaid=true},
    {key="nalnifan_lumen_waves_T1",  label="BOSS: Lumen Waves T1 (Nalnifan)",       mission="nalnifan_lumen_waves_T1",  isRaid=false},
    {key="nalnifan_lumen_waves_T5",  label="BOSS: Lumen Waves T5 (Nalnifan)",       mission="nalnifan_lumen_waves_T5",  isRaid=false},
    {key="planet_war_waves_T1",      label="BOSS: Planet War Waves T1",             mission="planet_war_waves_T1",      isRaid=false},
    {key="planet_war_waves_T5",      label="BOSS: Planet War Waves T5",             mission="planet_war_waves_T5",      isRaid=false},
    {key="pve_temple_of_last_hope",  label="BOSS: Temple of Last Hope",             mission="pve_temple_of_last_hope",  isRaid=false},
}

-- ---------------------------------------------------------------------
-- Group / Bots / AI Configuration
-- ---------------------------------------------------------------------
local VALID_GROUPS = { pvp=true, coop=true, practice=true, brawl=true, pve=true, boss=true }

function UI.ModPanelWnd:IsTeamOnlyGroup(group)
    local g = group or self:GetGroup()
    return (g == "pve" or g == "boss")
end

function UI.ModPanelWnd:GetAiPresets()
    return AI_PRESETS
end

function UI.ModPanelWnd:GetGroup()
    local g = _G.ModCfg and _G.ModCfg.currentGroup or "pvp"
    if not VALID_GROUPS[g] then return "pvp" end
    return g
end

function UI.ModPanelWnd:SetGroup(group)
    if type(group) ~= "string" or not VALID_GROUPS[group] then return false end
    local groups = _G.ModCfg and _G.ModCfg.groups
    if type(groups) ~= "table" or type(groups[group]) ~= "table" then return false end
    _G.ModCfg.currentGroup = group
    _G.ModCfg.bots = self:GetCurrentTotalBots()
    _G.ModCfg.ai   = self:GetCurrentActiveAi()
    if _G.ModCfg.liveAuto then self:SaveLiveConfig() end
    self:Refresh()
    return true
end

function UI.ModPanelWnd:GetGroupCfg(groupName)
    local g = groupName or self:GetGroup()
    if type(_G.ModCfg) == "table" and type(_G.ModCfg.groups) == "table" then
        return _G.ModCfg.groups[g] or _G.ModCfg.groups.pvp
    end
    return { allyBots=5, enemyBots=6, teamBots=3, allyAi="Mod_Smart_T3", enemyAi="Mod_Smart_T5", teamAi="Mod_Smart_T5" }
end

function UI.ModPanelWnd:GetCurrentAllyBots()
    local c = self:GetGroupCfg()
    if self:IsTeamOnlyGroup() then return c.teamBots or 3 end
    return c.allyBots or 0
end

function UI.ModPanelWnd:GetCurrentEnemyBots()
    if self:IsTeamOnlyGroup() then return 0 end
    local c = self:GetGroupCfg()
    return c.enemyBots or 0
end

function UI.ModPanelWnd:GetCurrentTeamBots()
    local c = self:GetGroupCfg()
    return c.teamBots or 3
end

function UI.ModPanelWnd:GetCurrentTotalBots()
    if self:IsTeamOnlyGroup() then return self:GetCurrentTeamBots() end
    return self:GetCurrentAllyBots() + self:GetCurrentEnemyBots()
end

function UI.ModPanelWnd:GetCurrentActiveAi()
    local c = self:GetGroupCfg()
    if self:IsTeamOnlyGroup() then return c.teamAi or "Mod_Smart_T5" end
    return c.enemyAi or "Mod_Smart_T5"
end

function UI.ModPanelWnd:GetCurrentAllyAi()
    local c = self:GetGroupCfg()
    if self:IsTeamOnlyGroup() then return c.teamAi or "Mod_Smart_T5" end
    return c.allyAi or "Mod_Smart_T3"
end

function UI.ModPanelWnd:GetCurrentEnemyAi()
    local c = self:GetGroupCfg()
    return c.enemyAi or "Mod_Smart_T5"
end

function UI.ModPanelWnd:GetCurrentTeamAi()
    local c = self:GetGroupCfg()
    return c.teamAi or "Mod_Smart_T5"
end

function UI.ModPanelWnd:SetBots(delta, which)
    delta = tonumber(delta) or 0
    local g = self:GetGroup()
    local c = self:GetGroupCfg()
    if self:IsTeamOnlyGroup(g) or which == "team" then
        if self:IsTeamOnlyGroup(g) then
            c.teamBots = math.max(0, math.min(11, (c.teamBots or 3) + delta))
            _G.ModCfg.bots = c.teamBots
        else
            -- If caller explicitly adjusts teamBots while not in pve/boss, clamp safely on pve group
            local pveC = self:GetGroupCfg("pve")
            pveC.teamBots = math.max(0, math.min(11, (pveC.teamBots or 3) + delta))
        end
    else
        if which == "ally" then
            c.allyBots = math.max(0, math.min(15, (c.allyBots or 0) + delta))
        else
            c.enemyBots = math.max(0, math.min(16, (c.enemyBots or 0) + delta))
        end
        _G.ModCfg.bots = (c.allyBots or 0) + (c.enemyBots or 0)
    end
    _G.ModCfg.ai = self:GetCurrentActiveAi()
    if _G.ModCfg.liveAuto and self:IsInBattle() then
        self:ApplyLiveBattleSettings()
    elseif _G.ModCfg.liveAuto then
        self:SaveLiveConfig()
    end
    self:Refresh()
    return true
end

local function AiPresetValid(name)
    if type(name) ~= "string" or name == "" then return false end
    if type(_G.AiPreset) == "table" and type(_G.AiPreset[name]) == "table" then return true end
    for _, p in ipairs(AI_PRESETS) do if p == name then return true end end
    return false
end

function UI.ModPanelWnd:SetAi(which, name)
    if not AiPresetValid(name) then return false end
    local g = self:GetGroup()
    local c = self:GetGroupCfg()
    if self:IsTeamOnlyGroup(g) then
        if which == "team" or which == "ally" then
            c.teamAi = name
        else
            c.enemyAi = name
        end
    else
        if which == "ally" then
            c.allyAi = name
        elseif which == "team" then
            c.teamAi = name
        else
            c.enemyAi = name
        end
    end
    _G.ModCfg.ai = self:GetCurrentActiveAi()
    if _G.ModCfg.liveAuto and self:IsInBattle() then
        self:ApplyLiveBattleSettings()
    elseif _G.ModCfg.liveAuto then
        self:SaveLiveConfig()
    end
    self:Refresh()
    return true
end

function UI.ModPanelWnd:CycleAi(which, delta)
    local g = self:GetGroup()
    local c = self:GetGroupCfg()
    local cur
    if self:IsTeamOnlyGroup(g) then
        cur = (which == "team" or which == "ally") and (c.teamAi or "Mod_Smart_T5") or (c.enemyAi or "Mod_Nightmare_TX")
    else
        cur = (which == "ally") and (c.allyAi or "Mod_Smart_T3") or ((which == "team") and (c.teamAi or "Mod_Smart_T5") or (c.enemyAi or "Mod_Smart_T5"))
    end
    local name = CycleList(AI_PRESETS, cur, delta or 1)
    if not AiPresetValid(name) then name = AI_PRESETS[1] end
    return self:SetAi(which, name)
end

-- ---------------------------------------------------------------------
-- Data Catalogs (Maps, Modes, PvE Missions, Bosses)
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
        for k, v in pairs(_G.PvE_Missions) do
            if type(k) == "string" and type(v) == "table" and k ~= "TestMission" and not s[k] then
                s[k] = true; table.insert(r, k)
            end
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

function UI.ModPanelWnd:GetActiveMapPool()
    if _G.ModCfg and _G.ModCfg.allMapsMode then
        return self:GetAllMaps()
    end
    return self.instMaps
end

-- ---------------------------------------------------------------------
-- Live Config Serialization / Battle Sync / God Mode / Ship Stats
-- ---------------------------------------------------------------------
local function safe_io_open(path, mode)
    if type(io) ~= "table" or type(io.open) ~= "function" then return nil end
    local ok, f = pcall(io.open, path, mode)
    if ok then return f end
    return nil
end

function UI.ModPanelWnd:BuildLivePayload()
    local g = self:GetGroup()
    local gc = self:GetGroupCfg(g)
    local isTeam = self:IsTeamOnlyGroup(g)
    return {
        MOD_LIVE_BOTS = self:GetCurrentTotalBots(),
        MOD_LIVE_CFG = {
            group        = g,
            startMethod  = _G.ModCfg.startMethod or "MM_QUEUE",
            bots         = self:GetCurrentTotalBots(),
            allyBots     = isTeam and (gc.teamBots or 3) or (gc.allyBots or 0),
            enemyBots    = isTeam and 0 or (gc.enemyBots or 0),
            teamBots     = gc.teamBots or 3,
            ai           = self:GetCurrentActiveAi(),
            allyAi       = isTeam and (gc.teamAi or "Mod_Smart_T5") or (gc.allyAi or "Mod_Smart_T3"),
            enemyAi      = gc.enemyAi or "Mod_Smart_T5",
            teamAi       = gc.teamAi or "Mod_Smart_T5",
            groups       = _G.ModCfg.groups,
            ship         = _G.ModCfg.ship,
            dmg          = _G.ModCfg.dmg or 1.0,
            resp         = _G.ModCfg.resp or 1.0,
            waveScale    = _G.ModCfg.waveScale or 1.0,
            randomBoss   = _G.ModCfg.randomBoss or false,
        },
    }
end

function UI.ModPanelWnd:SerializeLiveConfig(extra)
    local payload = self:BuildLivePayload()
    local lines = {
        extra or "",
        "_G.MOD_LIVE_BOTS = " .. tostring(payload.MOD_LIVE_BOTS),
        "_G.MOD_LIVE_CFG = " .. tableToString(payload.MOD_LIVE_CFG),
        "return { MOD_LIVE_BOTS = _G.MOD_LIVE_BOTS, MOD_LIVE_CFG = _G.MOD_LIVE_CFG }",
        ""
    }
    return table.concat(lines, "\n")
end

function UI.ModPanelWnd:ApplyLiveCfgToPveMissions(cfg)
    if type(_G.PvE_Missions) ~= "table" or type(cfg) ~= "table" then return end
    local wScale = tonumber(cfg.waveScale) or 1.0
    if wScale <= 0 then wScale = 1.0 end
    for mName, m in pairs(_G.PvE_Missions) do
        if type(m) == "table" and type(m.rounds) == "table" then
            local isBoss = (m.is_boss == true) or (m.is_raid == true) or (type(mName) == "string" and string.find(mName, "raid", 1, true) ~= nil)
            for _, r in pairs(m.rounds) do
                if type(r) == "table" then
                    if not isBoss and type(r.waves) == "table" then
                        for _, wv in pairs(r.waves) do
                            if type(wv) == "table" then
                                if wv._orig_max_agents_at_same_time == nil and type(wv.max_agents_at_same_time) == "number" then
                                    wv._orig_max_agents_at_same_time = wv.max_agents_at_same_time
                                end
                                if type(wv._orig_max_agents_at_same_time) == "number" then
                                    wv.max_agents_at_same_time = math.max(1, math.floor(wv._orig_max_agents_at_same_time * wScale + 0.5))
                                end
                                for _, sp in ipairs(wv) do
                                    if type(sp) == "table" then
                                        if sp._orig_count == nil and type(sp.count) == "number" then
                                            sp._orig_count = sp.count
                                        end
                                        if type(sp._orig_count) == "number" then
                                            sp.count = math.max(1, math.floor(sp._orig_count * wScale + 0.5))
                                        end
                                    end
                                end
                            end
                        end
                    end
                    if not isBoss and type(r.phases) == "table" and cfg.randomBoss ~= nil then
                        for _, ph in pairs(r.phases) do
                            if type(ph) == "table" then
                                ph.bRandomBoss = (cfg.randomBoss == true)
                            end
                        end
                    end
                end
            end
        end
    end
end

function UI.ModPanelWnd:LoadLiveConfigFromString(code)
    if type(code) ~= "string" or code == "" then return false end
    local fn = loadstring(code)
    if type(fn) ~= "function" then return false end
    local sandbox = { _G = {} }
    sandbox._G = sandbox
    if setfenv then pcall(setfenv, fn, sandbox) end
    local ok, res = pcall(fn)
    if not ok then return false end
    local cfg = (type(res) == "table" and type(res.MOD_LIVE_CFG) == "table" and res.MOD_LIVE_CFG)
             or (type(sandbox.MOD_LIVE_CFG) == "table" and sandbox.MOD_LIVE_CFG)
             or nil
    if type(cfg) ~= "table" then return false end

    if type(cfg.group) == "string" and VALID_GROUPS[cfg.group] then
        _G.ModCfg.currentGroup = cfg.group
    end
    if cfg.startMethod == "MM_QUEUE" or cfg.startMethod == "CUSTOM_LOBBY" or cfg.startMethod == "PRACTICE" then
        _G.ModCfg.startMethod = cfg.startMethod
    end
    if type(cfg.waveScale) == "number" and cfg.waveScale > 0 and cfg.waveScale <= 10 then
        _G.ModCfg.waveScale = cfg.waveScale
    end
    if type(cfg.randomBoss) == "boolean" then
        _G.ModCfg.randomBoss = cfg.randomBoss
    end
    if type(cfg.dmg) == "number" and cfg.dmg > 0 and cfg.dmg <= 100 then
        _G.ModCfg.dmg = cfg.dmg
    end
    if type(cfg.resp) == "number" and cfg.resp >= 0 and cfg.resp <= 10 then
        _G.ModCfg.resp = cfg.resp
    end
    if type(cfg.groups) == "table" and type(_G.ModCfg.groups) == "table" then
        for gk, gsrc in pairs(cfg.groups) do
            if VALID_GROUPS[gk] and type(gsrc) == "table" and type(_G.ModCfg.groups[gk]) == "table" then
                local gdst = _G.ModCfg.groups[gk]
                if gk == "pve" or gk == "boss" then
                    if type(gsrc.teamBots) == "number" then
                        gdst.teamBots = math.max(0, math.min(11, math.floor(gsrc.teamBots)))
                    end
                    if AiPresetValid(gsrc.teamAi) then gdst.teamAi = gsrc.teamAi end
                    if AiPresetValid(gsrc.enemyAi) then gdst.enemyAi = gsrc.enemyAi end
                else
                    if type(gsrc.allyBots) == "number" then
                        gdst.allyBots = math.max(0, math.min(15, math.floor(gsrc.allyBots)))
                    end
                    if type(gsrc.enemyBots) == "number" then
                        gdst.enemyBots = math.max(0, math.min(16, math.floor(gsrc.enemyBots)))
                    end
                    if AiPresetValid(gsrc.allyAi) then gdst.allyAi = gsrc.allyAi end
                    if AiPresetValid(gsrc.enemyAi) then gdst.enemyAi = gsrc.enemyAi end
                end
            end
        end
    end
    if type(cfg.ship) == "table" and type(_G.ModCfg.ship) == "table" then
        local sd = _G.ModCfg.ship
        local function clampMult(v)
            if type(v) == "number" and v > 0 and v <= 100 then return v end
            return nil
        end
        sd.godMode    = (cfg.ship.godMode == true)
        sd.hullMult   = clampMult(cfg.ship.hullMult)   or sd.hullMult
        sd.shieldMult = clampMult(cfg.ship.shieldMult) or sd.shieldMult
        sd.dmgMult    = clampMult(cfg.ship.dmgMult)    or sd.dmgMult
        sd.speedMult  = clampMult(cfg.ship.speedMult)  or sd.speedMult
        sd.energyMult = clampMult(cfg.ship.energyMult) or sd.energyMult
        _G.ModCfg.dmg = sd.dmgMult
    end
    _G.ModCfg.bots = self:GetCurrentTotalBots()
    _G.ModCfg.ai   = self:GetCurrentActiveAi()
    return true
end

function UI.ModPanelWnd:LoadLiveConfig()
    local app = (os and os.getenv and os.getenv("LOCALAPPDATA")) or ""
    local paths = {}
    if app ~= "" then table.insert(paths, app .. "\\Targem\\StarConflict\\mod_live_bots.lua") end
    table.insert(paths, "data/gamedata/mod_live_bots.lua")
    for _, p in ipairs(paths) do
        local f = safe_io_open(p, "r")
        if f then
            local content = f:read("*a")
            f:close()
            if self:LoadLiveConfigFromString(content) then
                return true
            end
        end
    end
    return false
end

function UI.ModPanelWnd:SaveLiveConfig(extra)
    local content = self:SerializeLiveConfig(extra)
    local f = safe_io_open("data/gamedata/mod_live_bots.lua", "w")
    if f then
        f:write(content); f:close()
        local app = (os and os.getenv and os.getenv("LOCALAPPDATA")) or ""
        if app ~= "" then
            local f2 = safe_io_open(app .. "\\Targem\\StarConflict\\mod_live_bots.lua", "w")
            if f2 then f2:write(content); f2:close() end
        end
        return true
    end
    return false
end

function UI.ModPanelWnd:SaveLiveBots()
    return self:SaveLiveConfig()
end

function UI.ModPanelWnd:ApplyLiveBattleSettings()
    local payload = self:BuildLivePayload()
    local cfg = payload.MOD_LIVE_CFG
    _G.MOD_LIVE_BOTS = payload.MOD_LIVE_BOTS
    _G.MOD_LIVE_CFG  = cfg
    self:SaveLiveConfig()

    -- Apply directly to engine cvars / console / server runtime
    pcall(function()
        if SetCvarValue then
            SetCvarValue("sv_numBots", tostring(cfg.bots))
            SetCvarValue("sv_botsInTeam1", tostring(cfg.allyBots))
            SetCvarValue("sv_botsInTeam2", tostring(cfg.enemyBots))
            SetCvarValue("sv_forceBotTeams", "1")
            SetCvarValue("bot_preset_name", tostring(cfg.ai))
            SetCvarValue("sv_shipWeaponDamageCoef", tostring(cfg.ship and cfg.ship.dmgMult or cfg.dmg or 1.0))
        end
        if sys and sys.concmd then
            sys.concmd("sv_numBots " .. tostring(cfg.bots))
            sys.concmd("sv_botsInTeam1 " .. tostring(cfg.allyBots))
            sys.concmd("sv_botsInTeam2 " .. tostring(cfg.enemyBots))
            sys.concmd("bot_preset_name " .. tostring(cfg.ai))
        end
        if type(_G.ReloadModLiveConfig) == "function" then
            _G.ReloadModLiveConfig()
        end
        if type(_G.MOD_CFG) == "table" then
            _G.MOD_CFG.pveWaveScale = cfg.waveScale
            _G.MOD_CFG.bossWaveScale = cfg.waveScale
            _G.MOD_CFG.pveRandomBoss = cfg.randomBoss
        end
        self:ApplyLiveCfgToPveMissions(cfg)
    end)

    self:SetStatus(string.format("LIVE APPLIED [%s]: T1=%d (%s) T2=%d (%s)",
        tostring(cfg.group), cfg.allyBots, Cut(cfg.allyAi, 14), cfg.enemyBots, Cut(cfg.enemyAi, 14)))
    return true
end

function UI.ModPanelWnd:ApplyGodMode(enabled, skipShipApply)
    _G.ModCfg.ship.godMode = (enabled == true)
    local inBattle = self:IsInBattle()
    pcall(function()
        if _G.ModCfg.ship.godMode then
            if sys and sys.concmd then
                sys.concmd("net_allowCheats 1")
                if inBattle and not self._undyingConCmdActive then
                    sys.concmd("undying")
                    self._undyingConCmdActive = true
                end
            end
            if SetCvarValue then
                SetCvarValue("sv_selfDamageCoef", "0")
                SetCvarValue("sv_teammateDamageCoef", "0")
            end
            if SetUndamageable then SetUndamageable(true) end
            if ActionSetUndamageable then ActionSetUndamageable(true) end
        else
            if sys and sys.concmd and inBattle and self._undyingConCmdActive then
                sys.concmd("undying")
                self._undyingConCmdActive = false
            elseif not inBattle then
                self._undyingConCmdActive = false
            end
            if SetCvarValue then
                SetCvarValue("sv_selfDamageCoef", "1")
                SetCvarValue("sv_teammateDamageCoef", "1")
            end
            if SetDamageable then SetDamageable(true) end
            if SetUndamageable then SetUndamageable(false) end
            if ActionSetDamageable then ActionSetDamageable(true) end
            if ActionSetUndamageable then ActionSetUndamageable(false) end
        end
    end)
    if not skipShipApply then
        self:ApplyShipStats()
    else
        self:SaveLiveConfig()
        self:Refresh()
    end
    self:SetStatus("God Mode " .. (_G.ModCfg.ship.godMode and "ON (Immortal)" or "OFF"))
    return true
end

function UI.ModPanelWnd:IsBotShipDef(name, def)
    if type(def) ~= "table" then return true end
    if def.ship4bot == true or def.for_bot == true or def.pve_ship_level ~= nil then
        return true
    end
    if type(name) == "string" then
        if string.sub(name, 1, 8) == "Ship_Bot"
        or string.sub(name, 1, 4) == "Bot_"
        or string.sub(name, 1, 11) == "Ship_Preset"
        or string.sub(name, 1, 8) == "Monster_" then
            return true
        end
    end
    return false
end

function UI.ModPanelWnd:GetSpaceShipList()
    local list = {}
    if type(_G.Def) == "table" then
        for name, def in pairs(_G.Def) do
            if type(def) == "table" and (def.class == "SpaceShip" or def.className == "SpaceShip")
               and not self:IsBotShipDef(name, def) then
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
    table.sort(list)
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
        if type(Def) == "table" then
            for name, def in pairs(Def) do
                if type(def) == "table" and (def.class == "SpaceShip" or def.className == "SpaceShip")
                   and not self:IsBotShipDef(name, def) then
                    targets[name] = def
                end
            end
            if type(Def.Ship_Base) == "table" then targets["Ship_Base"] = Def.Ship_Base end
        end
        if next(targets) == nil then
            targets["Ship_Base"] = {
                hull_health=3480, shield_max=2110, energy_max=250,
                health=1000, hull=1000, max_health=1000, hull_regen=10,
                shield=500, max_shield=500, shield_regen=5,
                max_speed=200, speed=200, energy=300, max_energy=300, energy_regen=15
            }
        end
    end
    local gM = s.godMode and 1e7 or 1
    local function scaleField(def, k, mult)
        if def["_orig_" .. k] == nil and type(def[k]) == "number" then
            def["_orig_" .. k] = def[k]
        end
        if type(def["_orig_" .. k]) == "number" then
            def[k] = def["_orig_" .. k] * mult
        end
    end
    for _, def in pairs(targets) do
        if def._orig_damageable == nil and type(def.damageable) == "boolean" then
            def._orig_damageable = def.damageable
        end
        if type(def._orig_damageable) == "boolean" then
            if s.godMode then
                def.damageable = false
            else
                def.damageable = def._orig_damageable
            end
        end
        -- Real Star Conflict ship def fields + mock/compatibility fields
        scaleField(def, "hull_health",  s.hullMult * gM)
        scaleField(def, "hull_regen",   s.hullMult * gM)
        -- Real Ship_Base defaults hull_regen to 0; grant strong regen in God Mode and restore 0 on Reset/OFF
        if s.godMode and def._orig_hull_regen == 0 then
            def.hull_regen = 100000
        end
        scaleField(def, "health",       s.hullMult * gM)
        scaleField(def, "hull",         s.hullMult * gM)
        scaleField(def, "max_health",   s.hullMult * gM)
        scaleField(def, "shield_max",   s.shieldMult * gM)
        scaleField(def, "shield_regen", s.shieldMult * gM)
        scaleField(def, "shield",       s.shieldMult * gM)
        scaleField(def, "max_shield",   s.shieldMult * gM)
        scaleField(def, "max_speed",    s.speedMult)
        scaleField(def, "speed",        s.speedMult)
        scaleField(def, "acceleration", s.speedMult)
        scaleField(def, "max_rearspeed",s.speedMult)
        scaleField(def, "max_xspeed",   s.speedMult)
        scaleField(def, "max_yspeed",   s.speedMult)
        scaleField(def, "energy_max",   s.energyMult)
        scaleField(def, "energy_regen", s.energyMult)
        scaleField(def, "energy",       s.energyMult)
        scaleField(def, "max_energy",   s.energyMult)
        scaleField(def, "damage_mul",   s.dmgMult)
    end
    _G.ModCfg.dmg = s.dmgMult
    pcall(function()
        if SetCvarValue then
            SetCvarValue("sv_shipWeaponDamageCoef", tostring(s.dmgMult))
            SetCvarValue("sv_moduleDamageCoef", tostring(s.dmgMult))
        end
        if type(_G.GameplayDef) == "table" then
            for _, g in pairs(_G.GameplayDef) do
                if type(g) == "table" then g.global_damage_coef = s.dmgMult end
            end
        end
    end)
    self:SaveLiveConfig()
    self:Refresh()
    self:SetStatus(string.format("Ship stats applied (%s): Hull x%.1f Shield x%.1f Dmg x%.1f Spd x%.1f En x%.1f",
        shipDefName or "player ships", s.hullMult, s.shieldMult, s.dmgMult, s.speedMult, s.energyMult))
    return true
end

function UI.ModPanelWnd:ResetShipStats()
    local s = _G.ModCfg and _G.ModCfg.ship or { hullMult=1, shieldMult=1, dmgMult=1, speedMult=1, energyMult=1, godMode=false }
    s.hullMult = 1.0; s.shieldMult = 1.0; s.dmgMult = 1.0; s.speedMult = 1.0; s.energyMult = 1.0; s.godMode = false
    self:ApplyGodMode(false, true)
    self:ApplyShipStats()
    self:Refresh()
    self:SetStatus("Ship stats reset to 1.0x")
    return true
end

-- ---------------------------------------------------------------------
-- Mode & Mission Launchers
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:IsInBattle()
    if UI.HudWnd and UI.HudWnd.IsOnScreen and UI.HudWnd:IsOnScreen() then
        return true
    end
    if _G.GetCurrentGameMode and ai and ai.Gameplay and ai.Gameplay.NONE then
        local gm = _G.GetCurrentGameMode()
        if gm ~= nil and gm ~= 0 and gm ~= ai.Gameplay.NONE then
            return true
        end
    end
    if UI.IsInBattle then
        local ok, res = pcall(function() return UI:IsInBattle() end)
        if ok and res == true then return true end
    end
    return false
end

function UI.ModPanelWnd:CheckCanStartQueue()
    if self:IsInBattle() then
        self:SetStatus("Exit battle first!")
        return false, "in_battle"
    end
    if type(UI.Squad) == "table" and type(UI.Squad.IsInSquad) == "function" and UI.Squad:IsInSquad() == true then
        local isLeader = true
        if type(UI.Squad.IsLeader) == "function" then
            isLeader = (UI.Squad:IsLeader() == true)
        elseif type(UI.Squad.GetLeaderUid) == "function" and type(_G.MasterServer_GetLocalUserId) == "function" then
            isLeader = (UI.Squad:GetLeaderUid() == _G.MasterServer_GetLocalUserId())
        end
        if not isLeader then
            self:SetStatus("Only squad leader can start matchmaking!")
            return false, "not_squad_leader"
        end
    end
    if type(UI.HangarWnd) == "table" and type(UI.HangarWnd.GetPrepareState) == "function"
       and type(UI.HangarWnd.prepareStates) == "table" and type(UI.HangarWnd.prepareStates.NONE) == "number" then
        local curState = UI.HangarWnd:GetPrepareState()
        if curState ~= nil and curState ~= UI.HangarWnd.prepareStates.NONE then
            self:SetStatus("Already in matchmaking queue / preparing!")
            return false, "already_in_queue"
        end
    end
    return true, nil
end

function UI.ModPanelWnd:StartQueue(mm)
    local canStart = self:CheckCanStartQueue()
    if not canStart then return false end
    self:SaveLiveConfig()
    self:ClosePanel()
    UI.GameplayWnd:SetGameplay({mmParams=mm})
    UI.GameplayWnd:StartMatchMaking()
    return true
end

function UI.ModPanelWnd:LaunchBossMission(bossEntry)
    if type(bossEntry) ~= "table" or type(bossEntry.mission) ~= "string" then return false end
    self:SetGroup("boss")
    local mm
    if bossEntry.isRaid then
        mm = { pve_raid = 1, pve_mission = bossEntry.mission, region = UI:GetGameRegion(), scheduled = false }
    else
        mm = { pve = 1, pve_mission = bossEntry.mission, region = UI:GetGameRegion(), scheduled = false }
    end
    return self:StartQueue(mm)
end

function UI.ModPanelWnd:LaunchPveMission(missionName)
    if type(missionName) ~= "string" or missionName == "" then return false end
    self:SetGroup("pve")
    return self:StartQueue({ pve = 1, pve_mission = missionName, region = UI:GetGameRegion(), scheduled = false })
end

function UI.ModPanelWnd:LaunchCustomMap(mapName, modeId)
    local canStart = self:CheckCanStartQueue()
    if not canStart then return false end
    self:SaveLiveConfig()
    local totalBots = self:GetCurrentTotalBots()
    local activeAi  = self:GetCurrentActiveAi()
    local method    = _G.ModCfg.startMethod or "MM_QUEUE"
    self:ClosePanel()
    if method == "CUSTOM_LOBBY" and _G.MasterServer_LobbyCreate then
        _G.MasterServer_LobbyCreate({
            name = "MOD Custom Battle",
            levelName = mapName,
            gameMode = modeId,
            regionPreference = 0,
            withPresetVessels = false,
            balancePlayers = _G.ModCfg.bal or false,
            friendlyFire = _G.ModCfg.ff or false,
            selfDamage = true,
            botsCount = totalBots,
            botPresetName = activeAi,
            damageMultiplier = _G.ModCfg.dmg or 1.0,
            respawnTimeMultiplier = _G.ModCfg.resp or 1.0,
            disableInfiniteRespawn = _G.ModCfg.noresp or false,
        })
        self:SetStatus("Created Custom Lobby: " .. tostring(mapName))
        return true
    end
    UI:LaunchSinglePractice(true, mapName, modeId, totalBots, nil)
    return true
end

function UI.ModPanelWnd:LaunchCurrentGroup()
    local g = self:GetGroup()
    if g == "pvp" then
        if _G.ModCfg.startMethod == "MM_QUEUE" then
            if not self:CheckCanStartQueue() then return false end
            self:SaveLiveConfig(); self:ClosePanel(); UI.GameplayWnd:PrepareAndStartArcade(); return true
        else
            local pool = self:GetActiveMapPool()
            local mn = pool[_G.ModCfg.mapIdx] or pool[1]
            local ms = self:GetInstModes(); local md = ms[_G.ModCfg.modeIdx] or ms[1]
            return self:LaunchCustomMap(mn, md.id)
        end
    elseif g == "coop" then
        return self:StartQueue({ coop_vs_ai = 1, region = UI:GetGameRegion() })
    elseif g == "practice" then
        if _G.ModCfg.startMethod == "PRACTICE" then
            local pool = self:GetActiveMapPool()
            local mn = pool[_G.ModCfg.mapIdx] or pool[1]
            local ms = self:GetInstModes(); local md = ms[_G.ModCfg.modeIdx] or ms[1]
            return self:LaunchCustomMap(mn, md.id)
        end
        return self:StartQueue({ practice = 1, region = UI:GetGameRegion() })
    elseif g == "brawl" then
        local br = self.brawls[_G.ModCfg.brawlIdx] or self.brawls[1]
        local p = { brawl = 1, region = UI:GetGameRegion() }; p[br.key] = 1
        return self:StartQueue(p)
    elseif g == "pve" then
        local pves = self:GetPveMissions()
        local m = (_G.ModCfg.pveMission ~= "" and _G.ModCfg.pveMission) or pves[1]
        return self:LaunchPveMission(m)
    elseif g == "boss" then
        local b = self.bossList[_G.ModCfg.bossIdx] or self.bossList[1]
        return self:LaunchBossMission(b)
    end
    return false
end

function UI.ModPanelWnd:SetStatus(msg)
    if UI.ModLbl_Status and UI.ModLbl_Status.SetText then UI.ModLbl_Status:SetText(tostring(msg), 1) end
end

function UI.ModPanelWnd:Refresh()
    local pves = self:GetPveMissions()
    if not _G.ModCfg.pveMission or _G.ModCfg.pveMission == "" then _G.ModCfg.pveMission = pves[1] end
    local br = self.brawls[_G.ModCfg.brawlIdx] or self.brawls[1]
    local ice = self.iceTiers[_G.ModCfg.iceTierIdx] or self.iceTiers[3]
    local bEntry = self.bossList[_G.ModCfg.bossIdx] or self.bossList[1]
    local pool = self:GetActiveMapPool()
    if _G.ModCfg.mapIdx > #pool then _G.ModCfg.mapIdx = 1 end
    local mn = pool[_G.ModCfg.mapIdx] or pool[1]
    local ms = self:GetInstModes(); if _G.ModCfg.modeIdx > #ms then _G.ModCfg.modeIdx = 1 end; local md = ms[_G.ModCfg.modeIdx] or ms[1]

    local g = self:GetGroup()
    local isTeam = self:IsTeamOnlyGroup(g)
    local c = self:GetGroupCfg()
    local ab, eb, tb = self:GetCurrentAllyBots(), self:GetCurrentEnemyBots(), self:GetCurrentTeamBots()
    local aai, eai, tai = c.allyAi or "Mod_Smart_T3", c.enemyAi or "Mod_Smart_T5", c.teamAi or "Mod_Smart_T5"

    -- Highlight active group button
    local grpBtns = {
        pvp = UI.ModBtn_GroupPvp, coop = UI.ModBtn_GroupCoop, practice = UI.ModBtn_GroupPractice,
        brawl = UI.ModBtn_GroupBrawl, pve = UI.ModBtn_GroupPve, boss = UI.ModBtn_GroupBoss
    }
    for gk, btn in pairs(grpBtns) do
        if btn and btn.SetBgColor then
            if gk == "pve" or gk == "boss" then
                btn:SetBgColor(gk == g and cPrA or cPr)
            else
                btn:SetBgColor(gk == g and cGrA or cGr)
            end
        end
    end

    UI.ModBtn_StartMethod:SetLabel("Method: " .. tostring(_G.ModCfg.startMethod or "MM_QUEUE"))
    UI.ModBtn_StartGroup:SetLabel("START: " .. string.upper(g))
    UI.ModBtn_LiveAuto:SetLabel("Auto Live: " .. (_G.ModCfg.liveAuto and "ON" or "OFF"))

    if isTeam then
        UI.ModBtn_AllyBotsVal:SetLabel("Allies: [Team]")
        UI.ModBtn_EnemyBotsVal:SetLabel("Enemies: [Waves]")
        UI.ModBtn_AllyAiVal:SetLabel("Ally AI: [use Team]")
        if UI.ModBtn_AllyBotsVal.SetBgColor then UI.ModBtn_AllyBotsVal:SetBgColor(cDim) end
        if UI.ModBtn_EnemyBotsVal.SetBgColor then UI.ModBtn_EnemyBotsVal:SetBgColor(cDim) end
        if UI.ModBtn_AllyAiVal.SetBgColor then UI.ModBtn_AllyAiVal:SetBgColor(cDim) end
        if UI.ModBtn_TeamBotsVal.SetBgColor then UI.ModBtn_TeamBotsVal:SetBgColor(cPrA) end
        if UI.ModBtn_TeamAiVal.SetBgColor then UI.ModBtn_TeamAiVal:SetBgColor(cPrA) end
    else
        UI.ModBtn_AllyBotsVal:SetLabel("Allies: " .. tostring(ab))
        UI.ModBtn_EnemyBotsVal:SetLabel("Enemies: " .. tostring(eb))
        UI.ModBtn_AllyAiVal:SetLabel("Ally: " .. ShortAiLabel(aai))
        if UI.ModBtn_AllyBotsVal.SetBgColor then UI.ModBtn_AllyBotsVal:SetBgColor(cMd) end
        if UI.ModBtn_EnemyBotsVal.SetBgColor then UI.ModBtn_EnemyBotsVal:SetBgColor(cMd) end
        if UI.ModBtn_AllyAiVal.SetBgColor then UI.ModBtn_AllyAiVal:SetBgColor(cMd) end
        if UI.ModBtn_TeamBotsVal.SetBgColor then UI.ModBtn_TeamBotsVal:SetBgColor(cDim) end
        if UI.ModBtn_TeamAiVal.SetBgColor then UI.ModBtn_TeamAiVal:SetBgColor(cDim) end
    end

    UI.ModBtn_EnemyAiVal:SetLabel("Enemy: " .. ShortAiLabel(eai))
    UI.ModBtn_TeamBotsVal:SetLabel("Team: " .. tostring(tb))
    UI.ModBtn_TeamAiVal:SetLabel("Team: " .. ShortAiLabel(tai))
    UI.ModBtn_WaveScale:SetLabel(string.format("Waves: x%.1f", _G.ModCfg.waveScale or 1.0))
    UI.ModBtn_RandomBoss:SetLabel("Rnd Boss: " .. (_G.ModCfg.randomBoss and "ON" or "OFF"))

    UI.ModBtn_BrawlVal:SetLabel("Brawl: " .. br.label)
    UI.ModBtn_BossVal:SetLabel(Cut(bEntry.label, 42))
    UI.ModBtn_BossIceTier:SetLabel(ice.label)
    UI.ModBtn_PveVal:SetLabel("PvE: " .. Cut(_G.ModCfg.pveMission, 36))
    UI.ModBtn_InstMapVal:SetLabel("Map: " .. Cut(mn, 24))
    UI.ModBtn_InstModeVal:SetLabel("Mode: " .. Cut(md.label, 16))
    UI.ModBtn_MapCatalog:SetLabel(_G.ModCfg.allMapsMode and ("Map Pool: All (" .. tostring(#pool) .. ")") or ("Map Pool: Quick (" .. tostring(#pool) .. ")"))

    local s = _G.ModCfg.ship or {}
    UI.ModBtn_GodMode:SetLabel("GOD MODE: " .. (s.godMode and "ON" or "OFF"))
    if UI.ModBtn_GodMode.SetBgColor then UI.ModBtn_GodMode:SetBgColor(s.godMode and cGrA or cR) end
    UI.ModBtn_ShipHullVal:SetLabel(string.format("Hull: %.1fx", s.hullMult or 1))
    UI.ModBtn_ShipShieldVal:SetLabel(string.format("Shield: %.1fx", s.shieldMult or 1))
    UI.ModBtn_ShipDmgVal:SetLabel(string.format("Dmg: %.1fx", s.dmgMult or 1))
    UI.ModBtn_ShipSpeedVal:SetLabel(string.format("Speed: %.1fx", s.speedMult or 1))
    UI.ModBtn_ShipEnergyVal:SetLabel(string.format("Energy: %.1fx", s.energyMult or 1))

    local sc = _G.MOD_CFG
    if UI.ModLbl_SrvInfo and UI.ModLbl_SrvInfo.SetText then
        if type(sc) == "table" then
            UI.ModLbl_SrvInfo:SetText(Cut(string.format(
                "Group[%s] Bots=%d (A:%d/E:%d/T:%d) | MM Defaults -> PvP:%d (%s) | Coop:%d | PvE:%d (x%.1f) | Boss HPx%.1f",
                g, self:GetCurrentTotalBots(), ab, eb, tb,
                sc.pvpBots or 11, tostring(sc.pvpModePreset or "ALL"), sc.coopBots or 7, sc.pveBots or 3, sc.pveWaveScale or 1, sc.bossHpCoef or 1), 98), 1)
        else
            UI.ModLbl_SrvInfo:SetText(Cut(string.format(
                "Group[%s] Bots=%d (A:%d/E:%d/T:%d) | Method:%s | God:%s | Wave x%.1f",
                g, self:GetCurrentTotalBots(), ab, eb, tb,
                tostring(_G.ModCfg.startMethod or "MM_QUEUE"), s.godMode and "ON" or "OFF", _G.ModCfg.waveScale or 1.0), 98), 1)
        end
    end
end

-- ---------------------------------------------------------------------
-- Window Lifecycle / Hooks / Battle & Hangar Integration
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:EnsureOverlayRegistered()
    if type(UI.overlayWnds) == "table" then
        for _, name in pairs(UI.overlayWnds) do
            if name == "UI.ModPanelWnd" then return true end
        end
        if UI.AddOverlayWnd then
            UI:AddOverlayWnd("UI.ModPanelWnd")
        else
            table.insert(UI.overlayWnds, "UI.ModPanelWnd")
        end
        return true
    end
    return false
end

function UI.ModPanelWnd:CanOpenPanel()
    local blocked = { "LoginWnd", "LoadingScreen_game", "LoadingScreen_sys", "LoadingScreen_hangar", "EffectTreePreviewWnd" }
    for _, wname in ipairs(blocked) do
        local w = UI[wname]
        if w and w.IsOnScreen and w:IsOnScreen() then
            return false
        end
    end
    return true
end

function UI.ModPanelWnd:RaiseAboveWindows()
    if not UI.Root then return end
    local firstMsgBox = UI.GetFirstMsgBox and UI:GetFirstMsgBox() or nil
    if firstMsgBox and UI.Root.MoveChildBefore then
        UI.Root:MoveChildBefore(self, firstMsgBox)
    elseif UI.Root.MoveChildToLastPosition then
        UI.Root:MoveChildToLastPosition(self)
    end
end

function UI.ModPanelWnd:OpenPanel()
    if not self:CanOpenPanel() then return false end
    self:EnsureOverlayRegistered()
    self._allowShow = true
    if UI.Root and UI.Root.AddChild then
        if not (self.IsChildOf and self:IsChildOf(UI.Root)) then
            UI.Root:AddChild(self)
        end
        self:RaiseAboveWindows()
    elseif UI.HangarWnd and UI.HangarWnd.AddChild then
        if not (self.IsOnScreen and self:IsOnScreen()) then
            UI.HangarWnd:AddChild(self)
        end
    end
    if self.SetPos then self:SetPos(82, 47) end
    if self.SetWidth then self:SetWidth(860) end
    if self.SetHeight then self:SetHeight(674) end
    if self.SetColor then self:SetColor(UI:ARGB(0xeb,0x0b,0x14,0x20), 0) end
    self:Refresh()
    if UI.Chat and UI.Chat.StopInput then pcall(function() UI.Chat:StopInput() end) end
    if UI.ValidateKeyboardFocus then UI:ValidateKeyboardFocus() end
    return true
end

function UI.ModPanelWnd:ClosePanel(bKeepPauseMenu)
    self._allowShow = false
    if self.IsOnScreen and self:IsOnScreen() and self.UnlinkFromParent then self:UnlinkFromParent() end
    if self._openedPauseForMod and not bKeepPauseMenu then
        self._openedPauseForMod = false
        if UI.MenuWnd and UI.MenuWnd.IsOnScreen and UI.MenuWnd:IsOnScreen() and UI.MenuWnd.level == "Pause" then
            UI.MenuWnd:HandleCommand("Continue")
        end
    else
        self._openedPauseForMod = false
    end
    if UI.HudWnd and UI.HudWnd.IsOnScreen and UI.HudWnd:IsOnScreen() and UI.HudWnd.UpdateKeyboardFocus then
        UI.HudWnd:UpdateKeyboardFocus()
    end
    if UI.ValidateKeyboardFocus then UI:ValidateKeyboardFocus() end
    return true
end

function UI.ModPanelWnd:Toggle(fromKey)
    if self.IsOnScreen and self:IsOnScreen() then
        return self:ClosePanel(false)
    end
    if not self:CanOpenPanel() then return false end
    local inBattle = self:IsInBattle()
    self._openedPauseForMod = false
    if inBattle and UI.MenuWnd and (not UI.MenuWnd.IsOnScreen or not UI.MenuWnd:IsOnScreen()) then
        local debriefOn = UI.DebriefingWnd and UI.DebriefingWnd.IsOnScreen and UI.DebriefingWnd:IsOnScreen()
        local debriefOwOn = UI.DebriefingOWWnd and UI.DebriefingOWWnd.IsOnScreen and UI.DebriefingOWWnd:IsOnScreen()
        if not debriefOn and not debriefOwOn and UI.ShowMenuInternal then
            self._openedPauseForMod = true
            UI:ShowMenuInternal("Pause", {}, nil, false)
        end
    end
    return self:OpenPanel()
end

local _bF9 = false
function UI.ModPanelWnd:CheckBattleHotkeys()
    if UI.Keys and UI.Keys.KEY_F9 and _G.Input_IsKeyPressed then
        local d = (_G.Input_IsKeyPressed(UI.Keys.KEY_F9) == true)
        if self._handledByBindThisFrame then
            _bF9 = d
            self._handledByBindThisFrame = false
            return
        end
        local editActive = UI.IsEditWndActive and UI:IsEditWndActive()
        if d and not _bF9 and not editActive and self:CanOpenPanel() then
            self:Toggle(true)
        end
        _bF9 = d
    else
        self._handledByBindThisFrame = false
    end
end

function UI.ModPanelWnd:OnGlobalFrame()
    local inBattle = self:IsInBattle()
    if inBattle and not self._wasInBattle then
        self._undyingConCmdActive = false
        if _G.ModCfg and _G.ModCfg.liveAuto then
            self:ApplyLiveBattleSettings()
        end
        local s = _G.ModCfg and _G.ModCfg.ship
        if s and s.godMode then
            self:ApplyGodMode(true, false)
        elseif s and ((s.hullMult or 1) ~= 1 or (s.shieldMult or 1) ~= 1 or (s.dmgMult or 1) ~= 1 or (s.speedMult or 1) ~= 1 or (s.energyMult or 1) ~= 1) then
            self:ApplyShipStats()
        end
    elseif not inBattle and self._wasInBattle then
        self._undyingConCmdActive = false
    end
    self._wasInBattle = inBattle
    self:CheckBattleHotkeys()
end

function UI.ModPanelWnd:InstallHooks()
    if rawget(self, "_hooksInstalled") == true then return end
    self._hooksInstalled = true
    self:EnsureOverlayRegistered()
end

function UI.ModPanelWnd:F_PostLoad()
    if UI.Wnd and UI.Wnd.F_PostLoad then UI.Wnd.F_PostLoad(self) end
    if self.SetPos then self:SetPos(82,47) end
    if self.SetWidth then self:SetWidth(860) end
    if self.SetHeight then self:SetHeight(674) end
    if self.SetColor then self:SetColor(UI:ARGB(0xeb,0x0b,0x14,0x20),0) end
    self:LoadLiveConfig()
    self:InstallHooks(); self:Refresh(); self._allowShow=false
    if self.UnlinkFromParent then self:UnlinkFromParent() end
end
function UI.ModPanelWnd:F_OnAfterAddToParent()
    if not self._allowShow then self:UnlinkFromParent() end
end
function UI.ModPanelWnd:F_OnKeyboardKeyDown(k)
    if k == UI.Keys.KEY_ESCAPE or k == UI.Keys.KEY_F9 then
        self:ClosePanel(false)
        return true
    end
    return false
end

-- ---------------------------------------------------------------------
-- OnBtnClick Handler
-- ---------------------------------------------------------------------
function UI.ModPanelWnd:OnBtnClick(wnd)
    if not wnd then return true end
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end

    -- Groups
    if wnd == UI.ModBtn_GroupPvp      then self:SetGroup("pvp"); return true end
    if wnd == UI.ModBtn_GroupCoop     then self:SetGroup("coop"); return true end
    if wnd == UI.ModBtn_GroupPractice then self:SetGroup("practice"); return true end
    if wnd == UI.ModBtn_GroupBrawl    then self:SetGroup("brawl"); return true end
    if wnd == UI.ModBtn_GroupPve      then self:SetGroup("pve"); return true end
    if wnd == UI.ModBtn_GroupBoss     then self:SetGroup("boss"); return true end

    if wnd == UI.ModBtn_Close then self:ClosePanel(false); return true
    elseif wnd == UI.ModBtn_ExitBattle then
        if self:IsInBattle() and UI.MenuWnd and UI.MenuWnd.DoExitFight then self._openedPauseForMod = false; self:ClosePanel(true); UI.MenuWnd:DoExitFight() else self:SetStatus("Not in battle.") end; return true
    elseif wnd == UI.ModBtn_StartMethod then
        local m = _G.ModCfg.startMethod
        if m == "MM_QUEUE" then m = "CUSTOM_LOBBY" elseif m == "CUSTOM_LOBBY" then m = "PRACTICE" else m = "MM_QUEUE" end
        _G.ModCfg.startMethod = m
        if _G.ModCfg.liveAuto then self:SaveLiveConfig() end
        self:SetStatus("Start method: " .. m)
    elseif wnd == UI.ModBtn_StartGroup then
        return self:LaunchCurrentGroup()
    elseif wnd == UI.ModBtn_ApplyLive then
        self:ApplyLiveBattleSettings(); self:Refresh(); return true
    elseif wnd == UI.ModBtn_LiveAuto then
        _G.ModCfg.liveAuto = not _G.ModCfg.liveAuto
        self:SaveLiveConfig()
        self:SetStatus("Auto-apply live: " .. (_G.ModCfg.liveAuto and "ON" or "OFF"))

    -- Ally bots & AI
    elseif wnd == UI.ModBtn_AllyBotsDec then self:SetBots(-1, "ally"); return true
    elseif wnd == UI.ModBtn_AllyBotsInc then self:SetBots(1, "ally"); return true
    elseif wnd == UI.ModBtn_AllyBotsVal then self:SetBots(0, "ally"); return true
    elseif wnd == UI.ModBtn_AllyAiPrev  then self:CycleAi("ally", -1); return true
    elseif wnd == UI.ModBtn_AllyAiVal or wnd == UI.ModBtn_AllyAiNext then self:CycleAi("ally", 1); return true

    -- Enemy bots & AI
    elseif wnd == UI.ModBtn_EnemyBotsDec then self:SetBots(-1, "enemy"); return true
    elseif wnd == UI.ModBtn_EnemyBotsInc then self:SetBots(1, "enemy"); return true
    elseif wnd == UI.ModBtn_EnemyBotsVal then self:SetBots(0, "enemy"); return true
    elseif wnd == UI.ModBtn_EnemyAiPrev  then self:CycleAi("enemy", -1); return true
    elseif wnd == UI.ModBtn_EnemyAiVal or wnd == UI.ModBtn_EnemyAiNext then self:CycleAi("enemy", 1); return true

    -- Team bots & AI (PvE / Boss)
    elseif wnd == UI.ModBtn_TeamBotsDec then self:SetBots(-1, "team"); return true
    elseif wnd == UI.ModBtn_TeamBotsInc then self:SetBots(1, "team"); return true
    elseif wnd == UI.ModBtn_TeamBotsVal then self:SetBots(0, "team"); return true
    elseif wnd == UI.ModBtn_TeamAiPrev  then self:CycleAi("team", -1); return true
    elseif wnd == UI.ModBtn_TeamAiVal or wnd == UI.ModBtn_TeamAiNext then self:CycleAi("team", 1); return true

    -- Wave scale & Random Boss
    elseif wnd == UI.ModBtn_WaveScale then
        local w = _G.ModCfg.waveScale or 1.0
        if w < 1.4 then w = 1.5 elseif w < 1.9 then w = 2.0 elseif w < 2.9 then w = 3.0 else w = 1.0 end
        _G.ModCfg.waveScale = w
        if type(_G.MOD_CFG) == "table" then _G.MOD_CFG.pveWaveScale = w; _G.MOD_CFG.bossWaveScale = w end
        if self:IsInBattle() or _G.ModCfg.liveAuto then self:ApplyLiveBattleSettings() else self:SaveLiveConfig() end
        self:SetStatus("Wave Scale set to x" .. string.format("%.1f", w))
    elseif wnd == UI.ModBtn_RandomBoss then
        _G.ModCfg.randomBoss = not _G.ModCfg.randomBoss
        if type(_G.MOD_CFG) == "table" then _G.MOD_CFG.pveRandomBoss = _G.ModCfg.randomBoss end
        if self:IsInBattle() or _G.ModCfg.liveAuto then self:ApplyLiveBattleSettings() else self:SaveLiveConfig() end
        self:SetStatus("Random Boss in PvE: " .. (_G.ModCfg.randomBoss and "ON" or "OFF"))

    -- Brawls
    elseif wnd == UI.ModBtn_BrawlPrev then _G.ModCfg.brawlIdx = _G.ModCfg.brawlIdx - 1; if _G.ModCfg.brawlIdx < 1 then _G.ModCfg.brawlIdx = #self.brawls end
    elseif wnd == UI.ModBtn_BrawlNext or wnd == UI.ModBtn_BrawlVal then _G.ModCfg.brawlIdx = (_G.ModCfg.brawlIdx % #self.brawls) + 1
    elseif wnd == UI.ModBtn_StartBrawl then
        self:SetGroup("brawl")
        local br = self.brawls[_G.ModCfg.brawlIdx] or self.brawls[1]
        local p = { brawl = 1, region = UI:GetGameRegion() }
        p[br.key] = 1
        return self:StartQueue(p)

    -- Bosses
    elseif wnd == UI.ModBtn_BossPrev then _G.ModCfg.bossIdx = _G.ModCfg.bossIdx - 1; if _G.ModCfg.bossIdx < 1 then _G.ModCfg.bossIdx = #self.bossList end
    elseif wnd == UI.ModBtn_BossNext or wnd == UI.ModBtn_BossVal then _G.ModCfg.bossIdx = (_G.ModCfg.bossIdx % #self.bossList) + 1
    elseif wnd == UI.ModBtn_StartBoss then
        local b = self.bossList[_G.ModCfg.bossIdx] or self.bossList[1]
        return self:LaunchBossMission(b)
    elseif wnd == UI.ModBtn_BossIceTier then _G.ModCfg.iceTierIdx = (_G.ModCfg.iceTierIdx % #self.iceTiers) + 1
    elseif wnd == UI.ModBtn_BossDefiler   then return self:LaunchBossMission(self.bossList[1])
    elseif wnd == UI.ModBtn_BossPlanetoid then return self:LaunchBossMission(self.bossList[2])
    elseif wnd == UI.ModBtn_BossIce       then
        local ice = self.iceTiers[_G.ModCfg.iceTierIdx] or self.iceTiers[3]
        return self:LaunchBossMission({ key=ice.mission, label=ice.label, mission=ice.mission, isRaid=true })
    elseif wnd == UI.ModBtn_StartDread  then
        local ut = _G.MasterServer and _G.MasterServer.UniverseType and _G.MasterServer.UniverseType.UT_BFS
        return self:StartQueue({universe=true, universeType=ut, universe_bfs=1, region=UI:GetGameRegion()})
    elseif wnd == UI.ModBtn_StartLeague then
        local ut = _G.MasterServer and _G.MasterServer.UniverseType and _G.MasterServer.UniverseType.UT_ARENA
        return self:StartQueue({universe=true, universeType=ut, universe_arena=1, region=UI:GetGameRegion()})

    -- PvE
    elseif wnd == UI.ModBtn_PvePrev then _G.ModCfg.pveMission = CycleList(self:GetPveMissions(), _G.ModCfg.pveMission, -1)
    elseif wnd == UI.ModBtn_PveNext or wnd == UI.ModBtn_PveVal then _G.ModCfg.pveMission = CycleList(self:GetPveMissions(), _G.ModCfg.pveMission, 1)
    elseif wnd == UI.ModBtn_StartPvE then
        return self:LaunchPveMission(_G.ModCfg.pveMission)
    elseif wnd == UI.ModBtn_BuffAtk then _G.MasterServer_UnlimPveUpgradePlayerLevel(1); self:SetStatus("Sent +1 PvE Attack Buff")
    elseif wnd == UI.ModBtn_BuffDef then _G.MasterServer_UnlimPveUpgradePlayerLevel(2); self:SetStatus("Sent +1 PvE Defense Buff")

    -- Instant / Custom Maps & Modes
    elseif wnd == UI.ModBtn_MapCatalog then
        _G.ModCfg.allMapsMode = not _G.ModCfg.allMapsMode
        _G.ModCfg.mapIdx = 1
        self:SetStatus("Map pool switched")
    elseif wnd == UI.ModBtn_StartInstant then
        local pool = self:GetActiveMapPool()
        local mn = pool[_G.ModCfg.mapIdx] or pool[1]
        local ms = self:GetInstModes(); local md = ms[_G.ModCfg.modeIdx] or ms[1]
        return self:LaunchCustomMap(mn, md.id)
    elseif wnd == UI.ModBtn_InstMapPrev then
        local pool = self:GetActiveMapPool()
        _G.ModCfg.mapIdx = _G.ModCfg.mapIdx - 1; if _G.ModCfg.mapIdx < 1 then _G.ModCfg.mapIdx = #pool end
    elseif wnd == UI.ModBtn_InstMapNext or wnd == UI.ModBtn_InstMapVal then
        local pool = self:GetActiveMapPool()
        _G.ModCfg.mapIdx = (_G.ModCfg.mapIdx % #pool) + 1
    elseif wnd == UI.ModBtn_InstModeVal or wnd == UI.ModBtn_InstModeNext then
        local ms = self:GetInstModes(); _G.ModCfg.modeIdx = (_G.ModCfg.modeIdx % #ms) + 1

    -- Ship / God Mode
    elseif wnd == UI.ModBtn_GodMode then
        local en = not (_G.ModCfg.ship and _G.ModCfg.ship.godMode)
        self:ApplyGodMode(en)
        return true
    elseif wnd == UI.ModBtn_ShipHullVal then
        _G.ModCfg.ship.hullMult = NextStatMult(_G.ModCfg.ship.hullMult); self:ApplyShipStats(); return true
    elseif wnd == UI.ModBtn_ShipShieldVal then
        _G.ModCfg.ship.shieldMult = NextStatMult(_G.ModCfg.ship.shieldMult); self:ApplyShipStats(); return true
    elseif wnd == UI.ModBtn_ShipDmgVal then
        _G.ModCfg.ship.dmgMult = NextStatMult(_G.ModCfg.ship.dmgMult); self:ApplyShipStats(); return true
    elseif wnd == UI.ModBtn_ShipSpeedVal then
        _G.ModCfg.ship.speedMult = NextStatMult(_G.ModCfg.ship.speedMult); self:ApplyShipStats(); return true
    elseif wnd == UI.ModBtn_ShipEnergyVal then
        _G.ModCfg.ship.energyMult = NextStatMult(_G.ModCfg.ship.energyMult); self:ApplyShipStats(); return true
    elseif wnd == UI.ModBtn_ShipPresetGod then
        local s = _G.ModCfg.ship
        s.hullMult = 5.0; s.shieldMult = 5.0; s.dmgMult = 5.0; s.speedMult = 2.0; s.energyMult = 5.0
        self:ApplyGodMode(true)
        return true
    elseif wnd == UI.ModBtn_ShipReset then
        self:ResetShipStats(); return true

    -- Server / OW / Quick Mode Launches
    elseif wnd == UI.ModBtn_ShowSrvInfo then self:Refresh(); self:SetStatus("Refreshed server & mod config"); return true
    elseif wnd == UI.ModBtn_StartOW then
        if not self:CheckCanStartQueue() then return true end
        self:SaveLiveConfig(); self:ClosePanel(); UI.GameplayWnd:PrepareAndStartFreeSpace(1, -1); return true
    elseif wnd == UI.ModBtn_StartPvP then
        if not self:CheckCanStartQueue() then return true end
        self:SetGroup("pvp"); self:SaveLiveConfig(); self:ClosePanel(); UI.GameplayWnd:PrepareAndStartArcade(); return true
    elseif wnd == UI.ModBtn_StartCoop then
        self:SetGroup("coop"); return self:StartQueue({coop_vs_ai=1, region=UI:GetGameRegion()})
    elseif wnd == UI.ModBtn_StartPractice then
        self:SetGroup("practice"); return self:StartQueue({practice=1, region=UI:GetGameRegion()})
    end
    self:Refresh(); return true
end

function UI.ModPanelWnd:F_OnMouseLButtonDown() return true end

-- Hangar / Pause buttons ----------------------------------------------
UI.ModHangarOpenBtn = Btn("ModHangarOpenBtn", 429, 156, 166, 26, UI:ARGB(0xff,0x14,0x30,0x4d), UI:ARGB(0xff,0x22,0x52,0x85), "[F9] GODMODE MOD", 10, 4)
UI.ModHangarOpenBtn._fg = UI:ARGB(0xff,0xff,0xd2,0x4d)
function UI.ModHangarOpenBtn:F_OnMouseLButtonDown()
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end
    if UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end; return true
end

UI.ModBattlePauseBtn = Btn("ModBattlePauseBtn", 412, 18, 200, 30, UI:ARGB(0xff,0x14,0x30,0x4d), UI:ARGB(0xff,0x22,0x52,0x85), "[F9] GODMODE MOD", 18, 6)
UI.ModBattlePauseBtn._fg = UI:ARGB(0xff,0xff,0xd2,0x4d)
local _origBP = UI.ModBattlePauseBtn.F_PostLoad
function UI.ModBattlePauseBtn:F_PostLoad() _origBP(self); self:UnlinkFromParent() end
function UI.ModBattlePauseBtn:F_OnMouseLButtonDown()
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end
    if UI.ModPanelWnd then UI.ModPanelWnd:Toggle(false) end; return true
end
