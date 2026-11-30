$scRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$gdDir  = Join-Path $scRoot "data\gamedata"
$cfgLua = Join-Path $gdDir "mod_server_cfg.lua"
$dpcFile = Join-Path $scRoot "cloud\data\default_platform_config.lua"
$dpcBak  = "$dpcFile.bak"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Read-Cfg {
    $txt = Get-Content $cfgLua -Raw -Encoding UTF8
    $h = [ordered]@{
        pvpBots=11; coopBots=7; practiceBots=7; pveBots=3; brawlBots=7;
        pvpAllyBots=5; pvpEnemyBots=6; pvpAllyAi="Mod_Smart_T3"; pvpEnemyAi="Mod_Smart_T5";
        coopAllyBots=0; coopEnemyBots=7; coopAllyAi="Mod_Smart_T3"; coopEnemyAi="Mod_Smart_T5";
        practiceAllyBots=0; practiceEnemyBots=7; practiceAllyAi="Mod_Smart_T3"; practiceEnemyAi="Mod_Smart_T5";
        brawlAllyBots=5; brawlEnemyBots=6; brawlAllyAi="Mod_Smart_T3"; brawlEnemyAi="Mod_Smart_T5";
        pveTeamBots=3; pveTeamAi="Mod_Smart_T5"; pveEnemyAi="Mod_Nightmare_TX";
        bossTeamBots=7; bossTeamAi="Mod_Smart_T5"; bossEnemyAi="Mod_Nightmare_TX";
        pvpModePreset="ALL"; pvpDuration=720; pvpDamageCoef=1.0; pvpRespawnSec=3; botAiRankOffs=0;
        pveWaveScale=1.0; pveLives=3; pveDifficulty=1; pveRandomBoss=$false;
        bossUnlock247=$true; bossHpCoef=1.0; bossDmgCoef=1.0; bossWaveScale=1.0; bossLives=5; bossDiff=2
    }
    foreach ($k in @($h.Keys)) {
        if ($txt -match "(?m)(?:^|,)\s*$k\s*=\s*([^,\r\n}]+)") {
            $v = ($matches[1] -replace '--.*$','').Trim()
            if ($v -eq "true") { $h[$k] = $true } elseif ($v -eq "false") { $h[$k] = $false }
            elseif ($v -match '^"([^"]+)"$') { $h[$k] = $matches[1] } elseif ($v -match '^-?\d+$') { $h[$k] = [int]$v } elseif ($v -match '^-?\d+(\.\d+)?$') { $h[$k] = [double]$v }
        }
    }
    $h.pvpBots = $h.pvpAllyBots + $h.pvpEnemyBots
    $h.coopBots = $h.coopAllyBots + $h.coopEnemyBots
    $h.practiceBots = $h.practiceAllyBots + $h.practiceEnemyBots
    $h.brawlBots = $h.brawlAllyBots + $h.brawlEnemyBots
    $h.pveBots = $h.pveTeamBots
    return $h
}

