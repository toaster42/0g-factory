<#
.SYNOPSIS
    Installs a stripped-down 0G Factory plugin (skills, agents, and rules) for OpenCode.

.DESCRIPTION
    Adapts the 0G Factory plugin for OpenCode (omitting Antigravity-specific workflows
    and hooks.json). Installs:
      1. Skills -> <OpenCodeConfigDir>/skills/<skill-name> (Junction by default, or Copy)
      2. Agents -> <OpenCodeConfigDir>/agents/<agent-name>.md (converted to OpenCode
         frontmatter: mode: all, with edit denied for read-only factory_reviewer)
      3. Rules  -> <OpenCodeConfigDir>/AGENTS.md (in User scope, if missing or managed
         by 0G Factory; skipped in Project scope to avoid clobbering repo AGENTS.md)

.PARAMETER Scope
    User (default, ~/.config/opencode) or Project (<TargetProject>/.opencode).

.PARAMETER Mode
    Junction (default, zero-copy live link for skills) or Copy (standalone copy for skills).

.PARAMETER TargetProject
    Target project directory when Scope is Project. Defaults to current directory.

.PARAMETER ConfigDirOverride
    Explicit destination OpenCode config directory (overrides Scope/TargetProject).

.PARAMETER SkipRules
    Skip installing AGENTS.md into the OpenCode config directory.

.PARAMETER Uninstall
    Remove 0G Factory skills, agents, and managed AGENTS.md from the target OpenCode config directory.

.PARAMETER SkipChecks
    Skip pre-install validate_skills.ps1, check_rules_budget.ps1, and audit_skill_package.ps1 checks.

.EXAMPLE
    # Install stripped-down 0G Factory globally for OpenCode
    .\scripts\install-opencode.ps1

.EXAMPLE
    # Preview without modifying files
    .\scripts\install-opencode.ps1 -WhatIf

.EXAMPLE
    # Install into a specific project's .opencode directory
    .\scripts\install-opencode.ps1 -Scope Project -TargetProject C:\path\to\repo -Mode Copy
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet("User", "Project")]
    [string]$Scope = "User",

    [ValidateSet("Junction", "Copy")]
    [string]$Mode = "Junction",

    [string]$TargetProject = "",

    [string]$ConfigDirOverride = "",

    [switch]$SkipRules,

    [switch]$Uninstall,

    [switch]$SkipChecks
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SourcePluginDir = Join-Path $RepoRoot ".agents\plugins\0g-factory"
$SourceSkillsDir = Join-Path $SourcePluginDir "skills"
$SourceAgentsDir = Join-Path $SourcePluginDir "agents"
$SourceRulesFile = Join-Path $SourcePluginDir "rules\AGENTS.md"
$ManagedMarker = "<!-- 0g-factory-managed -->"

if (-not (Test-Path -LiteralPath $SourceSkillsDir)) {
    throw "Cannot locate source skills at '$SourceSkillsDir'. Run install-opencode.ps1 from the 0G Factory repository."
}

if ($ConfigDirOverride) {
    $DestConfigRoot = $ConfigDirOverride
} elseif ($Scope -eq "User") {
    $DestConfigRoot = Join-Path $HOME ".config\opencode"
} else {
    if (-not $TargetProject) {
        $TargetProject = (Get-Location).Path
    }
    if (-not (Test-Path -LiteralPath $TargetProject)) {
        throw "TargetProject does not exist: '$TargetProject'"
    }
    $resolvedTarget = (Resolve-Path -LiteralPath $TargetProject).Path
    $DestConfigRoot = Join-Path $resolvedTarget ".opencode"
}

$DestSkillsRoot = Join-Path $DestConfigRoot "skills"
$DestAgentsRoot = Join-Path $DestConfigRoot "agents"
$DestRulesFile = Join-Path $DestConfigRoot "AGENTS.md"

$skillDirs = @(Get-ChildItem -LiteralPath $SourceSkillsDir -Directory | Sort-Object Name)
if ($skillDirs.Count -eq 0) {
    throw "No skill directories found under '$SourceSkillsDir'."
}

