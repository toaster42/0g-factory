$ErrorActionPreference = "Stop"

$script:GitValueFlags = @("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env", "--attr-source", "--super-prefix")
$script:GitBoolFlags = @("--no-pager", "--paginate", "-p", "-P", "--bare", "--no-replace-objects", "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs", "--icase-pathspecs", "--no-optional-locks", "--no-advice", "--no-lazy-fetch", "-v", "--version", "-h", "--help")

function Test-IsWindowsHost {
    return ($env:OS -eq "Windows_NT") -or ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT)
}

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

function Resolve-GrantsDir {
    if (-not [string]::IsNullOrWhiteSpace($env:FACTORY_GRANTS_DIR)) {
        return [System.IO.Path]::GetFullPath($env:FACTORY_GRANTS_DIR)
    }
    if (Test-IsWindowsHost) {
        if (-not [string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
            return [System.IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA "0g-factory\grants"))
        }
        $homeDir = if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) { $env:USERPROFILE } else { $HOME }
        return [System.IO.Path]::GetFullPath((Join-Path $homeDir ".local\state\0g-factory\grants"))
    }
    $xdg = if (-not [string]::IsNullOrWhiteSpace($env:XDG_STATE_HOME)) { $env:XDG_STATE_HOME } else { Join-Path $HOME ".local/state" }
    return [System.IO.Path]::GetFullPath((Join-Path $xdg "0g-factory/grants"))
}

function Test-IsStrictAbsolutePath {
    param([string]$PathIn)
    if ([string]::IsNullOrWhiteSpace($PathIn)) { return $false }
    $s = $PathIn.Trim()
    if (Test-IsWindowsHost) {
        return ($s -match '^[A-Za-z]:[/\\]') -or ($s -match '^\\\\[^\\]+\\[^\\]+')
    }
    return $s.StartsWith("/")
}

