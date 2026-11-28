-- GODMODE MOD PANEL v5.1
_G.ModCfg = _G.ModCfg or { bots = 7, mapIdx = 1, modeIdx = 1, brawlIdx = 1, iceTierIdx = 3, pveMission = "" }

local function Cut( s, n )
    s = tostring(s or ""); local c, i, l = 0, 1, string.len(s)
    while i <= l do
        local b = string.byte(s, i); local st = 1
        if b >= 240 then st = 4 elseif b >= 224 then st = 3 elseif b >= 192 then st = 2 end
        c = c + 1; if c > n then return string.sub(s, 1, i - 1) .. ".." end; i = i + st
    end; return s
end

local function Btn( name, x, y, w, h, bg, hov, txt, tx, ty )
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

local function Lbl( name, x, y, w, h, col, txt, bg )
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

UI.ModLbl_Title   = Lbl("ModLbl_Title",   24, 13, 700, 24, cG, "GODMODE MOD v5.1   |   [F9] Toggle   |   Instant Bots + MM + Boss 24/7")
UI.ModLbl_InstSec = Lbl("ModLbl_InstSec", 25, 140, 750, 22, cC, "--- INSTANT BATTLE (YOUR SHIP, EXACT BOTS 0..31, NO RESTART) ---")
UI.ModLbl_BossSec = Lbl("ModLbl_BossSec", 25, 250, 750, 22, cC, "--- BOSS BATTLES (24/7 UNLOCKED) & ARENA ---")
UI.ModLbl_PveSec  = Lbl("ModLbl_PveSec",  25, 360, 750, 22, cC, "--- PvE MISSIONS & UNLIMITED BUFFS ---")
UI.ModLbl_SrvInfo = Lbl("ModLbl_SrvInfo", 25, 512, 750, 32, cS, "MM defaults: edit in Nastroyki_Rezhimov_i_Bossov.bat", UI:ARGB(0xff,0x0d,0x1a,0x2b))
UI.ModLbl_Status  = Lbl("ModLbl_Status",  25, 550, 750, 38, cM, "Ready. Set Bots -/+ and click INSTANT START! or MM queues.", UI:ARGB(0xff,0x08,0x10,0x1a))

