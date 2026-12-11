# Dual-style CLI argument parser (POSIX --flag and PowerShell -Flag) for md-link-doctor.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

function Get-MdLinkDoctorUsage {
    [CmdletBinding()]
    [OutputType([string])]
    param()

    $lines = @(
        'md-link-doctor - Markdown local link, #heading anchor, and orphan file validator',
        '',
        'Usage:',
        '  md-link-doctor.ps1 [path] [options]',
        '',
        'Arguments:',
        '  [path]                           Target root directory to scan (default: .)',
        '',
        'Options (POSIX / PowerShell):',
        '  --path <dir>       | -Path <dir>          Root directory to scan (default: .)',
        '  --json             | -Json                Emit strict machine-readable JSON to stdout',
        '  --exclude <pat>    | -Exclude <pat>       Additional relative directory/glob patterns to skip',
        '                                            (repeatable or comma-separated)',
        '  --entry <relpath>  | -EntryPoint <path>   Additional root-relative .md entrypoints excluded',
        '                                            from orphan reporting (repeatable or comma-separated)',
        '  --fail-on-orphan   | -FailOnOrphan        Return exit code 1 when orphaned .md files exist',
        '  --help, -h         | -Help, -?            Show this usage help and exit 0',
        '',
        'Exit Codes:',
        '  0  Healthy scan (0 broken links; orphans are warnings unless --fail-on-orphan is set)',
        '  1  Validation failure (>= 1 broken links, or >= 1 orphans with --fail-on-orphan)',
        '  2  Usage error (invalid/unknown flag, missing flag value, duplicate path, or invalid target path)'
    )

    return ($lines -join [Environment]::NewLine)
}

function ConvertTo-CliBoolValue {
    param(
        [AllowNull()]
        [object]$RawValue,

        [Parameter(Mandatory = $true)]
        [string]$FlagDisplay
    )

    if ($RawValue -is [bool]) {
        return [PSCustomObject]@{
            Ok           = $true
            Value        = [bool]$RawValue
            ErrorMessage = ''
        }
    }

    if ($null -eq $RawValue) {
        return [PSCustomObject]@{
            Ok           = $false
            Value        = $false
            ErrorMessage = "Flag '$FlagDisplay' requires a boolean value (true or false)."
        }
    }

    $text = ([string]$RawValue).Trim().ToLowerInvariant()
    if ($text -eq 'true' -or $text -eq '$true') {
        return [PSCustomObject]@{
            Ok           = $true
            Value        = $true
            ErrorMessage = ''
        }
    }

    if ($text -eq 'false' -or $text -eq '$false') {
        return [PSCustomObject]@{
            Ok           = $true
            Value        = $false
            ErrorMessage = ''
        }
    }

    return [PSCustomObject]@{
        Ok           = $false
        Value        = $false
        ErrorMessage = "Invalid boolean value '$RawValue' for flag '$FlagDisplay'. Expected true or false."
    }
}

function Expand-CliListValues {
    param(
        [AllowNull()]
        [object]$RawValue
    )

    $results = New-Object 'System.Collections.Generic.List[string]'
    if ($null -eq $RawValue) {
        return [string[]]@()
    }

    $queue = New-Object 'System.Collections.Generic.Queue[object]'
    $queue.Enqueue($RawValue)

    while ($queue.Count -gt 0) {
        $item = $queue.Dequeue()
        if ($null -eq $item) {
            continue
        }

        if (($item -is [System.Collections.IEnumerable]) -and -not ($item -is [string])) {
            foreach ($sub in $item) {
                $queue.Enqueue($sub)
            }
            continue
        }

        $parts = ([string]$item).Split(',')
        foreach ($part in $parts) {
            $trimmed = $part.Trim()
            if (-not [string]::IsNullOrEmpty($trimmed)) {
                $results.Add($trimmed)
            }
        }
    }

    if ($results.Count -eq 0) {
        return [string[]]@()
    }

    return [string[]]@($results.ToArray())
}

function New-MdCliParseResult {
    param(
        [bool]$Ok,
        [string]$ErrorMessage,
        [bool]$ShowHelp,
        [psobject]$Options
    )

    return [PSCustomObject][ordered]@{
        Ok           = [bool]$Ok
        ErrorMessage = [string]$ErrorMessage
        ShowHelp     = [bool]$ShowHelp
        Options      = $Options
    }
}

