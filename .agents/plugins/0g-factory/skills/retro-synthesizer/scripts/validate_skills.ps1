param(
    [string]$SkillsRoot = "",
    [int]$MaxDescriptionChars = 1024,
    [int]$WarnTokens = 2500,
    [int]$MaxTokens = 4500,
    [int]$WarnLines = 300,
    [int]$MaxLines = 500,
    [int]$CatalogWarnCount = 12,
    [int]$CatalogFailCount = 18,
    [switch]$AllowLargeCatalog
)

$ErrorActionPreference = "Stop"

if (-not $SkillsRoot) {
    $SkillsRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
} elseif (Test-Path -LiteralPath $SkillsRoot) {
    $SkillsRoot = (Resolve-Path -LiteralPath $SkillsRoot).Path
} else {
    throw "Skills root directory not found: '$SkillsRoot'"
}

$skillDirs = @(Get-ChildItem -LiteralPath $SkillsRoot -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
$entries = @()
$warnings = New-Object System.Collections.Generic.List[string]
$violations = New-Object System.Collections.Generic.List[string]

function Parse-SkillFrontmatter {
    param([string]$RawText)
    $result = [ordered]@{
        valid       = $false
        name        = ""
        description = ""
        body        = $RawText
    }
    $m = [regex]::Match($RawText, '(?s)\A---\r?\n(.*?)\r?\n---\r?\n?(.*)\z')
    if (-not $m.Success) {
        return $result
    }
    $fm = $m.Groups[1].Value
    $result.body = $m.Groups[2].Value
    $result.valid = $true

    $nameMatch = [regex]::Match($fm, '(?m)^\s*name\s*:\s*(.+?)\s*$')
    if ($nameMatch.Success) {
        $result.name = $nameMatch.Groups[1].Value.Trim().Trim('"').Trim("'")
    }

    # Support single-line or YAML folded/literal block scalar (>-, >, |-, |) for description
    $fmLines = $fm -split "\r?\n"
    for ($i = 0; $i -lt $fmLines.Count; $i++) {
        $line = $fmLines[$i]
        if ($line -match '^\s*description\s*:\s*(.*)$') {
            $rest = $matches[1].Trim()
            if ($rest -in @('>-', '>', '|-', '|')) {
                $descParts = New-Object System.Collections.Generic.List[string]
                for ($j = $i + 1; $j -lt $fmLines.Count; $j++) {
                    if ($fmLines[$j] -match '^\s+\S' -or $fmLines[$j] -match '^\s*$') {
                        $trimmed = $fmLines[$j].Trim()
                        if ($trimmed) { $descParts.Add($trimmed) }
                    } else {
                        break
                    }
                }
                $result.description = ($descParts -join ' ').Trim()
            } else {
                $result.description = $rest.Trim('"').Trim("'")
            }
            break
        }
    }

    return $result
}

foreach ($dir in $skillDirs) {
    $skillMd = Join-Path $dir.FullName "SKILL.md"
    if (-not (Test-Path -LiteralPath $skillMd)) {
        $violations.Add("Skill directory '$($dir.Name)' is missing required SKILL.md.")
        continue
    }

    $item = Get-Item -LiteralPath $skillMd
    $raw = Get-Content -LiteralPath $skillMd -Raw -Encoding UTF8
    $bytes = [int]$item.Length
    $lines = @(($raw -split "\r?\n")).Count
    $estTokens = [int][Math]::Ceiling($bytes / 3.5)

    $fm = Parse-SkillFrontmatter -RawText $raw
    $skillViolations = New-Object System.Collections.Generic.List[string]
    $skillWarnings = New-Object System.Collections.Generic.List[string]

    if (-not $fm.valid) {
        $skillViolations.Add("Missing or malformed YAML frontmatter ('---' delimiters).")
    } else {
        if ([string]::IsNullOrWhiteSpace($fm.name)) {
            $skillViolations.Add("Missing required frontmatter field 'name'.")
        } else {
            if ($fm.name -cne $dir.Name) {
                $skillViolations.Add("Frontmatter name '$($fm.name)' does not match directory name '$($dir.Name)'.")
            }
            if ($fm.name -notmatch '^[a-z0-9]+(-[a-z0-9]+)*$') {
                $skillViolations.Add("Skill name '$($fm.name)' must be lowercase kebab-case.")
            }
        }

        if ([string]::IsNullOrWhiteSpace($fm.description)) {
            $skillViolations.Add("Missing required frontmatter field 'description'.")
        } else {
            if ($fm.description.Length -gt $MaxDescriptionChars) {
                $skillViolations.Add("Description length ($($fm.description.Length) chars) exceeds $MaxDescriptionChars-char limit.")
            }
            if ($fm.description -notmatch '(?i)\b(use when|use for|trigger)\b') {
                $skillWarnings.Add("Description lacks imperative trigger phrasing ('Use when...').")
            }
            if ($fm.description -notmatch "(?i)(don't use|do not use|not for|never use)") {
                $skillWarnings.Add("Description lacks explicit negative boundary ('Don't use for...').")
            }
        }
    }

    # Size & attention-cliff budgets
    if ($lines -gt $MaxLines) {
        $skillViolations.Add("Line count ($lines) exceeds hard limit of $MaxLines lines.")
    } elseif ($lines -gt $WarnLines) {
        $skillWarnings.Add("Line count ($lines) exceeds compact warning threshold ($WarnLines lines).")
    }

    if ($estTokens -gt $MaxTokens) {
        $skillViolations.Add("Estimated tokens ($estTokens) exceeds hard cap of $MaxTokens tokens (5,000-token compaction cliff).")
    } elseif ($estTokens -gt $WarnTokens) {
        $skillWarnings.Add("Estimated tokens ($estTokens) exceeds compact/standard sweet-spot threshold ($WarnTokens tokens).")
    }

    # Check redundant raw-slug H1 heading
    $h1Match = [regex]::Match($fm.body, '(?m)^#\s+(.+?)\s*$')
    if ($h1Match.Success -and ($h1Match.Groups[1].Value.Trim() -eq $dir.Name)) {
        $skillWarnings.Add("H1 heading duplicates raw kebab-case skill name '$($dir.Name)'.")
    }

    # Validate relative markdown links & 1-level-deep references/scripts hygiene
    $linkMatches = [regex]::Matches($fm.body, '\[[^\]]+\]\(([^)]+)\)')
    foreach ($lm in $linkMatches) {
        $href = $lm.Groups[1].Value.Trim()
        if ($href -match '^(?i)(https?://|mailto:|file://|#)') { continue }
        $cleanHref = ($href -split '#')[0].Split('?')[0].Trim()
        if ([string]::IsNullOrWhiteSpace($cleanHref)) { continue }

        $resolvedTarget = Join-Path $dir.FullName ($cleanHref.Replace('/', '\'))
        if (-not (Test-Path -LiteralPath $resolvedTarget)) {
            $skillViolations.Add("Broken relative link '$href' (resolved target does not exist).")
        } else {
            # Check progressive disclosure depth inside this skill folder (references/<file>, scripts/<file>)
            $normHref = $cleanHref.Replace('\', '/') -replace '^\./', ''
            if ($normHref -match '^(references|scripts|assets)/(.+)$') {
                $subPath = $matches[2]
                if ($subPath -match '/') {
                    $skillWarnings.Add("Link '$href' is nested deeper than one subdirectory level inside skill folder.")
                }
            }
        }
    }

    foreach ($v in $skillViolations) { $violations.Add("[$($dir.Name)] $v") }
    foreach ($w in $skillWarnings) { $warnings.Add("[$($dir.Name)] $w") }

    $entries += [ordered]@{
        name             = $dir.Name
        path             = $skillMd
        lines            = $lines
        bytes            = $bytes
        estimatedTokens  = $estTokens
        descriptionChars = $fm.description.Length
        hasTrigger       = ($fm.description -match '(?i)\b(use when|use for|trigger)\b')
        hasNegBoundary   = ($fm.description -match "(?i)(don't use|do not use|not for|never use)")
        warnings         = @($skillWarnings)
        violations       = @($skillViolations)
        status           = if ($skillViolations.Count -eq 0) { "PASS" } else { "FAIL" }
    }
}

$catalogStatus = "PASS"
if ($skillDirs.Count -ge $CatalogFailCount) {
    if ($AllowLargeCatalog) {
        $catalogStatus = "WARN"
        $warnings.Add("Skill catalog has $($skillDirs.Count) skills (>= $CatalogFailCount); two-level routing is required (-AllowLargeCatalog specified).")
    } else {
        $catalogStatus = "FAIL"
        $violations.Add("Skill catalog has $($skillDirs.Count) skills (>= $CatalogFailCount). Consolidate into references/ or adopt two-level routing to avoid semantic confusability.")
    }
} elseif ($skillDirs.Count -ge $CatalogWarnCount) {
    $catalogStatus = "WARN"
    $warnings.Add("Skill catalog has $($skillDirs.Count) skills (>= $CatalogWarnCount warning threshold). Prefer references/ over adding new skills.")
}

$overallPass = ($violations.Count -eq 0)
$report = [ordered]@{
    status        = if ($overallPass) { "PASS" } else { "FAIL" }
    skillsRoot    = $SkillsRoot
    skillCount    = $skillDirs.Count
    catalogStatus = $catalogStatus
    limits        = [ordered]@{
        maxDescriptionChars = $MaxDescriptionChars
        warnTokens          = $WarnTokens
        maxTokens           = $MaxTokens
        warnLines           = $WarnLines
        maxLines            = $MaxLines
        catalogWarnCount    = $CatalogWarnCount
        catalogFailCount    = $CatalogFailCount
    }
    skills        = $entries
    warnings      = @($warnings)
    violations    = @($violations)
}

Write-Output ($report | ConvertTo-Json -Depth 6)
if (-not $overallPass) {
    exit 1
}
exit 0
