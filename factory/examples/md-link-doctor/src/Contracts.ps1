# Shared DTO factories and cross-platform path helpers for md-link-doctor.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

function Get-CanonicalPath {
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$Path
    )

    $resolvedInput = $Path
    if (-not [System.IO.Path]::IsPathRooted($resolvedInput)) {
        $baseDir = $null
        if ($null -ne $ExecutionContext -and $null -ne $ExecutionContext.SessionState -and $null -ne $ExecutionContext.SessionState.Path) {
            try {
                $baseDir = $ExecutionContext.SessionState.Path.CurrentFileSystemLocation.ProviderPath
            } catch {
                $baseDir = $null
            }
        }
        if ([string]::IsNullOrEmpty($baseDir)) {
            $baseDir = [System.Environment]::CurrentDirectory
        }
        $resolvedInput = [System.IO.Path]::Combine($baseDir, $resolvedInput)
    }

    $full = [System.IO.Path]::GetFullPath($resolvedInput)
    $root = [System.IO.Path]::GetPathRoot($full)

    if (-not [string]::IsNullOrEmpty($root) -and $full.Length -gt $root.Length) {
        return $full.TrimEnd([System.IO.Path]::DirectorySeparatorChar, [System.IO.Path]::AltDirectorySeparatorChar)
    }

    return $full
}

function Test-PathWithinRoot {
    [CmdletBinding()]
    [OutputType([bool])]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$CandidateFullPath,

        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$RootFullPath
    )

    $canonicalCandidate = Get-CanonicalPath -Path $CandidateFullPath
    $canonicalRoot = Get-CanonicalPath -Path $RootFullPath

    $isWindowsPlatform = ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT)
    $comparison = if ($isWindowsPlatform) {
        [System.StringComparison]::OrdinalIgnoreCase
    } else {
        [System.StringComparison]::Ordinal
    }

    if ([string]::Equals($canonicalCandidate, $canonicalRoot, $comparison)) {
        return $true
    }

    $sep = [string][System.IO.Path]::DirectorySeparatorChar
    $rootPrefix = if ($canonicalRoot.EndsWith($sep)) {
        $canonicalRoot
    } else {
        $canonicalRoot + $sep
    }

    return $canonicalCandidate.StartsWith($rootPrefix, $comparison)
}

function ConvertTo-NormalizedRelPath {
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$FullPath,

        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$RootFullPath
    )

    $canonicalFull = Get-CanonicalPath -Path $FullPath
    $canonicalRoot = Get-CanonicalPath -Path $RootFullPath

    $isWindowsPlatform = ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT)
    $comparison = if ($isWindowsPlatform) {
        [System.StringComparison]::OrdinalIgnoreCase
    } else {
        [System.StringComparison]::Ordinal
    }

    if ([string]::Equals($canonicalFull, $canonicalRoot, $comparison)) {
        return ''
    }

    $sep = [string][System.IO.Path]::DirectorySeparatorChar
    $rootPrefix = if ($canonicalRoot.EndsWith($sep)) {
        $canonicalRoot
    } else {
        $canonicalRoot + $sep
    }

    if (-not $canonicalFull.StartsWith($rootPrefix, $comparison)) {
        throw (New-Object System.ArgumentException("Path '$FullPath' is outside root '$RootFullPath'."))
    }

    $relative = $canonicalFull.Substring($rootPrefix.Length)
    return $relative.Replace('\', '/').TrimStart('/')
}

function New-MdScanOptions {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [string]$RootPath = '.',

        [AllowNull()]
        [AllowEmptyCollection()]
        [string[]]$ExcludePatterns = @(),

        [AllowNull()]
        [AllowEmptyCollection()]
        [string[]]$EntryPoints = @(),

        [bool]$FailOnOrphan = $false,

        [bool]$Json = $false
    )

    [string[]]$excludes = @()
    if ($null -ne $ExcludePatterns) {
        $excludes = [string[]]@($ExcludePatterns)
    }

    [string[]]$entries = @()
    if ($null -ne $EntryPoints) {
        $entries = [string[]]@($EntryPoints)
    }

    return [PSCustomObject][ordered]@{
        RootPath        = $RootPath
        ExcludePatterns = $excludes
        EntryPoints     = $entries
        FailOnOrphan    = [bool]$FailOnOrphan
        Json            = [bool]$Json
    }
}

function New-MdLinkReference {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [Parameter(Mandatory = $true)]
        [string]$SourceRelPath,

        [Parameter(Mandatory = $true)]
        [int]$Line,

        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$RawTarget,

        [Parameter(Mandatory = $true)]
        [ValidateSet('inline', 'image', 'reference')]
        [string]$Kind
    )

    return [PSCustomObject][ordered]@{
        SourceRelPath = $SourceRelPath
        Line          = [int]$Line
        RawTarget     = $RawTarget
        Kind          = $Kind
    }
}

