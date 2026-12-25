param(
    [Parameter(Mandatory = $true)]
    [string]$SpecPath,

    [string]$RunId = "",
    [string]$TargetProject = "",
    [string]$ApprovedBy = "user",
    [switch]$ValidateOnly,
    [string]$WorkspaceRoot = ""
)

$ErrorActionPreference = "Stop"

if (-not $WorkspaceRoot) {
    $WorkspaceRoot = (Get-Location).Path
} elseif (Test-Path -LiteralPath $WorkspaceRoot) {
    $WorkspaceRoot = (Resolve-Path -LiteralPath $WorkspaceRoot).Path
}

$resolvedSpec = if ([System.IO.Path]::IsPathRooted($SpecPath)) {
    $SpecPath
} else {
    Join-Path $WorkspaceRoot $SpecPath
}

$violations = New-Object System.Collections.Generic.List[string]
$acIds = New-Object System.Collections.Generic.List[string]
$openQuestionsCount = 0
$detectedTarget = $TargetProject.Trim()
$specSha = ""
$gate1File = ""

if (-not (Test-Path -LiteralPath $resolvedSpec)) {
    $violations.Add("Spec file not found: '$resolvedSpec'.")
} else {
    $resolvedSpec = (Resolve-Path -LiteralPath $resolvedSpec).Path
    $raw = Get-Content -LiteralPath $resolvedSpec -Raw -Encoding UTF8

    # 1. Extract and validate numbered AC-1..N acceptance criteria (bullet, numbered, or table)
    $acMatches = [regex]::Matches($raw, '(?m)^\s*(?:[-*]\s+|\d+\.\s+|\|\s*)?(?:\*\*)?AC-(\d+)(?:\*\*)?(?:\s*\([^)]*\))?(?:\*\*)?\s*(?::|\|)')
    $seenNums = New-Object System.Collections.Generic.HashSet[int]
    $nums = New-Object System.Collections.Generic.List[int]
    foreach ($m in $acMatches) {
        $n = [int]$m.Groups[1].Value
        $id = "AC-$n"
        if (-not $seenNums.Add($n)) {
            $violations.Add("Duplicate acceptance criterion identifier '$id'.")
        } else {
            $nums.Add($n)
            $acIds.Add($id)
        }
    }
    if ($nums.Count -eq 0) {
        $violations.Add("No numbered acceptance criteria (AC-1..N) found in spec.")
    } else {
        $sorted = @($nums | Sort-Object)
        for ($expected = 1; $expected -le $sorted.Count; $expected++) {
            if ($sorted[$expected - 1] -ne $expected) {
                $violations.Add("Acceptance criteria numbering is non-sequential: expected 'AC-$expected', found 'AC-$($sorted[$expected - 1])'.")
                break
            }
        }
    }

    # 2. Check for unresolved open questions (- [ ] checkboxes)
    $openMatches = [regex]::Matches($raw, '(?m)^\s*-\s*\[\s\]\s+.+$')
    $openQuestionsCount = $openMatches.Count
    if ($openQuestionsCount -gt 0) {
        $violations.Add("Spec contains $openQuestionsCount unresolved open question(s) ('- [ ]'). Resolve before Gate 1 approval.")
    }

    # 3. Validate Target Project
    if ([string]::IsNullOrWhiteSpace($detectedTarget)) {
        $tpMatch = [regex]::Match($raw, '(?m)^\s*-\s*\*\*Target Project\*\*\s*:\s*`?([^`\r\n(]+)`?')
        if ($tpMatch.Success) {
            $detectedTarget = $tpMatch.Groups[1].Value.Trim()
        }
    }
    if ([string]::IsNullOrWhiteSpace($detectedTarget) -or ($detectedTarget -match '<[^>]+>')) {
        $violations.Add("Target Project is missing or still a placeholder ('$detectedTarget').")
    }
}

$passed = ($violations.Count -eq 0)

