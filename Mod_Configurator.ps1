$scRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$gdDir  = Join-Path $scRoot "data\gamedata"
$cfgLua = Join-Path $gdDir "mod_server_cfg.lua"
$dpcFile = Join-Path $scRoot "cloud\data\default_platform_config.lua"
$dpcBak  = "$dpcFile.bak"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Read-Cfg {
    $txt = Get-Content $cfgLua -Raw -Encoding UTF8
    $h = [ordered]@{ pvpBots=11; coopBots=7; practiceBots=7; pveBots=3; brawlBots=7; pvpModePreset="ALL"; pvpDuration=720; pvpDamageCoef=1.0; pvpRespawnSec=3; botAiRankOffs=0; pveWaveScale=1.0; pveLives=3; pveDifficulty=1; pveRandomBoss=$false; bossUnlock247=$true; bossHpCoef=1.0; bossDmgCoef=1.0; bossWaveScale=1.0; bossLives=5; bossDiff=2 }
    foreach ($k in @($h.Keys)) {
        if ($txt -match "(?m)^\s*$k\s*=\s*([^,\r\n]+)") {
            $v = ($matches[1] -replace '--.*$','').Trim()
            if ($v -eq "true") { $h[$k] = $true } elseif ($v -eq "false") { $h[$k] = $false }
            elseif ($v -match '^"([^"]+)"$') { $h[$k] = $matches[1] } elseif ($v -match '^-?\d+$') { $h[$k] = [int]$v } elseif ($v -match '^-?\d+(\.\d+)?$') { $h[$k] = [double]$v }
        }
    }
    return $h
}

