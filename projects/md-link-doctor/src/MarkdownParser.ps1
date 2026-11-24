# Markdown/GFM parser for links, ATX headings, GFM slugs, and explicit HTML anchors.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

function Find-MdClosingBackticks {
    [CmdletBinding()]
    [OutputType([int])]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Text,

        [Parameter(Mandatory = $true)]
        [int]$StartIndex,

        [Parameter(Mandatory = $true)]
        [int]$TickCount
    )

    $len = $Text.Length
    $pos = $StartIndex
    $backtick = [char]96

    while ($pos -lt $len) {
        if ($Text[$pos] -eq $backtick) {
            $run = 0
            while (($pos + $run -lt $len) -and ($Text[$pos + $run] -eq $backtick)) {
                $run++
            }
            if ($run -eq $TickCount) {
                return $pos
            }
            $pos += $run
        } else {
            $pos++
        }
    }

    return -1
}

function ConvertFrom-MdLineCommentsAndCode {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$Line,

        [Parameter(Mandatory = $true)]
        [bool]$InHtmlComment
    )

    $withoutComments = New-Object System.Text.StringBuilder
    $withoutCommentsAndCode = New-Object System.Text.StringBuilder

    $len = $Line.Length
    $pos = 0
    $commentState = $InHtmlComment
    $backtick = [char]96

    while ($pos -lt $len) {
        if ($commentState) {
            $endIdx = $Line.IndexOf('-->', $pos, [System.StringComparison]::Ordinal)
            if ($endIdx -lt 0) {
                break
            }
            $pos = $endIdx + 3
            $commentState = $false
            continue
        }

        if (($pos + 3 -lt $len) -and ($Line.Substring($pos, 4) -ceq '<!--')) {
            $commentState = $true
            $pos += 4
            continue
        }

        if ($Line[$pos] -eq $backtick) {
            $tickCount = 0
            while (($pos + $tickCount -lt $len) -and ($Line[$pos + $tickCount] -eq $backtick)) {
                $tickCount++
            }

            $closeStart = Find-MdClosingBackticks -Text $Line -StartIndex ($pos + $tickCount) -TickCount $tickCount
            if ($closeStart -ge 0) {
                $closeEnd = $closeStart + $tickCount
                $null = $withoutComments.Append($Line, $pos, $closeEnd - $pos)
                $null = $withoutCommentsAndCode.Append(' ')
                $pos = $closeEnd
                continue
            } else {
                $null = $withoutComments.Append($Line, $pos, $tickCount)
                $null = $withoutCommentsAndCode.Append($Line, $pos, $tickCount)
                $pos += $tickCount
                continue
            }
        }

        $ch = $Line[$pos]
        $null = $withoutComments.Append($ch)
        $null = $withoutCommentsAndCode.Append($ch)
        $pos++
    }

    return [PSCustomObject]@{
        WithoutComments        = $withoutComments.ToString()
        WithoutCommentsAndCode = $withoutCommentsAndCode.ToString()
        InHtmlComment          = $commentState
    }
}

