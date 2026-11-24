# Link/anchor validator and orphan graph detector for md-link-doctor.
# Depends only on Contracts.ps1 DTO factories and path helpers.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

function ConvertFrom-SafeUriComponent {
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [AllowNull()]
        [AllowEmptyString()]
        [string]$Value
    )

    if ([string]::IsNullOrEmpty($Value)) {
        return ''
    }

    try {
        return [System.Uri]::UnescapeDataString($Value)
    } catch {
        return $Value
    }
}

function Invoke-MdValidation {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [AllowNull()]
        [AllowEmptyCollection()]
        [object[]]$Documents = @(),

        [Parameter(Mandatory = $true)]
        [psobject]$Options,

        [AllowNull()]
        [string]$DisplayRoot = $null,

        [AllowNull()]
        [scriptblock]$DocumentParser = $null
    )

    if ($null -eq $Options -or [string]::IsNullOrWhiteSpace([string]$Options.RootPath)) {
        throw (New-Object System.ArgumentException('Options.RootPath must be a non-empty directory path.'))
    }

    $canonicalRoot = Get-CanonicalPath -Path ([string]$Options.RootPath)
    $effectiveDisplayRoot = if (-not [string]::IsNullOrEmpty($DisplayRoot)) {
        $DisplayRoot
    } else {
        [string]$Options.RootPath
    }

    $docList = New-Object 'System.Collections.Generic.List[object]'
    if ($null -ne $Documents) {
        foreach ($item in $Documents) {
            if ($null -ne $item) {
                $docList.Add($item)
            }
        }
    }

    $docByKey = New-Object 'System.Collections.Generic.Dictionary[string, object]'
    $anchorSets = New-Object 'System.Collections.Generic.Dictionary[string, object]'

    foreach ($doc in $docList) {
        $normalizedRel = ([string]$doc.RelPath).Replace('\', '/').TrimStart('/')
        $docKey = $normalizedRel.ToLowerInvariant()
        $docByKey[$docKey] = $doc

        $anchorSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
        if ($null -ne $doc.Anchors) {
            foreach ($anchor in $doc.Anchors) {
                if (-not [string]::IsNullOrEmpty([string]$anchor)) {
                    $null = $anchorSet.Add(([string]$anchor).ToLowerInvariant())
                }
            }
        }
        $anchorSets[$docKey] = $anchorSet
    }

    $incomingTargets = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $brokenLinks = New-Object 'System.Collections.Generic.List[object]'
    [int]$linksChecked = 0

    $platformSep = [System.IO.Path]::DirectorySeparatorChar

    foreach ($doc in $docList) {
        $sourceRel = ([string]$doc.RelPath).Replace('\', '/').TrimStart('/')
        $sourceKey = $sourceRel.ToLowerInvariant()

        if ($null -eq $doc.Links) {
            continue
        }

        foreach ($link in $doc.Links) {
            if ($null -eq $link) {
                continue
            }

            $rawTargetOriginal = if ($null -eq $link.RawTarget) { '' } else { [string]$link.RawTarget }
            $trimmedTarget = $rawTargetOriginal.Trim()

            if ([string]::IsNullOrEmpty($trimmedTarget)) {
                continue
            }

            # Ignore protocol-relative URLs (//example.com/path)
            if ($trimmedTarget.StartsWith('//')) {
                continue
            }

            # Ignore external URI schemes requiring 2+ scheme chars so Windows drive paths (e.g. C:\...) are NOT ignored
            if ($trimmedTarget -match '^[a-zA-Z][a-zA-Z0-9+.-]+:') {
                continue
            }

            $linksChecked++

            $sourceForReport = if (-not [string]::IsNullOrEmpty([string]$link.SourceRelPath)) {
                ([string]$link.SourceRelPath).Replace('\', '/').TrimStart('/')
            } else {
                $sourceRel
            }
            $lineNumber = [int]$link.Line

            # Split on first '#' into pathPart and anchorPart
            $hashIndex = $trimmedTarget.IndexOf('#')
            $hasAnchor = ($hashIndex -ge 0)
            if ($hasAnchor) {
                $pathPart = $trimmedTarget.Substring(0, $hashIndex)
                $anchorPart = $trimmedTarget.Substring($hashIndex + 1)
            } else {
                $pathPart = $trimmedTarget
                $anchorPart = ''
            }

            # Strip query string ('?...') from pathPart
            $queryIndex = $pathPart.IndexOf('?')
            if ($queryIndex -ge 0) {
                $pathPart = $pathPart.Substring(0, $queryIndex)
            }

            $decodedPath = ConvertFrom-SafeUriComponent -Value $pathPart
            $decodedAnchor = ConvertFrom-SafeUriComponent -Value $anchorPart
            $decodedAnchorOrNull = if ($hasAnchor -and (-not [string]::IsNullOrEmpty($decodedAnchor))) {
                $decodedAnchor
            } else {
                $null
            }

            # Pre-classify explicit rooted paths with pure string checks (safe even if path has illegal chars on .NET 4.x)
            $looksExternalRooted = $decodedPath.StartsWith('\') -or $decodedPath.StartsWith('//') -or ($decodedPath -match '^[a-zA-Z]:')
            $forceOutsideRoot = $false

            # Resolve and canonicalize candidate path safely inside try/catch because .NET 4.x
            # Path.IsPathRooted, Path.Combine, and Path.GetFullPath throw on illegal path characters.
            $candidateFull = $null
            try {
                $candidateRaw = $null
                if ([string]::IsNullOrEmpty($decodedPath)) {
                    # Same-file anchor or bare '#'
                    $candidateRaw = [string]$doc.FullPath
                } elseif ($decodedPath.StartsWith('/') -and (-not $decodedPath.StartsWith('//'))) {
                    # Root-relative path ('/path/to/file')
                    $trimmedRootRel = $decodedPath.TrimStart('/')
                    if ([string]::IsNullOrEmpty($trimmedRootRel)) {
                        $candidateRaw = $canonicalRoot
                    } elseif ($trimmedRootRel.StartsWith('\') -or ($trimmedRootRel -match '^[a-zA-Z]:') -or [System.IO.Path]::IsPathRooted($trimmedRootRel)) {
                        # Reject malformed rooted remainders (e.g., '/C:/...' or '/\share') before Path.Combine can discard $canonicalRoot
                        $looksExternalRooted = $true
                        $forceOutsideRoot = $true
                    } else {
                        $platformRel = $trimmedRootRel.Replace('/', $platformSep)
                        $candidateRaw = [System.IO.Path]::Combine($canonicalRoot, $platformRel)
                    }
                } elseif ($looksExternalRooted -or [System.IO.Path]::IsPathRooted($decodedPath)) {
                    # Absolute OS/drive/UNC path: keep as candidate so Test-PathWithinRoot rejects it as outside_root
                    $looksExternalRooted = $true
                    $candidateRaw = $decodedPath
                } else {
                    # Relative to source document's parent directory
                    $sourceDir = [System.IO.Path]::GetDirectoryName([string]$doc.FullPath)
                    if ([string]::IsNullOrEmpty($sourceDir)) {
                        $sourceDir = $canonicalRoot
                    }
                    $platformRel = $decodedPath.Replace('/', $platformSep)
                    $candidateRaw = [System.IO.Path]::Combine($sourceDir, $platformRel)
                }

                if (-not $forceOutsideRoot) {
                    $candidateFull = Get-CanonicalPath -Path $candidateRaw
                }
            } catch {
                if ($looksExternalRooted) {
                    $brokenLinks.Add((New-MdBrokenLink `
                        -Source $sourceForReport `
                        -Line $lineNumber `
                        -RawTarget $rawTargetOriginal `
                        -ResolvedPath $null `
                        -Anchor $decodedAnchorOrNull `
                        -Reason 'outside_root'))
                } else {
                    $fallbackRel = $decodedPath.Replace('\', '/').TrimStart('/')
                    $brokenLinks.Add((New-MdBrokenLink `
                        -Source $sourceForReport `
                        -Line $lineNumber `
                        -RawTarget $rawTargetOriginal `
                        -ResolvedPath $fallbackRel `
                        -Anchor $decodedAnchorOrNull `
                        -Reason 'missing_file'))
                }
                continue
            }

            # SECURITY BOUNDARY CHECK (AC-10) BEFORE ANY FILESYSTEM ACCESS
            if ($forceOutsideRoot -or (-not (Test-PathWithinRoot -CandidateFullPath $candidateFull -RootFullPath $canonicalRoot))) {
                $brokenLinks.Add((New-MdBrokenLink `
                    -Source $sourceForReport `
                    -Line $lineNumber `
                    -RawTarget $rawTargetOriginal `
                    -ResolvedPath $null `
                    -Anchor $decodedAnchorOrNull `
                    -Reason 'outside_root'))
                continue
            }

            $resolvedRel = ConvertTo-NormalizedRelPath -FullPath $candidateFull -RootFullPath $canonicalRoot

            # Existence check using -LiteralPath for wildcard-safe handling of [brackets]
            if (-not (Test-Path -LiteralPath $candidateFull)) {
                $brokenLinks.Add((New-MdBrokenLink `
                    -Source $sourceForReport `
                    -Line $lineNumber `
                    -RawTarget $rawTargetOriginal `
                    -ResolvedPath $resolvedRel `
                    -Anchor $decodedAnchorOrNull `
                    -Reason 'missing_file'))
                continue
            }

            # Orphan graph incoming edge (AC-5): self-links do NOT count
            $targetKey = $resolvedRel.ToLowerInvariant()
            if ($docByKey.ContainsKey($targetKey) -and ($targetKey -ne $sourceKey)) {
                $null = $incomingTargets.Add($targetKey)
            }

            # Anchor validation (AC-3)
            if ($hasAnchor -and (-not [string]::IsNullOrEmpty($decodedAnchor))) {
                $isMarkdownFile = $candidateFull.EndsWith('.md', [System.StringComparison]::OrdinalIgnoreCase) -and
                                  (Test-Path -LiteralPath $candidateFull -PathType Leaf)

                if ($isMarkdownFile) {
                    $targetAnchorSet = $null
                    if ($anchorSets.ContainsKey($targetKey)) {
                        $targetAnchorSet = $anchorSets[$targetKey]
                    } elseif ($null -ne $DocumentParser) {
                        $parsedDoc = & $DocumentParser $candidateFull $resolvedRel
                        $onDemandSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
                        if ($null -ne $parsedDoc -and $null -ne $parsedDoc.Anchors) {
                            foreach ($a in $parsedDoc.Anchors) {
                                if (-not [string]::IsNullOrEmpty([string]$a)) {
                                    $null = $onDemandSet.Add(([string]$a).ToLowerInvariant())
                                }
                            }
                        }
                        $anchorSets[$targetKey] = $onDemandSet
                        $targetAnchorSet = $onDemandSet
                    }

                    $anchorExists = $false
                    if ($null -ne $targetAnchorSet) {
                        $anchorExists = $targetAnchorSet.Contains($decodedAnchor.ToLowerInvariant())
                    }

                    if (-not $anchorExists) {
                        $brokenLinks.Add((New-MdBrokenLink `
                            -Source $sourceForReport `
                            -Line $lineNumber `
                            -RawTarget $rawTargetOriginal `
                            -ResolvedPath $resolvedRel `
                            -Anchor $decodedAnchor `
                            -Reason 'missing_anchor'))
                    }
                }
            }
        }
    }

    # Orphan detection (AC-5 & AC-6)
    $entryPointSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $null = $entryPointSet.Add('readme.md')
    $null = $entryPointSet.Add('index.md')

    if ($null -ne $Options.EntryPoints) {
        foreach ($ep in $Options.EntryPoints) {
            if ([string]::IsNullOrWhiteSpace([string]$ep)) {
                continue
            }
            $normalizedEp = ([string]$ep).Trim().Replace('\', '/')
            while ($normalizedEp.StartsWith('./')) {
                $normalizedEp = $normalizedEp.Substring(2)
            }
            $normalizedEp = $normalizedEp.TrimStart('/').ToLowerInvariant()
            if (-not [string]::IsNullOrEmpty($normalizedEp)) {
                $null = $entryPointSet.Add($normalizedEp)
            }
        }
    }

    $orphanedFiles = New-Object 'System.Collections.Generic.List[string]'
    $seenOrphanKeys = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)

    foreach ($doc in $docList) {
        $docRel = ([string]$doc.RelPath).Replace('\', '/').TrimStart('/')
        $docKey = $docRel.ToLowerInvariant()

        if ($entryPointSet.Contains($docKey)) {
            continue
        }

        if (-not $incomingTargets.Contains($docKey)) {
            if ($seenOrphanKeys.Add($docKey)) {
                $orphanedFiles.Add($docRel)
            }
        }
    }

    [object[]]$brokenArray = @()
    if ($brokenLinks.Count -gt 0) {
        $brokenArray = [object[]]@($brokenLinks.ToArray())
    }

    [string[]]$orphanArray = @()
    if ($orphanedFiles.Count -gt 0) {
        $orphanArray = [string[]]@($orphanedFiles.ToArray())
    }

    return New-MdDoctorReport `
        -Root $effectiveDisplayRoot `
        -FilesScanned $docList.Count `
        -LinksChecked $linksChecked `
        -BrokenLinks $brokenArray `
        -OrphanedFiles $orphanArray `
        -FailOnOrphan ([bool]$Options.FailOnOrphan)
}
