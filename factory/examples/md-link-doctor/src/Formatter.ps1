# Table and strict JSON output formatters for md-link-doctor.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

function Format-MdLinkDoctorTable {
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)]
        [psobject]$Report,

        [bool]$FailOnOrphan = $false
    )

    $root = if ($null -ne $Report.root) { [string]$Report.root } else { '' }
    $summary = $Report.summary
    $filesScanned = if ($null -ne $summary) { [int]$summary.filesScanned } else { 0 }
    $linksChecked = if ($null -ne $summary) { [int]$summary.linksChecked } else { 0 }
    $brokenLinkCount = if ($null -ne $summary) { [int]$summary.brokenLinkCount } else { 0 }
    $orphanCount = if ($null -ne $summary) { [int]$summary.orphanCount } else { 0 }
    $exitCode = if ($null -ne $summary) { [int]$summary.exitCode } else { 0 }

    $brokenItems = New-Object 'System.Collections.Generic.List[object]'
    if ($null -ne $Report.brokenLinks) {
        foreach ($item in @($Report.brokenLinks)) {
            if ($null -ne $item) {
                $brokenItems.Add($item)
            }
        }
    }

    $orphanItems = New-Object 'System.Collections.Generic.List[string]'
    if ($null -ne $Report.orphanedFiles) {
        foreach ($orphan in @($Report.orphanedFiles)) {
            if (-not [string]::IsNullOrEmpty([string]$orphan)) {
                $orphanItems.Add([string]$orphan)
            }
        }
    }

    $lines = New-Object 'System.Collections.Generic.List[string]'
    $lines.Add('md-link-doctor Summary')
    $lines.Add("  Root           : $root")
    $lines.Add("  Files scanned  : $filesScanned")
    $lines.Add("  Links checked  : $linksChecked")
    $lines.Add("  Broken links   : $brokenLinkCount")
    $lines.Add("  Orphaned files : $orphanCount")
    $lines.Add("  Exit code      : $exitCode")

    if ($brokenLinkCount -gt 0 -and $brokenItems.Count -gt 0) {
        $lines.Add('')
        $lines.Add('Broken Links:')

        $colSource = 'SOURCE'
        $colLine = 'LINE'
        $colTarget = 'TARGET'
        $colReason = 'REASON'

        $wSource = $colSource.Length
        $wLine = $colLine.Length
        $wTarget = $colTarget.Length
        $wReason = $colReason.Length

        foreach ($bl in $brokenItems) {
            $s = if ($null -ne $bl.source) { [string]$bl.source } else { '' }
            $l = if ($null -ne $bl.line) { [string]$bl.line } else { '' }
            $t = if ($null -ne $bl.rawTarget) { [string]$bl.rawTarget } else { '' }
            $r = if ($null -ne $bl.reason) { [string]$bl.reason } else { '' }

            if ($s.Length -gt $wSource) { $wSource = $s.Length }
            if ($l.Length -gt $wLine) { $wLine = $l.Length }
            if ($t.Length -gt $wTarget) { $wTarget = $t.Length }
            if ($r.Length -gt $wReason) { $wReason = $r.Length }
        }

        $headerLine = '  ' + $colSource.PadRight($wSource) + '  ' + $colLine.PadRight($wLine) + '  ' + $colTarget.PadRight($wTarget) + '  ' + $colReason
        $sepLine = '  ' + ('-' * $wSource) + '  ' + ('-' * $wLine) + '  ' + ('-' * $wTarget) + '  ' + ('-' * $wReason)
        $lines.Add($headerLine)
        $lines.Add($sepLine)

        foreach ($bl in $brokenItems) {
            $s = if ($null -ne $bl.source) { [string]$bl.source } else { '' }
            $l = if ($null -ne $bl.line) { [string]$bl.line } else { '' }
            $t = if ($null -ne $bl.rawTarget) { [string]$bl.rawTarget } else { '' }
            $r = if ($null -ne $bl.reason) { [string]$bl.reason } else { '' }

            $row = '  ' + $s.PadRight($wSource) + '  ' + $l.PadRight($wLine) + '  ' + $t.PadRight($wTarget) + '  ' + $r
            $lines.Add($row)
        }
    }

    if ($orphanCount -gt 0 -and $orphanItems.Count -gt 0) {
        $severityLabel = if ($FailOnOrphan) { 'Error' } else { 'Warning' }
        $lines.Add('')
        $lines.Add("Orphaned Files ($severityLabel):")
        foreach ($orphanPath in $orphanItems) {
            $lines.Add("  $orphanPath")
        }
    }

    if ($brokenLinkCount -eq 0 -and $orphanCount -eq 0) {
        $lines.Add('')
        $lines.Add('Status: OK - No broken links or orphaned files found.')
    }

    return ($lines.ToArray() -join [Environment]::NewLine)
}

