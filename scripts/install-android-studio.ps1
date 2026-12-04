<#
.SYNOPSIS
    Exposes Software Factory skills for Android Studio's built-in Gemini Agent Mode.

.DESCRIPTION
    Android Studio's native Agent Mode discovers Agent Skills from .agents/skills/ or
    .android-studio/skills/ (at the user home directory or project root) rather than
    Antigravity's .agents/plugins/software-factory/skills/ bundle path.

    This script links (via directory junctions, default) or copies all Software Factory
    skills into ~/.agents/skills/ (Scope: User) or <TargetProject>/.agents/skills/
    (Scope: Project).

.PARAMETER Scope
    User (default, ~/.agents/skills/) or Project (<TargetProject>/.agents/skills/).

.PARAMETER Mode
    Junction (default, zero-copy live link to this repo) or Copy (standalone copy).

.PARAMETER TargetProject
    Target project directory when Scope is Project (e.g. .\projects\GlidePad).

.PARAMETER SkillsDirOverride
    Explicit destination skills directory (overrides Scope/TargetProject).

.PARAMETER Uninstall
    Remove Software Factory skill entries from the target skills directory.

.PARAMETER SkipChecks
    Skip pre-install validate_skills.ps1, check_rules_budget.ps1, and audit_skill_package.ps1 checks.

.EXAMPLE
    # Link all factory skills globally for Android Studio (keeps project git trees clean)
    .\scripts\install-android-studio.ps1

.EXAMPLE
    # Preview without modifying files
    .\scripts\install-android-studio.ps1 -WhatIf

.EXAMPLE
    # Copy skills directly into a specific project
    .\scripts\install-android-studio.ps1 -Scope Project -TargetProject .\projects\GlidePad -Mode Copy
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet("User", "Project")]
    [string]$Scope = "User",

    [ValidateSet("Junction", "Copy")]
    [string]$Mode = "Junction",

    [string]$TargetProject = "",

    [string]$SkillsDirOverride = "",

    [switch]$Uninstall,

    [switch]$SkipChecks
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SourcePluginDir = Join-Path $RepoRoot ".agents\plugins\software-factory"
$SourceSkillsDir = Join-Path $SourcePluginDir "skills"

if (-not (Test-Path -LiteralPath $SourceSkillsDir)) {
    throw "Cannot locate source skills at '$SourceSkillsDir'. Run install-android-studio.ps1 from the Software Factory repository."
}

if ($SkillsDirOverride) {
    $DestSkillsRoot = $SkillsDirOverride
} elseif ($Scope -eq "User") {
    $DestSkillsRoot = Join-Path $HOME ".agents\skills"
} else {
    if (-not $TargetProject) {
        $TargetProject = (Get-Location).Path
    }
    if (-not (Test-Path -LiteralPath $TargetProject)) {
        throw "TargetProject does not exist: '$TargetProject'"
    }
    $resolvedTarget = (Resolve-Path -LiteralPath $TargetProject).Path
    $DestSkillsRoot = Join-Path $resolvedTarget ".agents\skills"
}

$skillDirs = @(Get-ChildItem -LiteralPath $SourceSkillsDir -Directory | Sort-Object Name)
if ($skillDirs.Count -eq 0) {
    throw "No skill directories found under '$SourceSkillsDir'."
}

function Remove-SkillTarget {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        # Remove junction without recursing into its target directory
        [System.IO.Directory]::Delete($Path, $false)
    } else {
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}

if ($Uninstall) {
    Write-Host "Uninstalling Software Factory skills from '$DestSkillsRoot'..." -ForegroundColor Cyan
    $removed = 0
    foreach ($skill in $skillDirs) {
        $dest = Join-Path $DestSkillsRoot $skill.Name
        if (Test-Path -LiteralPath $dest) {
            if ($PSCmdlet.ShouldProcess($dest, "Remove Android Studio skill")) {
                Remove-SkillTarget -Path $dest
                Write-Host "[OK] Removed $($skill.Name)" -ForegroundColor Green
                $removed++
            }
        }
    }
    if ($removed -eq 0) {
        Write-Host "[SKIP] No Software Factory skills found in '$DestSkillsRoot'." -ForegroundColor Yellow
    } else {
        Write-Host "`nDone! Removed $removed skill(s) from '$DestSkillsRoot'." -ForegroundColor Cyan
    }
    exit 0
}

Write-Host "Installing Software Factory Skills for Android Studio" -ForegroundColor Cyan
Write-Host "Source : $SourceSkillsDir"
Write-Host "Target : $DestSkillsRoot (Scope: $Scope, Mode: $Mode)"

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

if (-not (Test-Path -LiteralPath $DestSkillsRoot)) {
    if ($PSCmdlet.ShouldProcess($DestSkillsRoot, "Create destination skills directory")) {
        New-Item -ItemType Directory -Force -Path $DestSkillsRoot | Out-Null
    }
}

foreach ($skill in $skillDirs) {
    $dest = Join-Path $DestSkillsRoot $skill.Name
    if ($PSCmdlet.ShouldProcess($dest, "Install skill '$($skill.Name)' ($Mode)")) {
        if (Test-Path -LiteralPath $dest) {
            Remove-SkillTarget -Path $dest
        }
        if ($Mode -eq "Junction") {
            New-Item -ItemType Junction -Path $dest -Target $skill.FullName | Out-Null
            Write-Host "[LINK] $($skill.Name) -> $($skill.FullName)" -ForegroundColor Green
        } else {
            Copy-Item -LiteralPath $skill.FullName -Destination $dest -Recurse -Force
            Write-Host "[COPY] $($skill.Name) -> $dest" -ForegroundColor Green
        }
    }
}

Write-Host "`nDone! Android Studio Agent Mode will discover these skills from '$DestSkillsRoot'." -ForegroundColor Cyan
Write-Host "Invoke them in Android Studio chat via '@' (e.g. @factory-intake, @factory-orchestrator, @factory-qa-gate)." -ForegroundColor DarkGray
exit 0
