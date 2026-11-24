param(
    [string]$WorkspaceRoot = "",
    [string[]]$ExtraFiles = @(),
    [int]$PerFileByteCap = 24000,
    [int]$AggregateTokenBudget = 20000
)

$ErrorActionPreference = "Stop"

if (-not $WorkspaceRoot) {
    $cwd = (Get-Location).Path
    if ((Test-Path -LiteralPath (Join-Path $cwd "factory")) -or (Test-Path -LiteralPath (Join-Path $cwd ".git")) -or (Test-Path -LiteralPath (Join-Path $cwd "AGENTS.md"))) {
        $WorkspaceRoot = $cwd
    } else {
        $WorkspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..\..\..")).Path
    }
}

$ruleFiles = New-Object System.Collections.Generic.List[string]
$pluginRulesPath = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path "rules\AGENTS.md"

$candidates = @(
    (Join-Path $WorkspaceRoot "AGENTS.md"),
    (Join-Path $WorkspaceRoot "GEMINI.md"),
    (Join-Path $WorkspaceRoot ".agents\plugins\software-factory\rules\AGENTS.md"),
    $pluginRulesPath
)

foreach ($c in $candidates) {
    if ($c -and (Test-Path -LiteralPath $c)) {
        $resolved = (Resolve-Path -LiteralPath $c).Path
        if (-not $ruleFiles.Contains($resolved)) {
            $ruleFiles.Add($resolved)
        }
    }
}

# Also scan any project-level AGENTS.md / GEMINI.md under projects/ (excluding vendor/build directories)
# Note: Filter by Name in Where-Object because PowerShell 5.1 ignores -Include when paired with -LiteralPath.
$ignoredDirsPattern = '(?i)(\\|/)(node_modules|\.git|\.venv|venv|target|dist|build|bin|obj|\.next|\.dart_tool|__pycache__)(\\|/)'
$projectsDir = Join-Path $WorkspaceRoot "projects"
if (Test-Path -LiteralPath $projectsDir) {
    Get-ChildItem -LiteralPath $projectsDir -Recurse -File -ErrorAction SilentlyContinue | Where-Object {
        ($_.Name -eq "AGENTS.md" -or $_.Name -eq "GEMINI.md") -and ($_.FullName -notmatch $ignoredDirsPattern)
    } | ForEach-Object {
        if (-not $ruleFiles.Contains($_.FullName)) {
            $ruleFiles.Add($_.FullName)
        }
    }
}

foreach ($ef in $ExtraFiles) {
    if ($ef -and (Test-Path -LiteralPath $ef)) {
        $resolved = (Resolve-Path -LiteralPath $ef).Path
        if (-not $ruleFiles.Contains($resolved)) {
            $ruleFiles.Add($resolved)
        }
    }
}

$entries = @()
$totalBytes = 0
$totalEstTokens = 0
$violations = New-Object System.Collections.Generic.List[string]

foreach ($rf in $ruleFiles) {
    $item = Get-Item -LiteralPath $rf
    $bytes = [int]$item.Length
    $firstLine = (Get-Content -LiteralPath $rf -TotalCount 1 -ErrorAction SilentlyContinue)
    $hasFrontmatter = ($null -ne $firstLine) -and (([string]$firstLine).Trim() -eq "---")
    # Conservative token estimate (~3.5 chars/bytes per token)
    $estTokens = [int][Math]::Ceiling($bytes / 3.5)

    $fileOk = $true
    if ($bytes -gt $PerFileByteCap) {
        $fileOk = $false
        $violations.Add("File '$rf' is $bytes bytes (exceeds $PerFileByteCap-byte cap).")
    }
    if ($hasFrontmatter) {
        $fileOk = $false
        $violations.Add("Rule file '$rf' starts with '---' YAML frontmatter (AGENTS.md / GEMINI.md rules must be plain Markdown).")
    }

    $totalBytes += $bytes
    $totalEstTokens += $estTokens

    $entries += [ordered]@{
        path            = $rf
        bytes           = $bytes
        perFileByteCap  = $PerFileByteCap
        estimatedTokens = $estTokens
        hasFrontmatter  = $hasFrontmatter
        status          = if ($fileOk) { "PASS" } else { "FAIL" }
    }
}

if ($totalEstTokens -gt $AggregateTokenBudget) {
    $violations.Add("Aggregate estimated rules tokens ($totalEstTokens) exceeds $AggregateTokenBudget-token budget. Demote verbose guidance to Skills.")
}

$overallPass = ($violations.Count -eq 0)

$report = [ordered]@{
    status                 = if ($overallPass) { "PASS" } else { "FAIL" }
    perFileByteCap         = $PerFileByteCap
    aggregateTokenBudget   = $AggregateTokenBudget
    totalBytes             = $totalBytes
    totalEstimatedTokens   = $totalEstTokens
    budgetUtilizationPct   = [Math]::Round(($totalEstTokens / [double]$AggregateTokenBudget) * 100, 2)
    files                  = $entries
    violations             = @($violations)
}

Write-Output ($report | ConvertTo-Json -Depth 6)
if (-not $overallPass) {
    exit 1
}
exit 0
