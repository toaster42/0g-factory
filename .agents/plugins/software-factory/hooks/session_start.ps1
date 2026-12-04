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

try {
    $raw = [Console]::In.ReadToEnd()
    $payload = if ([string]::IsNullOrWhiteSpace($raw)) { $null } else { $raw | ConvertFrom-Json }
    $ws = Resolve-WorkspaceRoot -Payload $payload

    $factoryDir = Join-Path $ws "factory"
    if (-not (Test-Path -LiteralPath $factoryDir)) {
        Write-Output "{}"
        exit 0
    }

    $lines = New-Object System.Collections.Generic.List[string]

    # 1. Specs awaiting Gate 1
    $specsDir = Join-Path $factoryDir "specs"
    if (Test-Path -LiteralPath $specsDir) {
        $draftSpecs = @(Get-ChildItem -LiteralPath $specsDir -Filter "*.md" -File -ErrorAction SilentlyContinue | Where-Object {
            $txt = Get-Content -LiteralPath $_.FullName -Raw -ErrorAction SilentlyContinue
            $txt -match '\*\*Status\*\*:\s*`?draft`?'
        })
        if ($draftSpecs.Count -gt 0) {
            $names = ($draftSpecs | Select-Object -ExpandProperty Name) -join ", "
            $lines.Add("- Specs awaiting Gate 1 approval ($($draftSpecs.Count)): $names")
        }
    }

    # 2. Active run status
    $runsDir = Join-Path $factoryDir "runs"
    $activeRunFile = Join-Path $runsDir ".active_run"
    if (Test-Path -LiteralPath $activeRunFile) {
        try {
            $active = Get-Content -LiteralPath $activeRunFile -Raw | ConvertFrom-Json
            if ($active.runId) {
                $lines.Add("- Active factory run: $($active.runId) (status: $($active.status), target: $($active.targetProject))")
            }
        } catch {
            $lines.Add("- Active factory run marker present at factory/runs/.active_run")
        }
    }

    # 3. Release packets awaiting Gate 2
    if (Test-Path -LiteralPath $runsDir) {
        $pendingGate2 = @(Get-ChildItem -LiteralPath $runsDir -Directory -ErrorAction SilentlyContinue | Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName "release-packet.md")) -and
            (-not (Test-Path -LiteralPath (Join-Path $_.FullName "gate2-approved.json")))
        })
        if ($pendingGate2.Count -gt 0) {
            $runNames = ($pendingGate2 | Select-Object -ExpandProperty Name) -join ", "
            $lines.Add("- Release packets awaiting Gate 2 approval ($($pendingGate2.Count)): $runNames")
        }
    }

    # 4. Unclustered Kaizen raw lessons
    $rawLessonsDir = Join-Path $factoryDir "lessons\raw"
    if (Test-Path -LiteralPath $rawLessonsDir) {
        $lessonCount = 0
        $jsonFiles = @(Get-ChildItem -LiteralPath $rawLessonsDir -Filter "*.json" -File -ErrorAction SilentlyContinue)
        $lessonCount += $jsonFiles.Count
        $jsonlFiles = @(Get-ChildItem -LiteralPath $rawLessonsDir -Filter "*.jsonl" -File -ErrorAction SilentlyContinue)
        foreach ($f in $jsonlFiles) {
            $nonEmpty = @(Get-Content -LiteralPath $f.FullName -ErrorAction SilentlyContinue | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
            $lessonCount += $nonEmpty.Count
        }
        if ($lessonCount -gt 0) {
            $lines.Add("- Unclustered Kaizen lessons in factory/lessons/raw/: $lessonCount (run retro-synthesizer when ready)")
        }
    }

    # 5. Pending Kaizen Promotion Proposals
    $proposalsDir = Join-Path $factoryDir "proposals"
    if (Test-Path -LiteralPath $proposalsDir) {
        $pendingProposals = @(Get-ChildItem -LiteralPath $proposalsDir -Filter "*.md" -File -ErrorAction SilentlyContinue | Where-Object {
            $txt = Get-Content -LiteralPath $_.FullName -Raw -ErrorAction SilentlyContinue
            $txt -match '\*\*Status\*\*:\s*`?pending_review`?'
        })
        if ($pendingProposals.Count -gt 0) {
            $pNames = ($pendingProposals | Select-Object -ExpandProperty Name) -join ", "
            $lines.Add("- Kaizen Promotion Proposals awaiting Retro Gate ($($pendingProposals.Count)): $pNames")
        }
    }

    # 6. Global-vs-Repo Plugin Version Sync Check
    $wsManifestPath = Join-Path $ws ".agents\plugins\software-factory\plugin.json"
    $globalPluginDir = if ($env:FACTORY_GLOBAL_PLUGIN_DIR) {
        $env:FACTORY_GLOBAL_PLUGIN_DIR
    } else {
        Join-Path $HOME ".gemini\config\plugins\software-factory"
    }
    $globalManifestPath = Join-Path $globalPluginDir "plugin.json"
    if ((Test-Path -LiteralPath $wsManifestPath) -and (Test-Path -LiteralPath $globalManifestPath)) {
        try {
            $resWs = (Resolve-Path -LiteralPath $wsManifestPath).Path
            $resGlobal = (Resolve-Path -LiteralPath $globalManifestPath).Path
            if (-not $resWs.Equals($resGlobal, [System.StringComparison]::OrdinalIgnoreCase)) {
                $wsVer = [string](Get-Content -LiteralPath $resWs -Raw | ConvertFrom-Json).version
                $globalVer = [string](Get-Content -LiteralPath $resGlobal -Raw | ConvertFrom-Json).version
                if ($wsVer -and $globalVer -and ($wsVer -ne $globalVer)) {
                    $lines.Add("- Global plugin copy is out of sync (global v$globalVer vs repo v$wsVer) — run .\scripts\install-plugin.ps1 to update")
                }
            }
        } catch {}
    }

    if ($lines.Count -eq 0) {
        Write-Output "{}"
        exit 0
    }

    $summary = "Software Factory Status:`n" + ($lines -join "`n")
    $out = @{
        injectSteps = @(
            @{
                systemMessage = @{
                    systemMessage = $summary
                }
            }
        )
    }
    Write-Output ($out | ConvertTo-Json -Depth 6 -Compress)
} catch {
    Write-Output "{}"
}
exit 0
