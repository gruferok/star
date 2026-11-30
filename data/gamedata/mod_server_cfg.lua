-- GODMODE MOD SERVER & BOSS CONFIG
_G.MOD_CFG = _G.MOD_CFG or {
    pvpBots       = 11,
    coopBots      = 7,
    practiceBots  = 7,
    pveBots       = 3,
    brawlBots     = 7,
    pvpAllyBots      = 5,  pvpEnemyBots      = 6,  pvpAllyAi      = "Mod_Smart_T3", pvpEnemyAi      = "Mod_Smart_T5",
    coopAllyBots     = 0,  coopEnemyBots     = 7,  coopAllyAi     = "Mod_Smart_T3", coopEnemyAi     = "Mod_Smart_T5",
    practiceAllyBots = 0,  practiceEnemyBots = 7,  practiceAllyAi = "Mod_Smart_T3", practiceEnemyAi = "Mod_Smart_T5",
    brawlAllyBots    = 5,  brawlEnemyBots    = 6,  brawlAllyAi    = "Mod_Smart_T3", brawlEnemyAi    = "Mod_Smart_T5",
    pveTeamBots      = 3,  pveTeamAi         = "Mod_Smart_T5", pveEnemyAi      = "Mod_Nightmare_TX",
    bossTeamBots     = 7,  bossTeamAi        = "Mod_Smart_T5", bossEnemyAi     = "Mod_Nightmare_TX",
    pvpModePreset = "ALL",
    pvpDuration   = 720,
    pvpDamageCoef = 1,
    pvpRespawnSec = 3,
    botAiRankOffs = 0,
    pveWaveScale  = 1,
    pveLives      = 3,
    pveDifficulty = 1,
    pveRandomBoss = false,
    bossUnlock247 = true,
    bossHpCoef    = 1,
    bossDmgCoef   = 1,
    bossWaveScale = 1,
    bossLives     = 5,
    bossDiff      = 2,
}

if type(GameplayDef) == "table" and ai and ai.Gameplay and not _G._modCfgAppliedGameplay then
    _G._modCfgAppliedGameplay = true
    local cfg = _G.MOD_CFG
    local pvpModes = {
        ai.Gameplay.SPACE_BATTLE, ai.Gameplay.CAPTURE_THE_BASE, ai.Gameplay.CAPTURE_THE_BASE_2,
        ai.Gameplay.CONTROL, ai.Gameplay.KING_OF_THE_HILL, ai.Gameplay.SENTINEL,
        ai.Gameplay.BOMB_THE_BASE, ai.Gameplay.TDM, ai.Gameplay.CAPTURE_THE_FRAG
    }
    for _, gm in ipairs(pvpModes) do
        local g = gm and GameplayDef[gm]
        if type(g) == "table" then
            g.game_duration = cfg.pvpDuration
            g.spawn_time_penalty_per_death = cfg.pvpRespawnSec
            g.add_bots_delay_arcade = 1
            if cfg.pvpDamageCoef ~= 1.0 then
                g.global_damage_coef = cfg.pvpDamageCoef
            end
            if cfg.botAiRankOffs ~= 0 then
                g.ai_difficulty_medium_item_lvl = math.max(1, (g.ai_difficulty_medium_item_lvl or 18) + cfg.botAiRankOffs)
                g.ai_difficulty_hard_item_lvl   = math.max(1, (g.ai_difficulty_hard_item_lvl or 22) + cfg.botAiRankOffs)
            end
        end
    end
end

if type(PvE_Missions) == "table" and not _G._modCfgAppliedPve then
    _G._modCfgAppliedPve = true
    local cfg = _G.MOD_CFG
    if cfg.bossUnlock247 then
        local sched = {}
        local lvls = { "s8256_pve_raid_planetoid", "pve_raid_waterharvest", "pve_raid" }
        for d = 0, 6 do
            for h = 0, 23 do
                local idx = ((d * 24 + h) % 3) + 1
                table.insert(sched, { time = d .. "." .. h .. "-" .. d .. "." .. h, level = lvls[idx] })
            end
        end
        _G.RaidSchedule = sched
    end
    for mName, m in pairs(PvE_Missions) do
        if type(m) == "table" then
            m.disabled = false
            m.min_players = 1
            m.allowed_ranks = { 1, 17 }
            if cfg.bossUnlock247 then
                if m.is_raid or m.is_boss or string.find(mName, "raid") then
                    m.rank = 1
                    m.rank_max = 17
                end
            end
            local isBoss = (m.is_boss == true) or (m.is_raid == true) or (string.find(mName, "raid") ~= nil)
            local wScale = isBoss and cfg.bossWaveScale or cfg.pveWaveScale
            if isBoss then
                m.turret_health_coef = (m.turret_health_coef or 1.0) * cfg.bossHpCoef
                m.turret_damage_coef = (m.turret_damage_coef or 1.0) * cfg.bossDmgCoef
                m.resurrection_attempts = cfg.bossLives
                m.bot_difficulty = cfg.bossDiff
            else
                m.resurrection_attempts = cfg.pveLives
                m.bot_difficulty = cfg.pveDifficulty
            end
            if type(m.rounds) == "table" then
                for _, r in pairs(m.rounds) do
                    if type(r) == "table" then
                        if wScale ~= 1.0 and type(r.waves) == "table" then
                            for _, wv in pairs(r.waves) do
                                if type(wv) == "table" then
                                    if type(wv.max_agents_at_same_time) == "number" then
                                        wv.max_agents_at_same_time = math.max(1, math.floor(wv.max_agents_at_same_time * wScale + 0.5))
                                    end
                                    for _, sp in ipairs(wv) do
                                        if type(sp) == "table" and type(sp.count) == "number" then
                                            sp.count = math.max(1, math.floor(sp.count * wScale + 0.5))
                                        end
                                    end
                                end
                            end
                        end
                        if not isBoss and cfg.pveRandomBoss and type(r.phases) == "table" then
                            for _, ph in pairs(r.phases) do
                                if type(ph) == "table" then ph.bRandomBoss = true end
                            end
                        end
                    end
                end
            end
        end
    end
end