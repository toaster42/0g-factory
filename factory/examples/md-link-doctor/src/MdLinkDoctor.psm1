# Public module facade for md-link-doctor.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

. (Join-Path -Path $PSScriptRoot -ChildPath 'Contracts.ps1')

$optionalSourceFiles = @(
    'Scanner.ps1',
    'MarkdownParser.ps1',
    'Validator.ps1',
    'CliArgs.ps1',
    'Formatter.ps1'
)

foreach ($sourceFile in $optionalSourceFiles) {
    $sourcePath = Join-Path -Path $PSScriptRoot -ChildPath $sourceFile
    if (Test-Path -LiteralPath $sourcePath -PathType Leaf) {
        . $sourcePath
    }
}

function Invoke-MdLinkDoctor {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [Parameter(Mandatory = $true)]
        [psobject]$Options,

        [AllowNull()]
        [string]$DisplayRoot = $null
    )

    if ($null -eq $Options -or [string]::IsNullOrWhiteSpace([string]$Options.RootPath)) {
        throw (New-Object System.ArgumentException('Options.RootPath must be a non-empty directory path.'))
    }

    $rawRoot = [string]$Options.RootPath
    $canonicalRoot = Get-CanonicalPath -Path $rawRoot

    if (-not (Test-Path -LiteralPath $canonicalRoot -PathType Container)) {
        throw (New-Object System.IO.DirectoryNotFoundException("Target path does not exist or is not a directory: '$rawRoot' (resolved: '$canonicalRoot')."))
    }

    $effectiveRoot = if (-not [string]::IsNullOrEmpty($DisplayRoot)) {
        $DisplayRoot
    } else {
        $rawRoot
    }

    [string[]]$excludePatterns = @()
    if ($null -ne $Options.ExcludePatterns) {
        $excludePatterns = [string[]]@($Options.ExcludePatterns)
    }

    [string[]]$entryPoints = @()
    if ($null -ne $Options.EntryPoints) {
        $entryPoints = [string[]]@($Options.EntryPoints)
    }

    $normalizedOptions = New-MdScanOptions `
        -RootPath $canonicalRoot `
        -ExcludePatterns $excludePatterns `
        -EntryPoints $entryPoints `
        -FailOnOrphan ([bool]$Options.FailOnOrphan) `
        -Json ([bool]$Options.Json)

    $scannedFiles = @(Get-MdScanFiles -RootPath $canonicalRoot -ExcludePatterns $normalizedOptions.ExcludePatterns)

    $docList = New-Object 'System.Collections.Generic.List[object]'
    foreach ($fileItem in $scannedFiles) {
        if ($null -ne $fileItem) {
            $doc = ConvertFrom-MdDocument -FullPath $fileItem.FullPath -RelPath $fileItem.RelPath
            $docList.Add($doc)
        }
    }

    [object[]]$docs = @()
    if ($docList.Count -gt 0) {
        $docs = [object[]]@($docList.ToArray())
    }

    $documentParser = {
        param($fp, $rp)
        ConvertFrom-MdDocument -FullPath $fp -RelPath $rp
    }

    return Invoke-MdValidation `
        -Documents $docs `
        -Options $normalizedOptions `
        -DisplayRoot $effectiveRoot `
        -DocumentParser $documentParser
}

$publicApiFunctions = @(
    'New-MdScanOptions',
    'New-MdLinkReference',
    'New-MdDocument',
    'New-MdBrokenLink',
    'New-MdDoctorReport',
    'Get-CanonicalPath',
    'ConvertTo-NormalizedRelPath',
    'Test-PathWithinRoot',
    'Get-MdScanFiles',
    'ConvertTo-GfmSlug',
    'ConvertFrom-MdContent',
    'ConvertFrom-MdDocument',
    'Invoke-MdValidation',
    'Get-MdLinkDoctorUsage',
    'Resolve-MdLinkDoctorCliArgs',
    'Format-MdLinkDoctorTable',
    'Format-MdLinkDoctorJson',
    'Invoke-MdLinkDoctor'
)

$functionsToExport = @(
    foreach ($fnName in $publicApiFunctions) {
        if (Test-Path -LiteralPath ("Function:\$fnName")) {
            $fnName
        }
    }
)

Export-ModuleMember -Function $functionsToExport