function New-MdDocument {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [Parameter(Mandatory = $true)]
        [string]$FullPath,

        [Parameter(Mandatory = $true)]
        [string]$RelPath,

        [AllowNull()]
        [AllowEmptyCollection()]
        [object[]]$Links = @(),

        [AllowNull()]
        [AllowEmptyCollection()]
        [string[]]$Anchors = @()
    )

    [object[]]$linkArray = @()
    if ($null -ne $Links) {
        $linkArray = [object[]]@($Links)
    }

    [string[]]$anchorArray = @()
    if ($null -ne $Anchors) {
        $anchorArray = [string[]]@($Anchors)
    }

    return [PSCustomObject][ordered]@{
        FullPath = $FullPath
        RelPath  = $RelPath
        Links    = $linkArray
        Anchors  = $anchorArray
    }
}

function New-MdBrokenLink {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Source,

        [Parameter(Mandatory = $true)]
        [int]$Line,

        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$RawTarget,

        [AllowNull()]
        [string]$ResolvedPath = $null,

        [AllowNull()]
        [string]$Anchor = $null,

        [Parameter(Mandatory = $true)]
        [ValidateSet('missing_file', 'missing_anchor', 'outside_root')]
        [string]$Reason
    )

    $normalizedResolved = if ([string]::IsNullOrEmpty($ResolvedPath)) { $null } else { $ResolvedPath }
    $normalizedAnchor = if ([string]::IsNullOrEmpty($Anchor)) { $null } else { $Anchor }

    return [PSCustomObject][ordered]@{
        source       = $Source
        line         = [int]$Line
        rawTarget    = $RawTarget
        resolvedPath = $normalizedResolved
        anchor       = $normalizedAnchor
        reason       = $Reason
    }
}

function New-MdDoctorReport {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$Root,

        [Parameter(Mandatory = $true)]
        [int]$FilesScanned,

        [Parameter(Mandatory = $true)]
        [int]$LinksChecked,

        [AllowNull()]
        [AllowEmptyCollection()]
        [object[]]$BrokenLinks = @(),

        [AllowNull()]
        [AllowEmptyCollection()]
        [string[]]$OrphanedFiles = @(),

        [bool]$FailOnOrphan = $false
    )

    $brokenList = New-Object 'System.Collections.Generic.List[object]'
    if ($null -ne $BrokenLinks) {
        foreach ($item in $BrokenLinks) {
            if ($null -ne $item) {
                $brokenList.Add($item)
            }
        }
    }

    if ($brokenList.Count -gt 1) {
        $brokenComparer = [System.Comparison[object]]{
            param($a, $b)
            $cmp = [System.StringComparer]::OrdinalIgnoreCase.Compare([string]$a.source, [string]$b.source)
            if ($cmp -ne 0) { return $cmp }
            $cmp = ([int]$a.line).CompareTo([int]$b.line)
            if ($cmp -ne 0) { return $cmp }
            return [System.StringComparer]::Ordinal.Compare([string]$a.rawTarget, [string]$b.rawTarget)
        }
        $brokenList.Sort($brokenComparer)
    }

    [object[]]$sortedBroken = @()
    if ($brokenList.Count -gt 0) {
        $sortedBroken = [object[]]@($brokenList.ToArray())
    }

    $orphanList = New-Object 'System.Collections.Generic.List[string]'
    if ($null -ne $OrphanedFiles) {
        foreach ($orphan in $OrphanedFiles) {
            if (-not [string]::IsNullOrEmpty($orphan)) {
                $orphanList.Add([string]$orphan)
            }
        }
    }

    if ($orphanList.Count -gt 1) {
        $orphanList.Sort([System.StringComparer]::OrdinalIgnoreCase)
    }

    [string[]]$sortedOrphans = @()
    if ($orphanList.Count -gt 0) {
        $sortedOrphans = [string[]]@($orphanList.ToArray())
    }

    $exitCode = if (($sortedBroken.Count -gt 0) -or ($FailOnOrphan -and ($sortedOrphans.Count -gt 0))) {
        1
    } else {
        0
    }

    $summary = [PSCustomObject][ordered]@{
        filesScanned    = [int]$FilesScanned
        linksChecked    = [int]$LinksChecked
        brokenLinkCount = [int]$sortedBroken.Count
        orphanCount     = [int]$sortedOrphans.Count
        exitCode        = [int]$exitCode
    }

    return [PSCustomObject][ordered]@{
        root          = $Root
        summary       = $summary
        brokenLinks   = $sortedBroken
        orphanedFiles = $sortedOrphans
    }
}