function Strip-WinExtendedPrefix {
    param([string]$PathIn)
    if ($PathIn.StartsWith("//?/UNC/")) { return "//" + $PathIn.Substring(8) }
    if ($PathIn.StartsWith("\\?\UNC\")) { return "\\" + $PathIn.Substring(8) }
    if ($PathIn.StartsWith("//?/") -or $PathIn.StartsWith("\\?\")) { return $PathIn.Substring(4) }
    return $PathIn
}

function Normalize-PathKey {
    param([string]$PathIn, [string]$BasePath = "")
    if ([string]::IsNullOrWhiteSpace($PathIn)) { return "" }
    $p = Strip-WinExtendedPrefix -PathIn $PathIn.Trim()
    if (-not [string]::IsNullOrWhiteSpace($BasePath) -and (-not (Test-IsStrictAbsolutePath -PathIn $p))) {
        $p = Join-Path $BasePath $p
    }
    try {
        $p = [System.IO.Path]::GetFullPath($p)
    } catch {}
    $p = (Strip-WinExtendedPrefix -PathIn $p).Replace('\', '/')
    # Resolve reparse points (symlinks / NTFS junctions) on ALL ancestor segments (bounded hops)
    if (Test-IsWindowsHost) {
        try {
            $cur = $p.Replace('/', '\')
            for ($hop = 0; $hop -lt 8; $hop++) {
                $changed = $false
                $tailParts = New-Object System.Collections.Generic.List[string]
                $probe = $cur
                while ($probe) {
                    if (Test-Path -LiteralPath $probe) {
                        $item = Get-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
                        if ($item -and ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -and $item.Target) {
                            $tgt = if ($item.Target -is [array]) { [string]$item.Target[0] } else { [string]$item.Target }
                            if ($tgt) {
                                if (-not (Test-IsStrictAbsolutePath -PathIn $tgt)) {
                                    $tgt = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetDirectoryName($probe)) $tgt))
                                }
                                $cur = if ($tailParts.Count -gt 0) { Join-Path $tgt ($tailParts -join '\') } else { $tgt }
                                $cur = [System.IO.Path]::GetFullPath($cur)
                                $changed = $true
                                break
                            }
                        }
                    }
                    $parent = [System.IO.Path]::GetDirectoryName($probe)
                    if ([string]::IsNullOrWhiteSpace($parent) -or $parent -eq $probe) { break }
                    $leaf = [System.IO.Path]::GetFileName($probe)
                    if ($leaf) { $tailParts.Insert(0, $leaf) }
                    $probe = $parent
                }
                if (-not $changed) { break }
            }
            $p = (Strip-WinExtendedPrefix -PathIn ([System.IO.Path]::GetFullPath($cur))).Replace('\', '/')
        } catch {}
    }
    $segs = $p.Split('/') | ForEach-Object {
        if ((Test-IsWindowsHost) -and $_ -ne "" -and $_ -ne "." -and $_ -ne "..") {
            $_.TrimEnd(' ', '.')
        } else {
            $_
        }
    }
    return ($segs -join '/').TrimEnd('/').ToLowerInvariant()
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

function Test-IsGrantsPath {
    param([string]$TargetPath, [string]$WsPath = "")
    $normTarget = Normalize-PathKey -PathIn $TargetPath -BasePath $WsPath
    if ($normTarget -match '(?i)(^|/)0g-factory/grants(/|$)') {
        return $true
    }
    $rawNorm = (Strip-WinExtendedPrefix -PathIn $TargetPath).Replace('\', '/').ToLowerInvariant()
    if ($rawNorm -match '(?i)(^|/)0g-factory/grants(/|$)') {
        return $true
    }
    if (-not [string]::IsNullOrWhiteSpace($env:FACTORY_GRANTS_DIR)) {
        $normEnv = Normalize-PathKey -PathIn $env:FACTORY_GRANTS_DIR
        if ($normTarget -eq $normEnv -or $normTarget.StartsWith($normEnv + "/")) {
            return $true
        }
    }
    try {
        $defaultNorm = Normalize-PathKey -PathIn (Resolve-GrantsDir)
        if ($normTarget -eq $defaultNorm -or $normTarget.StartsWith($defaultNorm + "/")) {
            return $true
        }
    } catch {}
    return $false
}

function Split-CommandTokensStrict {
    param([string]$Cmd)
    $tokens = New-Object System.Collections.Generic.List[string]
    $i = 0
    $n = $Cmd.Length
    while ($i -lt $n) {
        while ($i -lt $n -and [char]::IsWhiteSpace($Cmd[$i])) { $i++ }
        if ($i -ge $n) { break }
        $ch = $Cmd[$i]
        if ($ch -eq "'" -or $ch -eq '"') {
            $quote = $ch
            $i++
            $sb = New-Object System.Text.StringBuilder
            while ($i -lt $n -and $Cmd[$i] -ne $quote) {
                if ($Cmd[$i] -eq '\' -and ($i + 1 -lt $n) -and $Cmd[$i + 1] -eq $quote) {
                    return $null
                }
                if ($Cmd[$i] -eq "'" -or $Cmd[$i] -eq '"') {
                    return $null
                }
                [void]$sb.Append($Cmd[$i])
                $i++
            }
            if ($i -ge $n) { return $null }
            if ($sb.Length -gt 0 -and $sb[$sb.Length - 1] -eq '\') { return $null }
            $i++
            if ($i -lt $n -and (-not [char]::IsWhiteSpace($Cmd[$i]))) { return $null }
            $tokens.Add($sb.ToString())
        } else {
            $sb = New-Object System.Text.StringBuilder
            while ($i -lt $n -and (-not [char]::IsWhiteSpace($Cmd[$i]))) {
                $c = $Cmd[$i]
                if ($c -eq "'" -or $c -eq '"') { return $null }
                if ($c -eq '\' -and ($i + 1 -lt $n) -and ($Cmd[$i + 1] -eq "'" -or $Cmd[$i + 1] -eq '"' -or $Cmd[$i + 1] -eq '\')) {
                    return $null
                }
                [void]$sb.Append($c)
                $i++
            }
            $tokens.Add($sb.ToString())
        }
    }
    return ,$tokens.ToArray()
}

function Split-CommandSegmentsLenient {
    param([string]$Cmd)
    $segments = New-Object System.Collections.Generic.List[string]
    $sb = New-Object System.Text.StringBuilder
    $quote = [char]0
    $i = 0
    $n = $Cmd.Length
    while ($i -lt $n) {
        $ch = $Cmd[$i]
        if ($quote -ne [char]0) {
            [void]$sb.Append($ch)
            if ($ch -eq $quote) { $quote = [char]0 }
            $i++
            continue
        }
        if ($ch -eq "'" -or $ch -eq '"') {
            $quote = $ch
            [void]$sb.Append($ch)
            $i++
            continue
        }
        if ($ch -eq ';' -or $ch -eq '|' -or $ch -eq "`r" -or $ch -eq "`n" -or $ch -eq '&') {
            $seg = $sb.ToString().Trim()
            if ($seg) { $segments.Add($seg) }
            $sb.Clear() | Out-Null
            if (($ch -eq '|' -and $i + 1 -lt $n -and $Cmd[$i + 1] -eq '|') -or ($ch -eq '&' -and $i + 1 -lt $n -and $Cmd[$i + 1] -eq '&')) {
                $i += 2
            } else {
                $i++
            }
            continue
        }
        [void]$sb.Append($ch)
        $i++
    }
    $last = $sb.ToString().Trim()
    if ($last) { $segments.Add($last) }
    return ,$segments.ToArray()
}

function Split-CommandTokensLenient {
    param([string]$Seg)
    $tokens = New-Object System.Collections.Generic.List[string]
    $i = 0
    $n = $Seg.Length
    while ($i -lt $n) {
        while ($i -lt $n -and [char]::IsWhiteSpace($Seg[$i])) { $i++ }
        if ($i -ge $n) { break }
        if ($Seg[$i] -eq '#') { break }
        $sb = New-Object System.Text.StringBuilder
        while ($i -lt $n -and (-not [char]::IsWhiteSpace($Seg[$i]))) {
            $ch = $Seg[$i]
            if ($ch -eq "'" -or $ch -eq '"') {
                $q = $ch
                $i++
                while ($i -lt $n -and $Seg[$i] -ne $q) {
                    if ($Seg[$i] -eq '\' -and $i + 1 -lt $n -and $Seg[$i + 1] -eq $q) {
                        [void]$sb.Append($q)
                        $i += 2
                        continue
                    }
                    [void]$sb.Append($Seg[$i])
                    $i++
                }
                if ($i -lt $n) { $i++ }
            } else {
                if ($ch -eq '\' -and $i + 1 -lt $n -and (-not [char]::IsWhiteSpace($Seg[$i + 1]))) {
                    [void]$sb.Append($Seg[$i + 1])
                    $i += 2
                    continue
                }
                [void]$sb.Append($ch)
                $i++
            }
        }
        $tokens.Add($sb.ToString())
    }
    return ,$tokens.ToArray()
}

function Unwrap-SegmentCommand {
    param([string[]]$Tokens)
    if ($null -eq $Tokens -or $Tokens.Count -eq 0) { return @{ tokens = @(); payload = "" } }
    $i = 0
    while ($i -lt $Tokens.Count) {
        $tok = $Tokens[$i]
        $low = $tok.ToLowerInvariant()
        $base = [System.IO.Path]::GetFileName($tok).ToLowerInvariant()
        if ($low -eq "&" -or $low -eq "." -or $low -eq "exec") {
            $i++
            continue
        }
        if ($base -eq "sudo") {
            $i++
            while ($i -lt $Tokens.Count -and $Tokens[$i].StartsWith("-")) {
                $fl = $Tokens[$i].ToLowerInvariant()
                if (@("-u", "-g", "-c", "-p", "-r", "-t", "-h", "--user", "--group", "--chdir", "--prompt", "--role", "--type", "--host") -contains $fl) {
                    $i += 2
                } else {
                    $i++
                }
            }
            continue
        }
        if ($base -eq "env") {
            $i++
            while ($i -lt $Tokens.Count -and ($Tokens[$i].StartsWith("-") -or ($Tokens[$i] -match '^[A-Za-z_][A-Za-z0-9_]*=.*'))) {
                $fl = $Tokens[$i].ToLowerInvariant()
                if (@("-u", "-c", "--unset", "--chdir") -contains $fl) {
                    $i += 2
                } else {
                    $i++
                }
            }
            continue
        }
        if ($base -eq "cmd" -or $base -eq "cmd.exe") {
            $j = $i + 1
            while ($j -lt $Tokens.Count) {
                $fl = $Tokens[$j].ToLowerInvariant()
                if ($fl -eq "/c" -or $fl -eq "/k") {
                    $restPayload = if ($j + 1 -lt $Tokens.Count) { ($Tokens[($j + 1)..($Tokens.Count - 1)] -join " ") } else { "" }
                    return @{ tokens = @(); payload = $restPayload }
                }
                if ($fl.StartsWith("/")) { $j++; continue }
                break
            }
            $i = $j
            continue
        }
        if ($base -eq "powershell" -or $base -eq "powershell.exe" -or $base -eq "pwsh" -or $base -eq "pwsh.exe") {
            $j = $i + 1
            while ($j -lt $Tokens.Count) {
                $fl = $Tokens[$j].ToLowerInvariant()
                if ($fl -eq "-c" -or $fl -eq "-command" -or ($fl.StartsWith("-co") -and "command".StartsWith($fl.Substring(1)))) {
                    $restPayload = if ($j + 1 -lt $Tokens.Count) { ($Tokens[($j + 1)..($Tokens.Count - 1)] -join " ") } else { "" }
                    return @{ tokens = @(); payload = $restPayload }
                }
                if (@("-executionpolicy", "-ep", "-windowstyle", "-w", "-outputformat", "-of", "-inputformat", "-if", "-configurationname", "-workingdirectory", "-wd") -contains $fl) {
                    $j += 2
                    continue
                }
                if ($fl.StartsWith("-")) { $j++; continue }
                break
            }
            break
        }
        if ($base -eq "bash" -or $base -eq "bash.exe" -or $base -eq "sh" -or $base -eq "sh.exe" -or $base -eq "zsh" -or $base -eq "dash") {
            $j = $i + 1
            while ($j -lt $Tokens.Count) {
                $fl = $Tokens[$j].ToLowerInvariant()
                if ($fl -eq "-c" -or ($fl.StartsWith("-") -and (-not $fl.StartsWith("--")) -and $fl.EndsWith("c"))) {
                    $restPayload = if ($j + 1 -lt $Tokens.Count) { ($Tokens[($j + 1)..($Tokens.Count - 1)] -join " ") } else { "" }
                    return @{ tokens = @(); payload = $restPayload }
                }
                if (@("-o", "--rcfile", "--init-file") -contains $fl) {
                    $j += 2
                    continue
                }
                if ($fl.StartsWith("-")) { $j++; continue }
                break
            }
            break
        }
        if ($tok -match '^[A-Za-z_][A-Za-z0-9_]*=.*') {
            $i++
            continue
        }
        break
    }
    if ($i -ge $Tokens.Count) { return @{ tokens = @(); payload = "" } }
    return @{ tokens = @($Tokens[$i..($Tokens.Count - 1)]); payload = "" }
}

function Skip-GitGlobalFlags {
    param([string[]]$Tokens)
    if ($null -eq $Tokens -or $Tokens.Count -eq 0) { return ,@() }
    $i = 1
    while ($i -lt $Tokens.Count) {
        $tok = $Tokens[$i]
        if ($tok -eq "--") {
            if ($i + 1 -ge $Tokens.Count) { return ,@() }
            return ,$Tokens[($i + 1)..($Tokens.Count - 1)]
        }
        if ($script:GitValueFlags -contains $tok) {
            $i += 2
            continue
        }
        if (($tok.StartsWith("-C") -or $tok.StartsWith("-c")) -and $tok.Length -gt 2) {
            $i++
            continue
        }
        $isEqVal = $false
        foreach ($vf in $script:GitValueFlags) {
            if ($vf.StartsWith("--") -and $tok.StartsWith($vf + "=")) {
                $isEqVal = $true
                break
            }
        }
        if ($isEqVal) { $i++; continue }
        if ($script:GitBoolFlags -contains $tok) { $i++; continue }
        if ($tok.StartsWith("-")) { $i++; continue }
        break
    }
    if ($i -ge $Tokens.Count) { return ,@() }
    return ,$Tokens[$i..($Tokens.Count - 1)]
}

function Test-IsBenignScriptInspection {
    param([string]$Cmd)
    if ($Cmd -match '[;&|`\r\n<>]|\$\(|\$\{') { return $false }
    $tokens = Split-CommandTokensStrict -Cmd $Cmd
    if ($null -eq $tokens -or $tokens.Count -eq 0) { return $false }
    $exe = [System.IO.Path]::GetFileName($tokens[0]).ToLowerInvariant()
    if ($exe -eq "git" -or $exe -eq "git.exe") {
        $i = 1
        while ($i -lt $tokens.Count) {
            $tok = $tokens[$i]
            if ($tok -ceq "-C" -and $i + 1 -lt $tokens.Count) { $i += 2 }
            elseif ($tok.StartsWith("-C", [System.StringComparison]::Ordinal) -and $tok.Length -gt 2) { $i++ }
            elseif ($tok -ceq "--no-pager") { $i++ }
            elseif ($tok.StartsWith("-")) { return $false }
            else { break }
        }
        if ($i -ge $tokens.Count) { return $false }
        return (@("status", "diff", "log", "show", "add", "blame", "ls-files", "rev-parse") -contains $tokens[$i].ToLowerInvariant())
    }
    return (@("select-string", "rg", "rg.exe", "grep", "grep.exe") -contains $exe)
}

function Test-IsGrantTamperCommand {
    param([string]$Cmd)
    # PowerShell encoded commands cannot be statically inspected
    if ($Cmd -match '(?im)\b(?:powershell|pwsh)(?:\.exe)?\b[^\r\n]*\s-(?:e|en|ec|enc[a-z]*)(?:[\s:]|$)') {
        return $true
    }
    # Any mention of grant_repo_elevation.{ps1,py} is denied unless strictly a benign read-only git/search inspection
    if ($Cmd -match '(?im)grant_repo_elevation\.(?:ps1|py)\b') {
        if (-not (Test-IsBenignScriptInspection -Cmd $Cmd)) {
            return $true
        }
    }
    # Any shell command referencing the grants directory is denied
    if ($Cmd -match '(?im)0g-factory[\\/]+grants(?:\b|[\\/.:])') {
        return $true
    }
    if (-not [string]::IsNullOrWhiteSpace($env:FACTORY_GRANTS_DIR)) {
        $normCmd = $Cmd.Replace('\', '/').ToLowerInvariant()
        $normEnv = (Strip-WinExtendedPrefix -PathIn $env:FACTORY_GRANTS_DIR.Replace('\', '/')).TrimEnd('/').ToLowerInvariant()
        if (-not [string]::IsNullOrWhiteSpace($normEnv) -and $normCmd.Contains($normEnv)) {
            return $true
        }
    }
    return $false
}

function Resolve-GitToplevel {
    param([string]$WsPath)
    try {
        $out = & git -C $WsPath rev-parse --show-toplevel 2>$null
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace(($out -join ""))) { return "" }
        return Normalize-PathKey -PathIn ($out -join "").Trim()
    } catch {
        return ""
    }
}

function Resolve-CurrentBranch {
    param([string]$WsPath)
    try {
        $out = & git -C $WsPath symbolic-ref --short HEAD 2>$null
        if ($LASTEXITCODE -ne 0) { return "" }
        return ($out -join "").Trim().ToLowerInvariant()
    } catch {
        return ""
    }
}

function Resolve-GitCommit {
    param([string]$WsPath, [string]$RefName)
    $ref = $RefName.Trim()
    if ([string]::IsNullOrWhiteSpace($ref) -or $ref.StartsWith("-")) { return "" }
    try {
        $out = & git -C $WsPath rev-parse --verify "$ref^{commit}" 2>$null
        $sha = ($out -join "").Trim().ToLowerInvariant()
        if ($LASTEXITCODE -ne 0 -or ($sha -notmatch '^[0-9a-f]{40}$')) { return "" }
        return $sha
    } catch {
        return ""
    }
}

function Extract-GitRepoAndRest {
    param([string[]]$Tokens, [string]$WsPath)
    $i = 1
    $repoDir = $WsPath
    while ($i -lt $Tokens.Count) {
        $tok = $Tokens[$i]
        if ($tok -eq "--") {
            $r = if ($i + 1 -lt $Tokens.Count) { $Tokens[($i + 1)..($Tokens.Count - 1)] } else { @() }
            return @{ repoDir = $repoDir; rest = @($r) }
        }
        if ($tok -ceq "-C" -and ($i + 1 -lt $Tokens.Count)) {
            $p = $Tokens[$i + 1]
            $repoDir = if (Test-IsStrictAbsolutePath -PathIn $p) { $p } else { Join-Path $repoDir $p }
            $i += 2
            continue
        }
        if ($tok.StartsWith("-C", [System.StringComparison]::Ordinal) -and $tok.Length -gt 2) {
            $p = $tok.Substring(2)
            $repoDir = if (Test-IsStrictAbsolutePath -PathIn $p) { $p } else { Join-Path $repoDir $p }
            $i++
            continue
        }
        if ($script:GitValueFlags -ccontains $tok) { $i += 2; continue }
        if ($tok.StartsWith("-c", [System.StringComparison]::Ordinal) -and $tok.Length -gt 2) { $i++; continue }
        $isEqVal = $false
        foreach ($vf in $script:GitValueFlags) {
            if ($vf.StartsWith("--") -and $tok.StartsWith($vf + "=")) { $isEqVal = $true; break }
        }
        if ($isEqVal) { $i++; continue }
        if ($script:GitBoolFlags -contains $tok) { $i++; continue }
        if ($tok.StartsWith("-")) { $i++; continue }
        break
    }
    $r = if ($i -lt $Tokens.Count) { $Tokens[$i..($Tokens.Count - 1)] } else { @() }
    return @{ repoDir = $repoDir; rest = @($r) }
}

function Test-IsSecretPath {
    param([string]$TargetPath)
    if ([string]::IsNullOrWhiteSpace($TargetPath)) { return $false }
    $norm = $TargetPath.Replace('\', '/').Trim()
    if ([string]::IsNullOrWhiteSpace($norm)) { return $false }
    $base = [System.IO.Path]::GetFileName($norm.TrimEnd('/')).ToLowerInvariant()
    if ([string]::IsNullOrWhiteSpace($base)) { return $false }
    $allowList = @(".env.example", ".env.sample", ".env.template")
    if ($allowList -contains $base) { return $false }
    $denyList = @(".env", "credentials.json", ".npmrc", ".pypirc", ".netrc", ".git-credentials")
    if ($denyList -contains $base) { return $true }
    if ($base.StartsWith(".env.")) { return $true }
    foreach ($ext in @(".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")) {
        if ($base.EndsWith($ext)) { return $true }
    }
    if (($base.StartsWith("id_rsa") -or $base.StartsWith("id_ed25519") -or $base.StartsWith("id_dsa") -or $base.StartsWith("service-account")) -and (-not $base.EndsWith(".pub"))) {
        return $true
    }
    if ($norm -match '(?i)(^|/)\.ssh/(?!.*\.pub$)') { return $true }
    return $false
}

function Test-IsProtectedBuilderPath {
    param([string]$TargetPath, [string]$WsPath = "")
    if ($env:FACTORY_WAVE_ROLE -and $env:FACTORY_WAVE_ROLE.Trim().ToLowerInvariant() -eq "builder") {
        if ([string]::IsNullOrWhiteSpace($TargetPath)) { return $false }
        $normT = if (-not [string]::IsNullOrWhiteSpace($WsPath)) { Normalize-PathKey -PathIn $TargetPath -BasePath $WsPath } else { $TargetPath.Replace('\', '/').ToLowerInvariant() }
        $normRaw = $TargetPath.Replace('\', '/').ToLowerInvariant()
        foreach ($cand in @($normT, $normRaw)) {
            if ($cand -match '(?i)(^|/)\.github/workflows(/|$)') { return $true }
            if ($cand -match '(?i)(^|/)(?:tests?/)?acceptance(/|$)') { return $true }
            if ($cand -match '(?i)(^|/)test_acceptance[^/]*\.(?:py|js|ts|ps1)$') { return $true }
        }
    }
    return $false
}

function Get-CommandPolicyTags {
    param([string]$Cmd, [string]$WsPath, [int]$Depth = 0)
    $tags = New-Object 'System.Collections.Generic.HashSet[string]'
    if ($Depth -gt 3) {
        [void]$tags.Add("wrapper_depth_exceeded")
        return ,$tags
    }
    $segs = Split-CommandSegmentsLenient -Cmd $Cmd
    foreach ($seg in $segs) {
        $rawToks = Split-CommandTokensLenient -Seg $seg
        $unwrapped = Unwrap-SegmentCommand -Tokens $rawToks
        if (-not [string]::IsNullOrWhiteSpace($unwrapped.payload)) {
            $nested = Get-CommandPolicyTags -Cmd $unwrapped.payload -WsPath $WsPath -Depth ($Depth + 1)
            if ($null -ne $nested) {
                foreach ($nt in $nested) { [void]$tags.Add($nt) }
            }
            continue
        }
        $tokens = $unwrapped.tokens
        if ($null -eq $tokens -or $tokens.Count -eq 0) { continue }
        $exe = [System.IO.Path]::GetFileName($tokens[0]).ToLowerInvariant()
        $readExes = @("cat", "type", "get-content", "gc", "head", "tail", "less", "more", "bat", "sed", "awk", "grep", "rg", "rg.exe", "select-string")
        if ($readExes -contains $exe -and $tokens.Count -gt 1) {
            for ($ri = 1; $ri -lt $tokens.Count; $ri++) {
                $rt = $tokens[$ri]
                if ((-not $rt.StartsWith("-")) -and (Test-IsSecretPath -TargetPath $rt)) {
                    [void]$tags.Add("secret_file_read")
                    break
                }
            }
        }
        if ($exe -eq "git" -or $exe -eq "git.exe") {
            $extracted = Extract-GitRepoAndRest -Tokens $tokens -WsPath $WsPath
            $repoDir = $extracted.repoDir
            $rest = $extracted.rest
            if ($null -eq $rest -or $rest.Count -eq 0) { continue }
            $sub = $rest[0].ToLowerInvariant()
            $argsRest = if ($rest.Count -gt 1) { $rest[1..($rest.Count - 1)] } else { @() }
            if ($sub -eq "commit") {
                $skipNext = $false
                $afterDd = $false
                $valFlags = @("-m", "--message", "-f", "-F", "--file", "-C", "--reuse-message", "-c", "--reedit-message", "--author", "--date", "--trailer", "--cleanup", "--fixup", "--squash", "-S", "--gpg-sign", "-t", "--template", "--pathspec-from-file")
                foreach ($tok in $argsRest) {
                    if ($skipNext) { $skipNext = $false; continue }
                    if ((-not $afterDd) -and $tok -eq "--") { $afterDd = $true; continue }
                    if ($afterDd) { continue }
                    if ($tok -eq "--no-verify") {
                        [void]$tags.Add("commit_no_verify")
                        break
                    }
                    if ($valFlags -ccontains $tok) {
                        $skipNext = $true
                        continue
                    }
                    if ($tok.StartsWith("-") -and (-not $tok.StartsWith("--"))) {
                        $shortChars = $tok.Substring(1)
                        $valIdx = -1
                        foreach ($vc in @('m', 'F', 'C', 'c', 't', 'S')) {
                            $idx = $shortChars.IndexOf($vc)
                            if ($idx -ge 0 -and ($valIdx -lt 0 -or $idx -lt $valIdx)) { $valIdx = $idx }
                        }
                        if ($valIdx -ge 0) {
                            $nIdx = $shortChars.IndexOf('n')
                            if ($nIdx -ge 0 -and $nIdx -lt $valIdx) {
                                [void]$tags.Add("commit_no_verify")
                                break
                            }
                            $lastCh = $shortChars[$shortChars.Length - 1]
                            if (@('m', 'F', 'C', 'c', 't', 'S') -ccontains $lastCh) { $skipNext = $true }
                        } elseif ($shortChars.Contains("n")) {
                            [void]$tags.Add("commit_no_verify")
                            break
                        }
                    }
                }
            }
            if ($sub -eq "push") {
                [void]$tags.Add("git_push")
                $hasForce = $false
                $hasExplicitForce = $false
                $hasLease = $false
                $targetsProtected = $false
                $allOrMirror = $false
                $pos = New-Object System.Collections.Generic.List[string]
                $afterDd = $false
                foreach ($tok in $argsRest) {
                    if ((-not $afterDd) -and $tok -eq "--") { $afterDd = $true; continue }
                    if ((-not $afterDd) -and $tok.StartsWith("-")) {
                        $low = $tok.ToLowerInvariant()
                        if ($low -eq "--force") {
                            $hasForce = $true
                            $hasExplicitForce = $true
                        } elseif ($low.StartsWith("--force-with-lease")) {
                            $hasLease = $true
                        } elseif ($low -eq "--all" -or $low -eq "--mirror") {
                            $allOrMirror = $true
                        } elseif ((-not $low.StartsWith("--")) -and $low.Substring(1).Contains("f")) {
                            $hasForce = $true
                            $hasExplicitForce = $true
                        }
                        continue
                    }
                    $pos.Add($tok)
                }
                if ($hasExplicitForce -or ($hasForce -and (-not $hasLease))) {
                    [void]$tags.Add("push_force_no_lease")
                }
                if ($allOrMirror) { $targetsProtected = $true }
                foreach ($p in $pos) {
                    $ref = $p.TrimStart('+')
                    $dst = if ($ref.Contains(":")) { $ref.Split(':')[-1] } else { $ref }
                    $dstLow = $dst.ToLowerInvariant()
                    if ($dstLow -eq "main" -or $dstLow -eq "master" -or $dstLow -eq "refs/heads/main" -or $dstLow -eq "refs/heads/master") {
                        $targetsProtected = $true
                    } elseif ($dstLow -eq "head") {
                        $curBr = Resolve-CurrentBranch -WsPath $repoDir
                        if ($curBr -eq "main" -or $curBr -eq "master") { $targetsProtected = $true }
                    }
                }
                if ($pos.Count -le 1) {
                    $curBr = Resolve-CurrentBranch -WsPath $repoDir
                    if ($curBr -eq "main" -or $curBr -eq "master") { $targetsProtected = $true }
                }
                if ($targetsProtected) { [void]$tags.Add("push_main") }
            } elseif ($sub -eq "reset") {
                foreach ($tok in $argsRest) {
                    if ($tok -eq "--") { break }
                    if ($tok.ToLowerInvariant() -eq "--hard") {
                        [void]$tags.Add("reset_hard")
                        break
                    }
                }
            } elseif ($sub -eq "clean") {
                $flagSet = New-Object 'System.Collections.Generic.HashSet[string]'
                foreach ($tok in $argsRest) {
                    if ($tok -eq "--") { break }
                    $low = $tok.ToLowerInvariant()
                    if ($low -eq "--force") { [void]$flagSet.Add("f") }
                    elseif ($low -eq "--directories") { [void]$flagSet.Add("d") }
                    elseif ($low.StartsWith("-") -and (-not $low.StartsWith("--"))) {
                        foreach ($ch in $low.Substring(1).ToCharArray()) {
                            [void]$flagSet.Add([string]$ch)
                        }
                    }
                }
                if ($flagSet.Contains("f") -and $flagSet.Contains("d") -and $flagSet.Contains("x")) {
                    [void]$tags.Add("clean_fdx")
                }
            }
        } elseif ($exe -eq "gh" -or $exe -eq "gh.exe") {
            $idx = 1
            $subPos = New-Object System.Collections.Generic.List[string]
            while ($idx -lt $tokens.Count -and $subPos.Count -lt 2) {
                $tok = $tokens[$idx]
                $low = $tok.ToLowerInvariant()
                if ($low -eq "-r" -or $low -eq "--repo" -or $low -eq "--hostname") {
                    $idx += 2
                    continue
                }
                if ($low.StartsWith("--repo=") -or ($low.StartsWith("-r") -and $low.Length -gt 2)) {
                    $idx++
                    continue
                }
                if ($low.StartsWith("-")) { $idx++; continue }
                $subPos.Add($low)
                $idx++
            }
            if ($subPos.Count -eq 2 -and $subPos[0] -eq "pr" -and $subPos[1] -eq "merge") {
                [void]$tags.Add("pr_merge")
            } elseif ($subPos.Count -eq 2 -and (($subPos[0] -eq "pr" -and $subPos[1] -eq "create") -or ($subPos[0] -eq "release" -and $subPos[1] -eq "create"))) {
                [void]$tags.Add("external_publish")
            }
        }
    }
    return ,$tags
}

function Parse-ElevatedAction {
    param([string]$Cmd, [string]$WsPath, [string]$WsNorm)
    if ($Cmd -match '[;&|`\r\n<>]|\$\(|\$\{') { return $null }
    $tokens = Split-CommandTokensStrict -Cmd $Cmd
    if ($null -eq $tokens -or $tokens.Count -eq 0) { return $null }

    $exe = [System.IO.Path]::GetFileName($tokens[0]).ToLowerInvariant()
    if ($exe -eq "git" -or $exe -eq "git.exe") {
        $i = 1
        while ($i -lt $tokens.Count) {
            $tok = $tokens[$i]
            if ($tok -ceq "-C") {
                if ($i + 1 -ge $tokens.Count) { return $null }
                if ((Normalize-PathKey -PathIn $tokens[$i + 1] -BasePath $WsPath) -ne $WsNorm) { return $null }
                $i += 2
            } elseif ($tok.StartsWith("-C", [System.StringComparison]::Ordinal) -and $tok.Length -gt 2) {
                if ((Normalize-PathKey -PathIn $tok.Substring(2) -BasePath $WsPath) -ne $WsNorm) { return $null }
                $i++
            } elseif ($tok -ceq "--no-pager") {
                $i++
            } elseif ($tok.StartsWith("-")) {
                return $null
            } else {
                break
            }
        }
        if ($i -ge $tokens.Count) { return $null }
        $sub = $tokens[$i].ToLowerInvariant()
        $argsRest = if ($i + 1 -lt $tokens.Count) { $tokens[($i + 1)..($tokens.Count - 1)] } else { @() }

        if ($sub -eq "push") {
            $allowedFlags = @("-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--porcelain")
            $pos = New-Object System.Collections.Generic.List[string]
            foreach ($tok in $argsRest) {
                if ($tok.StartsWith("-")) {
                    if ($allowedFlags -contains $tok) { continue }
                    return $null
                }
                $pos.Add($tok)
            }
            if ($pos.Count -ne 2) { return $null }
            $remote = $pos[0]
            $refspec = $pos[1]
            if ([string]::IsNullOrWhiteSpace($remote) -or ($remote -match '[:/\\@]')) { return $null }
            if ([string]::IsNullOrWhiteSpace($refspec) -or $refspec.StartsWith("+")) { return $null }
            if ($refspec.Contains(":")) {
                $parts = $refspec.Split(":")
                if ($parts.Count -ne 2 -or [string]::IsNullOrWhiteSpace($parts[0]) -or [string]::IsNullOrWhiteSpace($parts[1])) { return $null }
                $srcRef = $parts[0]
                $dstRef = $parts[1]
            } else {
                $srcRef = $refspec
                $dstRef = $refspec
            }
            $branch = if ($dstRef -eq "main" -or $dstRef -eq "refs/heads/main") {
                "main"
            } elseif ($dstRef -eq "master" -or $dstRef -eq "refs/heads/master") {
                "master"
            } else {
                ""
            }
            if (-not $branch) { return $null }
            $sha = Resolve-GitCommit -WsPath $WsPath -RefName $srcRef
            if (-not $sha) { return $null }
            return @{ action = "push_main"; targetBranch = $branch; targetSha = $sha }
        }

        if ($sub -eq "reset") {
            $hasHard = $false
            $pos = New-Object System.Collections.Generic.List[string]
            foreach ($tok in $argsRest) {
                if ($tok -eq "--hard") {
                    $hasHard = $true
                } elseif ($tok -eq "-q" -or $tok -eq "--quiet") {
                    continue
                } elseif ($tok.StartsWith("-")) {
                    return $null
                } else {
                    $pos.Add($tok)
                }
            }
            if ((-not $hasHard) -or $pos.Count -ne 1) { return $null }
            $sha = Resolve-GitCommit -WsPath $WsPath -RefName $pos[0]
            if (-not $sha) { return $null }
            return @{ action = "reset_hard"; targetSha = $sha }
        }
        return $null
    }

    if (($exe -eq "gh" -or $exe -eq "gh.exe") -and $tokens.Count -ge 4) {
        if (-not [string]::IsNullOrWhiteSpace($env:GH_REPO)) { return $null }
        if ($tokens[1].ToLowerInvariant() -ne "pr" -or $tokens[2].ToLowerInvariant() -ne "merge") { return $null }
        $simpleFlags = @("--merge", "-m", "--squash", "-s", "--rebase", "-r", "--delete-branch", "-d")
        $valueFlags = @("-t", "--subject", "-b", "--body")
        $pos = New-Object System.Collections.Generic.List[string]
        $idx = 3
        while ($idx -lt $tokens.Count) {
            $tok = $tokens[$idx]
            if ($simpleFlags -contains $tok) {
                $idx++
            } elseif ($valueFlags -contains $tok) {
                if ($idx + 1 -ge $tokens.Count) { return $null }
                $val = $tokens[$idx + 1]
                if ($val.StartsWith("-") -or $val.Contains('"') -or $val.Contains("'") -or $val.Contains('\')) { return $null }
                $idx += 2
            } elseif ($tok -eq "--match-head-commit") {
                if ($idx + 1 -ge $tokens.Count) { return $null }
                if ($tokens[$idx + 1].ToLowerInvariant() -notmatch '^[0-9a-f]{40}$') { return $null }
                $idx += 2
            } elseif ($tok.StartsWith("--match-head-commit=")) {
                $val = $tok.Substring("--match-head-commit=".Length).ToLowerInvariant()
                if ($val -notmatch '^[0-9a-f]{40}$') { return $null }
                $idx++
            } elseif ($tok.StartsWith("--subject=") -or $tok.StartsWith("--body=")) {
                $val = $tok.Split("=", 2)[1]
                if ($val.StartsWith("-") -or $val.Contains('"') -or $val.Contains("'") -or $val.Contains('\')) { return $null }
                $idx++
            } elseif ($tok.StartsWith("-")) {
                return $null
            } else {
                $pos.Add($tok)
                $idx++
            }
        }
        if ($pos.Count -ne 1 -or ($pos[0] -notmatch '^[0-9]+$')) { return $null }
        $prNum = [int]$pos[0]
        if ($prNum -lt 1) { return $null }
        return @{ action = "pr_merge"; targetPr = $prNum }
    }

    return $null
}

function Append-GrantAudit {
    param([string]$Dir, [hashtable]$Record)
    try {
        if (-not (Test-Path -LiteralPath $Dir)) {
            New-Item -ItemType Directory -Force -Path $Dir | Out-Null
        }
        $auditPath = Join-Path $Dir "audit.jsonl"
        $line = ($Record | ConvertTo-Json -Depth 6 -Compress) + "`n"
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        $fs = [System.IO.File]::Open($auditPath, [System.IO.FileMode]::Append, [System.IO.FileAccess]::Write, [System.IO.FileShare]::ReadWrite)
        try {
            $bytes = $utf8NoBom.GetBytes($line)
            $fs.Write($bytes, 0, $bytes.Length)
        } finally {
            $fs.Dispose()
        }
    } catch {}
}

function Try-ConsumeElevationGrant {
    param([string]$ExpectedAction, [string]$Cmd, [string]$WsPath)
    try {
        $grantsDir = Resolve-GrantsDir
        if (-not (Test-Path -LiteralPath $grantsDir -PathType Container)) { return $null }
        $grantFiles = @(Get-ChildItem -LiteralPath $grantsDir -Filter "grant-*.json" -File -ErrorAction SilentlyContinue | Sort-Object Name)
        if ($grantFiles.Count -eq 0) { return $null }

        $wsNorm = Normalize-PathKey -PathIn $WsPath
        $parsed = Parse-ElevatedAction -Cmd $Cmd -WsPath $WsPath -WsNorm $wsNorm
        if ($null -eq $parsed -or $parsed.action -ne $ExpectedAction) {
            Append-GrantAudit -Dir $grantsDir -Record ([ordered]@{
                event        = "grant_denied"
                timestampUtc = [DateTimeOffset]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")
                action       = $ExpectedAction
                repoPath     = $wsNorm
                reason       = "command_parse_or_compound_rejected"
                command      = $Cmd
            })
            return $null
        }

        $toplevelNorm = Resolve-GitToplevel -WsPath $WsPath
        if (-not $toplevelNorm) { return $null }

        $now = [DateTimeOffset]::UtcNow
        $consumedDir = Join-Path $grantsDir "consumed"

        foreach ($gf in $grantFiles) {
            $data = $null
            try {
                $data = Get-Content -LiteralPath $gf.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
            } catch {
                continue
            }
            if (-not $data) { continue }
            if ([string]$data.schemaVersion -ne "1") { continue }
            $grantId = ([string]$data.grantId).Trim()
            $nonce = ([string]$data.nonce).Trim().ToLowerInvariant()
            $action = ([string]$data.action).Trim()
            $repoRaw = ([string]$data.repoPath).Trim()
            $confirmProp = $data.PSObject.Properties["confirmMode"]
            if ($null -eq $confirmProp -or (-not ($confirmProp.Value -is [string]))) { continue }
            $confirmMode = $confirmProp.Value.Trim()

            if ($grantId -notmatch '^grant-[A-Za-z0-9TZ-]+$' -or ($nonce -notmatch '^[0-9a-f]{32,}$')) { continue }
            if ($action -ne $ExpectedAction -or (@("push_main", "pr_merge", "reset_hard") -notcontains $action)) { continue }
            if (@("force_ask", "allow") -notcontains $confirmMode) { continue }
            if (-not (Test-IsStrictAbsolutePath -PathIn $repoRaw)) { continue }
            $repoNorm = Normalize-PathKey -PathIn $repoRaw
            if ($repoNorm -ne $wsNorm -or $repoNorm -ne $toplevelNorm) { continue }

            $issued = $null
            $expires = $null
            try {
                $issued = [DateTimeOffset]::Parse([string]$data.issuedAtUtc, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AssumeUniversal -bor [System.Globalization.DateTimeStyles]::AdjustToUniversal)
                $expires = [DateTimeOffset]::Parse([string]$data.expiresAtUtc, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AssumeUniversal -bor [System.Globalization.DateTimeStyles]::AdjustToUniversal)
            } catch {
                continue
            }
            if ($expires -le $now -or $issued -gt $expires -or $issued -gt $now.AddSeconds(60) -or ($expires - $issued).TotalSeconds -gt 3600) { continue }

            if ($action -eq "push_main") {
                if (([string]$data.targetBranch).Trim() -ne $parsed.targetBranch) { continue }
                if (([string]$data.targetSha).Trim().ToLowerInvariant() -ne $parsed.targetSha) { continue }
            } elseif ($action -eq "reset_hard") {
                if (([string]$data.targetSha).Trim().ToLowerInvariant() -ne $parsed.targetSha) { continue }
            } elseif ($action -eq "pr_merge") {
                $prVal = $data.targetPr
                if ($null -eq $prVal -or (-not ($prVal -is [int] -or $prVal -is [long]))) { continue }
                if ([int]$prVal -ne $parsed.targetPr) { continue }
            }

            # Atomic single-use nonce claim
            if (-not (Test-Path -LiteralPath $consumedDir)) {
                New-Item -ItemType Directory -Force -Path $consumedDir | Out-Null
            }
            $marker = Join-Path $consumedDir "$nonce.used"
            $claimed = $false
            try {
                $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
                $fs = [System.IO.File]::Open($marker, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
                try {
                    $bytes = $utf8NoBom.GetBytes("$grantId`n$($now.ToString('yyyy-MM-ddTHH:mm:ssZ'))`n")
                    $fs.Write($bytes, 0, $bytes.Length)
                } finally {
                    $fs.Dispose()
                }
                $claimed = $true
            } catch {
                $claimed = $false
            }
            if (-not $claimed) { continue }

            try {
                Move-Item -LiteralPath $gf.FullName -Destination ($gf.FullName + ".consumed") -Force
            } catch {
                try { Remove-Item -LiteralPath $gf.FullName -Force } catch {}
            }

            Append-GrantAudit -Dir $grantsDir -Record ([ordered]@{
                event        = "grant_consumed"
                timestampUtc = $now.ToString("yyyy-MM-ddTHH:mm:ssZ")
                grantId      = $grantId
                noncePrefix  = $nonce.Substring(0, 8)
                action       = $action
                repoPath     = $repoNorm
                decision     = $confirmMode
                command      = $Cmd
            })

            return @{
                decision = $confirmMode
                reason   = "Factory Elevation Grant ($grantId) consumed for '$action' on pinned target."
            }
        }

        Append-GrantAudit -Dir $grantsDir -Record ([ordered]@{
            event        = "grant_denied"
            timestampUtc = $now.ToString("yyyy-MM-ddTHH:mm:ssZ")
            action       = $ExpectedAction
            repoPath     = $wsNorm
            reason       = "no_matching_valid_grant"
            command      = $Cmd
        })
    } catch {
        return $null
    }
    return $null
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

        # Unconditional anti-tamper guard (never grantable)
        if (Test-IsGrantTamperCommand -Cmd $cmd) {
            Emit-Decision -Decision "deny" -Reason "Factory Security Gate: Agents cannot invoke grant_repo_elevation, run encoded PowerShell commands, or access the elevation grants directory."
        }

        $tags = Get-CommandPolicyTags -Cmd $cmd -WsPath $ws

        # Permanently non-grantable hard-deny patterns
        if ($tags.Contains("wrapper_depth_exceeded")) {
            Emit-Decision -Decision "deny" -Reason "Factory Security Gate: Nested shell wrapper depth exceeded limit (>3); failing closed."
        }
        if ($tags.Contains("secret_file_read")) {
            Emit-Decision -Decision "deny" -Reason "Factory Security Gate: Reading secret or credential files (.env, *.pem, *.key, credentials.json, etc.) is blocked to prevent secrets entering context."
        }
        if ($tags.Contains("commit_no_verify")) {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: 'git commit --no-verify' / '-n' is blocked. Fix the hook failure instead of bypassing git hooks."
        }
        if ($tags.Contains("push_force_no_lease")) {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: Force-pushing without --force-with-lease is blocked. Use a feature branch and Gate 2 approval."
        }
        if ($tags.Contains("clean_fdx")) {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: 'git clean -fdx' is blocked to protect untracked artifacts and local state."
        }
        if ($cmd -match '(?i)\brm\s+-rf\s+(/|\*|\.\.)\b' -or $cmd -match '(?i)Remove-Item[^\r\n]*-Recurse[^\r\n]*-Force[^\r\n]*([A-Za-z]:\\["'']?(\s|$)|/\s*$)') {
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: Destructive root/wildcard recursive deletion is blocked."
        }
        if ($cmd -match '(?i)\b(curl|wget)\s+[^\r\n|]+?\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b' -or $cmd -match '(?i)\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\s+[^\r\n|]+?\|\s*(?:iex|Invoke-Expression)\b' -or $cmd -match '(?i)\b(iex|Invoke-Expression)\s*\(\s*(?:New-Object\s+Net\.WebClient|\(?.*?(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm))') {
            Emit-Decision -Decision "deny" -Reason "Factory Supply-Chain Gate: Piped remote script execution (curl/wget | sh or iwr/irm | iex) is blocked."
        }

        # Grant-eligible hard-deny patterns (Option B scoped single-use human grants)
        if ($tags.Contains("push_main")) {
            $granted = Try-ConsumeElevationGrant -ExpectedAction "push_main" -Cmd $cmd -WsPath $ws
            if ($null -ne $granted) {
                Emit-Decision -Decision $granted.decision -Reason $granted.reason
            }
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: Direct pushes to main/master are blocked. Push a feature branch and open a PR, or request a human-minted 'push_main' elevation grant."
        }
        if ($tags.Contains("reset_hard")) {
            $granted = Try-ConsumeElevationGrant -ExpectedAction "reset_hard" -Cmd $cmd -WsPath $ws
            if ($null -ne $granted) {
                Emit-Decision -Decision $granted.decision -Reason $granted.reason
            }
            Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: 'git reset --hard' is blocked to prevent silent work loss. Request a human-minted 'reset_hard' elevation grant if explicitly approved."
        }
        if ($tags.Contains("pr_merge")) {
            $granted = Try-ConsumeElevationGrant -ExpectedAction "pr_merge" -Cmd $cmd -WsPath $ws
            if ($null -ne $granted) {
                Emit-Decision -Decision $granted.decision -Reason $granted.reason
            }
            Emit-Decision -Decision "deny" -Reason "Factory Gate 2: Merging PRs autonomously is blocked. Human approval or a human-minted 'pr_merge' elevation grant is required."
        }

        # Force-ask patterns: external release, PR creation, package publishing, or package registry redirects
        if ($tags.Contains("external_publish") -or $tags.Contains("git_push") -or $cmd -match '(?i)\b(npm\s+publish|pnpm\s+publish|twine\s+upload|cargo\s+publish|docker\s+push)\b') {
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

    # 1b. Secret-read protection on read/search tools (before contents enter context)
    $readTools = @("read_file", "view_file", "grep_search")
    if ($readTools -contains $toolName -and $argsObj) {
        $readTarget = Get-TargetFilePath -ArgsObj $argsObj
        if ([string]::IsNullOrWhiteSpace($readTarget)) {
            if ($argsObj.SearchPath) { $readTarget = [string]$argsObj.SearchPath }
            elseif ($argsObj.DirectoryPath) { $readTarget = [string]$argsObj.DirectoryPath }
        }
        if ((-not [string]::IsNullOrWhiteSpace($readTarget)) -and (Test-IsSecretPath -TargetPath $readTarget)) {
            Emit-Decision -Decision "deny" -Reason "Factory Security Gate: Reading secret or credential files (.env, *.pem, *.key, credentials.json, etc.) is blocked to prevent secrets entering context."
        }
        Emit-Decision -Decision "allow"
    }

    # 2. Anti-tamper & Kaizen No-Silent-Self-Modification Guard on file write/edit tools
    $fileEditTools = @("write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content")
    if ($fileEditTools -contains $toolName) {
        $targetPath = Get-TargetFilePath -ArgsObj $argsObj
        if (-not [string]::IsNullOrWhiteSpace($targetPath)) {
            if (Test-IsGrantsPath -TargetPath $targetPath -WsPath $ws) {
                Emit-Decision -Decision "deny" -Reason "Factory Security Gate: Direct writes to the elevation grants directory are permanently blocked."
            }
            if (Test-IsProtectedBuilderPath -TargetPath $targetPath -WsPath $ws) {
                Emit-Decision -Decision "deny" -Reason "Factory Safety Gate: Builder waves cannot modify .github/workflows/* or acceptance tests."
            }

            $normalizedTarget = Normalize-PathKey -PathIn $targetPath -BasePath $ws
            $normalizedWs = Normalize-PathKey -PathIn $ws
            $resolvedPluginRoot = if ($env:PLUGIN_ROOT -and (Test-Path -LiteralPath $env:PLUGIN_ROOT)) {
                (Resolve-Path -LiteralPath $env:PLUGIN_ROOT).Path
            } else {
                (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
            }
            $globalPluginRoot = Normalize-PathKey -PathIn $resolvedPluginRoot
            $wsPluginRoot = Normalize-PathKey -PathIn (Join-Path $ws ".agents\plugins\0g-factory")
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
                    $rootAgents = Normalize-PathKey -PathIn (Join-Path $ws "AGENTS.md")

                    $isPluginEdit = (
                        $normalizedTarget.StartsWith($wsPluginRoot + "/") -or ($normalizedTarget -eq $wsPluginRoot) -or
                        $normalizedTarget.StartsWith($globalPluginRoot + "/") -or ($normalizedTarget -eq $globalPluginRoot) -or
                        ($normalizedTarget -match '(?i)(^|/)\.agents/plugins/0g-factory(/|$)') -or
                        ($normalizedTarget -match '(?i)(^|/)\.gemini/config/plugins/0g-factory(/|$)')
                    )
                    $isRootRuleEdit = ($normalizedTarget -eq $rootAgents) -or ($targetPath.ToLowerInvariant() -eq "agents.md")

                    if ($isPluginEdit -or $isRootRuleEdit) {
                        Emit-Decision -Decision "force_ask" -Reason "Kaizen Gate (No Silent Self-Modification): Direct edits to 0g-factory plugin files or root AGENTS.md during an active product run require explicit approval. Record a lesson in factory/lessons/raw/ or author a Promotion Proposal in factory/proposals/ instead."
                    }
                }
            }

            # Supply-chain guard: require explicit approval before writing binary/bytecode artifacts into .agents/ or plugin dir
            $targetsPluginOrAgents = (
                ($normalizedTarget -match '(?i)(^|/)\.agents/') -or
                $normalizedTarget.StartsWith($globalPluginRoot + "/")
            )
            if ($targetsPluginOrAgents -and ($normalizedTarget -match '(?i)\.(pyc|pyo|exe|dll|so|dylib|wasm)$')) {
                Emit-Decision -Decision "force_ask" -Reason "Factory Supply-Chain Gate: Writing binary or compiled bytecode artifacts into .agents/ or plugin directories requires explicit human confirmation."
            }

            # Preserve permission prompts for absolute writes outside workspace (except Antigravity brain artifacts)
            $isAbsolute = Test-IsStrictAbsolutePath -PathIn $targetPath
            $inWorkspace = $normalizedTarget.StartsWith($normalizedWs + "/") -or ($normalizedTarget -eq $normalizedWs)
            $inBrain = $normalizedTarget -match '(?i)/\.gemini/antigravity/brain/'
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