function ConvertTo-GfmSlug {
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [AllowNull()]
        [AllowEmptyString()]
        [string]$HeadingText = ''
    )

    if ([string]::IsNullOrWhiteSpace($HeadingText)) {
        return ''
    }

    # Protect inline code spans so HTML-like text or emphasis markers inside backticks are preserved as plain code text.
    $codeSpans = New-Object 'System.Collections.Generic.List[string]'
    $sb = New-Object System.Text.StringBuilder
    $backtick = [char]96
    $sentinel = [string][char]1
    $len = $HeadingText.Length
    $pos = 0

    while ($pos -lt $len) {
        if ($HeadingText[$pos] -eq $backtick) {
            $tickCount = 0
            while (($pos + $tickCount -lt $len) -and ($HeadingText[$pos + $tickCount] -eq $backtick)) {
                $tickCount++
            }

            $closeStart = Find-MdClosingBackticks -Text $HeadingText -StartIndex ($pos + $tickCount) -TickCount $tickCount
            if ($closeStart -ge 0) {
                $inner = $HeadingText.Substring($pos + $tickCount, $closeStart - ($pos + $tickCount))
                if ($inner.Length -ge 2 -and $inner.StartsWith(' ') -and $inner.EndsWith(' ') -and (-not [string]::IsNullOrWhiteSpace($inner))) {
                    $inner = $inner.Substring(1, $inner.Length - 2)
                }
                $idx = $codeSpans.Count
                $codeSpans.Add($inner)
                $null = $sb.Append($sentinel + 'CODE' + $idx + $sentinel)
                $pos = $closeStart + $tickCount
                continue
            } else {
                $null = $sb.Append($HeadingText, $pos, $tickCount)
                $pos += $tickCount
                continue
            }
        }

        $null = $sb.Append($HeadingText[$pos])
        $pos++
    }

    $text = $sb.ToString()

    # Strip images: ![alt](url) -> alt and ![alt][ref] -> alt
    $imageInlineRegex = '!\[((?:[^\[\]]|\[[^\]]*\])*)\]\(\s*(?:<[^>]+>|(?:[^()\s]|\([^()\s]*\))+)(?:\s+(?:"[^"]*"|''[^'']*''|\([^)]*\)))?\s*\)'
    $imageRefRegex = '!\[([^\]]*)\]\[[^\]]*\]'
    do {
        $prev = $text
        $text = [regex]::Replace($text, $imageInlineRegex, '$1')
        $text = [regex]::Replace($text, $imageRefRegex, '$1')
    } while ($text -cne $prev)

    # Strip links: [text](url) -> text and [text][ref] -> text
    $linkInlineRegex = '\[((?:[^\[\]]|\[[^\]]*\])*)\]\(\s*(?:<[^>]+>|(?:[^()\s]|\([^()\s]*\))+)(?:\s+(?:"[^"]*"|''[^'']*''|\([^)]*\)))?\s*\)'
    $linkRefRegex = '\[([^\]]+)\]\[[^\]]*\]'
    do {
        $prev = $text
        $text = [regex]::Replace($text, $linkInlineRegex, '$1')
        $text = [regex]::Replace($text, $linkRefRegex, '$1')
    } while ($text -cne $prev)

    # Strip HTML tags
    $text = [regex]::Replace($text, '<[^>]+>', '')

    # Strip emphasis wrappers (**text**, ~~text~~, *text*, boundary __text__, and boundary _text_)
    # Preserves underscores inside identifiers such as foo_bar.
    do {
        $prev = $text
        $text = [regex]::Replace($text, '\*\*(.+?)\*\*', '$1')
        $text = [regex]::Replace($text, '~~(.+?)~~', '$1')
        $text = [regex]::Replace($text, '\*(.+?)\*', '$1')
        $text = [regex]::Replace($text, '(?<![\p{L}\p{N}])__(.+?)__(?![\p{L}\p{N}])', '$1')
        $text = [regex]::Replace($text, '(?<![\p{L}\p{N}])_([^_]+)_(?![\p{L}\p{N}])', '$1')
    } while ($text -cne $prev)

    # Restore protected inline code span inner text
    for ($i = 0; $i -lt $codeSpans.Count; $i++) {
        $token = $sentinel + 'CODE' + $i + $sentinel
        $text = $text.Replace($token, $codeSpans[$i])
    }

    $text = $text.Trim().ToLowerInvariant()
    $text = [regex]::Replace($text, '[^\p{L}\p{N}\s_-]', '')
    $text = [regex]::Replace($text, '\s', '-')

    return $text
}