UI.ModBtn_Close         = Btn("ModBtn_Close",         750, 9,   36,  30, cR, cRH, "X", 13, 6)
UI.ModBtn_StartPvP      = Btn("ModBtn_StartPvP",      25,  56,  240, 34, cGr, cGrH, "PLAY PvP (MM)")
UI.ModBtn_StartCoop     = Btn("ModBtn_StartCoop",     280, 56,  240, 34, cGr, cGrH, "PLAY Coop vs AI (MM)")
UI.ModBtn_StartPractice = Btn("ModBtn_StartPractice", 535, 56,  240, 34, cGr, cGrH, "PLAY Practice (MM)")
UI.ModBtn_BrawlPrev     = Btn("ModBtn_BrawlPrev",     25,  98,  155, 34, cMd, cMdH, "< Prev Brawl")
UI.ModBtn_BrawlVal      = Btn("ModBtn_BrawlVal",      190, 98,  335, 34, cMd, cMdH, "Brawl: GTDM (x3 Dmg)")
UI.ModBtn_BrawlNext     = Btn("ModBtn_BrawlNext",     535, 98,  115, 34, cMd, cMdH, "Next >")
UI.ModBtn_StartBrawl    = Btn("ModBtn_StartBrawl",    660, 98,  115, 34, cBl, cBlH, "START!")
UI.ModBtn_BotsDec       = Btn("ModBtn_BotsDec",       25,  166, 175, 34, cMd, cMdH, "Bots -1")
UI.ModBtn_BotsVal       = Btn("ModBtn_BotsVal",       210, 166, 200, 34, cMd, cMdH, "Bots: 7 (+4)")
UI.ModBtn_BotsInc       = Btn("ModBtn_BotsInc",       420, 166, 175, 34, cMd, cMdH, "Bots +1")
UI.ModBtn_StartInstant  = Btn("ModBtn_StartInstant",  605, 166, 170, 34, cBl, cBlH, "INSTANT START!")
UI.ModBtn_InstMapPrev   = Btn("ModBtn_InstMapPrev",   25,  208, 95,  34, cMd, cMdH, "< Map")
UI.ModBtn_InstMapVal    = Btn("ModBtn_InstMapVal",    128, 208, 262, 34, cMd, cMdH, "Map: ...")
UI.ModBtn_InstModeVal   = Btn("ModBtn_InstModeVal",   400, 208, 285, 34, cMd, cMdH, "Mode: ...")
UI.ModBtn_InstModeNext  = Btn("ModBtn_InstModeNext",  693, 208, 82,  34, cMd, cMdH, "Mode >")
UI.ModBtn_BossDefiler   = Btn("ModBtn_BossDefiler",   25,  274, 240, 34, cPr, cPrH, "BOSS: Defiler (pve_raid)")
UI.ModBtn_BossPlanetoid = Btn("ModBtn_BossPlanetoid", 280, 274, 240, 34, cPr, cPrH, "BOSS: Leviathan (Planetoid)")
UI.ModBtn_BossIce       = Btn("ModBtn_BossIce",       535, 274, 240, 34, cPr, cPrH, "BOSS: Ice Belt (Harvester)")
UI.ModBtn_BossIceTier   = Btn("ModBtn_BossIceTier",   25,  316, 240, 34, cMd, cMdH, "Ice Belt Tier: T5")
UI.ModBtn_StartDread    = Btn("ModBtn_StartDread",    280, 316, 240, 34, cPr, cPrH, "BOSS: Dreadnoughts (BZS)")
UI.ModBtn_StartLeague   = Btn("ModBtn_StartLeague",   535, 316, 240, 34, cBl, cBlH, "ARENA: League")
UI.ModBtn_PvePrev       = Btn("ModBtn_PvePrev",       25,  384, 155, 34, cMd, cMdH, "< Prev PvE")
UI.ModBtn_PveVal        = Btn("ModBtn_PveVal",        190, 384, 460, 34, cMd, cMdH, "PvE: ...")
UI.ModBtn_PveNext       = Btn("ModBtn_PveNext",       660, 384, 115, 34, cMd, cMdH, "Next >")
UI.ModBtn_StartPvE      = Btn("ModBtn_StartPvE",      25,  426, 240, 34, cGr, cGrH, "START Selected PvE")
UI.ModBtn_BuffAtk       = Btn("ModBtn_BuffAtk",       280, 426, 240, 34, cBr, cBrH, "+1 PvE Attack Buff")
UI.ModBtn_BuffDef       = Btn("ModBtn_BuffDef",       535, 426, 240, 34, cBr, cBrH, "+1 PvE Defense Buff")
UI.ModBtn_StartOW       = Btn("ModBtn_StartOW",       25,  470, 240, 34, cGr, cGrH, "OPEN SPACE")
UI.ModBtn_ShowSrvInfo   = Btn("ModBtn_ShowSrvInfo",   280, 470, 240, 34, cMd, cMdH, "Refresh Server Info")
UI.ModBtn_ExitBattle    = Btn("ModBtn_ExitBattle",    535, 470, 240, 34, cR,  cRH,  "EXIT BATTLE -> Hangar")

