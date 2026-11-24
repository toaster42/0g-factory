# Recursive Markdown directory scanner with default and custom exclusion rules.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

function ConvertTo-MdExcludeRegex {
    [CmdletBinding()]
    [OutputType([regex])]
    param(
        [Parameter(Mandatory = $true)]
        [string]$GlobPattern,

        [bool]$MatchPrefixOrExact = $false
    )

    # Escape regex metacharacters first so characters like '[', ']', '.', '+' are matched literally.
    $escaped = [regex]::Escape($GlobPattern)

    # Translate glob wildcards: '**/' -> optional nested directories, '**' -> any chars, '*' -> single segment, '?' -> single non-slash char.
    $placeholderDoubleSlash = '__MD_GLOB_DS__'
    $placeholderDouble = '__MD_GLOB_D__'
    $translated = $escaped.Replace('\*\*/', $placeholderDoubleSlash)
    $translated = $translated.Replace('\*\*', $placeholderDouble)
    $translated = $translated.Replace('\*', '[^/]*')
    $translated = $translated.Replace('\?', '[^/]')
    $translated = $translated.Replace($placeholderDoubleSlash, '(?:.*/)?')
    $translated = $translated.Replace($placeholderDouble, '.*')

    $regexPattern = if ($MatchPrefixOrExact) {
        '^' + $translated + '(?:$|/)'
    } else {
        '^' + $translated + '$'
    }

    return (New-Object System.Text.RegularExpressions.Regex($regexPattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase))
}

