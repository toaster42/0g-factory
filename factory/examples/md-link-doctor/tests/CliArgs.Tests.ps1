$global:ProgressPreference = 'SilentlyContinue'

$projectRoot = Split-Path -Parent $PSScriptRoot
$modulePath = Join-Path -Path $projectRoot -ChildPath 'src\MdLinkDoctor.psm1'

Import-Module -Name $modulePath -Force

Describe 'CLI Argument Parser and Usage Help (AC-9)' {

    Context 'Get-MdLinkDoctorUsage' {
        It 'returns concise multi-line usage text documenting positional path, POSIX flags, PowerShell params, and exit codes' {
            $usage = Get-MdLinkDoctorUsage
            ($usage -is [string]) | Should Be $true
            $usage | Should Match '\[path\]'
            $usage | Should Match '--path'
            $usage | Should Match '-Path'
            $usage | Should Match '--json'
            $usage | Should Match '-Json'
            $usage | Should Match '--exclude'
            $usage | Should Match '-Exclude'
            $usage | Should Match '--entry'
            $usage | Should Match '-EntryPoint'
            $usage | Should Match '--fail-on-orphan'
            $usage | Should Match '-FailOnOrphan'
            $usage | Should Match '--help'
            $usage | Should Match '-h'
            $usage | Should Match '-Help'
            $usage | Should Match '0'
            $usage | Should Match '1'
            $usage | Should Match '2'
        }
    }

    Context 'Defaults and Positional Path' {
        It 'returns default options when called with no arguments or null' {
            $resEmpty = Resolve-MdLinkDoctorCliArgs -RawArgs @()
            $resEmpty.Ok | Should Be $true
            $resEmpty.ErrorMessage | Should Be ''
            $resEmpty.ShowHelp | Should Be $false
            $resEmpty.Options.RootPath | Should Be '.'
            $resEmpty.Options.ExcludePatterns.Count | Should Be 0
            $resEmpty.Options.EntryPoints.Count | Should Be 0
            $resEmpty.Options.FailOnOrphan | Should Be $false
            $resEmpty.Options.Json | Should Be $false

            $resNull = Resolve-MdLinkDoctorCliArgs -RawArgs $null
            $resNull.Ok | Should Be $true
            $resNull.Options.RootPath | Should Be '.'

            $resOmitted = Resolve-MdLinkDoctorCliArgs
            $resOmitted.Ok | Should Be $true
            $resOmitted.Options.RootPath | Should Be '.'
        }

        It 'accepts a single positional path before or between flags' {
            $r1 = Resolve-MdLinkDoctorCliArgs -RawArgs @('docs')
            $r1.Ok | Should Be $true
            $r1.Options.RootPath | Should Be 'docs'

            $r2 = Resolve-MdLinkDoctorCliArgs -RawArgs @('--json', 'docs/guides', '--fail-on-orphan')
            $r2.Ok | Should Be $true
            $r2.Options.RootPath | Should Be 'docs/guides'
            $r2.Options.Json | Should Be $true
            $r2.Options.FailOnOrphan | Should Be $true
        }
    }

    Context 'POSIX and PowerShell Flag Parity' {
        It 'produces identical options for POSIX flags and PowerShell parameters' {
            $posix = Resolve-MdLinkDoctorCliArgs -RawArgs @(
                '--path', 'docs',
                '--json',
                '--exclude', 'drafts,archive',
                '--exclude', 'temp',
                '--entry', 'HOME.md',
                '--entry', 'GUIDE.md,FAQ.md',
                '--fail-on-orphan'
            )

            $psStyle = Resolve-MdLinkDoctorCliArgs -RawArgs @(
                '-Path', 'docs',
                '-Json',
                '-Exclude', 'drafts,archive',
                '-Exclude', 'temp',
                '-EntryPoint', 'HOME.md',
                '-Entry', 'GUIDE.md,FAQ.md',
                '-FailOnOrphan'
            )

            $posix.Ok | Should Be $true
            $psStyle.Ok | Should Be $true
            $posix.ShowHelp | Should Be $false
            $psStyle.ShowHelp | Should Be $false

            $posix.Options.RootPath | Should Be 'docs'
            $psStyle.Options.RootPath | Should Be $posix.Options.RootPath
            $posix.Options.Json | Should Be $true
            $psStyle.Options.Json | Should Be $posix.Options.Json
            $posix.Options.FailOnOrphan | Should Be $true
            $psStyle.Options.FailOnOrphan | Should Be $posix.Options.FailOnOrphan

            ($posix.Options.ExcludePatterns -join '|') | Should Be 'drafts|archive|temp'
            ($psStyle.Options.ExcludePatterns -join '|') | Should Be ($posix.Options.ExcludePatterns -join '|')

            ($posix.Options.EntryPoints -join '|') | Should Be 'HOME.md|GUIDE.md|FAQ.md'
            ($psStyle.Options.EntryPoints -join '|') | Should Be ($posix.Options.EntryPoints -join '|')
        }

        It 'matches flags case-insensitively' {
            $res = Resolve-MdLinkDoctorCliArgs -RawArgs @('--PATH', 'wiki', '--JSON', '--FAIL-ON-ORPHAN', '-EXCLUDE', 'old', '-ENTRYPOINT', 'START.md')
            $res.Ok | Should Be $true
            $res.Options.RootPath | Should Be 'wiki'
            $res.Options.Json | Should Be $true
            $res.Options.FailOnOrphan | Should Be $true
            $res.Options.ExcludePatterns[0] | Should Be 'old'
            $res.Options.EntryPoints[0] | Should Be 'START.md'
        }

        It 'supports inline --flag=value and -Flag:value syntax including Windows drive paths and leading-dash values' {
            $rPosix = Resolve-MdLinkDoctorCliArgs -RawArgs @('--path=C:\repo\docs', '--json=true', '--exclude=drafts, old', '--entry=HOME.md, TOC.md', '--fail-on-orphan=true')
            $rPosix.Ok | Should Be $true
            $rPosix.Options.RootPath | Should Be 'C:\repo\docs'
            $rPosix.Options.Json | Should Be $true
            $rPosix.Options.FailOnOrphan | Should Be $true
            ($rPosix.Options.ExcludePatterns -join '|') | Should Be 'drafts|old'
            ($rPosix.Options.EntryPoints -join '|') | Should Be 'HOME.md|TOC.md'

            $rPs = Resolve-MdLinkDoctorCliArgs -RawArgs @('-Path:C:\repo\docs', '-Json:$false', '-FailOnOrphan:$false', '-Exclude:a,b', '-EntryPoint:x.md')
            $rPs.Ok | Should Be $true
            $rPs.Options.RootPath | Should Be 'C:\repo\docs'
            $rPs.Options.Json | Should Be $false
            $rPs.Options.FailOnOrphan | Should Be $false
            ($rPs.Options.ExcludePatterns -join '|') | Should Be 'a|b'
            ($rPs.Options.EntryPoints -join '|') | Should Be 'x.md'

            $rLeadingDash = Resolve-MdLinkDoctorCliArgs -RawArgs @('--path=-dash-dir', '--exclude=-skip-dir', '-Entry:-index.md')
            $rLeadingDash.Ok | Should Be $true
            $rLeadingDash.Options.RootPath | Should Be '-dash-dir'
            $rLeadingDash.Options.ExcludePatterns[0] | Should Be '-skip-dir'
            $rLeadingDash.Options.EntryPoints[0] | Should Be '-index.md'
        }

        It 'supports PowerShell native trailing-colon split tokens (e.g. -Path: docs, -Json: $false)' {
            $res = Resolve-MdLinkDoctorCliArgs -RawArgs @('-Path:', 'docs', '-Json:', $false, '-FailOnOrphan:', $true, '-Exclude:', @('a', 'b'), '-EntryPoint:', @('HOME.md', 'START.md'))
            $res.Ok | Should Be $true
            $res.Options.RootPath | Should Be 'docs'
            $res.Options.Json | Should Be $false
            $res.Options.FailOnOrphan | Should Be $true
            ($res.Options.ExcludePatterns -join '|') | Should Be 'a|b'
            ($res.Options.EntryPoints -join '|') | Should Be 'HOME.md|START.md'
        }

        It 'handles PowerShell array arguments for -Exclude and -EntryPoint, trimming and ignoring empty entries' {
            $res = Resolve-MdLinkDoctorCliArgs -RawArgs @(
                '-Exclude', [string[]]@(' drafts ', 'archive,  ,temp', ''),
                '-EntryPoint', [string[]]@(' HOME.md ', ',GUIDE.md, ')
            )
            $res.Ok | Should Be $true
            $res.Options.ExcludePatterns.Count | Should Be 3
            ($res.Options.ExcludePatterns -join '|') | Should Be 'drafts|archive|temp'
            $res.Options.EntryPoints.Count | Should Be 2
            ($res.Options.EntryPoints -join '|') | Should Be 'HOME.md|GUIDE.md'
        }

        It 'supports explicit false values on --json=false and -Json:false' {
            $r1 = Resolve-MdLinkDoctorCliArgs -RawArgs @('--json=false', '--fail-on-orphan=false')
            $r1.Ok | Should Be $true
            $r1.Options.Json | Should Be $false
            $r1.Options.FailOnOrphan | Should Be $false

            $r2 = Resolve-MdLinkDoctorCliArgs -RawArgs @('-Json:false', '-FailOnOrphan:false')
            $r2.Ok | Should Be $true
            $r2.Options.Json | Should Be $false
            $r2.Options.FailOnOrphan | Should Be $false
        }
    }

    Context 'Help Flags' {
        It 'sets ShowHelp and Ok for --help, -h, -Help, and -?' {
            foreach ($flag in @('--help', '-h', '-Help', '-?', '--HELP', '-H')) {
                $res = Resolve-MdLinkDoctorCliArgs -RawArgs @($flag)
                $res.Ok | Should Be $true
                $res.ShowHelp | Should Be $true
                $res.ErrorMessage | Should Be ''
            }
        }
    }

    Context 'Invalid Arguments and Error Handling' {
        It 'rejects unknown POSIX and PowerShell flags and names the offending flag' {
            $r1 = Resolve-MdLinkDoctorCliArgs -RawArgs @('--not-a-flag')
            $r1.Ok | Should Be $false
            $r1.ShowHelp | Should Be $false
            $r1.ErrorMessage | Should Match '--not-a-flag'

            $r2 = Resolve-MdLinkDoctorCliArgs -RawArgs @('-BogusFlag')
            $r2.Ok | Should Be $false
            $r2.ErrorMessage | Should Match '-BogusFlag'

            $r3 = Resolve-MdLinkDoctorCliArgs -RawArgs @('--unknown=123')
            $r3.Ok | Should Be $false
            $r3.ErrorMessage | Should Match '--unknown=123'
        }

        It 'rejects value-taking flags when no value follows or next token is another flag' {
            $cases = @(
                @('--path'),
                @('-Path'),
                @('-Path:'),
                @('--path='),
                @('--path', '--json'),
                @('-Path', '-Json'),
                @('--exclude'),
                @('-Exclude'),
                @('-Exclude:'),
                @('--exclude='),
                @('--exclude', ' , '),
                @('--exclude', '--json'),
                @('-Exclude', '-FailOnOrphan'),
                @('--entry'),
                @('-EntryPoint'),
                @('-Entry'),
                @('-EntryPoint:'),
                @('--entry='),
                @('--entry', '--fail-on-orphan'),
                @('-EntryPoint', '-Json')
            )

            foreach ($argList in $cases) {
                $res = Resolve-MdLinkDoctorCliArgs -RawArgs $argList
                $res.Ok | Should Be $false
                $res.ErrorMessage | Should Not BeNullOrEmpty
            }
        }

        It 'rejects duplicate or conflicting path arguments' {
            $r1 = Resolve-MdLinkDoctorCliArgs -RawArgs @('docs', '--path', 'other')
            $r1.Ok | Should Be $false
            $r1.ErrorMessage | Should Match 'Duplicate|conflicting'

            $r2 = Resolve-MdLinkDoctorCliArgs -RawArgs @('--path', 'docs', 'other')
            $r2.Ok | Should Be $false
            $r2.ErrorMessage | Should Match 'Duplicate|conflicting'

            $r3 = Resolve-MdLinkDoctorCliArgs -RawArgs @('docs', 'other')
            $r3.Ok | Should Be $false
            $r3.ErrorMessage | Should Match 'Duplicate|conflicting'

            $r4 = Resolve-MdLinkDoctorCliArgs -RawArgs @('--path', 'docs', '-Path', 'other')
            $r4.Ok | Should Be $false
            $r4.ErrorMessage | Should Match 'Duplicate|conflicting'
        }

        It 'rejects invalid boolean values for switch flags' {
            $r1 = Resolve-MdLinkDoctorCliArgs -RawArgs @('--json=maybe')
            $r1.Ok | Should Be $false
            $r1.ErrorMessage | Should Match 'maybe'

            $r2 = Resolve-MdLinkDoctorCliArgs -RawArgs @('-FailOnOrphan:invalid')
            $r2.Ok | Should Be $false
            $r2.ErrorMessage | Should Match 'invalid'
        }
    }
}