$agentFiles = @()
if (Test-Path -LiteralPath $SourceAgentsDir) {
    $agentFiles = @(Get-ChildItem -LiteralPath $SourceAgentsDir -Filter "*.md" -File | Sort-Object Name)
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

function Remove-SkillTarget {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        [System.IO.Directory]::Delete($Path, $false)
    } else {
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}

function ConvertTo-OpenCodeAgent {
    param([string]$RawContent, [string]$FileName)

    $description = ""
    $body = $RawContent
    $isReadOnly = $true

    if ($RawContent -match "(?s)^---\r?\n(.*?)\r?\n---\r?\n(.*)$") {
        $frontmatter = $Matches[1]
        $body = $Matches[2].TrimStart("`r", "`n")

        if ($frontmatter -match '(?m)^description:\s*(.+)$') {
            $description = $Matches[1].Trim()
        }
        if ($frontmatter -match '(?m)^\s*-\s*(write_to_file|replace_file_content|multi_replace_file_content)\s*$') {
            $isReadOnly = $false
        }
    }

    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("---")
    if ($description) {
        $lines.Add("description: $description")
    }
    $lines.Add("mode: all")
    if ($isReadOnly) {
        $lines.Add("permissions:")
        $lines.Add("  - action: edit")
        $lines.Add('    resource: "*"')
        $lines.Add("    effect: deny")
    }
    $lines.Add("---")
    $lines.Add("")
    $lines.Add($body)

    return ($lines -join "`n")
}

if ($Uninstall) {
    Write-Host "Uninstalling 0G Factory from OpenCode ('$DestConfigRoot')..." -ForegroundColor Cyan
    $removed = 0

    foreach ($skill in $skillDirs) {
        $dest = Join-Path $DestSkillsRoot $skill.Name
        if (Test-Path -LiteralPath $dest) {
            if ($PSCmdlet.ShouldProcess($dest, "Remove OpenCode skill")) {
                Remove-SkillTarget -Path $dest
                Write-Host "[OK] Removed skill $($skill.Name)" -ForegroundColor Green
                $removed++
            }
        }
    }

    foreach ($agent in $agentFiles) {
        $dest = Join-Path $DestAgentsRoot $agent.Name
        if (Test-Path -LiteralPath $dest) {
            if ($PSCmdlet.ShouldProcess($dest, "Remove OpenCode agent")) {
                Remove-Item -LiteralPath $dest -Force
                Write-Host "[OK] Removed agent $($agent.Name)" -ForegroundColor Green
                $removed++
            }
        }
    }

    if (Test-Path -LiteralPath $DestRulesFile) {
        $existingRules = Get-Content -LiteralPath $DestRulesFile -Raw -ErrorAction SilentlyContinue
        if ($existingRules -and $existingRules.Contains($ManagedMarker)) {
            if ($PSCmdlet.ShouldProcess($DestRulesFile, "Remove managed AGENTS.md")) {
                Remove-Item -LiteralPath $DestRulesFile -Force
                Write-Host "[OK] Removed managed AGENTS.md" -ForegroundColor Green
                $removed++
            }
        } else {
            Write-Host "[SKIP] Existing '$DestRulesFile' is not managed by 0G Factory; leaving untouched." -ForegroundColor Yellow
        }
    }

    if ($removed -eq 0) {
        Write-Host "[SKIP] No 0G Factory OpenCode artifacts found in '$DestConfigRoot'." -ForegroundColor Yellow
    } else {
        Write-Host "`nDone! Removed $removed item(s) from '$DestConfigRoot'." -ForegroundColor Cyan
    }
    exit 0
}

Write-Host "Installing Stripped-Down 0G Factory for OpenCode" -ForegroundColor Cyan
Write-Host "Source : $SourcePluginDir"
Write-Host "Target : $DestConfigRoot (Scope: $Scope, Mode: $Mode)"

if (-not $SkipChecks) {
    $validateScript = Join-Path $SourcePluginDir "skills\retro-synthesizer\scripts\validate_skills.ps1"
    $budgetScript = Join-Path $SourcePluginDir "skills\retro-synthesizer\scripts\check_rules_budget.ps1"
    $auditScript = Join-Path $SourcePluginDir "skills\factory-qa-gate\scripts\audit_skill_package.ps1"

    if (Test-Path -LiteralPath $validateScript) {
        $vOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $validateScript -SkillsRoot $SourceSkillsDir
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
        $aOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $auditScript -TargetPath $SourceSkillsDir
        if ($LASTEXITCODE -ne 0) { throw "Skill supply-chain audit failed:`n$($aOut -join "`n")" }
        $a = ($aOut -join "`n") | ConvertFrom-Json
        Write-Host "[PASS] audit_skill_package.ps1: $($a.filesScanned) files scanned, 0 blocking findings" -ForegroundColor Green
    }
}

foreach ($dir in @($DestSkillsRoot, $DestAgentsRoot)) {
    if (-not (Test-Path -LiteralPath $dir)) {
        if ($PSCmdlet.ShouldProcess($dir, "Create directory")) {
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
        }
    }
}

foreach ($skill in $skillDirs) {
    $dest = Join-Path $DestSkillsRoot $skill.Name
    if ($PSCmdlet.ShouldProcess($dest, "Install OpenCode skill '$($skill.Name)' ($Mode)")) {
        if (Test-Path -LiteralPath $dest) {
            Remove-SkillTarget -Path $dest
        }
        if ($Mode -eq "Junction") {
            New-Item -ItemType Junction -Path $dest -Target $skill.FullName | Out-Null
            Write-Host "[LINK] skill $($skill.Name) -> $($skill.FullName)" -ForegroundColor Green
        } else {
            Copy-Item -LiteralPath $skill.FullName -Destination $dest -Recurse -Force
            Write-Host "[COPY] skill $($skill.Name) -> $dest" -ForegroundColor Green
        }
    }
}

foreach ($agent in $agentFiles) {
    $dest = Join-Path $DestAgentsRoot $agent.Name
    $raw = Get-Content -LiteralPath $agent.FullName -Raw -Encoding UTF8
    $converted = ConvertTo-OpenCodeAgent -RawContent $raw -FileName $agent.Name
    if ($PSCmdlet.ShouldProcess($dest, "Install OpenCode agent '$($agent.Name)'")) {
        Write-Utf8NoBom -Path $dest -Content $converted
        Write-Host "[AGENT] $($agent.Name) -> $dest" -ForegroundColor Green
    }
}

if (-not $SkipRules -and $Scope -eq "User" -and (Test-Path -LiteralPath $SourceRulesFile)) {
    $shouldWriteRules = $true
    if (Test-Path -LiteralPath $DestRulesFile) {
        $existingRules = Get-Content -LiteralPath $DestRulesFile -Raw -ErrorAction SilentlyContinue
        if ($existingRules -and -not $existingRules.Contains($ManagedMarker)) {
            $shouldWriteRules = $false
            Write-Host "[SKIP] '$DestRulesFile' already exists and is not managed by 0G Factory; leaving untouched." -ForegroundColor Yellow
        }
    }
    if ($shouldWriteRules) {
        $rulesContent = "$ManagedMarker`n" + (Get-Content -LiteralPath $SourceRulesFile -Raw -Encoding UTF8)
        if ($PSCmdlet.ShouldProcess($DestRulesFile, "Install global OpenCode AGENTS.md rules")) {
            Write-Utf8NoBom -Path $DestRulesFile -Content $rulesContent
            Write-Host "[RULES] AGENTS.md -> $DestRulesFile" -ForegroundColor Green
        }
    }
}

Write-Host "`nDone! OpenCode will discover 0G Factory skills and agents from '$DestConfigRoot'." -ForegroundColor Cyan
Write-Host "Verify with: opencode debug agents" -ForegroundColor DarkGray
exit 0
