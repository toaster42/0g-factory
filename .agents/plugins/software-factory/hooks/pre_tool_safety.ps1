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

function Emit-Decision {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Decision,
        [string]$Reason = ""
    )
    $obj = [ordered]@{
        decision = $Decision
    }
    if (-not [string]::IsNullOrWhiteSpace($Reason)) {
        $obj.reason = $Reason
    }
    Write-Output ($obj | ConvertTo-Json -Depth 4 -Compress)
    exit 0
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
        Emit-Decision -Decision "ask" -Reason "Factory Safety Gate: Empty PreToolUse payload; deferring to standard confirmation."
    }
    $payload = $raw | ConvertFrom-Json
    $ws = Resolve-WorkspaceRoot -Payload $payload

    $toolName = ""
    if ($payload.toolCall -and $payload.toolCall.name) {
        $toolName = [string]$payload.toolCall.name
    }
    $argsObj = if ($payload.toolCall) { $payload.toolCall.args } else { $null }

    # 1. Command safety & Gate 2 release protection
    if ($toolName -eq "run_command" -and $argsObj -and $argsObj.CommandLine) {
        $cmd = [string]$argsObj.CommandLine
        $gitPrefix = '\bgit(?:\s+(?:-[Cc]\s+(?:"[^"]+"|''[^'']+''|\S+)|--git-dir(?:=|\s+)(?:"[^"]+"|''[^'']+''|\S+)|--work-tree(?:=|\s+)(?:"[^"]+"|''[^'']+''|\S+)))*\s+'

        # Hard-deny patterns: irreversible destructive operations & autonomous merges
        if ($cmd -match "(?i)${gitPrefix}push\b[^\r\n]*(\s--force\b|\s-f\b)" -and ($cmd -notmatch '(?i)--force-with-lease')) {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: Force-pushing without --force-with-lease is blocked. Use a feature branch and Gate 2 approval."
        }
        if ($cmd -match "(?i)${gitPrefix}push\b[^\r\n]*\b(main|master)\b") {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: Direct pushes to main/master are blocked. Push a feature branch and open a PR after Gate 2 approval."
        }
        if ($cmd -match "(?i)${gitPrefix}reset\s+--hard\b") {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: 'git reset --hard' is blocked to prevent silent work loss."
        }
        if ($cmd -match "(?i)${gitPrefix}clean\s+-[^\s]*f[^\s]*d[^\s]*x\b" -or $cmd -match "(?i)${gitPrefix}clean\s+-fdx\b") {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: 'git clean -fdx' is blocked to protect untracked artifacts and local state."
        }
        if ($cmd -match '(?i)\bgh\s+pr\s+merge\b') {
            Emit-Decision -Decision "deny" -Reason "Factory Gate 2: Merging PRs autonomously is blocked. Human approval and merge are required at Gate 2."
        }
        if ($cmd -match '(?i)\brm\s+-rf\s+(/|\*|\.\.)\b' -or $cmd -match '(?i)Remove-Item[^\r\n]*-Recurse[^\r\n]*-Force[^\r\n]*([A-Za-z]:\\["'']?(\s|$)|/\s*$)') {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: Destructive root/wildcard recursive deletion is blocked."
        }
        if ($cmd -match '(?i)\b(curl|wget)\s+[^\r\n|]+?\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b' -or $cmd -match '(?i)\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\s+[^\r\n|]+?\|\s*(?:iex|Invoke-Expression)\b' -or $cmd -match '(?i)\b(iex|Invoke-Expression)\s*\(\s*(?:New-Object\s+Net\.WebClient|\(?.*?(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm))') {
            Emit-Decision -Decision "deny" -Reason "Factory Supply-Chain Gate: Piped remote script execution (curl/wget | sh or iwr/irm | iex) is blocked."
        }

        # Force-ask patterns: external release, PR creation, package publishing, or package registry redirects
        if ($cmd -match '(?i)\b(gh\s+pr\s+create|gh\s+release\s+create|npm\s+publish|pnpm\s+publish|twine\s+upload|cargo\s+publish|docker\s+push)\b' -or $cmd -match "(?i)${gitPrefix}push\b") {
            Emit-Decision -Decision "force_ask" -Reason "Factory Gate 2: External publish, push, or PR creation requires explicit human confirmation."
        }
        if ($cmd -match '(?i)\bnpm\s+config\s+set\s+registry\b' -or $cmd -match '(?i)\bpip\s+install[^\r\n]*--(extra-)?index-url\b') {
            Emit-Decision -Decision "force_ask" -Reason "Factory Supply-Chain Gate: Overriding a package registry URL requires explicit human confirmation."
        }

        # Never silently auto-allow unsandboxed commands; preserve user approval prompt
        if ($argsObj.BypassSandbox -eq $true) {
            Emit-Decision -Decision "ask" -Reason "Command requests sandbox bypass; deferring to user permission policy."
        }

        Emit-Decision -Decision "allow"
    }

    # 2. Kaizen No-Silent-Self-Modification Guard on file write/edit tools
    $fileEditTools = @("write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content")
    if ($fileEditTools -contains $toolName) {
        $targetPath = Get-TargetFilePath -ArgsObj $argsObj
        if (-not [string]::IsNullOrWhiteSpace($targetPath)) {
            $normalizedTarget = $targetPath.ToLowerInvariant()
            $normalizedWs = $ws.Replace('/', '\').TrimEnd('\').ToLowerInvariant()
            $resolvedPluginRoot = if ($env:PLUGIN_ROOT -and (Test-Path -LiteralPath $env:PLUGIN_ROOT)) {
                (Resolve-Path -LiteralPath $env:PLUGIN_ROOT).Path
            } else {
                (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
            }
            $globalPluginRoot = $resolvedPluginRoot.Replace('/', '\').TrimEnd('\').ToLowerInvariant()
            $wsPluginRoot = (Join-Path $ws ".agents\plugins\software-factory").ToLowerInvariant()
            $activeRunFile = Join-Path $ws "factory\runs\.active_run"

            if (Test-Path -LiteralPath $activeRunFile) {
                $activeStatus = ""
                try {
                    $active = Get-Content -LiteralPath $activeRunFile -Raw | ConvertFrom-Json
                    $activeStatus = [string]$active.status
                } catch {
                    $activeStatus = "implementing"
                }

                if ($activeStatus -eq "implementing" -or $activeStatus -eq "verifying") {
                    $rootAgents = (Join-Path $ws "AGENTS.md").ToLowerInvariant()

                    $isPluginEdit = (
                        $normalizedTarget.StartsWith($wsPluginRoot + "\") -or ($normalizedTarget -eq $wsPluginRoot) -or
                        $normalizedTarget.StartsWith($globalPluginRoot + "\") -or ($normalizedTarget -eq $globalPluginRoot) -or
                        ($normalizedTarget -match '\\\.agents\\plugins\\software-factory(\\|$)') -or
                        ($normalizedTarget -match '\\\.gemini\\config\\plugins\\software-factory(\\|$)')
                    )
                    $isRootRuleEdit = ($normalizedTarget -eq $rootAgents) -or ($normalizedTarget -eq "agents.md")

                    if ($isPluginEdit -or $isRootRuleEdit) {
                        Emit-Decision -Decision "force_ask" -Reason "Kaizen Gate (No Silent Self-Modification): Direct edits to software-factory plugin files or root AGENTS.md during an active product run require explicit approval. Record a lesson in factory/lessons/raw/ or author a Promotion Proposal in factory/proposals/ instead."
                    }
                }
            }

            # Supply-chain guard: require explicit approval before writing binary/bytecode artifacts into .agents/ or plugin dir
            $targetsPluginOrAgents = (
                ($normalizedTarget -match '(^|\\)\.agents\\') -or
                $normalizedTarget.StartsWith($globalPluginRoot + "\")
            )
            if ($targetsPluginOrAgents -and ($normalizedTarget -match '\.(pyc|pyo|exe|dll|so|dylib|wasm)$')) {
                Emit-Decision -Decision "force_ask" -Reason "Factory Supply-Chain Gate: Writing binary or compiled bytecode artifacts into .agents/ or plugin directories requires explicit human confirmation."
            }

            # Preserve permission prompts for absolute writes outside workspace (except Antigravity brain artifacts)
            $isAbsolute = [System.IO.Path]::IsPathRooted($targetPath)
            $inWorkspace = $normalizedTarget.StartsWith($normalizedWs + "\") -or ($normalizedTarget -eq $normalizedWs)
            $inBrain = $normalizedTarget -match '\\\.gemini\\antigravity\\brain\\'
            if ($isAbsolute -and (-not $inWorkspace) -and (-not $inBrain)) {
                Emit-Decision -Decision "ask" -Reason "Write targets a path outside the active workspace; deferring to user permission policy."
            }
        }

        Emit-Decision -Decision "allow"
    }

    Emit-Decision -Decision "allow"
} catch {
    Emit-Decision -Decision "ask" -Reason "Factory Safety Gate encountered an internal error; deferring to standard confirmation."
}
exit 0
