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

function Emit-StopDecision {
    param(
        [string]$Decision,
        [string]$Reason = ""
    )
    $obj = @{ decision = $Decision }
    if (-not [string]::IsNullOrWhiteSpace($Reason)) {
        $obj.reason = $Reason
    }
    Write-Output ($obj | ConvertTo-Json -Depth 4 -Compress)
    exit 0
}

try {
    $raw = [Console]::In.ReadToEnd()
    if ([string]::IsNullOrWhiteSpace($raw)) {
        Emit-StopDecision -Decision "stop"
    }
    $payload = $raw | ConvertFrom-Json
    $ws = Resolve-WorkspaceRoot -Payload $payload

    # Loop prevention: never re-prompt if continuationActive is already true or termination wasn't normal completion
    if ($payload.continuationActive -eq $true) {
        Emit-StopDecision -Decision "stop"
    }
    if ($payload.terminationReason -and ([string]$payload.terminationReason) -ne "NO_TOOL_CALL") {
        Emit-StopDecision -Decision "stop"
    }

    $runsDir = Join-Path $ws "factory\runs"
    if (-not (Test-Path -LiteralPath $runsDir)) {
        Emit-StopDecision -Decision "stop"
    }

    $activeRunFile = Join-Path $runsDir ".active_run"
    $activeRunId = $null
    $activeStatus = ""
    $ownerConvId = ""
    if (Test-Path -LiteralPath $activeRunFile) {
        try {
            $active = Get-Content -LiteralPath $activeRunFile -Raw | ConvertFrom-Json
            $activeRunId = [string]$active.runId
            $activeStatus = [string]$active.status
            if ($active.ownerConversationId) {
                $ownerConvId = [string]$active.ownerConversationId
            }
        } catch {}
    }

    $convId = if ($payload.conversationId) { [string]$payload.conversationId } else { "unknown" }

    # Determine whether this conversation owns the active run (or actually edited workspace product files)
    $isRunOwner = $false
    if ($activeRunId) {
        if (-not [string]::IsNullOrWhiteSpace($ownerConvId)) {
            $isRunOwner = ($convId -eq $ownerConvId)
        } else {
            # Fallback when ownerConversationId wasn't recorded: check if this conversation edited product files
            $auditFile = Join-Path $runsDir "audit.jsonl"
            if (Test-Path -LiteralPath $auditFile) {
                $convEdited = Get-Content -LiteralPath $auditFile -ErrorAction SilentlyContinue | Where-Object {
                    $_ -match ([regex]::Escape("`"conversationId`":`"$convId`"")) -and ($_ -match '"editedProject"\s*:\s*true')
                } | Select-Object -First 1
                $isRunOwner = ($null -ne $convEdited)
            } else {
                # No audit file yet (e.g. direct unit test): preserve check when active run exists
                $isRunOwner = $true
            }
        }
    }

    # Check 1: Verification freshness gate for active implementation runs (scoped to run owner/editor)
    if ($activeRunId -and $activeStatus -eq "implementing" -and $isRunOwner) {
        $runFolder = Join-Path $runsDir $activeRunId
        $lastEditFile = Join-Path $runFolder ".last_edit_utc"
        $receiptFile = Join-Path $runFolder "verification-passed.json"

        # Allow a coordinator conversation to yield cleanly while a background run_workflow it launched is executing
        $waitingOnWorkflow = $false
        $auditFile = Join-Path $runsDir "audit.jsonl"
        if (Test-Path -LiteralPath $auditFile) {
            $convEntries = @(Get-Content -LiteralPath $auditFile -ErrorAction SilentlyContinue | Where-Object {
                $_ -match ([regex]::Escape("`"conversationId`":`"$convId`""))
            })
            $lastWorkflowIdx = -1
            $lastProjectEditIdx = -1
            for ($i = 0; $i -lt $convEntries.Count; $i++) {
                if ($convEntries[$i] -match '"tool"\s*:\s*"run_workflow"') {
                    $lastWorkflowIdx = $i
                }
                if ($convEntries[$i] -match '"editedProject"\s*:\s*true') {
                    $lastProjectEditIdx = $i
                }
            }
            if ($lastWorkflowIdx -ge 0 -and $lastWorkflowIdx -gt $lastProjectEditIdx) {
                $waitingOnWorkflow = $true
            }
        }
        if ((-not $waitingOnWorkflow) -and (Test-Path -LiteralPath (Join-Path $runFolder "task-graph.json")) -and ($active -and $active.updatedAtUtc)) {
            $waitingOnWorkflow = $true
        }

        if ((-not $waitingOnWorkflow) -and (Test-Path -LiteralPath $lastEditFile)) {
            if (-not (Test-Path -LiteralPath $receiptFile)) {
                Emit-StopDecision -Decision "continue" -Reason "Factory Stop Gate: Product source code was modified during active run '$activeRunId', but factory/runs/$activeRunId/verification-passed.json does not exist. Run stack verification commands and record verification-passed.json before concluding."
            }

            $editTimeStr = (Get-Content -LiteralPath $lastEditFile -Raw).Trim()
            $editTime = [DateTime]::Parse($editTimeStr, $null, [System.Globalization.DateTimeStyles]::RoundtripKind)
            $receiptWriteTime = (Get-Item -LiteralPath $receiptFile).LastWriteTimeUtc

            if ($receiptWriteTime -lt $editTime) {
                Emit-StopDecision -Decision "continue" -Reason "Factory Stop Gate: Product source files were edited after verification-passed.json was written for run '$activeRunId'. Re-run verification and update factory/runs/$activeRunId/verification-passed.json before concluding."
            }
        }
    }

    # Check 2: One-shot Kaizen capture reminder if >= 2 tool failures occurred without a recorded lesson
    $safeConv = ($convId -replace '[^a-zA-Z0-9\-_]', '_')
    $failPath = if ($activeRunId -and $isRunOwner) {
        Join-Path (Join-Path $runsDir $activeRunId) "tool-failures.jsonl"
    } else {
        Join-Path $runsDir ".session-failures-$safeConv.jsonl"
    }

    if (Test-Path -LiteralPath $failPath) {
        $failLines = @(Get-Content -LiteralPath $failPath -ErrorAction SilentlyContinue | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
        $ackPath = Join-Path $runsDir ".kaizen-reminded-$safeConv.json"
        $acknowledgedCount = 0
        if (Test-Path -LiteralPath $ackPath) {
            try {
                $ackObj = Get-Content -LiteralPath $ackPath -Raw | ConvertFrom-Json
                if ($null -ne $ackObj.acknowledgedCount) {
                    $acknowledgedCount = [int]$ackObj.acknowledgedCount
                }
            } catch {
                $acknowledgedCount = 0
            }
        }

        if ($failLines.Count -ge 2 -and $failLines.Count -gt $acknowledgedCount) {
            $failTime = (Get-Item -LiteralPath $failPath).LastWriteTimeUtc
            $rawLessonsDir = Join-Path $ws "factory\lessons\raw"
            $hasRecentLesson = $false

            if (Test-Path -LiteralPath $rawLessonsDir) {
                $recentFiles = @(Get-ChildItem -LiteralPath $rawLessonsDir -File -ErrorAction SilentlyContinue | Where-Object {
                    ($_.Name -ne ".gitkeep") -and ($_.LastWriteTimeUtc -ge $failTime.AddMinutes(-10))
                })
                if ($recentFiles.Count -gt 0) {
                    $hasRecentLesson = $true
                }
            }

            if (-not $hasRecentLesson) {
                try {
                    $ackPayload = [ordered]@{
                        acknowledgedCount = $failLines.Count
                        updatedAtUtc      = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
                    }
                    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
                    [System.IO.File]::WriteAllText($ackPath, (($ackPayload | ConvertTo-Json -Depth 4 -Compress) + "`n"), $utf8NoBom)
                } catch {}
                Emit-StopDecision -Decision "continue" -Reason "Kaizen Capture Reminder: $($failLines.Count) tool failures were logged during this run/turn. If you hit a non-obvious constraint, OS quirk, or retry loop, record a concise structured lesson via the record-lesson skill (append_lesson.ps1) — or briefly note if the errors were purely transient."
            }
        }
    }

    Emit-StopDecision -Decision "stop"
} catch {
    Emit-StopDecision -Decision "stop"
}
exit 0