UI.ModPanelWnd = { _allowShow = false }
UI.ModPanelWnd.def = {
    className="Wnd", props={name="ModPanelWnd", style=UI.WS_UPDATE_IF_VISIBLE+UI.WS_REDIRECT_ACTIVATION_TO_CHILDREN, rectAbs=Quat(112,74,800,600), activationOrder=100},
    layers={numLayers=1,{layerType=UI.LAYER_TEXTURE, layerStyle=UI.WLS_RESIZABLE, texture="white", color=UI:ARGB(0xeb,0x0b,0x14,0x20)}},
    children={
        "UI.ModHeaderBg","UI.ModLbl_Title","UI.ModLbl_InstSec","UI.ModLbl_BossSec","UI.ModLbl_PveSec","UI.ModLbl_SrvInfo","UI.ModLbl_Status","UI.ModBtn_Close",
        "UI.ModBtn_StartPvP","UI.ModBtn_StartCoop","UI.ModBtn_StartPractice",
        "UI.ModBtn_BrawlPrev","UI.ModBtn_BrawlVal","UI.ModBtn_BrawlNext","UI.ModBtn_StartBrawl",
        "UI.ModBtn_BotsDec","UI.ModBtn_BotsVal","UI.ModBtn_BotsInc","UI.ModBtn_StartInstant",
        "UI.ModBtn_InstMapPrev","UI.ModBtn_InstMapVal","UI.ModBtn_InstModeVal","UI.ModBtn_InstModeNext",
        "UI.ModBtn_BossDefiler","UI.ModBtn_BossPlanetoid","UI.ModBtn_BossIce",
        "UI.ModBtn_BossIceTier","UI.ModBtn_StartDread","UI.ModBtn_StartLeague",
        "UI.ModBtn_PvePrev","UI.ModBtn_PveVal","UI.ModBtn_PveNext",
        "UI.ModBtn_StartPvE","UI.ModBtn_BuffAtk","UI.ModBtn_BuffDef",
        "UI.ModBtn_StartOW","UI.ModBtn_ShowSrvInfo","UI.ModBtn_ExitBattle"
    }
}
UI.ModPanelWnd.instMaps = {"s1338_devilsjaw","s1420_ceres3_northmsite","s1420_ceres3_asteroidcity","s8256_thar_barrierdebris","s1338_pandora_dreadnwreck","s1338_pandora_anomaly","s1347_smallstation","pvp_fed_test_map","s1340_thar_alienruins","s8256_thar_lavastone"}
UI.ModPanelWnd.brawls = {{key="gtdm",label="GTDM (x3 Damage)"},{key="one_against_all",label="One Against All (FFA)"},{key="hunger_games",label="Hunger Games (BR)"},{key="zombie",label="Zombie / Infection"},{key="three_teams_dm",label="Three Teams DM"},{key="capture_the_base",label="Capture the Base"},{key="sentinel",label="Sentinel (Beacon Hunt)"},{key="close_distance",label="Close Distance"},{key="autogen_dm",label="Autogen DM"},{key="football",label="Space Football"},{key="atdm",label="Paper Airplanes TDM"},{key="april_control",label="Paper Airplanes Control"}}
UI.ModPanelWnd.iceTiers = {{mission="pve_raid_waterharvest_t3",label="Ice Belt Tier: T3 (Rank 7-9)"},{mission="pve_raid_waterharvest_t4",label="Ice Belt Tier: T4 (Rank 10-12)"},{mission="pve_raid_waterharvest_t5",label="Ice Belt Tier: T5 (Rank 13-17)"}}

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
function UI.ModPanelWnd:GetPveMissions()
    local r, s = {}, {}
    if type(_G.PvE_Missions)=="table" then for k,_ in pairs(_G.PvE_Missions) do if type(k)=="string" and not s[k] then s[k]=true; table.insert(r,k) end end end
    if type(_G.AvailableLobbySettings)=="table" then for _,e in ipairs(_G.AvailableLobbySettings) do if type(e.levelName)=="string" and string.sub(e.levelName,1,4)=="pve." then local m=string.sub(e.levelName,5); if not s[m] then s[m]=true; table.insert(r,m) end end end end
    if #r==0 then table.insert(r,"bigship_building_2_easy") end; table.sort(r); return r
end
function UI.ModPanelWnd:SaveLiveBots()
    if io and io.open then
        local app = (os and os.getenv and os.getenv("LOCALAPPDATA")) or ""
        local ps = {"data/gamedata/mod_live_bots.lua"}
        if app ~= "" then table.insert(ps, 1, app .. "\\Targem\\StarConflict\\mod_live_bots.lua") end
        for _, p in ipairs(ps) do
            local ok, f = pcall(io.open, p, "w")
            if ok and f then f:write("_G.MOD_LIVE_BOTS = " .. tostring(_G.ModCfg.bots) .. "\n"); f:close(); return true end
        end
    end
    return false
end
function UI.ModPanelWnd:SetStatus(m) if UI.ModLbl_Status then UI.ModLbl_Status:SetText(Cut(tostring(m),78),1) end end
function UI.ModPanelWnd:Refresh()
    local pves = self:GetPveMissions()
    if not _G.ModCfg.pveMission or _G.ModCfg.pveMission=="" then _G.ModCfg.pveMission = pves[1] end
    local br = self.brawls[_G.ModCfg.brawlIdx] or self.brawls[1]
    local ice = self.iceTiers[_G.ModCfg.iceTierIdx] or self.iceTiers[3]
    local mn = self.instMaps[_G.ModCfg.mapIdx] or self.instMaps[1]
    local ms = self:GetInstModes(); if _G.ModCfg.modeIdx>#ms then _G.ModCfg.modeIdx=1 end; local md = ms[_G.ModCfg.modeIdx] or ms[1]
    UI.ModBtn_BotsVal:SetLabel("Bots: " .. tostring(_G.ModCfg.bots) .. "  (+4)")
    UI.ModBtn_InstMapVal:SetLabel("Map: " .. Cut(mn, 20)); UI.ModBtn_InstModeVal:SetLabel("Mode: " .. Cut(md.label, 20))
    UI.ModBtn_BrawlVal:SetLabel("Brawl: " .. br.label); UI.ModBtn_BossIceTier:SetLabel(ice.label); UI.ModBtn_PveVal:SetLabel("PvE: " .. Cut(_G.ModCfg.pveMission, 34))
    local sc = _G.MOD_CFG
    if type(sc)=="table" and UI.ModLbl_SrvInfo then
        UI.ModLbl_SrvInfo:SetText(Cut(string.format("MM -> PvP:%d (%s, x%.1f) | Coop:%d | Pract:%d | PvE:%d (x%.1f) | Boss HPx%.1f", sc.pvpBots or 11, tostring(sc.pvpModePreset or "ALL"), sc.pvpDamageCoef or 1, sc.coopBots or 7, sc.practiceBots or 7, sc.pveBots or 3, sc.pveWaveScale or 1, sc.bossHpCoef or 1), 80), 1)
    end
