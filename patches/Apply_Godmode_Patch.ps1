param(
    [string]$TargetRoot = (Split-Path -Parent $PSScriptRoot),
    [switch]$SkipDocs,
    [switch]$WhatIf
)

$ErrorActionPreference = "Stop"
$PatchSourceRoot = Split-Path -Parent $PSScriptRoot

$ModFiles = @(
    "data/gamedata/mod_server_cfg.lua",
    "data/gamedata/gameplaysettings.lua",
    "data/gamedata/user_bindings.lua",
    "data/gamedata/shared/ai_settings.lua",
    "data/gamedata/shared/pve_missions/base.lua",
    "data/gamedata/shared/vessel_custom_elements.lua",
    "data/gamedata/shared/vessel_materials.lua",
    "data/gamedata/shared/vessel_mpresets.lua",
    "data/gamedata/shared/vessel_stickers.lua",
    "data/ui/uiresources.txt",
    "data/ui/scripts/windows/modpanelwnd.lua",
    "data/ui/scripts/windows/menuwnd.lua",
    "data/ui/scripts/windows/hudwnd.lua",
    "data/ui/scripts/windows/hangarwnd.lua",
    "data/ui/scripts/windows/gameplaycustomwnd.lua",
    "data/ui/scripts/work/uigamefuncs.lua",
    "data/ui/scripts/work/gameobjects/chat.lua",
    "data/ui/scripts/public/uipublic.lua",
    "cloud/data/default_platform_config.lua",
    "cloud/data/aux_limits.xml",
    "cloud/data/clan_emblems.xml",
    "cloud/data/stickers.xml",
    "cloud/data/titles.xml",
    "cloud/data/vessel_custom_elements.xml",
    "Mod_Configurator.ps1",
    "tests/test_04_mods_and_gameplay.lua"
)

$DocFiles = @(
    "AGENTS.md",
    "README.md",
    "docs/INDEX.md",
    "docs/architecture-overview.md",
    "docs/def-system-and-entities.md",
    "docs/gameplay-and-shared-data.md",
    "docs/matchmaking.md",
    "docs/mods-and-patches.md",
    "docs/server-and-cloud.md",
    "docs/testing-guide.md",
    "docs/ui-and-localization.md"
)

$FilesToInstall = @($ModFiles)
if (-not $SkipDocs) {
    $FilesToInstall += $DocFiles
}

Write-Host "=== GODMODE MOD v7.2 PATCH INSTALLER ===" -ForegroundColor Yellow
Write-Host "Source : $PatchSourceRoot"
Write-Host "Target : $TargetRoot"

$srcResolved = [System.IO.Path]::GetFullPath($PatchSourceRoot)
$dstResolved = [System.IO.Path]::GetFullPath($TargetRoot)

$copied = 0
foreach ($rel in $FilesToInstall) {
    $srcPath = Join-Path $srcResolved ($rel -replace "/", "\")
    $dstPath = Join-Path $dstResolved ($rel -replace "/", "\")
    if (-not (Test-Path $srcPath)) {
        throw "Missing source file in patch package: $srcPath"
    }

    if ($srcResolved.TrimEnd("\") -ieq $dstResolved.TrimEnd("\")) {
        $copied++
        continue
    }

    $dstDir = Split-Path -Parent $dstPath
    if (-not (Test-Path $dstDir) -and -not $WhatIf) {
        New-Item -ItemType Directory -Path $dstDir -Force | Out-Null
    }

    if ((Test-Path $dstPath) -and -not (Test-Path "$dstPath.bak")) {
        if ($WhatIf) {
            Write-Host "[WhatIf] Backup -> $dstPath.bak"
        } else {
            Copy-Item -Path $dstPath -Destination "$dstPath.bak" -Force
        }
    }

    if ($WhatIf) {
        Write-Host "[WhatIf] Copy $rel -> $dstPath"
    } else {
        Copy-Item -Path $srcPath -Destination $dstPath -Force
    }
    $copied++
}

$cfgScript = Join-Path $dstResolved "Mod_Configurator.ps1"
if ((Test-Path $cfgScript) -and -not $WhatIf) {
    & $cfgScript -ApplyOnly
}

Write-Host ("Done: {0} files verified/applied." -f $copied) -ForegroundColor Green