function ConvertTo-MdExcludeMatchers {
    [CmdletBinding()]
    [OutputType([object[]])]
    param(
        [AllowNull()]
        [AllowEmptyCollection()]
        [string[]]$ExcludePatterns = @()
    )

    $matchers = New-Object 'System.Collections.Generic.List[object]'
    if ($null -eq $ExcludePatterns -or $ExcludePatterns.Count -eq 0) {
        return [object[]]@()
    }

    foreach ($rawEntry in $ExcludePatterns) {
        if ([string]::IsNullOrWhiteSpace($rawEntry)) {
            continue
        }

        $tokens = $rawEntry.Split(',')
        foreach ($token in $tokens) {
            if ([string]::IsNullOrWhiteSpace($token)) {
                continue
            }

            $normalized = $token.Trim().Replace('\', '/')
            while ($normalized.StartsWith('./')) {
                $normalized = $normalized.Substring(2)
            }
            $normalized = $normalized.TrimStart('/').TrimEnd('/')

            if ([string]::IsNullOrEmpty($normalized)) {
                continue
            }

            $hasSlash = ($normalized.IndexOf('/') -ge 0)
            $hasWildcard = ($normalized.IndexOf('*') -ge 0) -or ($normalized.IndexOf('?') -ge 0)

            if ($hasSlash) {
                if ($hasWildcard) {
                    $matchers.Add([PSCustomObject]@{
                        Kind    = 'PathGlob'
                        Pattern = $normalized
                        Regex   = (ConvertTo-MdExcludeRegex -GlobPattern $normalized -MatchPrefixOrExact $true)
                    })
                } else {
                    $matchers.Add([PSCustomObject]@{
                        Kind       = 'PathPrefix'
                        Pattern    = $normalized
                        PrefixWith = $normalized + '/'
                    })
                }
            } else {
                if ($hasWildcard) {
                    $matchers.Add([PSCustomObject]@{
                        Kind    = 'SegmentGlob'
                        Pattern = $normalized
                        Regex   = (ConvertTo-MdExcludeRegex -GlobPattern $normalized -MatchPrefixOrExact $false)
                    })
                } else {
                    $matchers.Add([PSCustomObject]@{
                        Kind    = 'SegmentExact'
                        Pattern = $normalized
                    })
                }
            }
        }
    }

    return [object[]]@($matchers.ToArray())
}

function Test-MdRelPathExcluded {
    [CmdletBinding()]
    [OutputType([bool])]
    param(
        [Parameter(Mandatory = $true)]
        [string]$RelPath,

        [AllowNull()]
        [AllowEmptyCollection()]
        [object[]]$Matchers = @()
    )

    if ($null -eq $Matchers -or $Matchers.Count -eq 0) {
        return $false
    }

    $segments = $RelPath.Split('/')

    foreach ($matcher in $Matchers) {
        switch ($matcher.Kind) {
            'SegmentExact' {
                foreach ($seg in $segments) {
                    if ([string]::Equals($seg, $matcher.Pattern, [System.StringComparison]::OrdinalIgnoreCase)) {
                        return $true
                    }
                }
            }
            'SegmentGlob' {
                foreach ($seg in $segments) {
                    if ($matcher.Regex.IsMatch($seg)) {
                        return $true
                    }
                }
            }
            'PathPrefix' {
                if ([string]::Equals($RelPath, $matcher.Pattern, [System.StringComparison]::OrdinalIgnoreCase) -or
                    $RelPath.StartsWith($matcher.PrefixWith, [System.StringComparison]::OrdinalIgnoreCase)) {
                    return $true
                }
            }
            'PathGlob' {
                if ($matcher.Regex.IsMatch($RelPath)) {
                    return $true
                }
            }
        }
    }

    return $false
}

function Test-MdDirectoryReparsePoint {
    <#
    .SYNOPSIS
        Returns $true when a DirectoryInfo represents a reparse point (junction or symlink).
    #>
    [CmdletBinding()]
    [OutputType([bool])]
    param(
        [Parameter(Mandatory = $true)]
        [System.IO.DirectoryInfo]$Directory
    )

    return (($Directory.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0)
}

function Get-MdScanFiles {
    [CmdletBinding()]
    [OutputType([object[]])]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$RootPath,

        [AllowNull()]
        [AllowEmptyCollection()]
        [string[]]$ExcludePatterns = @()
    )

    $canonicalRoot = Get-CanonicalPath -Path $RootPath
    if (-not (Test-Path -LiteralPath $canonicalRoot -PathType Container)) {
        throw (New-Object System.IO.DirectoryNotFoundException("Scan root directory does not exist or is not a directory: '$RootPath' (resolved: '$canonicalRoot')."))
    }

    $defaultExcludedDirs = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($dirName in @('.git', 'node_modules', '.venv', 'bin', 'obj')) {
        $null = $defaultExcludedDirs.Add($dirName)
    }

    [object[]]$excludeMatchers = @(ConvertTo-MdExcludeMatchers -ExcludePatterns $ExcludePatterns)

    $stack = New-Object 'System.Collections.Generic.Stack[string]'
    $stack.Push($canonicalRoot)

    $results = New-Object 'System.Collections.Generic.List[object]'

    while ($stack.Count -gt 0) {
        $currentDir = $stack.Pop()

        $currentDirInfo = New-Object System.IO.DirectoryInfo($currentDir)
        foreach ($subDirInfo in $currentDirInfo.EnumerateDirectories()) {
            if (Test-MdDirectoryReparsePoint -Directory $subDirInfo) {
                continue
            }

            $subDir = $subDirInfo.FullName
            $dirName = $subDirInfo.Name
            if ($defaultExcludedDirs.Contains($dirName)) {
                continue
            }

            $dirRelPath = ConvertTo-NormalizedRelPath -FullPath $subDir -RootFullPath $canonicalRoot
            if (Test-MdRelPathExcluded -RelPath $dirRelPath -Matchers $excludeMatchers) {
                continue
            }

            $stack.Push($subDir)
        }

        $files = [System.IO.Directory]::GetFiles($currentDir)
        foreach ($filePath in $files) {
            $ext = [System.IO.Path]::GetExtension($filePath)
            if (-not [string]::Equals($ext, '.md', [System.StringComparison]::OrdinalIgnoreCase)) {
                continue
            }

            $fileRelPath = ConvertTo-NormalizedRelPath -FullPath $filePath -RootFullPath $canonicalRoot
            if (Test-MdRelPathExcluded -RelPath $fileRelPath -Matchers $excludeMatchers) {
                continue
            }

            $results.Add([PSCustomObject][ordered]@{
                FullPath = $filePath
                RelPath  = $fileRelPath
            })
        }
    }

    if ($results.Count -gt 1) {
        $comparer = [System.Comparison[object]]{
            param($a, $b)
            $cmp = [System.StringComparer]::OrdinalIgnoreCase.Compare([string]$a.RelPath, [string]$b.RelPath)
            if ($cmp -ne 0) { return $cmp }
            return [System.StringComparer]::Ordinal.Compare([string]$a.RelPath, [string]$b.RelPath)
        }
        $results.Sort($comparer)
    }

    if ($results.Count -eq 0) {
        return [object[]]@()
    }

    return [object[]]@($results.ToArray())
}