end
function UI.ModPanelWnd:OpenPanel()
    self._allowShow=true; if self:IsOnScreen() then self:UnlinkFromParent() end
    if UI.Root then UI.Root:AddChild(self) elseif UI.HangarWnd then UI.HangarWnd:AddChild(self) end
    self:SetPos(112,74); self:SetWidth(800); self:SetHeight(600); self:SetColor(UI:ARGB(0xeb,0x0b,0x14,0x20),0); self:Refresh()
end
function UI.ModPanelWnd:ClosePanel() self._allowShow=false; if self:IsOnScreen() then self:UnlinkFromParent() end end
function UI.ModPanelWnd:Toggle(k)
    if self:IsOnScreen() then self:ClosePanel(); if k and self:IsInBattle() and UI.MenuWnd and UI.MenuWnd:IsOnScreen() and UI.MenuWnd.level=="Pause" then UI.MenuWnd:HandleCommand("Continue") end
    else if self:IsInBattle() and UI.MenuWnd and not UI.MenuWnd:IsOnScreen() and UI.ShowMenuInternal then UI:ShowMenuInternal("Pause",{},nil,true) end; self:OpenPanel() end
end
local _bF9 = false
function UI.ModPanelWnd:CheckBattleHotkeys()
    if UI.Keys and UI.Keys.KEY_F9 and _G.Input_IsKeyPressed then local d=_G.Input_IsKeyPressed(UI.Keys.KEY_F9); if d and not _bF9 then self:Toggle(true) end; _bF9=d end
end
function UI.ModPanelWnd:InstallHooks()
    if UI._modHooksV51 then return end; UI._modHooksV51 = true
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
function UI.ModPanelWnd:StartQueue(mm) if self:IsInBattle() then self:SetStatus("Exit battle first!"); return end; self:ClosePanel(); UI.GameplayWnd:SetGameplay({mmParams=mm}); UI.GameplayWnd:StartMatchMaking() end
local function Cyc(l, cur, d) local i=1; for k,v in ipairs(l) do if v==cur then i=k; break end end; i=i+d; if i<1 then i=#l elseif i>#l then i=1 end; return l[i] end