function Save-All($c) {
    $inv = [System.Globalization.CultureInfo]::InvariantCulture
    $c.pvpBots = [int]$c.pvpAllyBots + [int]$c.pvpEnemyBots
    $c.coopBots = [int]$c.coopAllyBots + [int]$c.coopEnemyBots
    $c.practiceBots = [int]$c.practiceAllyBots + [int]$c.practiceEnemyBots
    $c.brawlBots = [int]$c.brawlAllyBots + [int]$c.brawlEnemyBots
    $c.pveBots = [int]$c.pveTeamBots
    $raw = Get-Content $cfgLua -Raw -Encoding UTF8
    $lines = @(
        "_G.MOD_CFG = _G.MOD_CFG or {"
        "    pvpBots       = $($c.pvpBots),"
        "    coopBots      = $($c.coopBots),"
        "    practiceBots  = $($c.practiceBots),"
        "    pveBots       = $($c.pveBots),"
        "    brawlBots     = $($c.brawlBots),"
        "    pvpAllyBots      = $($c.pvpAllyBots),  pvpEnemyBots      = $($c.pvpEnemyBots),  pvpAllyAi      = ""$($c.pvpAllyAi)"", pvpEnemyAi      = ""$($c.pvpEnemyAi)"","
        "    coopAllyBots     = $($c.coopAllyBots),  coopEnemyBots     = $($c.coopEnemyBots),  coopAllyAi     = ""$($c.coopAllyAi)"", coopEnemyAi     = ""$($c.coopEnemyAi)"","
        "    practiceAllyBots = $($c.practiceAllyBots),  practiceEnemyBots = $($c.practiceEnemyBots),  practiceAllyAi = ""$($c.practiceAllyAi)"", practiceEnemyAi = ""$($c.practiceEnemyAi)"","
        "    brawlAllyBots    = $($c.brawlAllyBots),  brawlEnemyBots    = $($c.brawlEnemyBots),  brawlAllyAi    = ""$($c.brawlAllyAi)"", brawlEnemyAi    = ""$($c.brawlEnemyAi)"","
        "    pveTeamBots      = $($c.pveTeamBots),  pveTeamAi         = ""$($c.pveTeamAi)"", pveEnemyAi      = ""$($c.pveEnemyAi)"","
        "    bossTeamBots     = $($c.bossTeamBots),  bossTeamAi        = ""$($c.bossTeamAi)"", bossEnemyAi     = ""$($c.bossEnemyAi)"","
        "    pvpModePreset = ""$($c.pvpModePreset)"","
        "    pvpDuration   = $($c.pvpDuration),"
        "    pvpDamageCoef = $([string]::Format($inv, '{0:0.##}', $c.pvpDamageCoef)),"
        "    pvpRespawnSec = $($c.pvpRespawnSec),"
        "    botAiRankOffs = $($c.botAiRankOffs),"
        "    pveWaveScale  = $([string]::Format($inv, '{0:0.##}', $c.pveWaveScale)),"
        "    pveLives      = $($c.pveLives),"
        "    pveDifficulty = $($c.pveDifficulty),"
        "    pveRandomBoss = $($c.pveRandomBoss.ToString().ToLower()),"
        "    bossUnlock247 = $($c.bossUnlock247.ToString().ToLower()),"
        "    bossHpCoef    = $([string]::Format($inv, '{0:0.##}', $c.bossHpCoef)),"
        "    bossDmgCoef   = $([string]::Format($inv, '{0:0.##}', $c.bossDmgCoef)),"
        "    bossWaveScale = $([string]::Format($inv, '{0:0.##}', $c.bossWaveScale)),"
        "    bossLives     = $($c.bossLives),"
        "    bossDiff      = $($c.bossDiff),"
        "}"
    ) -join "`r`n"
    $raw = [regex]::Replace($raw, '(?s)_G\.MOD_CFG\s*=\s*_G\.MOD_CFG\s*or\s*\{.*?\r?\n\}', $lines)
    [System.IO.File]::WriteAllText($cfgLua, $raw, $utf8NoBom)

    if (Test-Path $dpcFile) {
        $dpc = [System.IO.File]::ReadAllText($dpcFile, $utf8NoBom)
        $dpc = [regex]::Replace($dpc, 'cvars\.mm_botsCount\s*=\s*\d+', "cvars.mm_botsCount = $($c.pvpBots)")
        $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*gameMode\s*=\s*5\s*,\s*botsCount\s*=\s*\d+\s*\}', "special = { gameMode = 5, botsCount = $($c.practiceBots) }")
        $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*pve\s*=\s*1\s*,\s*gameMode\s*=\s*7\s*\}', "special = { botsCount = $($c.pveBots), pve = 1, gameMode = 7 }")
        $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*pve_raid\s*=\s*1\s*,\s*gameMode\s*=\s*7\s*\}', "special = { botsCount = $($c.bossTeamBots), pve_raid = 1, gameMode = 7 }")
        $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*arcade\s*=\s*1\s*\}', "special = { botsCount = $($c.pvpBots), arcade = 1 }")
        $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*coop_vs_ai\s*=\s*1\s*\}', "special = { botsCount = $($c.coopBots), coop_vs_ai = 1 }")
        $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*(brawl|hunger_games|zombie|close_distance|three_teams_dm)\s*=\s*1\s*\}', "special = { botsCount = $($c.brawlBots), `$1 = 1 }")
        $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*one_against_all\s*=\s*1\s*,\s*botsCount\s*=\s*\d+\s*\}', "special = { one_against_all = 1, botsCount = $($c.brawlBots) }")
        [System.IO.File]::WriteAllText($dpcFile, $dpc, $utf8NoBom)
    }
}

