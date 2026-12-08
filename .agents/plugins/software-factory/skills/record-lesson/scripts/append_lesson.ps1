param(
    [Parameter(Mandatory = $true)]
    [string]$AgentRole,

    [Parameter(Mandatory = $true)]
    [ValidateSet("project", "process")]
    [string]$Scope,

    [Parameter(Mandatory = $true)]
    [ValidateSet("tooling", "architecture", "testing", "security", "workflow")]
    [string]$Category,

    [Parameter(Mandatory = $true)]
    [ValidateSet("low", "medium", "high", "critical")]
    [string]$Severity,

    [Parameter(Mandatory = $true)]
    [string]$Symptom,

    [Parameter(Mandatory = $true)]
    [string]$RootCause,

    [Parameter(Mandatory = $true)]
    [string]$Recommendation,

    [Parameter(Mandatory = $true)]
    [string]$Tags,

    [ValidateSet("failure", "verified_fix", "verified_procedure")]
    [string]$Outcome = "failure",

    [string]$VerifiedPattern = "",
    [string]$EvidenceRef = "",
    [string]$Project = "",
    [string]$RunId = "",
    [ValidateSet("", "flash_lite", "flash", "pro", "inherit", "unknown")]
    [string]$ModelTier = "",
    [string]$TraceRef = "",
    [string]$Slug = "",
    [string]$WorkspaceRoot = "",
    [switch]$GlobalLedger
)

$pyScript = Join-Path $PSScriptRoot "append_lesson.py"
if (Test-Path -LiteralPath $pyScript) {
    $workingPy = $null
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    foreach ($pyCandidate in @("python3", "python")) {
        $pyCmd = Get-Command $pyCandidate -ErrorAction SilentlyContinue
        if ($pyCmd) {
            try {
                & $pyCmd.Source -B -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)" *> $null
                if ($LASTEXITCODE -eq 0) {
                    $workingPy = $pyCmd.Source
                    break
                }
            } catch {
                $workingPy = $null
            }
        }
    }
    $ErrorActionPreference = $prevEap
    if ($workingPy) {
        $pyArgs = @(
            "-B", $pyScript,
            "--agent-role", $AgentRole,
            "--scope", $Scope,
            "--category", $Category,
            "--severity", $Severity,
            "--symptom", $Symptom,
            "--root-cause", $RootCause,
            "--recommendation", $Recommendation,
            "--tags", $Tags
        )
        if (-not [string]::IsNullOrWhiteSpace($Outcome)) { $pyArgs += @("--outcome", $Outcome) }
        if (-not [string]::IsNullOrWhiteSpace($VerifiedPattern)) { $pyArgs += @("--verified-pattern", $VerifiedPattern) }
        if (-not [string]::IsNullOrWhiteSpace($EvidenceRef)) { $pyArgs += @("--evidence-ref", $EvidenceRef) }
        if (-not [string]::IsNullOrWhiteSpace($Project)) { $pyArgs += @("--project", $Project) }
        if (-not [string]::IsNullOrWhiteSpace($RunId)) { $pyArgs += @("--run-id", $RunId) }
        if (-not [string]::IsNullOrWhiteSpace($ModelTier)) { $pyArgs += @("--model-tier", $ModelTier) }
        if (-not [string]::IsNullOrWhiteSpace($TraceRef)) { $pyArgs += @("--trace-ref", $TraceRef) }
        if (-not [string]::IsNullOrWhiteSpace($Slug)) { $pyArgs += @("--slug", $Slug) }
        if (-not [string]::IsNullOrWhiteSpace($WorkspaceRoot)) { $pyArgs += @("--workspace-root", $WorkspaceRoot) }
        if ($GlobalLedger) { $pyArgs += "--global-ledger" }
        & $workingPy @pyArgs
        exit $LASTEXITCODE
    }
}

$ErrorActionPreference = "Stop"

if (-not $WorkspaceRoot) {
    $WorkspaceRoot = (Get-Location).Path
} elseif (Test-Path -LiteralPath $WorkspaceRoot) {
    $WorkspaceRoot = (Resolve-Path -LiteralPath $WorkspaceRoot).Path
}

if ($Scope -eq "project" -and [string]::IsNullOrWhiteSpace($Project)) {
    $Project = "."
}

$tagList = @($Tags -split ',' | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ -ne "" } | Select-Object -Unique)
if ($tagList.Count -eq 0) {
    throw "At least one non-empty tag is required in -Tags."
}

$nowUtc = (Get-Date).ToUniversalTime()
$dateCompact = $nowUtc.ToString("yyyyMMdd")
$timeCompact = $nowUtc.ToString("yyyyMMdd-HHmmss")
$randHex = ([guid]::NewGuid().ToString("N")).Substring(0, 6)

if (-not $Slug) {
    $rawSlug = ($Category + "-" + ($tagList[0]))
    $Slug = ($rawSlug.ToLowerInvariant() -replace '[^a-z0-9\-]+', '-').Trim('-')
} else {
    $Slug = ($Slug.ToLowerInvariant() -replace '[^a-z0-9\-]+', '-').Trim('-')
}
if (-not $Slug) { $Slug = "lesson" }

$lessonId = "L-$dateCompact-$randHex"

$lessonObj = [ordered]@{
    id             = $lessonId
    agent_role     = $AgentRole.Trim()
    scope          = $Scope
    category       = $Category
    severity       = $Severity
    outcome        = $Outcome
    symptom        = $Symptom.Trim()
    root_cause     = $RootCause.Trim()
    recommendation = $Recommendation.Trim()
    tags           = $tagList
    created_at     = $nowUtc.ToString("yyyy-MM-ddTHH:mm:ssZ")
}
if (-not [string]::IsNullOrWhiteSpace($VerifiedPattern)) { $lessonObj.verified_pattern = $VerifiedPattern.Trim() }
if (-not [string]::IsNullOrWhiteSpace($EvidenceRef)) { $lessonObj.evidence_ref = $EvidenceRef.Trim() }
if (-not [string]::IsNullOrWhiteSpace($Project)) { $lessonObj.project = $Project.Trim() }
if (-not [string]::IsNullOrWhiteSpace($RunId)) { $lessonObj.run_id = $RunId.Trim() }
if (-not [string]::IsNullOrWhiteSpace($ModelTier)) { $lessonObj.model_tier = $ModelTier.Trim() }
if (-not [string]::IsNullOrWhiteSpace($TraceRef)) { $lessonObj.trace_ref = $TraceRef.Trim() }

$hasWorkspaceFactory = Test-Path -LiteralPath (Join-Path $WorkspaceRoot "factory")
if ($GlobalLedger -or ($Scope -eq "process" -and (-not $hasWorkspaceFactory))) {
    $globalBase = if ($env:PLUGIN_DATA) { $env:PLUGIN_DATA } else { Join-Path $HOME ".gemini\config\plugin-data\software-factory" }
    $outDir = Join-Path $globalBase "lessons\raw"
} else {
    $outDir = Join-Path $WorkspaceRoot "factory\lessons\raw"
}
if (-not (Test-Path -LiteralPath $outDir)) {
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null
}

$fileName = "$timeCompact-$randHex-$Slug.json"
$outPath = Join-Path $outDir $fileName

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$jsonText = ($lessonObj | ConvertTo-Json -Depth 6) + "`n"
[System.IO.File]::WriteAllText($outPath, $jsonText, $utf8NoBom)

$summary = [ordered]@{
    status = "recorded"
    id     = $lessonId
    path   = $outPath
}
Write-Output ($summary | ConvertTo-Json -Depth 4 -Compress)
exit 0
