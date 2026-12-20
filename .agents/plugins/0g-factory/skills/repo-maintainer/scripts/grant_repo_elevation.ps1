<#
.SYNOPSIS
    Human-run helper to mint, list, or revoke scoped single-use 0G Factory elevation grants.

.DESCRIPTION
    Writes short-lived, single-use grant files outside the workspace so
    pre_tool_safety.{ps1,py} can downgrade specific human-approved actions
    (push_main, pr_merge, reset_hard) pinned to an exact repository and SHA/PR.
    Agents are blocked from invoking this script directly.
#>
param(
    [ValidateSet("", "push_main", "pr_merge", "reset_hard")]
    [string]$Action = "",

    [string]$RepoPath = ".",

    [string]$TargetBranch = "",

    [string]$TargetRef = "",

    [int]$TargetPr = 0,

    [int]$TtlMinutes = 15,

    [ValidateSet("force_ask", "allow")]
    [string]$ConfirmMode = "force_ask",

    [string]$Reason = "",

    [string]$IssuedBy = "",

    [switch]$List,

    [string]$Revoke = "",

    [string]$GrantsDir = ""
)

$ErrorActionPreference = "Stop"

function Resolve-GrantsDir {
    param([string]$Override)
    if (-not [string]::IsNullOrWhiteSpace($Override)) {
        return [System.IO.Path]::GetFullPath($Override)
    }
    if (-not [string]::IsNullOrWhiteSpace($env:FACTORY_GRANTS_DIR)) {
        return [System.IO.Path]::GetFullPath($env:FACTORY_GRANTS_DIR)
    }
    $isWin = ($env:OS -eq "Windows_NT") -or ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT)
    if ($isWin) {
        if (-not [string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
            return [System.IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA "0g-factory\grants"))
        }
        $homeDir = if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) { $env:USERPROFILE } else { $HOME }
        return [System.IO.Path]::GetFullPath((Join-Path $homeDir ".local\state\0g-factory\grants"))
    }
    $xdg = if (-not [string]::IsNullOrWhiteSpace($env:XDG_STATE_HOME)) { $env:XDG_STATE_HOME } else { Join-Path $HOME ".local/state" }
    return [System.IO.Path]::GetFullPath((Join-Path $xdg "0g-factory/grants"))
}

function Ensure-GrantsDir {
    param([string]$Dir)
    if (-not (Test-Path -LiteralPath $Dir)) {
        New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    }
    $consumed = Join-Path $Dir "consumed"
    if (-not (Test-Path -LiteralPath $consumed)) {
        New-Item -ItemType Directory -Force -Path $consumed | Out-Null
    }
    $isWin = ($env:OS -eq "Windows_NT") -or ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT)
    if (-not $isWin) {
        try { & chmod 700 $Dir $consumed 2>$null | Out-Null } catch {}
    }
}

function Append-Audit {
    param([string]$Dir, [hashtable]$Record)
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
}

function Parse-Utc {
    param([string]$Raw)
    return [DateTimeOffset]::Parse($Raw, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AssumeUniversal -bor [System.Globalization.DateTimeStyles]::AdjustToUniversal)
}

function Resolve-RepoRoot {
    param([string]$PathIn)
    $full = [System.IO.Path]::GetFullPath($PathIn)
    if (-not (Test-Path -LiteralPath $full -PathType Container)) {
        throw "Repository path does not exist or is not a directory: $full"
    }
    $out = & git -C $full rev-parse --show-toplevel 2>$null
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace(($out -join ""))) {
        throw "Path is not inside a git repository: $full"
    }
    return [System.IO.Path]::GetFullPath(($out -join "").Trim())
}

function Resolve-CommitSha {
    param([string]$RepoRoot, [string]$RefName)
    $ref = $RefName.Trim()
    if ([string]::IsNullOrWhiteSpace($ref) -or $ref.StartsWith("-")) {
        throw "Invalid target ref: '$ref'"
    }
    $out = & git -C $RepoRoot rev-parse --verify "$ref^{commit}" 2>$null
    $sha = ($out -join "").Trim().ToLowerInvariant()
    if ($LASTEXITCODE -ne 0 -or ($sha -notmatch '^[0-9a-f]{40}$')) {
        throw "Could not resolve '$ref' to a 40-char commit SHA in '$RepoRoot'."
    }
    return $sha
}

