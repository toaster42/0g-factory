# Recursively parses all PowerShell source, module, manifest, and test files
# using the built-in PowerShell AST Parser to detect syntax errors and
# PowerShell 7-only syntax regressions under Windows PowerShell 5.1.

param(
    [string]$RootPath = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $RootPath -PathType Container)) {
    [Console]::Error.WriteLine("Syntax check error: Root directory not found: '$RootPath'")
    exit 1
}

$resolvedRoot = [System.IO.Path]::GetFullPath($RootPath).TrimEnd([System.IO.Path]::DirectorySeparatorChar, [System.IO.Path]::AltDirectorySeparatorChar)
$targetExtensions = @('.ps1', '.psm1', '.psd1')

$files = @(
    Get-ChildItem -LiteralPath $resolvedRoot -Recurse -File |
        Where-Object { $targetExtensions -contains $_.Extension.ToLowerInvariant() } |
        Sort-Object -Property FullName
)

if ($files.Count -eq 0) {
    [Console]::Error.WriteLine("Syntax check error: No PowerShell files (*.ps1, *.psm1, *.psd1) found under '$resolvedRoot'.")
    exit 1
}

$totalErrors = 0

foreach ($file in $files) {
    $tokens = $null
    $parseErrors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$parseErrors)

    if ($null -ne $parseErrors -and $parseErrors.Count -gt 0) {
        $relPath = $file.FullName
        if ($relPath.StartsWith($resolvedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            $relPath = $relPath.Substring($resolvedRoot.Length).TrimStart('\', '/').Replace('\', '/')
        }

        foreach ($err in $parseErrors) {
            $totalErrors++
            $line = $err.Extent.StartLineNumber
            $col = $err.Extent.StartColumnNumber
            [Console]::Error.WriteLine("${relPath}:${line}:${col}: [$($err.ErrorId)] $($err.Message)")
        }
    }
}

if ($totalErrors -gt 0) {
    [Console]::Error.WriteLine("Syntax check failed: $totalErrors error(s) found across $($files.Count) file(s).")
    exit 1
}

Write-Output "Syntax check passed: $($files.Count) PowerShell file(s) parsed with 0 errors."
exit 0
