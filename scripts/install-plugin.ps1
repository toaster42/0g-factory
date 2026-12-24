<#
.SYNOPSIS
    Installs, updates, links, or uninstalls the 0G Factory Antigravity plugin globally.

.DESCRIPTION
    Installs the bundled `0g-factory` plugin (skills, custom agents, always-on rules,
    lifecycle hooks, workflows, templates, and eval suite) into Antigravity's global plugin
    configuration (~/.gemini/config/) so it is available across all workspaces.

    Modes:
      - Copy (default) : Copies .agents/plugins/0g-factory/ into
                         ~/.gemini/config/plugins/0g-factory/ (zero-config auto-discovery;
                         re-running updates the installed copy in place).
      - Link           : Registers this repository's .agents/plugins folder in
                         ~/.gemini/config/plugins.json (include_only: ["0g-factory"])
                         so git pulls take effect globally without re-copying.

.PARAMETER Mode
    Installation mode: Copy (default) or Link.

.PARAMETER ConfigDir
    Antigravity global config directory. Defaults to ~/.gemini/config.

.PARAMETER AgentsSkillsDir
    Shared agent skills directory for 1-hop skill junctions. Defaults to ~/.agents/skills
    when ConfigDir is not overridden. Pass explicitly when using a custom ConfigDir.

.PARAMETER Uninstall
    Remove the global 0g-factory plugin copy and/or unlink it from plugins.json.

.PARAMETER SkipChecks
    Skip pre-install validate_skills.ps1, check_rules_budget.ps1, and audit_skill_package.ps1 checks.

.EXAMPLE
    # Install or update 0G Factory globally (standalone copy, recommended)
    .\scripts\install-plugin.ps1

.EXAMPLE
    # Link directly to this git repo so local edits take effect globally
    .\scripts\install-plugin.ps1 -Mode Link

.EXAMPLE
    # Preview without modifying files
    .\scripts\install-plugin.ps1 -WhatIf

.EXAMPLE
    # Uninstall the global plugin
    .\scripts\install-plugin.ps1 -Uninstall
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet("Copy", "Link")]
    [string]$Mode = "Copy",

    [string]$ConfigDir = "",

    [string]$AgentsSkillsDir = "",

    [switch]$Uninstall,

    [switch]$SkipChecks
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SourcePluginsParent = Join-Path $RepoRoot ".agents\plugins"
$SourcePluginDir = Join-Path $SourcePluginsParent "0g-factory"
$ManifestPath = Join-Path $SourcePluginDir "plugin.json"

if (-not (Test-Path -LiteralPath $ManifestPath)) {
    throw "Cannot locate source plugin at '$SourcePluginDir'. Run install-plugin.ps1 from the 0G Factory repository."
}

$manifest = Get-Content -LiteralPath $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$pluginName = if ($manifest.name) { [string]$manifest.name } else { "0g-factory" }
$pluginVersion = if ($manifest.version) { [string]$manifest.version } else { "0.0.0" }

$configDirOverridden = -not [string]::IsNullOrWhiteSpace($ConfigDir)
if (-not $configDirOverridden) {
    $ConfigDir = Join-Path $HOME ".gemini\config"
}
if ([string]::IsNullOrWhiteSpace($AgentsSkillsDir) -and -not $configDirOverridden) {
    $AgentsSkillsDir = Join-Path $HOME ".agents\skills"
}
$ConfigSkillsDir = Join-Path $ConfigDir "skills"
$GlobalPluginDir = Join-Path $ConfigDir "plugins\$pluginName"
$PluginsJsonPath = Join-Path $ConfigDir "plugins.json"

$SkillLinkDirs = New-Object System.Collections.Generic.List[string]
$SkillLinkDirs.Add($ConfigSkillsDir)
if (-not [string]::IsNullOrWhiteSpace($AgentsSkillsDir)) {
    $SkillLinkDirs.Add($AgentsSkillsDir)
}

function Remove-SkillLink {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        # Remove junction/symlink without recursing into its target directory
        [System.IO.Directory]::Delete($Path, $false)
    } else {
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}