$cfg = Read-Cfg
if ($args -contains "-ApplyOnly") { Save-All $cfg; exit 0 }

while ($true) {
    Clear-Host
    Write-Host "=== STAR CONFLICT GODMODE v7.0 - НАСТРОЙКИ РЕЖИМОВ, БОТОВ И БОССОВ ===" -ForegroundColor Yellow
    Write-Host ("1. PvP Боты (Союз/Враг): {0}/{1} ({2}/{3}) | 2. Режим PvP: {4}" -f $cfg.pvpAllyBots,$cfg.pvpEnemyBots,$cfg.pvpAllyAi,$cfg.pvpEnemyAi,$cfg.pvpModePreset)
    Write-Host ("3. Coop Боты (Союз/Враг): {0}/{1} | 4. Тренировка (Союз/Враг): {2}/{3} | 5. Потасовки (Союз/Враг): {4}/{5}" -f $cfg.coopAllyBots,$cfg.coopEnemyBots,$cfg.practiceAllyBots,$cfg.practiceEnemyBots,$cfg.brawlAllyBots,$cfg.brawlEnemyBots)
    Write-Host ("6. Команда PvE: {0} ({1}, Враги: {2}) | 7. Команда Боссы: {3} ({4}, Враги: {5})" -f $cfg.pveTeamBots,$cfg.pveTeamAi,$cfg.pveEnemyAi,$cfg.bossTeamBots,$cfg.bossTeamAi,$cfg.bossEnemyAi)
    Write-Host ("8. Урон PvP: x{0} | 9. Волны PvE: x{1} | 10. Случ. Босс: {2}" -f $cfg.pvpDamageCoef,$cfg.pveWaveScale,$(if($cfg.pveRandomBoss){"ВКЛ"}else{"ВЫКЛ"}))
    Write-Host ("11. Босс HP: x{0} | 12. Босс Урон: x{1} | 13. Охрана Босса: x{2} | 14. Жизней: {3}" -f $cfg.bossHpCoef,$cfg.bossDmgCoef,$cfg.bossWaveScale,$cfg.bossLives)
    Write-Host "P1. Дуэль (1/1) | P2. Малый бой (3/4) | P3. Соло-Босс | P4. Стандарт" -ForegroundColor Cyan
    Write-Host "S. Сохранить | Q. Выход" -ForegroundColor Green
    $ch = (Read-Host "Пункт").Trim().ToUpper()
    switch ($ch) {
        "1"  { $cfg.pvpAllyBots=[Math]::Max(0,[Math]::Min(15,[int](Read-Host "PvP союзн. боты (0..15)"))); $cfg.pvpEnemyBots=[Math]::Max(0,[Math]::Min(16,[int](Read-Host "PvP враж. боты (0..16)"))) }
        "2"  { $m=(Read-Host "ALL/TDM/CONTROL/BEACONS").Trim().ToUpper(); if($m -in @("ALL","TDM","CONTROL","BEACONS")){$cfg.pvpModePreset=$m} }
        "3"  { $cfg.coopAllyBots=[Math]::Max(0,[Math]::Min(15,[int](Read-Host "Coop союзн. (0..15)"))); $cfg.coopEnemyBots=[Math]::Max(0,[Math]::Min(16,[int](Read-Host "Coop враги (0..16)"))) }
        "4"  { $cfg.practiceAllyBots=[Math]::Max(0,[Math]::Min(15,[int](Read-Host "Practice союзн. (0..15)"))); $cfg.practiceEnemyBots=[Math]::Max(0,[Math]::Min(16,[int](Read-Host "Practice враги (0..16)"))) }
        "5"  { $cfg.brawlAllyBots=[Math]::Max(0,[Math]::Min(15,[int](Read-Host "Brawl союзн. (0..15)"))); $cfg.brawlEnemyBots=[Math]::Max(0,[Math]::Min(16,[int](Read-Host "Brawl враги (0..16)"))) }
        "6"  { $cfg.pveTeamBots=[Math]::Max(0,[Math]::Min(11,[int](Read-Host "PvE команда (0..11)"))) }
        "7"  { $cfg.bossTeamBots=[Math]::Max(0,[Math]::Min(11,[int](Read-Host "Боссы команда (0..11)"))) }
        "8"  { $cfg.pvpDamageCoef=[double]((Read-Host "Множ. урона PvP") -replace ',','.') }
        "9"  { $cfg.pveWaveScale=[double]((Read-Host "Множ. волн PvE") -replace ',','.') }
        "10" { $cfg.pveRandomBoss = -not $cfg.pveRandomBoss }
        "11" { $cfg.bossHpCoef=[double]((Read-Host "Босс HP") -replace ',','.') }
        "12" { $cfg.bossDmgCoef=[double]((Read-Host "Босс Урон") -replace ',','.') }
        "13" { $cfg.bossWaveScale=[double]((Read-Host "Охрана Босса") -replace ',','.') }
        "14" { $cfg.bossLives=[Math]::Max(1,[int](Read-Host "Жизней на Боссе")) }
        "P1" { $cfg.pvpAllyBots=1;$cfg.pvpEnemyBots=1;$cfg.coopAllyBots=0;$cfg.coopEnemyBots=1;$cfg.practiceAllyBots=1;$cfg.practiceEnemyBots=1;$cfg.brawlAllyBots=1;$cfg.brawlEnemyBots=2;$cfg.pveTeamBots=1;$cfg.bossTeamBots=1 }
        "P2" { $cfg.pvpAllyBots=3;$cfg.pvpEnemyBots=4;$cfg.coopAllyBots=2;$cfg.coopEnemyBots=5;$cfg.practiceAllyBots=3;$cfg.practiceEnemyBots=4;$cfg.brawlAllyBots=3;$cfg.brawlEnemyBots=4;$cfg.pveTeamBots=3;$cfg.bossTeamBots=3 }
        "P3" { $cfg.pveTeamBots=0;$cfg.bossTeamBots=0;$cfg.bossHpCoef=0.7;$cfg.bossDmgCoef=0.8;$cfg.bossWaveScale=0.5;$cfg.bossLives=15;$cfg.pveRandomBoss=$true }
        "P4" { $cfg.pvpAllyBots=5;$cfg.pvpEnemyBots=6;$cfg.coopAllyBots=0;$cfg.coopEnemyBots=7;$cfg.practiceAllyBots=0;$cfg.practiceEnemyBots=7;$cfg.brawlAllyBots=5;$cfg.brawlEnemyBots=6;$cfg.pveTeamBots=3;$cfg.bossTeamBots=7;$cfg.pvpModePreset="ALL";$cfg.pvpDamageCoef=1.0;$cfg.pvpDuration=720;$cfg.botAiRankOffs=0;$cfg.pveWaveScale=1.0;$cfg.pveRandomBoss=$false;$cfg.bossHpCoef=1.0;$cfg.bossDmgCoef=1.0;$cfg.bossWaveScale=1.0;$cfg.bossLives=5 }
        "S"  { Save-All $cfg; Write-Host "Сохранено!" -ForegroundColor Green; Start-Sleep -Milliseconds 600 }
        "Q"  { Save-All $cfg; break }
    }
}