function ConvertFrom-MdContent {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [AllowNull()]
        [AllowEmptyString()]
        [string]$Content = '',

        [Parameter(Mandatory = $true)]
        [string]$FullPath,

        [Parameter(Mandatory = $true)]
        [string]$RelPath
    )

    if ([string]::IsNullOrEmpty($Content)) {
        return (New-MdDocument -FullPath $FullPath -RelPath $RelPath -Links @() -Anchors @())
    }

    $normalizedContent = $Content.Replace("`r`n", "`n").Replace("`r", "`n")
    $rawLines = $normalizedContent.Split("`n")

    # Precompiled regexes for Pass 1 & Pass 2
    $fenceOpenRegex = New-Object System.Text.RegularExpressions.Regex('^\s{0,3}(`{3,}|~{3,})(.*)$')
    $fenceCloseRegex = New-Object System.Text.RegularExpressions.Regex('^\s{0,3}(`{3,}|~{3,})\s*$')
    $atxHeadingRegex = New-Object System.Text.RegularExpressions.Regex('^\s{0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$')
    $htmlAnchorTagRegex = New-Object System.Text.RegularExpressions.Regex('<a\b([^>]*)>', [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
    $htmlAnchorAttrRegex = New-Object System.Text.RegularExpressions.Regex('\b(?:id|name)\s*=\s*["'']([^"'']+)["'']', [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
    $refDefRegex = New-Object System.Text.RegularExpressions.Regex('^\s{0,3}\[([^\]]+)\]:[ \t]*(?:<([^>]+)>|(\S+))(?:[ \t]+(?:"[^"]*"|''[^'']*''|\([^)]*\)))?[ \t]*$')

    $inlineLinkRegex = New-Object System.Text.RegularExpressions.Regex('(!?)\[((?:[^\[\]]|\[[^\]]*\])*)\]\(\s*(<[^>]+>|(?:[^()\s]|\([^()\s]*\))+)(?:\s+(?:"[^"]*"|''[^'']*''|\([^)]*\)))?\s*\)')
    $fullRefLinkRegex = New-Object System.Text.RegularExpressions.Regex('!?\[([^\]]*)\]\[([^\]]*)\]')
    $shortcutRefLinkRegex = New-Object System.Text.RegularExpressions.Regex('!?\[([^\]]+)\](?![(\[])')

    $inFence = $false
    $fenceChar = ''
    $fenceLen = 0
    $inHtmlComment = $false

    $anchors = New-Object 'System.Collections.Generic.List[string]'
    $emittedAnchors = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $headingSlugSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $slugCounts = @{}
    $refDefinitions = @{}
    $cleanedLines = New-Object 'System.Collections.Generic.List[object]'

    # Pass 1: Fenced code blocks, HTML comments, ATX headings, explicit HTML anchors, reference definitions
    for ($i = 0; $i -lt $rawLines.Length; $i++) {
        $lineNum = $i + 1
        $line = $rawLines[$i]

        if ($inFence) {
            $closeMatch = $fenceCloseRegex.Match($line)
            if ($closeMatch.Success) {
                $marker = $closeMatch.Groups[1].Value
                if (($marker[0].ToString() -eq $fenceChar) -and ($marker.Length -ge $fenceLen)) {
                    $inFence = $false
                    $fenceChar = ''
                    $fenceLen = 0
                }
            }
            continue
        }

        if (-not $inHtmlComment) {
            $openMatch = $fenceOpenRegex.Match($line)
            if ($openMatch.Success) {
                $marker = $openMatch.Groups[1].Value
                $infoString = $openMatch.Groups[2].Value
                $openerChar = $marker[0].ToString()
                # Per CommonMark, backtick fence info strings cannot contain backticks (prevents matching inline ```code```)
                $isBacktickInline = ($openerChar -eq ([string][char]96)) -and ($infoString.IndexOf([char]96) -ge 0)
                if (-not $isBacktickInline) {
                    $inFence = $true
                    $fenceChar = $openerChar
                    $fenceLen = $marker.Length
                    continue
                }
            }
        }

        $lineState = ConvertFrom-MdLineCommentsAndCode -Line $line -InHtmlComment $inHtmlComment
        $inHtmlComment = $lineState.InHtmlComment
        $lineNoComments = $lineState.WithoutComments
        $lineForLinks = $lineState.WithoutCommentsAndCode

        if ([string]::IsNullOrWhiteSpace($lineNoComments)) {
            continue
        }

        # Reference link definitions (skip adding to cleanedLines so they are not re-parsed as shortcut links)
        $refMatch = $refDefRegex.Match($lineNoComments)
        if ($refMatch.Success) {
            $rawLabel = $refMatch.Groups[1].Value
            $normLabel = [regex]::Replace($rawLabel.Trim().ToLowerInvariant(), '\s+', ' ')
            $dest = if ($refMatch.Groups[2].Success) {
                $refMatch.Groups[2].Value.Trim()
            } else {
                $refMatch.Groups[3].Value.Trim()
            }
            if (-not [string]::IsNullOrEmpty($normLabel) -and -not $refDefinitions.ContainsKey($normLabel)) {
                $refDefinitions[$normLabel] = $dest
            }
            continue
        }

        # ATX headings
        $headingMatch = $atxHeadingRegex.Match($lineNoComments)
        if ($headingMatch.Success) {
            $rawHeadingText = $headingMatch.Groups[2].Value
            $baseSlug = ConvertTo-GfmSlug -HeadingText $rawHeadingText
            if (-not [string]::IsNullOrEmpty($baseSlug)) {
                $candidate = $baseSlug
                if ($headingSlugSet.Contains($candidate)) {
                    $suffix = if ($slugCounts.ContainsKey($baseSlug)) { [int]$slugCounts[$baseSlug] } else { 1 }
                    while ($headingSlugSet.Contains("$baseSlug-$suffix")) {
                        $suffix++
                    }
                    $candidate = "$baseSlug-$suffix"
                    $slugCounts[$baseSlug] = $suffix + 1
                } else {
                    $slugCounts[$baseSlug] = 1
                }

                $null = $headingSlugSet.Add($candidate)
                if ($emittedAnchors.Add($candidate)) {
                    $anchors.Add($candidate)
                }
            }
        }

        # Explicit HTML anchors (<a id="..."> / <a name="...">) on comment- and inline-code-stripped text
        $tagMatches = $htmlAnchorTagRegex.Matches($lineForLinks)
        foreach ($tagMatch in $tagMatches) {
            $attrs = $tagMatch.Groups[1].Value
            $attrMatches = $htmlAnchorAttrRegex.Matches($attrs)
            foreach ($attrMatch in $attrMatches) {
                $anchorVal = $attrMatch.Groups[1].Value.Trim().ToLowerInvariant()
                if (-not [string]::IsNullOrEmpty($anchorVal) -and $emittedAnchors.Add($anchorVal)) {
                    $anchors.Add($anchorVal)
                }
            }
        }

        if (-not [string]::IsNullOrWhiteSpace($lineForLinks)) {
            $cleanedLines.Add([PSCustomObject]@{
                LineNumber = $lineNum
                Text       = $lineForLinks
            })
        }
    }

    # Pass 2: Extract inline, image, full/collapsed reference, and shortcut reference links
    $links = New-Object 'System.Collections.Generic.List[object]'

    foreach ($entry in $cleanedLines) {
        $lineNum = $entry.LineNumber
        $workText = $entry.Text
        $workChars = $workText.ToCharArray()
        $lineMatches = New-Object 'System.Collections.Generic.List[object]'

        # 2a. Inline and image links
        $inlineMatches = $inlineLinkRegex.Matches($workText)
        foreach ($m in $inlineMatches) {
            $isImage = ($m.Groups[1].Value -eq '!')
            $innerLabel = $m.Groups[2].Value
            $rawDest = $m.Groups[3].Value.Trim()

            if ($rawDest.StartsWith('<') -and $rawDest.EndsWith('>') -and $rawDest.Length -ge 2) {
                $rawDest = $rawDest.Substring(1, $rawDest.Length - 2).Trim()
            }

            $kind = if ($isImage) { 'image' } else { 'inline' }
            $lineMatches.Add([PSCustomObject]@{
                Index = $m.Index
                Link  = (New-MdLinkReference -SourceRelPath $RelPath -Line $lineNum -RawTarget $rawDest -Kind $kind)
            })

            # Also extract linked image inside an inline link such as [![Alt](badge.png)](guide.md)
            if ((-not $isImage) -and ($innerLabel.IndexOf('](') -ge 0)) {
                $nestedMatches = $inlineLinkRegex.Matches($innerLabel)
                foreach ($nm in $nestedMatches) {
                    $nestedIsImage = ($nm.Groups[1].Value -eq '!')
                    $nestedDest = $nm.Groups[3].Value.Trim()
                    if ($nestedDest.StartsWith('<') -and $nestedDest.EndsWith('>') -and $nestedDest.Length -ge 2) {
                        $nestedDest = $nestedDest.Substring(1, $nestedDest.Length - 2).Trim()
                    }
                    $nestedKind = if ($nestedIsImage) { 'image' } else { 'inline' }
                    $lineMatches.Add([PSCustomObject]@{
                        Index = $m.Index + 1 + $nm.Index
                        Link  = (New-MdLinkReference -SourceRelPath $RelPath -Line $lineNum -RawTarget $nestedDest -Kind $nestedKind)
                    })
                }
            }

            for ($c = $m.Index; $c -lt ($m.Index + $m.Length); $c++) {
                $workChars[$c] = ' '
            }
        }

        if ($refDefinitions.Count -gt 0) {
            $afterInline = New-Object string -ArgumentList (,$workChars)

            # 2b. Full and collapsed reference links: [text][label], ![alt][label], [label][]
            $fullRefMatches = $fullRefLinkRegex.Matches($afterInline)
            foreach ($m in $fullRefMatches) {
                $firstGroup = $m.Groups[1].Value
                $secondGroup = $m.Groups[2].Value
                $rawLabel = if (-not [string]::IsNullOrWhiteSpace($secondGroup)) { $secondGroup } else { $firstGroup }
                $normLabel = [regex]::Replace($rawLabel.Trim().ToLowerInvariant(), '\s+', ' ')

                if (-not [string]::IsNullOrEmpty($normLabel) -and $refDefinitions.ContainsKey($normLabel)) {
                    $lineMatches.Add([PSCustomObject]@{
                        Index = $m.Index
                        Link  = (New-MdLinkReference -SourceRelPath $RelPath -Line $lineNum -RawTarget $refDefinitions[$normLabel] -Kind 'reference')
                    })

                    for ($c = $m.Index; $c -lt ($m.Index + $m.Length); $c++) {
                        $workChars[$c] = ' '
                    }
                }
            }

            $afterFullRef = New-Object string -ArgumentList (,$workChars)

            # 2c. Shortcut reference links: [label] (not followed by '(' or '[')
            $shortcutMatches = $shortcutRefLinkRegex.Matches($afterFullRef)
            foreach ($m in $shortcutMatches) {
                $normLabel = [regex]::Replace($m.Groups[1].Value.Trim().ToLowerInvariant(), '\s+', ' ')
                if (-not [string]::IsNullOrEmpty($normLabel) -and $refDefinitions.ContainsKey($normLabel)) {
                    $lineMatches.Add([PSCustomObject]@{
                        Index = $m.Index
                        Link  = (New-MdLinkReference -SourceRelPath $RelPath -Line $lineNum -RawTarget $refDefinitions[$normLabel] -Kind 'reference')
                    })
                }
            }
        }

        if ($lineMatches.Count -gt 1) {
            $indexComparer = [System.Comparison[object]]{
                param($a, $b)
                return ([int]$a.Index).CompareTo([int]$b.Index)
            }
            $lineMatches.Sort($indexComparer)
        }

        foreach ($lm in $lineMatches) {
            $links.Add($lm.Link)
        }
    }

    [object[]]$linkArray = @()
    if ($links.Count -gt 0) {
        $linkArray = [object[]]@($links.ToArray())
    }

    [string[]]$anchorArray = @()
    if ($anchors.Count -gt 0) {
        $anchorArray = [string[]]@($anchors.ToArray())
    }

    return (New-MdDocument -FullPath $FullPath -RelPath $RelPath -Links $linkArray -Anchors $anchorArray)
}

function ConvertFrom-MdDocument {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$FullPath,

        [Parameter(Mandatory = $true)]
        [ValidateNotNullOrEmpty()]
        [string]$RelPath
    )

    if (-not (Test-Path -LiteralPath $FullPath -PathType Leaf)) {
        throw (New-Object System.IO.FileNotFoundException("Markdown file not found: '$FullPath'.", $FullPath))
    }

    $content = [System.IO.File]::ReadAllText($FullPath)
    return (ConvertFrom-MdContent -Content $content -FullPath $FullPath -RelPath $RelPath)
}
