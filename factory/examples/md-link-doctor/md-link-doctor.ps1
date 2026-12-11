# Thin CLI entrypoint for md-link-doctor.
# Intentionally omits [CmdletBinding()] and param(...) so Windows PowerShell 5.1
# passes raw POSIX (--flag) and PowerShell (-Flag) tokens verbatim via $args.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

$ErrorActionPreference = 'Stop'

[object[]]$rawCliArgs = @($args)

try {
    $srcDir = Join-Path -Path $PSScriptRoot -ChildPath 'src'
    $modulePath = Join-Path -Path $srcDir -ChildPath 'MdLinkDoctor.psm1'

    if (-not (Test-Path -LiteralPath $modulePath -PathType Leaf)) {
        [Console]::Error.WriteLine("Error: Required module file not found: '$modulePath'")
        exit 2
    }

    $null = Import-Module -Name $modulePath -Force -DisableNameChecking

    $parsed = Resolve-MdLinkDoctorCliArgs -RawArgs $rawCliArgs

    if ($parsed.ShowHelp) {
        Write-Output (Get-MdLinkDoctorUsage)
        exit 0
    }

    if (-not $parsed.Ok) {
        [Console]::Error.WriteLine("Error: $($parsed.ErrorMessage)")
        exit 2
    }

    $targetPath = [string]$parsed.Options.RootPath
    if (-not (Test-Path -LiteralPath $targetPath -PathType Container)) {
        if (Test-Path -LiteralPath $targetPath -PathType Leaf) {
            [Console]::Error.WriteLine("Error: Target path is a file, not a directory: '$targetPath'")
        } else {
            [Console]::Error.WriteLine("Error: Target directory does not exist: '$targetPath'")
        }
        exit 2
    }

    $report = Invoke-MdLinkDoctor -Options $parsed.Options -DisplayRoot $targetPath

    if ($parsed.Options.Json) {
        $output = Format-MdLinkDoctorJson -Report $report
    } else {
        $output = Format-MdLinkDoctorTable -Report $report -FailOnOrphan $parsed.Options.FailOnOrphan
    }

    Write-Output $output
    exit ([int]$report.summary.exitCode)
} catch {
    $errorMessage = if ($null -ne $_.Exception -and -not [string]::IsNullOrWhiteSpace($_.Exception.Message)) {
        $_.Exception.Message
    } else {
        [string]$_
    }
    [Console]::Error.WriteLine("Error: $errorMessage")
    exit 2
}