function UI.ModPanelWnd:OnBtnClick( wnd )
    if not wnd then return true end
    if UI.sounds and UI.sounds.btnClick then UI:PlayGlobalSound(UI.sounds.btnClick) end
    if wnd==UI.ModBtn_Close then self:ClosePanel(); return true
    elseif wnd==UI.ModBtn_ExitBattle then if self:IsInBattle() and UI.MenuWnd and UI.MenuWnd.DoExitFight then self:ClosePanel(); UI.MenuWnd:DoExitFight() else self:SetStatus("Not in battle.") end; return true
    elseif wnd==UI.ModBtn_BotsDec then _G.ModCfg.bots=math.max(0,_G.ModCfg.bots-1); self:SetStatus("Bots = "..tostring(_G.ModCfg.bots)..(self:SaveLiveBots() and " (Instant + Server!)" or " (Ready for INSTANT START!)"))
    elseif wnd==UI.ModBtn_BotsInc then _G.ModCfg.bots=math.min(31,_G.ModCfg.bots+1); self:SetStatus("Bots = "..tostring(_G.ModCfg.bots)..(self:SaveLiveBots() and " (Instant + Server!)" or " (Ready for INSTANT START!)"))
    elseif wnd==UI.ModBtn_BotsVal then local b=_G.ModCfg.bots+4; if b>31 and _G.ModCfg.bots<31 then b=31 elseif b>31 then b=0 end; _G.ModCfg.bots=b; self:SetStatus("Bots = "..tostring(_G.ModCfg.bots)..(self:SaveLiveBots() and " (Instant + Server!)" or " (Ready for INSTANT START!)"))
    elseif wnd==UI.ModBtn_InstMapPrev then _G.ModCfg.mapIdx=_G.ModCfg.mapIdx-1; if _G.ModCfg.mapIdx<1 then _G.ModCfg.mapIdx=#self.instMaps end
    elseif wnd==UI.ModBtn_InstMapVal then _G.ModCfg.mapIdx=(_G.ModCfg.mapIdx % #self.instMaps)+1
    elseif wnd==UI.ModBtn_InstModeVal or wnd==UI.ModBtn_InstModeNext then local ms=self:GetInstModes(); _G.ModCfg.modeIdx=(_G.ModCfg.modeIdx % #ms)+1
    elseif wnd==UI.ModBtn_StartInstant then if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end; local mn=self.instMaps[_G.ModCfg.mapIdx] or self.instMaps[1]; local ms=self:GetInstModes(); local md=ms[_G.ModCfg.modeIdx] or ms[1]; self:ClosePanel(); UI:LaunchSinglePractice(true,mn,md.id,_G.ModCfg.bots,nil); return true
    elseif wnd==UI.ModBtn_ShowSrvInfo then self:Refresh(); self:SetStatus("Refreshed! MM defaults in Nastroyki_Rezhimov_i_Bossov.bat"); return true
    elseif wnd==UI.ModBtn_StartPvP then if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end; self:ClosePanel(); UI.GameplayWnd:PrepareAndStartArcade(); return true
    elseif wnd==UI.ModBtn_StartCoop then self:StartQueue({coop_vs_ai=1, region=UI:GetGameRegion()}); return true
    elseif wnd==UI.ModBtn_StartPractice then self:StartQueue({practice=1, region=UI:GetGameRegion()}); return true
    elseif wnd==UI.ModBtn_BrawlPrev then _G.ModCfg.brawlIdx=_G.ModCfg.brawlIdx-1; if _G.ModCfg.brawlIdx<1 then _G.ModCfg.brawlIdx=#self.brawls end
    elseif wnd==UI.ModBtn_BrawlNext or wnd==UI.ModBtn_BrawlVal then _G.ModCfg.brawlIdx=(_G.ModCfg.brawlIdx % #self.brawls)+1
    elseif wnd==UI.ModBtn_StartBrawl then local br=self.brawls[_G.ModCfg.brawlIdx] or self.brawls[1]; local p={region=UI:GetGameRegion()}; p[br.key]=1; self:StartQueue(p); return true
    elseif wnd==UI.ModBtn_BossDefiler then self:StartQueue({pve=1, pve_mission="pve_raid", region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd==UI.ModBtn_BossPlanetoid then self:StartQueue({pve=1, pve_mission="pve_planetoidraid", region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd==UI.ModBtn_BossIceTier then _G.ModCfg.iceTierIdx=(_G.ModCfg.iceTierIdx % #self.iceTiers)+1
    elseif wnd==UI.ModBtn_BossIce then local ice=self.iceTiers[_G.ModCfg.iceTierIdx] or self.iceTiers[3]; self:StartQueue({pve=1, pve_mission=ice.mission, region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd==UI.ModBtn_StartDread then self:StartQueue({universe=1, universe_bfs=1, region=UI:GetGameRegion()}); return true
    elseif wnd==UI.ModBtn_StartLeague then self:StartQueue({universe=1, universe_arena=1, region=UI:GetGameRegion()}); return true
    elseif wnd==UI.ModBtn_PvePrev then _G.ModCfg.pveMission=Cyc(self:GetPveMissions(),_G.ModCfg.pveMission,-1)
    elseif wnd==UI.ModBtn_PveNext or wnd==UI.ModBtn_PveVal then _G.ModCfg.pveMission=Cyc(self:GetPveMissions(),_G.ModCfg.pveMission,1)
    elseif wnd==UI.ModBtn_StartPvE then self:StartQueue({pve=1, pve_mission=_G.ModCfg.pveMission, region=UI:GetGameRegion(), scheduled=false}); return true
    elseif wnd==UI.ModBtn_BuffAtk then _G.MasterServer_UnlimPveUpgradePlayerLevel(1); self:SetStatus("Sent +1 PvE Attack Buff")
    elseif wnd==UI.ModBtn_BuffDef then _G.MasterServer_UnlimPveUpgradePlayerLevel(2); self:SetStatus("Sent +1 PvE Defense Buff")
    elseif wnd==UI.ModBtn_StartOW then if self:IsInBattle() then self:SetStatus("Exit battle first!"); return true end; self:ClosePanel(); UI.GameplayWnd:PrepareAndStartFreeSpace(1,-1); return true
    end
    self:Refresh(); return true
end
function UI.ModPanelWnd:F_OnMouseLButtonDown() return true end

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