function Format-MdLinkDoctorJson {
    [CmdletBinding()]
    [OutputType([string])]
    param(
        [Parameter(Mandatory = $true)]
        [psobject]$Report
    )

    $brokenList = New-Object 'System.Collections.Generic.List[object]'
    if ($null -ne $Report.brokenLinks) {
        foreach ($item in @($Report.brokenLinks)) {
            if ($null -ne $item) {
                $resolvedPathVal = if ($null -eq $item.resolvedPath -or [string]::IsNullOrEmpty([string]$item.resolvedPath)) {
                    $null
                } else {
                    [string]$item.resolvedPath
                }

                $anchorVal = if ($null -eq $item.anchor -or [string]::IsNullOrEmpty([string]$item.anchor)) {
                    $null
                } else {
                    [string]$item.anchor
                }

                $entry = [ordered]@{
                    source       = [string]$item.source
                    line         = [int]$item.line
                    rawTarget    = [string]$item.rawTarget
                    resolvedPath = $resolvedPathVal
                    anchor       = $anchorVal
                    reason       = [string]$item.reason
                }
                $brokenList.Add($entry)
            }
        }
    }

    if ($brokenList.Count -gt 1) {
        $brokenComparer = [System.Comparison[object]]{
            param($a, $b)
            $cmp = [System.StringComparer]::OrdinalIgnoreCase.Compare([string]$a['source'], [string]$b['source'])
            if ($cmp -ne 0) { return $cmp }
            $cmp = ([int]$a['line']).CompareTo([int]$b['line'])
            if ($cmp -ne 0) { return $cmp }
            return [System.StringComparer]::Ordinal.Compare([string]$a['rawTarget'], [string]$b['rawTarget'])
        }
        $brokenList.Sort($brokenComparer)
    }

    # Explicit ArrayList guarantees Windows PowerShell 5.1 ConvertTo-Json ALWAYS emits JSON arrays
    # for 0, 1, and 2+ elements (never null and never unwrapped singletons).
    $brokenArray = New-Object 'System.Collections.ArrayList'
    foreach ($sortedItem in $brokenList) {
        [void]$brokenArray.Add($sortedItem)
    }

    $orphanList = New-Object 'System.Collections.Generic.List[string]'
    if ($null -ne $Report.orphanedFiles) {
        foreach ($orphan in @($Report.orphanedFiles)) {
            if (-not [string]::IsNullOrEmpty([string]$orphan)) {
                $orphanList.Add([string]$orphan)
            }
        }
    }

    if ($orphanList.Count -gt 1) {
        $orphanList.Sort([System.StringComparer]::OrdinalIgnoreCase)
    }

    $orphanArray = New-Object 'System.Collections.ArrayList'
    foreach ($sortedOrphan in $orphanList) {
        [void]$orphanArray.Add($sortedOrphan)
    }

    $summary = $Report.summary
    $filesScanned = if ($null -ne $summary) { [int]$summary.filesScanned } else { 0 }
    $linksChecked = if ($null -ne $summary) { [int]$summary.linksChecked } else { 0 }
    $brokenLinkCount = if ($null -ne $summary) { [int]$summary.brokenLinkCount } else { [int]$brokenArray.Count }
    $orphanCount = if ($null -ne $summary) { [int]$summary.orphanCount } else { [int]$orphanArray.Count }
    $exitCode = if ($null -ne $summary) { [int]$summary.exitCode } else { 0 }

    $payload = [ordered]@{
        root          = if ($null -ne $Report.root) { [string]$Report.root } else { '' }
        summary       = [ordered]@{
            filesScanned    = $filesScanned
            linksChecked    = $linksChecked
            brokenLinkCount = $brokenLinkCount
            orphanCount     = $orphanCount
            exitCode        = $exitCode
        }
        brokenLinks   = $brokenArray
        orphanedFiles = $orphanArray
    }

    $rawJson = ConvertTo-Json -InputObject $payload -Depth 6
    # Normalize Windows PowerShell 5.1 multi-line empty arrays (`[\r\n   ]`) to canonical `[]`.
    # Unescaped newlines are illegal inside JSON strings, so this only matches empty JSON arrays.
    $normalizedJson = [regex]::Replace($rawJson, '\[\s*\r?\n\s*\]', '[]')

    return $normalizedJson
}