function Sync-SkillJunctions {
    param(
        [string]$SkillsSourceDir,
        [string[]]$DestDirs
    )
    $skillDirs = @(Get-ChildItem -LiteralPath $SkillsSourceDir -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
    foreach ($destRoot in $DestDirs) {
        if (-not (Test-Path -LiteralPath $destRoot)) {
            if ($PSCmdlet.ShouldProcess($destRoot, "Create skills directory")) {
                New-Item -ItemType Directory -Force -Path $destRoot | Out-Null
            }
        }
        foreach ($skill in $skillDirs) {
            $linkPath = Join-Path $destRoot $skill.Name
            if ($PSCmdlet.ShouldProcess($linkPath, "Link 1-hop junction -> $($skill.FullName)")) {
                if (Test-Path -LiteralPath $linkPath) {
                    Remove-SkillLink -Path $linkPath
                }
                New-Item -ItemType Junction -Path $linkPath -Target $skill.FullName | Out-Null
                Write-Host "[LINK] $($skill.Name) -> $($skill.FullName) ($destRoot)" -ForegroundColor Green
            }
        }
    }
}

function Remove-SkillJunctions {
    param(
        [string]$SkillsSourceDir,
        [string[]]$DestDirs,
        [string]$PluginName
    )
    $skillNames = @(Get-ChildItem -LiteralPath $SkillsSourceDir -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
    $removed = 0
    foreach ($destRoot in $DestDirs) {
        if (-not (Test-Path -LiteralPath $destRoot)) { continue }
        foreach ($name in $skillNames) {
            $linkPath = Join-Path $destRoot $name
            if (-not (Test-Path -LiteralPath $linkPath)) { continue }
            $item = Get-Item -LiteralPath $linkPath -Force
            if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                $targetStr = if ($item.Target) { [string]($item.Target -join ";") } else { "" }
                if (-not $targetStr -or $targetStr -like "*$PluginName*") {
                    if ($PSCmdlet.ShouldProcess($linkPath, "Remove skill junction")) {
                        Remove-SkillLink -Path $linkPath
                        Write-Host "[OK] Removed junction $linkPath" -ForegroundColor Green
                        $removed++
                    }
                }
            }
        }
    }
    return $removed
}

function Warn-LegacyPluginConflict {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $cfg = Read-PluginsJson -Path $Path
    foreach ($entry in $cfg["entries"]) {
        $ep = if ($entry.path) { [string]$entry.path } else { "" }
        $inc = if ($entry.include_only) { @($entry.include_only) } else { @() }
        if (($inc -contains "software-factory") -or ($ep -match "Software Factory")) {
            Write-Warning "Legacy 'software-factory' entry detected in '$Path' ($ep). Remove it to prevent stale skills from conflicting with '0g-factory'."
        }
    }
}

function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $parent = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Content, $utf8NoBom)
}

