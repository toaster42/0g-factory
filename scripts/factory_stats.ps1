<#
.SYNOPSIS
    Aggregates cross-run Software Factory verification, remediation, tool-failure, and skill-activation telemetry.

.EXAMPLE
    .\scripts\factory_stats.ps1
    .\scripts\factory_stats.ps1 -Json
#>
param(
    [string]$WorkspaceRoot = "",
    [string]$PluginDataDir = "",
    [string]$SkillsRoot = "",
    [string]$BrainDir = "",
    [string]$PricingConfig = "",
    [string]$Baseline = "",
    [int]$DeadSkillMinRuns = 3,
    [switch]$NoBackfill,
    [switch]$WriteBackfill,
    [switch]$Json
)

$pyScript = Join-Path $PSScriptRoot "factory_stats.py"
if (Test-Path -LiteralPath $pyScript) {
    $pyCmd = $null
    foreach ($candidate in @("python3", "python")) {
        $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($cmd) {
            try {
                & $cmd.Source --version *> $null
                if ($LASTEXITCODE -eq 0) {
                    $pyCmd = $cmd.Source
                    break
                }
            } catch {}
        }
    }
    if ($pyCmd) {
        $pyArgs = New-Object System.Collections.Generic.List[string]
        $pyArgs.Add("-B")
        $pyArgs.Add($pyScript)
        if ($WorkspaceRoot) { $pyArgs.Add("-WorkspaceRoot"); $pyArgs.Add($WorkspaceRoot) }
        if ($PluginDataDir) { $pyArgs.Add("-PluginDataDir"); $pyArgs.Add($PluginDataDir) }
        if ($SkillsRoot)    { $pyArgs.Add("-SkillsRoot");    $pyArgs.Add($SkillsRoot) }
        if ($BrainDir)      { $pyArgs.Add("-BrainDir");      $pyArgs.Add($BrainDir) }
        if ($PricingConfig) { $pyArgs.Add("-PricingConfig"); $pyArgs.Add($PricingConfig) }
        if ($Baseline)      { $pyArgs.Add("-Baseline");      $pyArgs.Add($Baseline) }
        $pyArgs.Add("-DeadSkillMinRuns"); $pyArgs.Add([string]$DeadSkillMinRuns)
        if ($NoBackfill)    { $pyArgs.Add("-NoBackfill") }
        if ($WriteBackfill) { $pyArgs.Add("-WriteBackfill") }
        if ($Json)          { $pyArgs.Add("-Json") }
        & $pyCmd @pyArgs
        exit $LASTEXITCODE
    }
}

$ErrorActionPreference = "Stop"

if (-not $WorkspaceRoot) {
    $WorkspaceRoot = (Get-Location).Path
} elseif (Test-Path -LiteralPath $WorkspaceRoot) {
    $WorkspaceRoot = (Resolve-Path -LiteralPath $WorkspaceRoot).Path
}

if (-not $PluginDataDir) {
    $PluginDataDir = if ($env:PLUGIN_DATA) { $env:PLUGIN_DATA } else { Join-Path $HOME ".gemini\config\plugin-data\software-factory" }
}

if (-not $SkillsRoot) {
    $wsSkills = Join-Path $WorkspaceRoot ".agents\plugins\software-factory\skills"
    $globalSkills = Join-Path $HOME ".gemini\config\plugins\software-factory\skills"
    if (Test-Path -LiteralPath $wsSkills) { $SkillsRoot = $wsSkills }
    elseif (Test-Path -LiteralPath $globalSkills) { $SkillsRoot = $globalSkills }
}

$runsDir = Join-Path $WorkspaceRoot "factory\runs"

# 1. Run & Verification / Remediation Summary
$totalRuns = 0
$verifiedRuns = 0
$approvedRuns = 0
$shippedRuns = 0
$remediationSamples = New-Object System.Collections.Generic.List[int]

if (Test-Path -LiteralPath $runsDir) {
    $runDirs = @(Get-ChildItem -LiteralPath $runsDir -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
    foreach ($rd in $runDirs) {
        if ($rd.Name -like "EVAL-*") { continue }
        $totalRuns++
        $verPath = Join-Path $rd.FullName "verification-passed.json"
        if (Test-Path -LiteralPath $verPath) {
            $verifiedRuns++
            try {
                $ver = Get-Content -LiteralPath $verPath -Raw | ConvertFrom-Json
                if ($ver.reviewerApproved -eq $true -and $ver.qaApproved -eq $true) {
                    $approvedRuns++
                }
            } catch {}
        }
        if (Test-Path -LiteralPath (Join-Path $rd.FullName "gate2-approved.json")) {
            $shippedRuns++
        }
        $cpPath = Join-Path $rd.FullName "checkpoint.json"
        if (Test-Path -LiteralPath $cpPath) {
            try {
                $cp = Get-Content -LiteralPath $cpPath -Raw | ConvertFrom-Json
                if ($null -ne $cp.fix_round) {
                    $remediationSamples.Add([int]$cp.fix_round)
                }
            } catch {}
        }
    }
}

$avgRemediation = 0.0
if ($remediationSamples.Count -gt 0) {
    $sumRem = 0
    foreach ($r in $remediationSamples) { $sumRem += $r }
    $avgRemediation = [Math]::Round(($sumRem / [double]$remediationSamples.Count), 2)
}
$passRatePct = if ($totalRuns -gt 0) { [Math]::Round(($approvedRuns / [double]$totalRuns) * 100, 1) } else { 0.0 }

# 2. Tool Failures Aggregation
$toolFailCounts = @{}
$totalToolFailures = 0
$failFiles = New-Object System.Collections.Generic.List[string]
if (Test-Path -LiteralPath $runsDir) {
    Get-ChildItem -LiteralPath $runsDir -Filter ".session-failures-*.jsonl" -File -ErrorAction SilentlyContinue | ForEach-Object { $failFiles.Add($_.FullName) }
    Get-ChildItem -LiteralPath $runsDir -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $tf = Join-Path $_.FullName "tool-failures.jsonl"
        if (Test-Path -LiteralPath $tf) { $failFiles.Add($tf) }
    }
}
foreach ($ff in $failFiles) {
    foreach ($ln in (Get-Content -LiteralPath $ff -ErrorAction SilentlyContinue)) {
        if ([string]::IsNullOrWhiteSpace($ln)) { continue }
        try {
            $ev = $ln | ConvertFrom-Json
            $tName = if ($ev.tool) { [string]$ev.tool } else { "unknown" }
            if (-not $toolFailCounts.ContainsKey($tName)) { $toolFailCounts[$tName] = 0 }
            $toolFailCounts[$tName]++
            $totalToolFailures++
        } catch {}
    }
}

