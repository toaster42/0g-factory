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
    [string]$Slug = "",
    [string]$WorkspaceRoot = "",
    [switch]$GlobalLedger
)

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