function Save-All($c) {
    $inv = [System.Globalization.CultureInfo]::InvariantCulture
    $raw = Get-Content $cfgLua -Raw -Encoding UTF8
    $lines = @(
        "_G.MOD_CFG = _G.MOD_CFG or {"
        "    pvpBots       = $($c.pvpBots),"
        "    coopBots      = $($c.coopBots),"
        "    practiceBots  = $($c.practiceBots),"
        "    pveBots       = $($c.pveBots),"
        "    brawlBots     = $($c.brawlBots),"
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

    $src = if (Test-Path $dpcBak) { $dpcBak } else { $dpcFile }
    $dpc = [System.IO.File]::ReadAllText($src, $utf8NoBom)
    $dpc = $dpc -replace 'cvars\.store_allowAllItemsForBying\s*=\s*0', 'cvars.store_allowAllItemsForBying = 1'
    $dpc = $dpc -replace '(\["mmParams\.coop_vs_ai"\]\s*=\s*1,\s*mmRank\s*=\s*\{\s*\["\$gte"\]\s*=\s*1,\s*\["\$lte"\]\s*=\s*)15', '${1}17'
    $dpc = $dpc -replace 'InstantiateQueueTemplate\(\s*coopQueueTemplate,\s*1,\s*15', 'InstantiateQueueTemplate( coopQueueTemplate, 1, 17'

    $days = "1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28"
    $bLines = @("_G.BrawlManager_SetupSchedule( brawlSchedule )", "_G.BrawlManager_SetupSchedule({")
    foreach ($bm in @("one_against_all","gtdm","hunger_games","sentinel","capture_the_base","three_teams_dm")) { $bLines += "    { days = {$days}, time_intervals = {{0,24}}, gameplay = ""$bm"" }," }
    $bLines += "})"
    $dpc = $dpc.Replace('_G.BrawlManager_SetupSchedule( brawlSchedule )', ($bLines -join "`r`n"))

    $dpc = [regex]::Replace($dpc, 'cvars\.mm_botsCount\s*=\s*\d+', "cvars.mm_botsCount = $($c.pvpBots)")
    $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*gameMode\s*=\s*5\s*,\s*botsCount\s*=\s*\d+\s*\}', "special = { gameMode = 5, botsCount = $($c.practiceBots) }")
    $dpc = [regex]::Replace($dpc, '(?s)maxPlayers\s*=\s*\d+(?=,\s*\r?\n\s*minPlayers\s*=\s*1,.{1,240}?\["mmParams\.pve"\])', "maxPlayers = $([Math]::Max(1, 1 + $c.pveBots))")
    $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*pve\s*=\s*1\s*,\s*gameMode\s*=\s*7\s*\}', "special = { botsCount = $($c.pveBots), pve = 1, gameMode = 7 }")
    $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*arcade\s*=\s*1\s*\}', "special = { botsCount = $($c.pvpBots), arcade = 1 }")
    $dpc = [regex]::Replace($dpc, '\{\s*special\s*=\s*\{\s*queueFlags\s*=\s*\{\s*newbie\s*=\s*1\s*,\s*\}\s*,\s*\}\s*,\s*maxPlayers\s*=\s*16\s*\}', "{ special = { botsCount = $($c.pvpBots), arcade = 1, queueFlags = { newbie = 1, }, }, maxPlayers = $([Math]::Max(2, 1 + $c.pvpBots)) }")
    $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*coop_vs_ai\s*=\s*1\s*\}', "special = { botsCount = $($c.coopBots), coop_vs_ai = 1 }")
    $dpc = [regex]::Replace($dpc, '\{\s*special\s*=\s*\{\s*queueFlags\s*=\s*\{\s*newbie\s*=\s*1\s*,\s*\}\s*(?:,\s*coop_vs_ai\s*=\s*1\s*)?\}\s*,\s*maxPlayers\s*=\s*8\s*\}', "{ special = { botsCount = $($c.coopBots), coop_vs_ai = 1, queueFlags = { newbie = 1, }, }, maxPlayers = $([Math]::Max(2, 1 + $c.coopBots)) }")
    $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*(brawl|hunger_games|zombie|close_distance|three_teams_dm)\s*=\s*1\s*\}', "special = { botsCount = $($c.brawlBots), `$1 = 1 }")
    $dpc = [regex]::Replace($dpc, 'special\s*=\s*\{\s*one_against_all\s*=\s*1\s*,\s*botsCount\s*=\s*\d+\s*\}', "special = { one_against_all = 1, botsCount = $($c.brawlBots) }")

    if ($c.pvpModePreset -ne "ALL") {
        $mNum = switch ($c.pvpModePreset) { "TDM" { 10 } "CONTROL" { 11 } "BEACONS" { 4 } default { 4 } }
        $dpc = $dpc -replace '\{4,9,11\}', "{$mNum}"
        $dpc = $dpc -replace 's1338_devilsjaw\s*=\s*\{9\}', "s1338_devilsjaw = {$mNum}"
    }

    $liveHook = "function ConfigureDediServerFlags( queueFlags )`r`n    local app = (os and os.getenv and os.getenv(""LOCALAPPDATA"")) or """"`r`n    if app ~= """" then pcall(dofile, app .. ""\\Targem\\StarConflict\\mod_live_bots.lua"") end`r`n    pcall(dofile, ""data/gamedata/mod_live_bots.lua"")`r`n    if type(_G.MOD_LIVE_BOTS) == ""number"" then cvars.sv_numBots = _G.MOD_LIVE_BOTS end"
    $dpc = $dpc.Replace('function ConfigureDediServerFlags( queueFlags )', $liveHook)
    [System.IO.File]::WriteAllText($dpcFile, $dpc, $utf8NoBom)
}

$cfg = Read-Cfg
if ($args -contains "-ApplyOnly") { Save-All $cfg; exit 0 }