function ConvertTo-AntigravityPath {
    param([string]$AbsPath)
    $normPath = $AbsPath.Replace('\', '/').TrimEnd('/')
    $normHome = $HOME.Replace('\', '/').TrimEnd('/')
    if ($normPath.StartsWith($normHome + "/", [System.StringComparison]::OrdinalIgnoreCase)) {
        return "~/" + $normPath.Substring($normHome.Length + 1)
    }
    return $normPath
}

function Read-PluginsJson {
    param([string]$Path)
    $obj = [ordered]@{}
    if (Test-Path -LiteralPath $Path) {
        $raw = Get-Content -LiteralPath $Path -Raw -ErrorAction SilentlyContinue
        if (-not [string]::IsNullOrWhiteSpace($raw)) {
            $parsed = $raw | ConvertFrom-Json
            foreach ($prop in $parsed.PSObject.Properties) {
                if ($prop.Name -eq "entries" -or $prop.Name -eq "inherits") {
                    $obj[$prop.Name] = @($prop.Value)
                } else {
                    $obj[$prop.Name] = $prop.Value
                }
            }
        }
    }
    if (-not $obj.Contains("entries")) {
        $obj["entries"] = @()
    }
    return $obj
}

if ($Uninstall) {
    Write-Host "Uninstalling global Antigravity plugin '$pluginName'..." -ForegroundColor Cyan
    $removedAnything = $false

    $removedLinks = Remove-SkillJunctions -SkillsSourceDir (Join-Path $SourcePluginDir "skills") -DestDirs $SkillLinkDirs.ToArray() -PluginName $pluginName
    if ($removedLinks -gt 0) {
        $removedAnything = $true
    }

    if (Test-Path -LiteralPath $GlobalPluginDir) {
        if ($PSCmdlet.ShouldProcess($GlobalPluginDir, "Remove global plugin directory")) {
            Remove-Item -LiteralPath $GlobalPluginDir -Recurse -Force
            Write-Host "[OK] Removed $GlobalPluginDir" -ForegroundColor Green
            $removedAnything = $true
        }
    }

    if (Test-Path -LiteralPath $PluginsJsonPath) {
        $cfg = Read-PluginsJson -Path $PluginsJsonPath
        $newEntries = New-Object System.Collections.Generic.List[object]
        $changed = $false
        $homeRelParent = ConvertTo-AntigravityPath -AbsPath $SourcePluginsParent
        $absParent = $SourcePluginsParent.Replace('\', '/').TrimEnd('/')

        foreach ($entry in $cfg["entries"]) {
            $ep = if ($entry.path) { ([string]$entry.path).Replace('\', '/').TrimEnd('/') } else { "" }
            $matchesParent = $ep.Equals($homeRelParent, [System.StringComparison]::OrdinalIgnoreCase) -or $ep.Equals($absParent, [System.StringComparison]::OrdinalIgnoreCase)
            if ($matchesParent) {
                $inc = @($entry.include_only | Where-Object { $_ -ne $pluginName })
                if ($entry.include_only -and $inc.Count -gt 0) {
                    $entry.include_only = $inc
                    $newEntries.Add($entry)
                }
                $changed = $true
            } else {
                $newEntries.Add($entry)
            }
        }

        if ($changed) {
            if ($PSCmdlet.ShouldProcess($PluginsJsonPath, "Remove '$pluginName' entry from plugins.json")) {
                $cfg["entries"] = $newEntries.ToArray()
                Write-Utf8NoBom -Path $PluginsJsonPath -Content (($cfg | ConvertTo-Json -Depth 8) + "`n")
                Write-Host "[OK] Unlinked '$pluginName' from $PluginsJsonPath" -ForegroundColor Green
                $removedAnything = $true
            }
        }
    }

    if (-not $removedAnything) {
        Write-Host "[SKIP] No global installation of '$pluginName' was found under '$ConfigDir'." -ForegroundColor Yellow
    } else {
        Write-Host "`nDone! '$pluginName' has been uninstalled globally." -ForegroundColor Cyan
    }
    exit 0
}

Write-Host "Installing Antigravity Plugin: $pluginName v$pluginVersion (Mode: $Mode)" -ForegroundColor Cyan
Write-Host "Source : $SourcePluginDir"
Write-Host "Config : $ConfigDir"

# Pre-flight validation against source plugin bundle
if (-not $SkipChecks) {
    $validateScript = Join-Path $SourcePluginDir "skills\retro-synthesizer\scripts\validate_skills.ps1"
    $budgetScript = Join-Path $SourcePluginDir "skills\retro-synthesizer\scripts\check_rules_budget.ps1"
    $auditScript = Join-Path $SourcePluginDir "skills\factory-qa-gate\scripts\audit_skill_package.ps1"
    $skillsDir = Join-Path $SourcePluginDir "skills"

    if (Test-Path -LiteralPath $validateScript) {
        $vOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $validateScript -SkillsRoot $skillsDir
        if ($LASTEXITCODE -ne 0) { throw "Skill packaging validation failed:`n$($vOut -join "`n")" }
        $v = ($vOut -join "`n") | ConvertFrom-Json
        Write-Host "[PASS] validate_skills.ps1: $($v.skillCount) skills, $($v.warnings.Count) warnings, 0 violations" -ForegroundColor Green
    }
    if (Test-Path -LiteralPath $budgetScript) {
        $bOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $budgetScript -WorkspaceRoot $RepoRoot
        if ($LASTEXITCODE -ne 0) { throw "Rules budget check failed:`n$($bOut -join "`n")" }
        $b = ($bOut -join "`n") | ConvertFrom-Json
        Write-Host "[PASS] check_rules_budget.ps1: ~$($b.totalEstimatedTokens) tokens ($($b.budgetUtilizationPct)% of 20k budget)" -ForegroundColor Green
    }
    if (Test-Path -LiteralPath $auditScript) {
        $aOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $auditScript -TargetPath $skillsDir
        if ($LASTEXITCODE -ne 0) { throw "Skill supply-chain audit failed:`n$($aOut -join "`n")" }
        $a = ($aOut -join "`n") | ConvertFrom-Json
        Write-Host "[PASS] audit_skill_package.ps1: $($a.filesScanned) files scanned, 0 blocking findings" -ForegroundColor Green
    }
}

if ($Mode -eq "Copy") {
    if ($PSCmdlet.ShouldProcess($GlobalPluginDir, "Install standalone plugin copy")) {
        $pluginsRoot = Split-Path -Parent $GlobalPluginDir
        if (-not (Test-Path -LiteralPath $pluginsRoot)) {
            New-Item -ItemType Directory -Force -Path $pluginsRoot | Out-Null
        }
        if (Test-Path -LiteralPath $GlobalPluginDir) {
            Remove-Item -LiteralPath $GlobalPluginDir -Recurse -Force
        }
        Copy-Item -LiteralPath $SourcePluginDir -Destination $GlobalPluginDir -Recurse -Force
        Write-Host "[OK] Installed $pluginName v$pluginVersion -> $GlobalPluginDir" -ForegroundColor Green
    }
    Sync-SkillJunctions -SkillsSourceDir (Join-Path $GlobalPluginDir "skills") -DestDirs $SkillLinkDirs.ToArray()
} else {
    $entryPath = ConvertTo-AntigravityPath -AbsPath $SourcePluginsParent
    $absParent = $SourcePluginsParent.Replace('\', '/').TrimEnd('/')
    $cfg = Read-PluginsJson -Path $PluginsJsonPath

    $matched = $null
    foreach ($entry in $cfg["entries"]) {
        $ep = if ($entry.path) { ([string]$entry.path).Replace('\', '/').TrimEnd('/') } else { "" }
        if ($ep.Equals($entryPath, [System.StringComparison]::OrdinalIgnoreCase) -or $ep.Equals($absParent, [System.StringComparison]::OrdinalIgnoreCase)) {
            $matched = $entry
            break
        }
    }

    $needsWrite = $false
    if ($null -eq $matched) {
        $newEntry = [ordered]@{
            path         = $entryPath
            include_only = @($pluginName)
        }
        $cfg["entries"] = @($cfg["entries"]) + @($newEntry)
        $needsWrite = $true
    } elseif ($matched.PSObject.Properties.Name -contains "include_only" -and $null -ne $matched.include_only) {
        $inc = @($matched.include_only)
        if ($inc -notcontains $pluginName) {
            $matched.include_only = @($inc + @($pluginName))
            $needsWrite = $true
        }
    }

    if ($needsWrite) {
        if ($PSCmdlet.ShouldProcess($PluginsJsonPath, "Register '$entryPath' ($pluginName) in plugins.json")) {
            Write-Utf8NoBom -Path $PluginsJsonPath -Content (($cfg | ConvertTo-Json -Depth 8) + "`n")
            Write-Host "[OK] Linked '$pluginName' via $PluginsJsonPath -> $entryPath" -ForegroundColor Green
        }
    } else {
        Write-Host "[SKIP] '$pluginName' is already linked in $PluginsJsonPath" -ForegroundColor Yellow
    }
    Sync-SkillJunctions -SkillsSourceDir (Join-Path $SourcePluginDir "skills") -DestDirs $SkillLinkDirs.ToArray()
}

Warn-LegacyPluginConflict -Path $PluginsJsonPath

$skillCount = @(Get-ChildItem -LiteralPath (Join-Path $SourcePluginDir "skills") -Directory -ErrorAction SilentlyContinue).Count
$agentCount = @(Get-ChildItem -LiteralPath (Join-Path $SourcePluginDir "agents") -Filter "*.md" -File -ErrorAction SilentlyContinue).Count
$workflowCount = @(Get-ChildItem -LiteralPath (Join-Path $SourcePluginDir "workflows") -Filter "*.py" -File -ErrorAction SilentlyContinue).Count

Write-Host "`nInstalled Bundle: $skillCount skills, $agentCount custom agents, rules/AGENTS.md, hooks.json, $workflowCount workflows, templates & evals." -ForegroundColor Cyan
Write-Host "Antigravity discovers global plugins automatically on the next turn (manage via Customizations -> $pluginName)." -ForegroundColor DarkGray
exit 0
