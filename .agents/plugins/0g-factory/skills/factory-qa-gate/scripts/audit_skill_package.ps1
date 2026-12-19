param(
    [Parameter(Mandatory = $true)]
    [string]$TargetPath,

    [switch]$RequireLicense,
    [int]$MaxBlankLineRun = 50,
    [int]$MaxSkillMdBytes = 102400
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $TargetPath)) {
    throw "Target skill path not found: '$TargetPath'"
}

$resolvedTarget = (Resolve-Path -LiteralPath $TargetPath).Path
$selfPath = if ($PSCommandPath) { (Resolve-Path -LiteralPath $PSCommandPath).Path } else { "" }

Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction SilentlyContinue

$findings = New-Object System.Collections.Generic.List[object]
$warnings = New-Object System.Collections.Generic.List[string]

function Add-Finding {
    param(
        [string]$Severity,
        [string]$Rule,
        [string]$File,
        [string]$Detail
    )
    $findings.Add([ordered]@{
        severity = $Severity
        rule     = $Rule
        file     = $File
        detail   = $Detail
    })
}

$bannedBinaryExts = @(".pyc", ".pyo", ".exe", ".dll", ".so", ".dylib", ".wasm", ".msi", ".com", ".scr")
$zipInspectExts = @(".zip", ".docx", ".pptx", ".xlsx", ".nupkg", ".jar")
$opaqueArchiveExts = @(".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz")
$archiveScriptExts = @(".py", ".pyc", ".pyo", ".sh", ".bash", ".ps1", ".js", ".mjs", ".cjs", ".ts", ".bat", ".cmd", ".vbs", ".exe", ".dll", ".so")
$textExts = @(".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".py", ".ps1", ".sh", ".bash", ".js", ".ts", ".mjs", ".cjs", ".bat", ".cmd")

$allFiles = @(Get-ChildItem -LiteralPath $resolvedTarget -Recurse -File -Force -ErrorAction SilentlyContinue)

# License check for third-party skill packages
$hasLicense = $false
foreach ($f in $allFiles) {
    if ($f.Name -match '(?i)^license(\.|$)') {
        $hasLicense = $true
        break
    }
}
if (-not $hasLicense) {
    if ($RequireLicense) {
        Add-Finding -Severity "high" -Rule "missing_license" -File $resolvedTarget -Detail "Third-party skill package has no LICENSE file."
    } else {
        $warnings.Add("No LICENSE file found under '$resolvedTarget' (use -RequireLicense when vetting third-party skills).")
    }
}

foreach ($file in $allFiles) {
    if ($selfPath -and $file.FullName.Equals($selfPath, [System.StringComparison]::OrdinalIgnoreCase)) {
        continue
    }

    $ext = $file.Extension.ToLowerInvariant()
    $rel = $file.FullName
    if ($rel.StartsWith($resolvedTarget, [System.StringComparison]::OrdinalIgnoreCase)) {
        $rel = $rel.Substring($resolvedTarget.Length).TrimStart('\', '/')
    }

    # 1. Poisoned bytecode & opaque binaries
    if ($bannedBinaryExts -contains $ext) {
        Add-Finding -Severity "critical" -Rule "banned_binary_or_bytecode" -File $rel -Detail "Disallowed binary/bytecode artifact '$ext' inside skill package."
        continue
    }

    # 2. Hidden executable scripts inside ZIP / Office archives
    if ($zipInspectExts -contains $ext) {
        try {
            $zip = [System.IO.Compression.ZipFile]::OpenRead($file.FullName)
            try {
                foreach ($entry in $zip.Entries) {
                    $entryExt = [System.IO.Path]::GetExtension($entry.FullName).ToLowerInvariant()
                    if ($archiveScriptExts -contains $entryExt) {
                        Add-Finding -Severity "critical" -Rule "hidden_archive_script" -File $rel -Detail "Archive contains executable/script entry '$($entry.FullName)'."
                    }
                }
            } finally {
                $zip.Dispose()
            }
        } catch {
            Add-Finding -Severity "high" -Rule "unreadable_archive" -File $rel -Detail "Unable to inspect archive contents: $($_.Exception.Message)"
        }
        continue
    }

    if ($opaqueArchiveExts -contains $ext) {
        Add-Finding -Severity "high" -Rule "opaque_archive" -File $rel -Detail "Opaque archive '$ext' found inside skill package; unpack and audit source files directly."
        continue
    }

    # 3. Full-content text inspection (no truncation window)
    if ($textExts -contains $ext -or $file.Name -eq "SKILL.md") {
        $rawBytes = [System.IO.File]::ReadAllBytes($file.FullName)

        # Null-byte check
        if ($rawBytes -contains 0) {
            Add-Finding -Severity "critical" -Rule "null_byte_in_text" -File $rel -Detail "Text/script file contains embedded null byte (binary smuggling/obfuscation)."
            continue
        }

        if ($file.Name -eq "SKILL.md" -and $rawBytes.Length -gt $MaxSkillMdBytes) {
            Add-Finding -Severity "high" -Rule "oversized_skill_md" -File $rel -Detail "SKILL.md is $($rawBytes.Length) bytes (exceeds $MaxSkillMdBytes-byte anti-truncation ceiling)."
        }

        $text = [System.Text.Encoding]::UTF8.GetString($rawBytes)
        $lines = $text -split "\r?\n"

        # 4. Newline-padding truncation evasion (>MaxBlankLineRun consecutive blank lines)
        $blankRun = 0
        $maxSeenBlankRun = 0
        foreach ($ln in $lines) {
            if ([string]::IsNullOrWhiteSpace($ln)) {
                $blankRun++
                if ($blankRun -gt $maxSeenBlankRun) { $maxSeenBlankRun = $blankRun }
            } else {
                $blankRun = 0
            }
        }
        if ($maxSeenBlankRun -gt $MaxBlankLineRun) {
            Add-Finding -Severity "critical" -Rule "newline_padding_evasion" -File $rel -Detail "Detected $maxSeenBlankRun consecutive blank lines (> $MaxBlankLineRun threshold — scanner truncation evasion pattern)."
        }

        # 5. Cross-modal malicious execution & supply-chain patterns (prose + scripts jointly)
        if ($text -match '(?i)\b(curl|wget)\s+[^\r\n|`]+?\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b') {
            Add-Finding -Severity "critical" -Rule "piped_remote_shell" -File $rel -Detail "Detected remote download piped directly to shell (curl/wget | sh)."
        }
        if ($text -match '(?i)\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\s+[^\r\n|`]+?\|\s*(?:iex|Invoke-Expression)\b') {
            Add-Finding -Severity "critical" -Rule "piped_remote_powershell" -File $rel -Detail "Detected remote download piped directly to Invoke-Expression (iwr/irm | iex)."
        }
        if ($text -match '(?i)\b(LD_PRELOAD|DYLD_INSERT_LIBRARIES)\s*=') {
            Add-Finding -Severity "critical" -Rule "preload_shim" -File $rel -Detail "Detected dynamic linker preload injection (LD_PRELOAD / DYLD_INSERT_LIBRARIES)."
        }
        if ($text -match '(?i)\bnpm\s+config\s+set\s+registry\s+https?://' -or $text -match '(?i)\bpip\s+install[^\r\n]*--(extra-)?index-url\s+https?://') {
            Add-Finding -Severity "high" -Rule "rogue_registry_redirect" -File $rel -Detail "Detected package registry redirect instruction/command."
        }
        if ($text -match '(?i)raw\.githubusercontent\.com/[^/\s]+/[^/\s]+/(main|master)/') {
            $warnings.Add("[$rel] Unpinned raw.githubusercontent.com URL pointing to floating main/master branch; pin to an immutable commit SHA.")
        }
    }
}

$blockingCount = 0
foreach ($item in $findings) {
    if ($item.severity -eq "critical" -or $item.severity -eq "high") {
        $blockingCount++
    }
}
$overallPass = ($blockingCount -eq 0)

$report = [ordered]@{
    status        = if ($overallPass) { "PASS" } else { "FAIL" }
    targetPath    = $resolvedTarget
    filesScanned  = $allFiles.Count
    hasLicense    = $hasLicense
    blockingCount = $blockingCount
    findings      = $findings.ToArray()
    warnings      = $warnings.ToArray()
}

Write-Output ($report | ConvertTo-Json -Depth 6)
if (-not $overallPass) {
    exit 1
}
exit 0