while ($true) {
    Clear-Host
    Write-Host "=== STAR CONFLICT GODMODE - НАСТРОЙКИ РЕЖИМОВ И БОССОВ ===" -ForegroundColor Yellow
    Write-Host ("1. Боты PvP: {0} | 2. Режим PvP: {1} | 3. Урон PvP: x{2} | 4. Время PvP: {3} мин | 5. ИИ ранг: {4:+#;-#;0}" -f $cfg.pvpBots,$cfg.pvpModePreset,$cfg.pvpDamageCoef,([math]::Round($cfg.pvpDuration/60,1)),$cfg.botAiRankOffs)
    Write-Host ("6. Боты Coop: {0} | 7. Боты Тренировка: {1} | 8. Боты Потасовки: {2}" -f $cfg.coopBots,$cfg.practiceBots,$cfg.brawlBots)
    Write-Host ("9. Союзные боты PvE: {0} | 10. Волны PvE: x{1} | 11. Случ. Босс в PvE: {2}" -f $cfg.pveBots,$cfg.pveWaveScale,$(if($cfg.pveRandomBoss){"ВКЛ"}else{"ВЫКЛ"}))
    Write-Host ("12. Босс HP: x{0} | 13. Босс Урон: x{1} | 14. Охрана Босса: x{2} | 15. Жизней: {3}" -f $cfg.bossHpCoef,$cfg.bossDmgCoef,$cfg.bossWaveScale,$cfg.bossLives)
    Write-Host "P1. Дуэль (1 бот) | P2. Малый бой (7) | P3. Соло-Босс | P4. Стандарт (11/7/7/3)" -ForegroundColor Cyan
    Write-Host "S. Сохранить | R. Сохранить и перезапустить Hub.exe | Q. Выход" -ForegroundColor Green
    $ch = (Read-Host "Пункт").Trim().ToUpper()
    switch ($ch) {
        "1"  { $cfg.pvpBots=[Math]::Max(0,[Math]::Min(31,[int](Read-Host "PvP боты (0..31)"))) }
        "2"  { $m=(Read-Host "ALL/TDM/CONTROL/BEACONS").Trim().ToUpper(); if($m -in @("ALL","TDM","CONTROL","BEACONS")){$cfg.pvpModePreset=$m} }
        "3"  { $cfg.pvpDamageCoef=[double]((Read-Host "Множ. урона PvP") -replace ',','.') }
        "4"  { $cfg.pvpDuration=[Math]::Max(60,[int]([double]((Read-Host "Минут боя PvP") -replace ',','.')*60)) }
        "5"  { $cfg.botAiRankOffs=[Math]::Max(-10,[Math]::Min(10,[int](Read-Host "Сдвиг ИИ (-5..+5)"))) }
        "6"  { $cfg.coopBots=[Math]::Max(0,[Math]::Min(31,[int](Read-Host "Coop боты (0..31)"))) }
        "7"  { $cfg.practiceBots=[Math]::Max(0,[Math]::Min(31,[int](Read-Host "Practice боты (0..31)"))) }
        "8"  { $cfg.brawlBots=[Math]::Max(0,[Math]::Min(23,[int](Read-Host "Brawl боты (0..23)"))) }
        "9"  { $cfg.pveBots=[Math]::Max(0,[Math]::Min(15,[int](Read-Host "PvE союзн. боты (0..15)"))) }
        "10" { $cfg.pveWaveScale=[double]((Read-Host "Множ. волн PvE") -replace ',','.') }
        "11" { $cfg.pveRandomBoss = -not $cfg.pveRandomBoss }
        "12" { $cfg.bossHpCoef=[double]((Read-Host "Босс HP") -replace ',','.') }
        "13" { $cfg.bossDmgCoef=[double]((Read-Host "Босс Урон") -replace ',','.') }
        "14" { $cfg.bossWaveScale=[double]((Read-Host "Охрана Босса") -replace ',','.') }
        "15" { $cfg.bossLives=[Math]::Max(1,[int](Read-Host "Жизней на Боссе")) }
        "P1" { $cfg.pvpBots=1;$cfg.coopBots=1;$cfg.practiceBots=1;$cfg.brawlBots=3;$cfg.pveBots=1 }
        "P2" { $cfg.pvpBots=7;$cfg.coopBots=7;$cfg.practiceBots=7;$cfg.brawlBots=7;$cfg.pveBots=3 }
        "P3" { $cfg.pveBots=0;$cfg.bossHpCoef=0.7;$cfg.bossDmgCoef=0.8;$cfg.bossWaveScale=0.5;$cfg.bossLives=15;$cfg.pveRandomBoss=$true }
        "P4" { $cfg.pvpBots=11;$cfg.coopBots=7;$cfg.practiceBots=7;$cfg.brawlBots=7;$cfg.pveBots=3;$cfg.pvpModePreset="ALL";$cfg.pvpDamageCoef=1.0;$cfg.pvpDuration=720;$cfg.botAiRankOffs=0;$cfg.pveWaveScale=1.0;$cfg.pveRandomBoss=$false;$cfg.bossHpCoef=1.0;$cfg.bossDmgCoef=1.0;$cfg.bossWaveScale=1.0;$cfg.bossLives=5 }
        "S"  { Save-All $cfg; Write-Host "Сохранено!" -ForegroundColor Green; Start-Sleep -Milliseconds 600 }
        "R"  { Save-All $cfg; Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath -like "$scRoot\cloud\*" -and $_.Name -ne 'mongod.exe' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep -Seconds 1; Start-Process (Join-Path $scRoot "launch_server.bat") -WorkingDirectory $scRoot; Start-Sleep -Seconds 2 }
        "Q"  { Save-All $cfg; break }
    }
}