if ($passed -and (-not $ValidateOnly)) {
    # Compute workspace-relative spec path for gate1-approved.json
    $relSpec = $SpecPath.Replace('\', '/')
    $normWs = $WorkspaceRoot.Replace('\', '/').TrimEnd('/')
    $normAbsSpec = $resolvedSpec.Replace('\', '/')
    if ($normAbsSpec.StartsWith($normWs + "/", [System.StringComparison]::OrdinalIgnoreCase)) {
        $relSpec = $normAbsSpec.Substring($normWs.Length + 1)
    }

    # Generate next sequential RUN-YYYYMMDD-NNN if RunId omitted
    $runsDir = Join-Path $WorkspaceRoot "factory\runs"
    if (-not (Test-Path -LiteralPath $runsDir)) {
        New-Item -ItemType Directory -Force -Path $runsDir | Out-Null
    }
    if ([string]::IsNullOrWhiteSpace($RunId)) {
        $datePrefix = "RUN-" + (Get-Date).ToUniversalTime().ToString("yyyyMMdd") + "-"
        $maxSeq = 0
        Get-ChildItem -LiteralPath $runsDir -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            if ($_.Name.StartsWith($datePrefix) -and ($_.Name.Substring($datePrefix.Length) -match '^\d+$')) {
                $val = [int]$_.Name.Substring($datePrefix.Length)
                if ($val -gt $maxSeq) { $maxSeq = $val }
            }
        }
        $RunId = $datePrefix + ($maxSeq + 1).ToString("D3")
    }

    $reserved = Join-Path $runsDir $RunId
    if ((Test-Path -LiteralPath (Join-Path $reserved "run-policy.json")) -or
        (Test-Path -LiteralPath (Join-Path $reserved "gate1-decision.json"))) {
        throw "Resume this policy run in its authenticated parent host."
    }
    $utcNow = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")

    # Update spec status & pending Gate 1 metadata before hashing
    $updated = $raw
    $updated = [regex]::Replace($updated, '(?m)^(\s*-\s*\*\*Status\*\*\s*:\s*).*$', '$1`gate1_approved`', 1)
    $updated = [regex]::Replace($updated, '(?m)^(\s*-\s*\*\*Approved By\*\*\s*:\s*)`?<Pending>`?\s*$', "`$1``$ApprovedBy``", 1)
    $updated = [regex]::Replace($updated, '(?m)^(\s*-\s*\*\*Approved At\*\*\s*:\s*)`?<Pending>`?\s*$', "`$1``$utcNow``", 1)
    $updated = [regex]::Replace($updated, '(?m)^(\s*-\s*\*\*Run ID\*\*\s*:\s*)`?<(?:Pending|RUN-YYYYMMDD-NNN)>`?\s*$', "`$1``$RunId``", 1)

    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($resolvedSpec, $updated, $utf8NoBom)

    # Compute SHA-256 of the finalized spec on disk
    $specSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $resolvedSpec).Hash.ToLowerInvariant()

    $runFolder = Join-Path $runsDir $RunId
    if (-not (Test-Path -LiteralPath $runFolder)) {
        New-Item -ItemType Directory -Force -Path $runFolder | Out-Null
    }
    $gate1File = Join-Path $runFolder "gate1-approved.json"
    $gate1Obj = [ordered]@{
        runId         = $RunId
        specPath      = $relSpec
        specSha256    = $specSha
        targetProject = $detectedTarget
        approvedAtUtc = $utcNow
        approvalMode  = "standard"
        decisionBasis = "human"
        approvedBy    = $ApprovedBy
    }
    [System.IO.File]::WriteAllText($gate1File, (($gate1Obj | ConvertTo-Json -Depth 4) + "`n"), $utf8NoBom)
} elseif ($passed -and (Test-Path -LiteralPath $resolvedSpec)) {
    $specSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $resolvedSpec).Hash.ToLowerInvariant()
}

$report = [ordered]@{
    status             = if ($passed) { "PASS" } else { "FAIL" }
    validateOnly       = [bool]$ValidateOnly
    specPath           = $SpecPath
    runId              = $RunId
    targetProject      = $detectedTarget
    specSha256         = $specSha
    acIds              = $acIds.ToArray()
    openQuestionsCount = $openQuestionsCount
    gate1File          = $gate1File
    violations         = $violations.ToArray()
}

Write-Output ($report | ConvertTo-Json -Depth 6)
if (-not $passed) {
    exit 1
}
exit 0