function Resolve-MdLinkDoctorCliArgs {
    [CmdletBinding()]
    [OutputType([PSCustomObject])]
    param(
        [AllowNull()]
        [AllowEmptyCollection()]
        [object[]]$RawArgs = @()
    )

    $argCount = if ($null -eq $RawArgs) { 0 } else { $RawArgs.Count }

    $rootPath = '.'
    $pathProvided = $false
    $json = $false
    $failOnOrphan = $false
    $showHelp = $false
    $excludeList = New-Object 'System.Collections.Generic.List[string]'
    $entryList = New-Object 'System.Collections.Generic.List[string]'

    for ($i = 0; $i -lt $argCount; $i++) {
        $current = $RawArgs[$i]

        if ($null -eq $current) {
            return (New-MdCliParseResult -Ok $false -ErrorMessage "Empty or null argument at position $i." -ShowHelp $false -Options (New-MdScanOptions))
        }

        if (-not ($current -is [string])) {
            return (New-MdCliParseResult -Ok $false -ErrorMessage "Unexpected non-string argument at position $i." -ShowHelp $false -Options (New-MdScanOptions))
        }

        $token = [string]$current

        if ($token.StartsWith('-')) {
            $flagName = $null
            $hasInlineValue = $false
            $inlineValue = $null
            $hasTrailingColon = $false

            if ($token -match '^(--[^=]+)=(.*)$') {
                $flagName = $Matches[1].ToLowerInvariant()
                $hasInlineValue = $true
                $inlineValue = $Matches[2]
            } elseif ($token -match '^(-[^-:][^:]*):(.*)$') {
                $flagName = $Matches[1].ToLowerInvariant()
                $afterColon = $Matches[2]
                if ($afterColon.Length -gt 0) {
                    $hasInlineValue = $true
                    $inlineValue = $afterColon
                } else {
                    $hasTrailingColon = $true
                }
            } else {
                $flagName = $token.ToLowerInvariant()
            }

            switch ($flagName) {
                { $_ -eq '--help' -or $_ -eq '-h' -or $_ -eq '-help' -or $_ -eq '-?' } {
                    if ($hasInlineValue) {
                        $parsedBool = ConvertTo-CliBoolValue -RawValue $inlineValue -FlagDisplay $token
                        if (-not $parsedBool.Ok) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage $parsedBool.ErrorMessage -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $showHelp = $parsedBool.Value
                    } elseif ($hasTrailingColon) {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Flag '$token' requires a boolean value." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $parsedBool = ConvertTo-CliBoolValue -RawValue $RawArgs[$i] -FlagDisplay $token
                        if (-not $parsedBool.Ok) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage $parsedBool.ErrorMessage -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $showHelp = $parsedBool.Value
                    } else {
                        $showHelp = $true
                    }
                    break
                }

                { $_ -eq '--json' -or $_ -eq '-json' } {
                    if ($hasInlineValue) {
                        $parsedBool = ConvertTo-CliBoolValue -RawValue $inlineValue -FlagDisplay $token
                        if (-not $parsedBool.Ok) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage $parsedBool.ErrorMessage -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $json = $parsedBool.Value
                    } elseif ($hasTrailingColon) {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Flag '$token' requires a boolean value." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $parsedBool = ConvertTo-CliBoolValue -RawValue $RawArgs[$i] -FlagDisplay $token
                        if (-not $parsedBool.Ok) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage $parsedBool.ErrorMessage -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $json = $parsedBool.Value
                    } else {
                        $json = $true
                    }
                    break
                }

                { $_ -eq '--fail-on-orphan' -or $_ -eq '-failonorphan' } {
                    if ($hasInlineValue) {
                        $parsedBool = ConvertTo-CliBoolValue -RawValue $inlineValue -FlagDisplay $token
                        if (-not $parsedBool.Ok) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage $parsedBool.ErrorMessage -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $failOnOrphan = $parsedBool.Value
                    } elseif ($hasTrailingColon) {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Flag '$token' requires a boolean value." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $parsedBool = ConvertTo-CliBoolValue -RawValue $RawArgs[$i] -FlagDisplay $token
                        if (-not $parsedBool.Ok) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage $parsedBool.ErrorMessage -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $failOnOrphan = $parsedBool.Value
                    } else {
                        $failOnOrphan = $true
                    }
                    break
                }

                { $_ -eq '--path' -or $_ -eq '-path' } {
                    $pathVal = $null
                    if ($hasInlineValue) {
                        $pathVal = $inlineValue
                    } elseif ($hasTrailingColon) {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $nextVal = $RawArgs[$i + 1]
                        if ($null -eq $nextVal -or -not ($nextVal -is [string])) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Invalid or missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $pathVal = [string]$nextVal
                    } else {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $nextVal = $RawArgs[$i + 1]
                        if ($null -eq $nextVal -or -not ($nextVal -is [string]) -or ([string]$nextVal).StartsWith('-')) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $pathVal = [string]$nextVal
                    }

                    if ([string]::IsNullOrWhiteSpace($pathVal)) {
                        return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                    }

                    if ($pathProvided) {
                        return (New-MdCliParseResult -Ok $false -ErrorMessage "Duplicate or conflicting path argument '$pathVal' (path was already specified as '$rootPath')." -ShowHelp $false -Options (New-MdScanOptions))
                    }

                    $rootPath = $pathVal
                    $pathProvided = $true
                    break
                }

                { $_ -eq '--exclude' -or $_ -eq '-exclude' } {
                    $rawVal = $null
                    if ($hasInlineValue) {
                        $rawVal = $inlineValue
                    } elseif ($hasTrailingColon) {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $nextVal = $RawArgs[$i + 1]
                        if ($null -eq $nextVal) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $rawVal = $nextVal
                    } else {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $nextVal = $RawArgs[$i + 1]
                        if ($null -eq $nextVal -or (($nextVal -is [string]) -and ([string]$nextVal).StartsWith('-'))) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $rawVal = $nextVal
                    }

                    $expanded = Expand-CliListValues -RawValue $rawVal
                    if ($expanded.Count -eq 0) {
                        return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                    }

                    foreach ($entry in $expanded) {
                        $excludeList.Add($entry)
                    }
                    break
                }

                { $_ -eq '--entry' -or $_ -eq '-entrypoint' -or $_ -eq '-entry' } {
                    $rawVal = $null
                    if ($hasInlineValue) {
                        $rawVal = $inlineValue
                    } elseif ($hasTrailingColon) {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $nextVal = $RawArgs[$i + 1]
                        if ($null -eq $nextVal) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $rawVal = $nextVal
                    } else {
                        if (($i + 1) -ge $argCount) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $nextVal = $RawArgs[$i + 1]
                        if ($null -eq $nextVal -or (($nextVal -is [string]) -and ([string]$nextVal).StartsWith('-'))) {
                            return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                        }
                        $i++
                        $rawVal = $nextVal
                    }

                    $expanded = Expand-CliListValues -RawValue $rawVal
                    if ($expanded.Count -eq 0) {
                        return (New-MdCliParseResult -Ok $false -ErrorMessage "Missing value for flag '$token'." -ShowHelp $false -Options (New-MdScanOptions))
                    }

                    foreach ($entry in $expanded) {
                        $entryList.Add($entry)
                    }
                    break
                }

                default {
                    return (New-MdCliParseResult -Ok $false -ErrorMessage "Unknown flag: '$token'. Run with --help or -Help for usage." -ShowHelp $false -Options (New-MdScanOptions))
                }
            }
        } else {
            if ([string]::IsNullOrWhiteSpace($token)) {
                return (New-MdCliParseResult -Ok $false -ErrorMessage 'Positional path argument cannot be empty.' -ShowHelp $false -Options (New-MdScanOptions))
            }

            if ($pathProvided) {
                return (New-MdCliParseResult -Ok $false -ErrorMessage "Duplicate or conflicting positional path argument '$token' (path was already specified as '$rootPath')." -ShowHelp $false -Options (New-MdScanOptions))
            }

            $rootPath = $token
            $pathProvided = $true
        }
    }

    [string[]]$excludes = if ($excludeList.Count -gt 0) { [string[]]@($excludeList.ToArray()) } else { @() }
    [string[]]$entries = if ($entryList.Count -gt 0) { [string[]]@($entryList.ToArray()) } else { @() }

    $options = New-MdScanOptions `
        -RootPath $rootPath `
        -ExcludePatterns $excludes `
        -EntryPoints $entries `
        -FailOnOrphan $failOnOrphan `
        -Json $json

    return (New-MdCliParseResult -Ok $true -ErrorMessage '' -ShowHelp $showHelp -Options $options)
}