try {
    $modeCount = 0
    if ($List) { $modeCount++ }
    if (-not [string]::IsNullOrWhiteSpace($Revoke)) { $modeCount++ }
    if (-not [string]::IsNullOrWhiteSpace($Action)) { $modeCount++ }
    if ($modeCount -ne 1) {
        throw "Specify exactly one mode: -Action (push_main|pr_merge|reset_hard), -List, or -Revoke <grantId>."
    }

    $dir = Resolve-GrantsDir -Override $GrantsDir
    Ensure-GrantsDir -Dir $dir

    if ($List) {
        $now = [DateTimeOffset]::UtcNow
        $items = @()
        Get-ChildItem -LiteralPath $dir -Filter "grant-*.json" -File -ErrorAction SilentlyContinue | Sort-Object Name | ForEach-Object {
            $fileObj = $_
            try {
                $data = Get-Content -LiteralPath $fileObj.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
                $exp = Parse-Utc -Raw ([string]$data.expiresAtUtc)
                $nonce = ([string]$data.nonce).Trim().ToLowerInvariant()
                $used = (-not [string]::IsNullOrWhiteSpace($nonce)) -and (Test-Path -LiteralPath (Join-Path (Join-Path $dir "consumed") "$nonce.used"))
                $items += [ordered]@{
                    grantId      = [string]$data.grantId
                    action       = $data.action
                    repoPath     = $data.repoPath
                    targetBranch = $data.targetBranch
                    targetSha    = $data.targetSha
                    targetPr     = $data.targetPr
                    confirmMode  = $data.confirmMode
                    expiresAtUtc = $data.expiresAtUtc
                    expired      = ($exp -le $now)
                    consumed     = $used
                    path         = $fileObj.FullName
                }
            } catch {
                $items += [ordered]@{
                    grantId = $fileObj.BaseName
                    path    = $fileObj.FullName
                    error   = $_.Exception.Message
                }
            }
        }
        Write-Output (([ordered]@{ grantsDir = $dir; grants = $items }) | ConvertTo-Json -Depth 6)
        exit 0
    }

    if (-not [string]::IsNullOrWhiteSpace($Revoke)) {
        $gid = $Revoke.Trim()
        if ($gid -notmatch '^grant-[A-Za-z0-9TZ-]+$') {
            throw "Invalid grantId format: '$gid'"
        }
        $target = [System.IO.Path]::GetFullPath((Join-Path $dir "$gid.json"))
        if ([System.IO.Path]::GetDirectoryName($target).TrimEnd('\', '/') -ne $dir.TrimEnd('\', '/')) {
            throw "Grant path escapes grants directory."
        }
        if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
            Write-Output (([ordered]@{ status = "NOT_FOUND"; grantId = $gid; grantsDir = $dir }) | ConvertTo-Json -Depth 4)
            exit 1
        }
        $nonce = ""; $act = ""; $rp = ""
        try {
            $d = Get-Content -LiteralPath $target -Raw -Encoding UTF8 | ConvertFrom-Json
            $nonce = ([string]$d.nonce).Trim().ToLowerInvariant()
            $act = [string]$d.action
            $rp = [string]$d.repoPath
        } catch {}
        # Claim tombstone BEFORE deleting grant file to eliminate revoke/consume race
        if ($nonce -match '^[0-9a-f]{32,}$') {
            $consumedDir = Join-Path $dir "consumed"
            if (-not (Test-Path -LiteralPath $consumedDir)) {
                New-Item -ItemType Directory -Force -Path $consumedDir | Out-Null
            }
            $marker = Join-Path $consumedDir "$nonce.used"
            try {
                $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
                $tfs = [System.IO.File]::Open($marker, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
                try {
                    $tb = $utf8NoBom.GetBytes("$gid`nREVOKED`n$([DateTimeOffset]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ'))`n")
                    $tfs.Write($tb, 0, $tb.Length)
                } finally {
                    $tfs.Dispose()
                }
            } catch {}
        }
        Remove-Item -LiteralPath $target -Force
        Append-Audit -Dir $dir -Record ([ordered]@{
            event        = "grant_revoked"
            timestampUtc = [DateTimeOffset]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")
            grantId      = $gid
            noncePrefix  = if ($nonce.Length -ge 8) { $nonce.Substring(0, 8) } else { $nonce }
            action       = $act
            repoPath     = $rp
        })
        Write-Output (([ordered]@{ status = "REVOKED"; grantId = $gid; grantsDir = $dir }) | ConvertTo-Json -Depth 4)
        exit 0
    }

    if ($TtlMinutes -lt 1 -or $TtlMinutes -gt 60) {
        throw "TTL must be between 1 and 60 minutes (got $TtlMinutes)."
    }

    $repoRoot = Resolve-RepoRoot -PathIn $RepoPath
    $targetBranchVal = $null
    $targetShaVal = $null
    $targetPrVal = $null

    if ($Action -eq "push_main") {
        $br = $TargetBranch.Trim()
        if ($br -ne "main" -and $br -ne "master") {
            throw "push_main requires -TargetBranch main or master (got '$br')."
        }
        $ref = if (-not [string]::IsNullOrWhiteSpace($TargetRef)) { $TargetRef.Trim() } else { $br }
        $targetBranchVal = $br
        $targetShaVal = Resolve-CommitSha -RepoRoot $repoRoot -RefName $ref
    } elseif ($Action -eq "pr_merge") {
        if ($TargetPr -lt 1) {
            throw "pr_merge requires -TargetPr <positive integer>."
        }
        $targetPrVal = [int]$TargetPr
    } elseif ($Action -eq "reset_hard") {
        if ([string]::IsNullOrWhiteSpace($TargetRef)) {
            throw "reset_hard requires -TargetRef <ref-or-sha>."
        }
        $targetShaVal = Resolve-CommitSha -RepoRoot $repoRoot -RefName $TargetRef
    }

    $now = [DateTimeOffset]::UtcNow
    $expires = $now.AddMinutes($TtlMinutes)
    $nonceBytes = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($nonceBytes)
    } finally {
        $rng.Dispose()
    }
    $nonce = ([System.BitConverter]::ToString($nonceBytes) -replace '-', '').ToLowerInvariant()
    $grantId = "grant-" + $now.ToString("yyyyMMddTHHmmssZ") + "-" + $nonce.Substring(0, 8)
    $issuer = if (-not [string]::IsNullOrWhiteSpace($IssuedBy)) {
        $IssuedBy.Trim()
    } elseif (-not [string]::IsNullOrWhiteSpace($env:USERNAME)) {
        $env:USERNAME
    } elseif (-not [string]::IsNullOrWhiteSpace($env:USER)) {
        $env:USER
    } else {
        "human"
    }

    $repoNorm = $repoRoot.Replace('\', '/')
    $doc = [ordered]@{
        schemaVersion = "1"
        grantId       = $grantId
        nonce         = $nonce
        action        = $Action
        repoPath      = $repoNorm
        targetBranch  = $targetBranchVal
        targetSha     = $targetShaVal
        targetPr      = $targetPrVal
        confirmMode   = $ConfirmMode
        issuedAtUtc   = $now.ToString("yyyy-MM-ddTHH:mm:ssZ")
        expiresAtUtc  = $expires.ToString("yyyy-MM-ddTHH:mm:ssZ")
        issuedBy      = $issuer
        reason        = $Reason.Trim()
    }

    $grantPath = Join-Path $dir "$grantId.json"
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    $jsonBytes = $utf8NoBom.GetBytes(($doc | ConvertTo-Json -Depth 6) + "`n")
    $fs = [System.IO.File]::Open($grantPath, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    try {
        $fs.Write($jsonBytes, 0, $jsonBytes.Length)
    } finally {
        $fs.Dispose()
    }
    $isWin = ($env:OS -eq "Windows_NT") -or ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT)
    if (-not $isWin) {
        try { & chmod 600 $grantPath 2>$null | Out-Null } catch {}
    }

    Append-Audit -Dir $dir -Record ([ordered]@{
        event        = "grant_created"
        timestampUtc = $doc.issuedAtUtc
        grantId      = $grantId
        noncePrefix  = $nonce.Substring(0, 8)
        action       = $Action
        repoPath     = $repoNorm
        targetBranch = $targetBranchVal
        targetSha    = $targetShaVal
        targetPr     = $targetPrVal
        confirmMode  = $ConfirmMode
        expiresAtUtc = $doc.expiresAtUtc
        issuedBy     = $issuer
        reason       = $doc.reason
    })

    $out = [ordered]@{}
    foreach ($k in $doc.Keys) { $out[$k] = $doc[$k] }
    $out["grantFile"] = $grantPath
    $out["status"] = "GRANTED"
    Write-Output ($out | ConvertTo-Json -Depth 6)
    exit 0
} catch {
    $errObj = [ordered]@{ status = "ERROR"; error = $_.Exception.Message }
    [Console]::Error.WriteLine(($errObj | ConvertTo-Json -Depth 4))
    exit 1
}
