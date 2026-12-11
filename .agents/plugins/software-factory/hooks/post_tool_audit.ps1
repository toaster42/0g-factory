$ErrorActionPreference = "Stop"

function Resolve-WorkspaceRoot {
    param($Payload)
    if ($Payload -and $Payload.cwd -and (Test-Path -LiteralPath $Payload.cwd)) {
        return $Payload.cwd
    }
    if ($Payload -and $Payload.workspacePaths -and $Payload.workspacePaths.Count -gt 0 -and (Test-Path -LiteralPath $Payload.workspacePaths[0])) {
        return $Payload.workspacePaths[0]
    }
    return (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
}

function Append-Utf8Line {
    param(
        [string]$FilePath,
        [string]$Line
    )
    $parent = Split-Path -Parent $FilePath
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::AppendAllText($FilePath, $Line + "`n", $utf8NoBom)
}

function Get-TargetFilePath {
    param($ArgsObj)
    if (-not $ArgsObj) { return "" }
    foreach ($prop in @("Path", "TargetFile", "AbsolutePath", "file_path")) {
        $val = $ArgsObj.$prop
        if ($val -and (-not [string]::IsNullOrWhiteSpace([string]$val))) {
            return ([string]$val).Replace('/', '\')
        }
    }
    return ""
}

try {
    $raw = [Console]::In.ReadToEnd()
    if ([string]::IsNullOrWhiteSpace($raw)) {
        Write-Output "{}"
        exit 0
    }
    $payload = $raw | ConvertFrom-Json
    $ws = Resolve-WorkspaceRoot -Payload $payload

    $runsDir = Join-Path $ws "factory\runs"
    $hasFactoryRuns = Test-Path -LiteralPath $runsDir

    $utcNow = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $toolName = if ($payload.toolCall -and $payload.toolCall.name) { [string]$payload.toolCall.name } else { "unknown" }
    $convId = if ($payload.conversationId) { [string]$payload.conversationId } else { "unknown" }
    $stepIdx = if ($null -ne $payload.stepIdx) { [int]$payload.stepIdx } else { -1 }
    $errText = if ($payload.error) { [string]$payload.error } else { "" }

    $fileEditTools = @("write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content")
    $fileReadTools = @("read_file", "view_file")
    $targetPath = if ($payload.toolCall) { Get-TargetFilePath -ArgsObj $payload.toolCall.args } else { "" }

    # Fast path for file reads: only log SKILL.md activation telemetry (avoid bloating audit.jsonl with routine reads)
    $skillLoaded = ""
    if ($fileReadTools -contains $toolName) {
        if (-not [string]::IsNullOrWhiteSpace($targetPath)) {
            $normRead = $targetPath.Replace('\', '/')
            if ($normRead -match '(?i)/skills/([^/]+)/SKILL\.md$') {
                $skillLoaded = $matches[1]
            }
        }
        if ([string]::IsNullOrWhiteSpace($skillLoaded) -and [string]::IsNullOrWhiteSpace($errText)) {
            Write-Output "{}"
            exit 0
        }
    }

    # Global skill telemetry mirror when running in non-factory workspaces (if PLUGIN_DATA is provided)
    if ((-not $hasFactoryRuns) -and (-not [string]::IsNullOrWhiteSpace($skillLoaded)) -and $env:PLUGIN_DATA) {
        $globalRec = [ordered]@{
            timestampUtc   = $utcNow
            conversationId = $convId
            workspace      = $ws
            tool           = $toolName
            skillLoaded    = $skillLoaded
        }
        Append-Utf8Line -FilePath (Join-Path $env:PLUGIN_DATA "skill-telemetry.jsonl") -Line ($globalRec | ConvertTo-Json -Depth 4 -Compress)
    }

    if (-not $hasFactoryRuns) {
        Write-Output "{}"
        exit 0
    }

    # Check active run marker first so product-edit detection works for single-workspace targeting ("." or an optional workspace subdirectory)
    $activeRunId = $null
    $activeTargetProject = ""
    $activeRunFile = Join-Path $runsDir ".active_run"
    if (Test-Path -LiteralPath $activeRunFile) {
        try {
            $active = Get-Content -LiteralPath $activeRunFile -Raw | ConvertFrom-Json
            if ($active.runId) { $activeRunId = [string]$active.runId }
            if ($active.targetProject) { $activeTargetProject = ([string]$active.targetProject).Replace('/', '\').Trim() }
        } catch {}
    }

    $editedProject = $false
    if (($fileEditTools -contains $toolName) -and (-not [string]::IsNullOrWhiteSpace($targetPath))) {
        $normalizedTarget = $targetPath.Replace('/', '\').Trim()
        $editedLower = $normalizedTarget.ToLowerInvariant()
        $wsLower = $ws.Replace('/', '\').TrimEnd('\').ToLowerInvariant()

        # Resolve workspace-relative path if target lies inside workspace
        $relPath = ""
        if ([System.IO.Path]::IsPathRooted($normalizedTarget)) {
            if ($editedLower.StartsWith($wsLower + "\")) {
                $relPath = $editedLower.Substring($wsLower.Length + 1)
            }
        } else {
            $relPath = ($editedLower -replace '^(?:\.\\)+', '').TrimStart('\')
            if ($relPath -eq ".") { $relPath = "" }
        }

        if (-not [string]::IsNullOrWhiteSpace($relPath)) {
            $isFactoryMeta = (
                $relPath.StartsWith("factory\") -or ($relPath -eq "factory") -or
                $relPath.StartsWith(".agents\") -or ($relPath -eq ".agents") -or
                $relPath.StartsWith(".git\") -or ($relPath -eq ".git")
            )
            if (-not $isFactoryMeta) {
                $normActiveTarget = ($activeTargetProject -replace '^(?:\.\\)+', '').Trim('\').ToLowerInvariant()
                if ($normActiveTarget -eq ".") { $normActiveTarget = "" }
                if ($activeRunId -and ([string]::IsNullOrWhiteSpace($normActiveTarget))) {
                    # Single-repo workspace (targetProject = "."): any non-factory/non-.agents workspace file edit marks dirty
                    $editedProject = $true
                } elseif (-not [string]::IsNullOrWhiteSpace($normActiveTarget)) {
                    if ($relPath.StartsWith($normActiveTarget + "\") -or ($relPath -eq $normActiveTarget)) {
                        $editedProject = $true
                    }
                }
            }
        }
    }

    # 1. Append compact audit record
    $auditRecord = [ordered]@{
        timestampUtc   = $utcNow
        conversationId = $convId
        stepIdx        = $stepIdx
        tool           = $toolName
        editedProject  = $editedProject
        hasError       = (-not [string]::IsNullOrWhiteSpace($errText))
    }
    if (-not [string]::IsNullOrWhiteSpace($skillLoaded)) {
        $auditRecord.skillLoaded = $skillLoaded
    }
    if (-not [string]::IsNullOrWhiteSpace($errText)) {
        $auditRecord.errorPreview = if ($errText.Length -gt 240) { $errText.Substring(0, 240) } else { $errText }
    }
    Append-Utf8Line -FilePath (Join-Path $runsDir "audit.jsonl") -Line ($auditRecord | ConvertTo-Json -Depth 4 -Compress)

    # 2. Mark dirty timestamp when product source is edited during an active run
    if ($activeRunId -and $editedProject) {
        $runFolder = Join-Path $runsDir $activeRunId
        if (-not (Test-Path -LiteralPath $runFolder)) {
            New-Item -ItemType Directory -Force -Path $runFolder | Out-Null
        }
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText((Join-Path $runFolder ".last_edit_utc"), $utcNow, $utf8NoBom)
    }

    # 3. Hook-assisted Kaizen failure tracker (log tool errors to detect retry loops; skip intentional PreToolUse blocks)
    if ((-not [string]::IsNullOrWhiteSpace($errText)) -and ($errText -notmatch '(?i)denied by pre-tool hook')) {
        $failureRecord = [ordered]@{
            timestampUtc   = $utcNow
            conversationId = $convId
            stepIdx        = $stepIdx
            tool           = $toolName
            error          = if ($errText.Length -gt 400) { $errText.Substring(0, 400) } else { $errText }
        }
        if ($activeRunId) {
            $failPath = Join-Path (Join-Path $runsDir $activeRunId) "tool-failures.jsonl"
        } else {
            $safeConv = ($convId -replace '[^a-zA-Z0-9\-_]', '_')
            $failPath = Join-Path $runsDir ".session-failures-$safeConv.jsonl"
        }
        Append-Utf8Line -FilePath $failPath -Line ($failureRecord | ConvertTo-Json -Depth 4 -Compress)
    }

    Write-Output "{}"
} catch {
    Write-Output "{}"
}
exit 0