$topToolFailures = New-Object System.Collections.Generic.List[object]
foreach ($kv in ($toolFailCounts.GetEnumerator() | Sort-Object Value -Descending)) {
    $topToolFailures.Add([ordered]@{ tool = $kv.Key; count = $kv.Value })
}

# 3. Skill Activation Telemetry (Local audit.jsonl + Global skill-telemetry.jsonl)
$skillLoads = [ordered]@{}
$installedSkills = New-Object System.Collections.Generic.List[string]
if ($SkillsRoot -and (Test-Path -LiteralPath $SkillsRoot)) {
    Get-ChildItem -LiteralPath $SkillsRoot -Directory -ErrorAction SilentlyContinue | Sort-Object Name | ForEach-Object {
        if (Test-Path -LiteralPath (Join-Path $_.FullName "SKILL.md")) {
            $installedSkills.Add($_.Name)
            $skillLoads[$_.Name] = 0
        }
    }
}

$telemetryFiles = @(
    (Join-Path $runsDir "audit.jsonl"),
    (Join-Path $PluginDataDir "skill-telemetry.jsonl")
)
$eventsScanned = 0
foreach ($tf in $telemetryFiles) {
    if (-not (Test-Path -LiteralPath $tf)) { continue }
    foreach ($ln in (Get-Content -LiteralPath $tf -ErrorAction SilentlyContinue)) {
        if ([string]::IsNullOrWhiteSpace($ln)) { continue }
        try {
            $ev = $ln | ConvertFrom-Json
            $eventsScanned++
            if ($ev.skillLoaded) {
                $sName = [string]$ev.skillLoaded
                if (-not $skillLoads.Contains($sName)) { $skillLoads[$sName] = 0 }
                $skillLoads[$sName] = [int]$skillLoads[$sName] + 1
            }
        } catch {}
    }
}

$zeroLoadSkills = New-Object System.Collections.Generic.List[string]
foreach ($s in $installedSkills) {
    if ([int]$skillLoads[$s] -eq 0) {
        $zeroLoadSkills.Add($s)
    }
}

$deadSkillThreshold = [Math]::Max(0, $DeadSkillMinRuns)
$deadSkillCandidates = if ($totalRuns -ge $deadSkillThreshold) { $zeroLoadSkills.ToArray() } else { @() }

$summary = [ordered]@{
    workspaceRoot = $WorkspaceRoot
    runs          = [ordered]@{
        total                = $totalRuns
        verified             = $verifiedRuns
        approved             = $approvedRuns
        shippedGate2         = $shippedRuns
        approvalRatePct      = $passRatePct
        avgRemediationRounds = $avgRemediation
    }
    runsDetail    = @()
    toolFailures  = [ordered]@{
        total     = $totalToolFailures
        byTool    = $topToolFailures.ToArray()
    }
    skillTelemetry = [ordered]@{
        eventsScanned          = $eventsScanned
        loadCounts             = $skillLoads
        zeroLoadSkills         = $zeroLoadSkills.ToArray()
        deadSkillThresholdRuns = $deadSkillThreshold
        deadSkillCandidates    = $deadSkillCandidates
    }
    trends        = [ordered]@{
        baselineRunId         = $null
        baselineVersion       = $null
        latestRunId           = $null
        costPerAcDeltaPct     = $null
        tokensPerAcDeltaPct   = $null
        durationPerAcDeltaPct = $null
    }
}

if ($Json) {
    Write-Output ($summary | ConvertTo-Json -Depth 6)
    exit 0
}

Write-Host "=== Software Factory Telemetry Summary ===" -ForegroundColor Cyan
Write-Host ("Runs            : {0} total | {1} verified | {2} approved ({3}%) | {4} shipped (Gate 2) | avg remediation: {5}" -f `
    $totalRuns, $verifiedRuns, $approvedRuns, $passRatePct, $shippedRuns, $avgRemediation)
Write-Host ("Tool Failures   : {0} total" -f $totalToolFailures)
if ($topToolFailures.Count -gt 0) {
    foreach ($item in ($topToolFailures | Select-Object -First 5)) {
        Write-Host ("  - {0}: {1}" -f $item.tool, $item.count)
    }
}
Write-Host ("Skill Telemetry : {0} audit events scanned" -f $eventsScanned)
foreach ($k in $skillLoads.Keys) {
    Write-Host ("  - {0}: {1} load(s)" -f $k, $skillLoads[$k])
}
if ($zeroLoadSkills.Count -gt 0) {
    Write-Host ("Zero-Load Skills: {0}" -f ($zeroLoadSkills -join ", ")) -ForegroundColor Yellow
}
exit 0
