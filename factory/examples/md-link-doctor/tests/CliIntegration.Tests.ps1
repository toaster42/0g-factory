$global:ProgressPreference = 'SilentlyContinue'

$script:ProjectRoot = Split-Path -Parent $PSScriptRoot
$script:CliScriptPath = Join-Path -Path $script:ProjectRoot -ChildPath 'md-link-doctor.ps1'
$script:ModulePath = Join-Path -Path (Join-Path -Path $script:ProjectRoot -ChildPath 'src') -ChildPath 'MdLinkDoctor.psm1'

function Format-CliProcessArg {
    param(
        [AllowNull()]
        [AllowEmptyString()]
        [string]$Value
    )

    if ($null -eq $Value -or $Value.Length -eq 0) {
        return '""'
    }

    if ($Value -notmatch '[\s"]') {
        return $Value
    }

    $escaped = [regex]::Replace($Value, '(\\*)"', '$1$1\"')
    $escaped = [regex]::Replace($escaped, '(\\+)$', '$1$1')
    return '"' + $escaped + '"'
}

function Invoke-DoctorCli {
    param(
        [AllowNull()]
        [AllowEmptyCollection()]
        [string[]]$Arguments = @(),

        [AllowNull()]
        [string]$WorkingDirectory = $null
    )

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'powershell.exe'
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true

    if (-not [string]::IsNullOrEmpty($WorkingDirectory)) {
        $psi.WorkingDirectory = $WorkingDirectory
    }

    $argTokens = New-Object 'System.Collections.Generic.List[string]'
    $argTokens.Add('-NoProfile')
    $argTokens.Add('-ExecutionPolicy')
    $argTokens.Add('Bypass')
    $argTokens.Add('-File')
    $argTokens.Add((Format-CliProcessArg -Value $script:CliScriptPath))

    if ($null -ne $Arguments) {
        foreach ($arg in $Arguments) {
            $argTokens.Add((Format-CliProcessArg -Value ([string]$arg)))
        }
    }

    $psi.Arguments = ($argTokens.ToArray() -join ' ')

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    try {
        $null = $proc.Start()
        $stderrTask = $proc.StandardError.ReadToEndAsync()
        $stdout = $proc.StandardOutput.ReadToEnd()
        $proc.WaitForExit()
        $stderr = $stderrTask.GetAwaiter().GetResult()

        return [PSCustomObject]@{
            ExitCode = [int]$proc.ExitCode
            StdOut   = [string]$stdout
            StdErr   = [string]$stderr
        }
    } finally {
        $proc.Dispose()
    }
}

function New-CliFixtureFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$RootDir,

        [Parameter(Mandatory = $true)]
        [string]$RelativePath,

        [AllowEmptyString()]
        [string]$Content = ''
    )

    $platformRel = $RelativePath.Replace('/', [System.IO.Path]::DirectorySeparatorChar)
    $fullPath = Join-Path -Path $RootDir -ChildPath $platformRel
    $parentDir = [System.IO.Path]::GetDirectoryName($fullPath)
    if (-not [string]::IsNullOrEmpty($parentDir) -and (-not (Test-Path -LiteralPath $parentDir -PathType Container))) {
        $null = [System.IO.Directory]::CreateDirectory($parentDir)
    }

    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($fullPath, $Content, $utf8NoBom)
    return $fullPath
}

Describe 'md-link-doctor End-to-End CLI Integration & Performance (AC-1..AC-10)' {

    Context 'AC-1: Clean Scan & Exit Code 0' {
        It 'exits 0 with brokenLinkCount = 0 and orphanCount = 0 on a clean multi-directory Markdown tree' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac1-clean'

            $readmeContent = @(
                '# Project Home',
                '',
                'Read the [Setup Guide](docs/guide.md) or jump to [Installation](docs/guide.md#installation).',
                'Check [Deep Dive](docs/nested/deep.md#details) and [Root Usage](/docs/guide.md#usage).',
                '![Project Logo](assets/logo.png)'
            ) -join "`n"

            $guideContent = @(
                '# Guide',
                '',
                '## Installation',
                'Return to [Home](../README.md#project-home).',
                '',
                '## Usage',
                'See [Deep Details](nested/deep.md#details) and [Config](../assets/config.json).'
            ) -join "`n"

            $deepContent = @(
                '# Deep Dive',
                '',
                '## Details',
                'Back to [Root Home](/README.md) or [Local Section](#details).'
            ) -join "`n"

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content $readmeContent
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/guide.md' -Content $guideContent
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/nested/deep.md' -Content $deepContent
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'assets/logo.png' -Content 'fake-png-bytes'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'assets/config.json' -Content '{"ok":true}'

            $resJson = Invoke-DoctorCli -Arguments @($root, '--json')
            $resJson.ExitCode | Should Be 0
            $resJson.StdErr.Trim() | Should Be ''

            $parsed = $resJson.StdOut | ConvertFrom-Json
            $parsed.summary.filesScanned | Should Be 3
            $parsed.summary.linksChecked | Should Be 10
            $parsed.summary.brokenLinkCount | Should Be 0
            $parsed.summary.orphanCount | Should Be 0
            $parsed.summary.exitCode | Should Be 0
            @($parsed.brokenLinks).Count | Should Be 0
            @($parsed.orphanedFiles).Count | Should Be 0

            # Also verify default current working directory scan with table output
            $resTable = Invoke-DoctorCli -Arguments @() -WorkingDirectory $root
            $resTable.ExitCode | Should Be 0
            $resTable.StdErr.Trim() | Should Be ''
            $resTable.StdOut | Should Match 'Status: OK'
            $resTable.StdOut | Should Match 'Broken links\s*:\s*0'
            $resTable.StdOut | Should Match 'Orphaned files\s*:\s*0'
        }
    }

    Context 'AC-2: Broken Local File & Asset Detection' {
        It 'exits 1 and reports inline .md, image asset, reference-style, and root-relative missing files with exact metadata' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac2-broken-files'

            $readmeContent = @(
                '# Broken Links Test',
                '',
                'Inline missing doc: [Missing Doc](docs/missing.md)',
                '',
                'Missing image asset: ![Diagram](assets/diagram.png)',
                '',
                'Reference link: [Broken Ref][ref-doc]',
                '',
                'Valid link: [Guide](docs/guide.md)',
                '',
                '[ref-doc]: docs/ref-missing.md'
            ) -join "`n"

            $guideContent = @(
                '# Guide',
                '',
                'Broken root-relative: [Root Missing](/docs/missing.md)',
                '',
                'Broken asset file: [Schema](../data/schema.json)'
            ) -join "`n"

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content $readmeContent
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/guide.md' -Content $guideContent

            $res = Invoke-DoctorCli -Arguments @($root, '--json')
            $res.ExitCode | Should Be 1
            $res.StdErr.Trim() | Should Be ''

            $parsed = $res.StdOut | ConvertFrom-Json
            $parsed.summary.filesScanned | Should Be 2
            $parsed.summary.brokenLinkCount | Should Be 5
            $parsed.summary.orphanCount | Should Be 0
            $parsed.summary.exitCode | Should Be 1

            $broken = @($parsed.brokenLinks)
            $broken.Count | Should Be 5

            # Deterministic sort: docs/guide.md (lines 3, 5) before README.md (lines 3, 5, 7)
            $broken[0].source | Should Be 'docs/guide.md'
            $broken[0].line | Should Be 3
            $broken[0].rawTarget | Should Be '/docs/missing.md'
            $broken[0].resolvedPath | Should Be 'docs/missing.md'
            $broken[0].anchor | Should Be $null
            $broken[0].reason | Should Be 'missing_file'

            $broken[1].source | Should Be 'docs/guide.md'
            $broken[1].line | Should Be 5
            $broken[1].rawTarget | Should Be '../data/schema.json'
            $broken[1].resolvedPath | Should Be 'data/schema.json'
            $broken[1].reason | Should Be 'missing_file'

            $broken[2].source | Should Be 'README.md'
            $broken[2].line | Should Be 3
            $broken[2].rawTarget | Should Be 'docs/missing.md'
            $broken[2].resolvedPath | Should Be 'docs/missing.md'
            $broken[2].reason | Should Be 'missing_file'

            $broken[3].source | Should Be 'README.md'
            $broken[3].line | Should Be 5
            $broken[3].rawTarget | Should Be 'assets/diagram.png'
            $broken[3].resolvedPath | Should Be 'assets/diagram.png'
            $broken[3].reason | Should Be 'missing_file'

            $broken[4].source | Should Be 'README.md'
            $broken[4].line | Should Be 7
            $broken[4].rawTarget | Should Be 'docs/ref-missing.md'
            $broken[4].resolvedPath | Should Be 'docs/ref-missing.md'
            $broken[4].reason | Should Be 'missing_file'
        }
    }

    Context 'AC-3: GFM #heading Anchor Validation' {
        It 'validates same-file, cross-file, formatted, duplicate, percent-decoded, and HTML anchors and reports missing_anchor with exit 1' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac3-anchors'

            $readmeContent = @(
                '# Overview & Intro!',
                '',
                '<a id="top-id"></a>',
                '<a name="top-name"></a>',
                '',
                'Valid same-file: [Intro](#overview--intro), [TopId](#top-id), [TopName](#top-name)',
                'Valid cross-file formatted: [Fmt](guide.md#bold-code-and-link-heading)',
                'Valid cross-file duplicates: [N0](guide.md#notes), [N1](guide.md#notes-1), [N2](guide.md#notes-2)',
                'Valid percent-decoded: [Pct](guide.md#getting%2Dstarted), [PctHtml](guide.md#custom%20anchor)',
                'Valid HTML anchors: [HtmlId](guide.md#explicit-id), [HtmlName](guide.md#explicit-name)',
                'Broken same-file: [Missing Same](#no-such-heading)',
                'Broken cross-file dup: [Missing Dup](guide.md#notes-3)',
                'Broken cross-file pct: [Missing Pct](guide.md#bad%2Danchor)'
            ) -join "`n"

            $guideContent = @(
                '# Getting Started',
                '',
                '## **Bold**, `code`, and [link](README.md) Heading!',
                '',
                '### Notes',
                'First notes section.',
                '',
                '### Notes',
                'Second notes section.',
                '',
                '### Notes',
                'Third notes section.',
                '',
                '<a id="explicit-id"></a>',
                '<a name="explicit-name"></a>',
                '<a id="custom anchor"></a>'
            ) -join "`n"

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content $readmeContent
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'guide.md' -Content $guideContent

            $res = Invoke-DoctorCli -Arguments @($root, '--json')
            $res.ExitCode | Should Be 1
            $res.StdErr.Trim() | Should Be ''

            $parsed = $res.StdOut | ConvertFrom-Json
            $parsed.summary.filesScanned | Should Be 2
            $parsed.summary.brokenLinkCount | Should Be 3
            $parsed.summary.orphanCount | Should Be 0
            $parsed.summary.exitCode | Should Be 1

            $broken = @($parsed.brokenLinks)
            $broken.Count | Should Be 3

            $broken[0].source | Should Be 'README.md'
            $broken[0].line | Should Be 11
            $broken[0].rawTarget | Should Be '#no-such-heading'
            $broken[0].resolvedPath | Should Be 'README.md'
            $broken[0].anchor | Should Be 'no-such-heading'
            $broken[0].reason | Should Be 'missing_anchor'

            $broken[1].source | Should Be 'README.md'
            $broken[1].line | Should Be 12
            $broken[1].rawTarget | Should Be 'guide.md#notes-3'
            $broken[1].resolvedPath | Should Be 'guide.md'
            $broken[1].anchor | Should Be 'notes-3'
            $broken[1].reason | Should Be 'missing_anchor'

            $broken[2].source | Should Be 'README.md'
            $broken[2].line | Should Be 13
            $broken[2].rawTarget | Should Be 'guide.md#bad%2Danchor'
            $broken[2].resolvedPath | Should Be 'guide.md'
            $broken[2].anchor | Should Be 'bad-anchor'
            $broken[2].reason | Should Be 'missing_anchor'
        }
    }

    Context 'AC-4: Ignore External URLs, Code Blocks, Inline Code, and HTML Comments' {
        It 'produces zero false positives and exits 0 for external URIs, fenced blocks, inline code, and HTML comments' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac4-ignores'

            $bt = [string][char]96
            $bt3 = $bt + $bt + $bt
            $bt2 = $bt + $bt

            $readmeContent = @(
                '# Ignored Patterns',
                '',
                'External links:',
                '[HTTP](http://example.com/missing.md)',
                '[HTTPS](https://example.com/nope.md#bad)',
                '[Mailto](mailto:team@example.com)',
                '[Tel](tel:+1-555-0199)',
                '[Data](data:text/plain;base64,SGVsbG8=)',
                '[JS](javascript:void(0))',
                '[FTP](ftp://files.example.com/archive.zip)',
                '',
                ($bt3 + 'markdown'),
                '[BacktickFenceBroken](missing-in-backtick-fence.md)',
                '![BacktickFenceImg](missing-img.png)',
                $bt3,
                '',
                '~~~markdown',
                '[TildeFenceBroken](missing-in-tilde-fence.md#missing)',
                '~~~',
                '',
                ('Inline single: ' + $bt + '[InlineSingle](missing-inline-1.md)' + $bt),
                ('Inline double: ' + $bt2 + '[InlineDouble](missing-inline-2.md)' + $bt2),
                '',
                '<!-- [SingleLineComment](missing-single-comment.md) -->',
                '<!--',
                '[MultiLineComment](missing-multi-comment.md)',
                '![CommentImg](missing-comment.png)',
                '-->',
                '',
                'Real valid anchor: [Top](#ignored-patterns)'
            ) -join "`n"

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content $readmeContent

            $res = Invoke-DoctorCli -Arguments @($root, '--json')
            $res.ExitCode | Should Be 0
            $res.StdErr.Trim() | Should Be ''

            $parsed = $res.StdOut | ConvertFrom-Json
            $parsed.summary.filesScanned | Should Be 1
            $parsed.summary.linksChecked | Should Be 1
            $parsed.summary.brokenLinkCount | Should Be 0
            $parsed.summary.orphanCount | Should Be 0
            $parsed.summary.exitCode | Should Be 0
        }
    }

    Context 'AC-5: Orphaned .md Detection & Entrypoints' {
        It 'detects orphans including self-linked files, excludes root README.md/index.md case-insensitively, and honors --entry / -EntryPoint' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac5-orphans'

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content "# Root`n[Linked](docs/linked.md)"
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'INDEX.md' -Content '# Index Entrypoint'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/linked.md' -Content '# Linked Doc'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/orphan.md' -Content '# Orphan Doc'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/self-only.md' -Content "# Self Only`n[Self](self-only.md)`n[SelfAnchor](#self-only)"
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/custom-entry.md' -Content '# Custom Entry'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'sub/README.md' -Content '# Nested Readme'

            $resDefault = Invoke-DoctorCli -Arguments @($root, '--json')
            $resDefault.ExitCode | Should Be 0
            $resDefault.StdErr.Trim() | Should Be ''

            $defaultReport = $resDefault.StdOut | ConvertFrom-Json
            $defaultReport.summary.brokenLinkCount | Should Be 0
            $defaultReport.summary.orphanCount | Should Be 4
            $orphans = @($defaultReport.orphanedFiles)
            $orphans.Count | Should Be 4
            $orphans[0] | Should Be 'docs/custom-entry.md'
            $orphans[1] | Should Be 'docs/orphan.md'
            $orphans[2] | Should Be 'docs/self-only.md'
            $orphans[3] | Should Be 'sub/README.md'

            # POSIX --entry exclusion
            $resPosixEntry = Invoke-DoctorCli -Arguments @($root, '--entry', 'docs/custom-entry.md', '--entry', 'sub/README.md', '--json')
            $resPosixEntry.ExitCode | Should Be 0
            $posixReport = $resPosixEntry.StdOut | ConvertFrom-Json
            $posixReport.summary.orphanCount | Should Be 2
            $posixOrphans = @($posixReport.orphanedFiles)
            $posixOrphans[0] | Should Be 'docs/orphan.md'
            $posixOrphans[1] | Should Be 'docs/self-only.md'

            # PowerShell -EntryPoint exclusion (comma-separated)
            $resPsEntry = Invoke-DoctorCli -Arguments @('-Path', $root, '-EntryPoint', 'docs/custom-entry.md,sub/README.md', '-Json')
            $resPsEntry.ExitCode | Should Be 0
            $psReport = $resPsEntry.StdOut | ConvertFrom-Json
            $psReport.summary.orphanCount | Should Be 2
            $psOrphans = @($psReport.orphanedFiles)
            $psOrphans[0] | Should Be 'docs/orphan.md'
            $psOrphans[1] | Should Be 'docs/self-only.md'
        }
    }

    Context 'AC-6: Orphan Warning vs --fail-on-orphan' {
        It 'exits 0 with warning in table output by default, and exits 1 with both --fail-on-orphan and -FailOnOrphan' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac6-fail-orphan'

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content '# Home'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'unreferenced.md' -Content '# Unreferenced'

            # Default behavior: warning + exit 0
            $resDefault = Invoke-DoctorCli -Arguments @($root)
            $resDefault.ExitCode | Should Be 0
            $resDefault.StdErr.Trim() | Should Be ''
            $resDefault.StdOut | Should Match 'Orphaned Files \(Warning\):'
            $resDefault.StdOut | Should Match 'unreferenced\.md'
            $resDefault.StdOut | Should Match 'Exit code\s*:\s*0'

            # POSIX --fail-on-orphan (table)
            $resPosixTable = Invoke-DoctorCli -Arguments @($root, '--fail-on-orphan')
            $resPosixTable.ExitCode | Should Be 1
            $resPosixTable.StdErr.Trim() | Should Be ''
            $resPosixTable.StdOut | Should Match 'Orphaned Files \(Error\):'
            $resPosixTable.StdOut | Should Match 'Exit code\s*:\s*1'

            # POSIX --fail-on-orphan (json)
            $resPosixJson = Invoke-DoctorCli -Arguments @($root, '--fail-on-orphan', '--json')
            $resPosixJson.ExitCode | Should Be 1
            $posixJsonObj = $resPosixJson.StdOut | ConvertFrom-Json
            $posixJsonObj.summary.brokenLinkCount | Should Be 0
            $posixJsonObj.summary.orphanCount | Should Be 1
            $posixJsonObj.summary.exitCode | Should Be 1

            # PowerShell -FailOnOrphan (json)
            $resPsJson = Invoke-DoctorCli -Arguments @('-Path', $root, '-FailOnOrphan', '-Json')
            $resPsJson.ExitCode | Should Be 1
            $psJsonObj = $resPsJson.StdOut | ConvertFrom-Json
            $psJsonObj.summary.brokenLinkCount | Should Be 0
            $psJsonObj.summary.orphanCount | Should Be 1
            $psJsonObj.summary.exitCode | Should Be 1
        }
    }

    Context 'AC-7: Exclusion Filtering (Default & Custom Patterns)' {
        It 'skips default excluded directories and honors custom --exclude and -Exclude patterns' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac7-excludes'

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content '# Root Clean'

            # Default excluded directories with broken links and unlinked docs
            $null = New-CliFixtureFile -RootDir $root -RelativePath '.git/hooks.md' -Content '[Bad](missing.md)'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'node_modules/pkg/README.md' -Content '[Bad](missing.md)'
            $null = New-CliFixtureFile -RootDir $root -RelativePath '.venv/lib/info.md' -Content '[Bad](missing.md)'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'bin/notes.md' -Content '[Bad](missing.md)'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'obj/temp.md' -Content '[Bad](missing.md)'

            # Custom-excluded targets
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'drafts/wip.md' -Content '[BadDraft](missing.md)'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'archive/2025/old.md' -Content '[BadArchive](missing.md)'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/spec.draft.md' -Content '[BadGlob](missing.md)'

            # Without custom excludes: default dirs are still skipped, only root + 3 custom files scanned
            $resNoCustom = Invoke-DoctorCli -Arguments @($root, '--json')
            $resNoCustom.ExitCode | Should Be 1
            $noCustomObj = $resNoCustom.StdOut | ConvertFrom-Json
            $noCustomObj.summary.filesScanned | Should Be 4
            $noCustomObj.summary.brokenLinkCount | Should Be 3
            $noCustomObj.summary.orphanCount | Should Be 3

            # With POSIX --exclude flags
            $resPosix = Invoke-DoctorCli -Arguments @($root, '--exclude', 'drafts', '--exclude', 'archive/*', '--exclude', '*.draft.md', '--json')
            $resPosix.ExitCode | Should Be 0
            $resPosix.StdErr.Trim() | Should Be ''
            $posixObj = $resPosix.StdOut | ConvertFrom-Json
            $posixObj.summary.filesScanned | Should Be 1
            $posixObj.summary.brokenLinkCount | Should Be 0
            $posixObj.summary.orphanCount | Should Be 0

            # With PowerShell -Exclude (comma-separated)
            $resPs = Invoke-DoctorCli -Arguments @('-Path', $root, '-Exclude', 'drafts,archive/*,*.draft.md', '-Json')
            $resPs.ExitCode | Should Be 0
            $resPs.StdErr.Trim() | Should Be ''
            $psObj = $resPs.StdOut | ConvertFrom-Json
            $psObj.summary.filesScanned | Should Be 1
            $psObj.summary.brokenLinkCount | Should Be 0
            $psObj.summary.orphanCount | Should Be 0
        }
    }

    Context 'AC-8: Concise Table & Strict JSON Output Contract' {
        It 'emits aligned table output and strict JSON arrays for 0, 1, and 2+ items with deterministic sorting' {
            # --- Case 0: 0 broken links, 0 orphans ---
            $root0 = Join-Path -Path $TestDrive -ChildPath 'ac8-zero'
            $null = New-CliFixtureFile -RootDir $root0 -RelativePath 'README.md' -Content '# Clean'

            $res0Json = Invoke-DoctorCli -Arguments @($root0, '--json')
            $res0Json.ExitCode | Should Be 0
            $res0Json.StdErr.Trim() | Should Be ''
            $trimmed0 = $res0Json.StdOut.Trim()
            $trimmed0.StartsWith('{') | Should Be $true
            $trimmed0.EndsWith('}') | Should Be $true
            $trimmed0 | Should Match '"brokenLinks"\s*:\s*\[\s*\]'
            $trimmed0 | Should Match '"orphanedFiles"\s*:\s*\[\s*\]'
            $obj0 = $trimmed0 | ConvertFrom-Json
            ($obj0.brokenLinks -is [System.Array]) | Should Be $true
            ($obj0.orphanedFiles -is [System.Array]) | Should Be $true
            $obj0.brokenLinks.Count | Should Be 0
            $obj0.orphanedFiles.Count | Should Be 0

            # --- Case 1: exactly 1 broken link, 1 orphan ---
            $root1 = Join-Path -Path $TestDrive -ChildPath 'ac8-one'
            $null = New-CliFixtureFile -RootDir $root1 -RelativePath 'README.md' -Content "# Home`n[Broken](nope.md)"
            $null = New-CliFixtureFile -RootDir $root1 -RelativePath 'lone.md' -Content '# Lone'

            $res1Table = Invoke-DoctorCli -Arguments @($root1)
            $res1Table.ExitCode | Should Be 1
            $res1Table.StdOut | Should Match 'md-link-doctor Summary'
            $res1Table.StdOut | Should Match 'SOURCE\s+LINE\s+TARGET\s+REASON'
            $res1Table.StdOut | Should Match 'README\.md\s+2\s+nope\.md\s+missing_file'
            $res1Table.StdOut | Should Match 'Orphaned Files \(Warning\):'
            $res1Table.StdOut | Should Match 'lone\.md'

            $res1Json = Invoke-DoctorCli -Arguments @('-Path', $root1, '-Json')
            $res1Json.ExitCode | Should Be 1
            $res1Json.StdErr.Trim() | Should Be ''
            $trimmed1 = $res1Json.StdOut.Trim()
            $trimmed1.StartsWith('{') | Should Be $true
            $trimmed1.EndsWith('}') | Should Be $true
            $trimmed1 | Should Match '"brokenLinks"\s*:\s*\['
            $trimmed1 | Should Match '"orphanedFiles"\s*:\s*\['
            $obj1 = $trimmed1 | ConvertFrom-Json
            ($obj1.brokenLinks -is [System.Array]) | Should Be $true
            ($obj1.orphanedFiles -is [System.Array]) | Should Be $true
            $obj1.brokenLinks.Count | Should Be 1
            $obj1.orphanedFiles.Count | Should Be 1

            # --- Case 2+: multiple broken links and orphans sorted deterministically ---
            $root2 = Join-Path -Path $TestDrive -ChildPath 'ac8-multi'
            $readme2 = @(
                '# Root',
                '[ZLink](z-missing.md) [ALink](a-missing.md)',
                '[Line3](b-missing.md)',
                '[Alpha](alpha.md)'
            ) -join "`n"
            $alpha2 = @(
                '# Alpha',
                '[AlphaMissing](missing-from-alpha.md)'
            ) -join "`n"

            $null = New-CliFixtureFile -RootDir $root2 -RelativePath 'README.md' -Content $readme2
            $null = New-CliFixtureFile -RootDir $root2 -RelativePath 'alpha.md' -Content $alpha2
            $null = New-CliFixtureFile -RootDir $root2 -RelativePath 'zeta.md' -Content '# Zeta'
            $null = New-CliFixtureFile -RootDir $root2 -RelativePath 'Beta.md' -Content '# Beta'

            $res2RunA = Invoke-DoctorCli -Arguments @($root2, '--json')
            $res2RunB = Invoke-DoctorCli -Arguments @($root2, '--json')
            $res2RunA.ExitCode | Should Be 1
            $res2RunA.StdOut | Should Be $res2RunB.StdOut

            $obj2 = $res2RunA.StdOut | ConvertFrom-Json
            $broken2 = @($obj2.brokenLinks)
            $broken2.Count | Should Be 4
            $broken2[0].source | Should Be 'alpha.md'
            $broken2[1].source | Should Be 'README.md'
            $broken2[1].line | Should Be 2
            $broken2[1].rawTarget | Should Be 'a-missing.md'
            $broken2[2].source | Should Be 'README.md'
            $broken2[2].line | Should Be 2
            $broken2[2].rawTarget | Should Be 'z-missing.md'
            $broken2[3].source | Should Be 'README.md'
            $broken2[3].line | Should Be 3
            $broken2[3].rawTarget | Should Be 'b-missing.md'

            $orphans2 = @($obj2.orphanedFiles)
            $orphans2.Count | Should Be 2
            $orphans2[0] | Should Be 'Beta.md'
            $orphans2[1] | Should Be 'zeta.md'
        }
    }

    Context 'AC-9: Dual Flag Style Parity & Usage Errors (Exit Code 2)' {
        It 'produces identical results for POSIX flags and PowerShell parameters, including --help / -Help' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac9-parity'

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content '# Home'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'custom.md' -Content '# Custom Entry'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'drafts/skip.md' -Content '[Bad](missing.md)'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'orphan.md' -Content '# Orphan'

            $resPosix = Invoke-DoctorCli -Arguments @('--path', $root, '--exclude', 'drafts', '--entry', 'custom.md', '--fail-on-orphan', '--json')
            $resPs = Invoke-DoctorCli -Arguments @('-Path', $root, '-Exclude', 'drafts', '-EntryPoint', 'custom.md', '-FailOnOrphan', '-Json')

            $resPosix.ExitCode | Should Be 1
            $resPs.ExitCode | Should Be $resPosix.ExitCode
            $resPosix.StdErr.Trim() | Should Be ''
            $resPs.StdErr.Trim() | Should Be ''
            $resPs.StdOut | Should Be $resPosix.StdOut

            # Help parity
            $helpPosix = Invoke-DoctorCli -Arguments @('--help')
            $helpPs = Invoke-DoctorCli -Arguments @('-Help')
            $helpShort = Invoke-DoctorCli -Arguments @('-h')

            $helpPosix.ExitCode | Should Be 0
            $helpPs.ExitCode | Should Be 0
            $helpShort.ExitCode | Should Be 0
            $helpPosix.StdErr.Trim() | Should Be ''
            $helpPs.StdErr.Trim() | Should Be ''
            $helpPosix.StdOut | Should Match 'Usage:'
            $helpPosix.StdOut | Should Match '--fail-on-orphan'
            $helpPosix.StdOut | Should Match '-FailOnOrphan'
            $helpPs.StdOut | Should Be $helpPosix.StdOut
            $helpShort.StdOut | Should Be $helpPosix.StdOut
        }

        It 'writes a clear error to stderr and exits 2 for invalid flags, duplicate paths, non-existent path, and file path' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac9-errors'
            $existingFile = New-CliFixtureFile -RootDir $root -RelativePath 'sample.md' -Content '# Sample'
            $missingDir = Join-Path -Path $TestDrive -ChildPath 'ac9-does-not-exist'

            $invalidPosix = Invoke-DoctorCli -Arguments @($root, '--unknown-flag')
            $invalidPosix.ExitCode | Should Be 2
            $invalidPosix.StdOut.Trim() | Should Be ''
            $invalidPosix.StdErr | Should Match 'Error:'
            $invalidPosix.StdErr | Should Match '--unknown-flag'

            $invalidPs = Invoke-DoctorCli -Arguments @('-Path', $root, '-BadParam')
            $invalidPs.ExitCode | Should Be 2
            $invalidPs.StdOut.Trim() | Should Be ''
            $invalidPs.StdErr | Should Match 'Error:'
            $invalidPs.StdErr | Should Match '-BadParam'

            $dupPaths = Invoke-DoctorCli -Arguments @('--path', $root, $root)
            $dupPaths.ExitCode | Should Be 2
            $dupPaths.StdOut.Trim() | Should Be ''
            $dupPaths.StdErr | Should Match 'Error:'
            $dupPaths.StdErr | Should Match 'Duplicate'

            $nonExistent = Invoke-DoctorCli -Arguments @($missingDir)
            $nonExistent.ExitCode | Should Be 2
            $nonExistent.StdOut.Trim() | Should Be ''
            $nonExistent.StdErr | Should Match 'Error:'
            $nonExistent.StdErr | Should Match 'does not exist'

            $fileNotDir = Invoke-DoctorCli -Arguments @($existingFile)
            $fileNotDir.ExitCode | Should Be 2
            $fileNotDir.StdOut.Trim() | Should Be ''
            $fileNotDir.StdErr | Should Match 'Error:'
            $fileNotDir.StdErr | Should Match 'file, not a directory'
        }
    }

    Context 'AC-10: Path Traversal Guard, Path Normalization & Read-Only Operation' {
        It 'rejects path traversal links outside the scan root with reason outside_root and exit 1' {
            $parentDir = Join-Path -Path $TestDrive -ChildPath 'ac10-traversal-parent'
            $root = Join-Path -Path $parentDir -ChildPath 'scan-root'

            # Create real outside file to confirm traversal is rejected without validating external existence
            $null = New-CliFixtureFile -RootDir $parentDir -RelativePath 'outside.md' -Content '# Outside Secret'

            $readmeContent = @(
                '# Traversal Guard',
                '[EtcPasswd](../../../etc/passwd)',
                '[OutsideDirect](../outside.md)',
                '[OutsideDeep](../../outside.md)',
                '[ValidSub](docs/sub.md)'
            ) -join "`n"

            $subContent = @(
                '# Sub',
                '[SubEscape](../../outside.md)'
            ) -join "`n"

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content $readmeContent
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/sub.md' -Content $subContent

            $res = Invoke-DoctorCli -Arguments @($root, '--json')
            $res.ExitCode | Should Be 1
            $res.StdErr.Trim() | Should Be ''

            $parsed = $res.StdOut | ConvertFrom-Json
            $parsed.summary.brokenLinkCount | Should Be 4
            $parsed.summary.exitCode | Should Be 1

            $broken = @($parsed.brokenLinks)
            foreach ($item in $broken) {
                $item.reason | Should Be 'outside_root'
                $item.resolvedPath | Should Be $null
            }

            $targets = @($broken | ForEach-Object { $_.rawTarget })
            ($targets -contains '../../../etc/passwd') | Should Be $true
            ($targets -contains '../outside.md') | Should Be $true
            ($targets -contains '../../outside.md') | Should Be $true
        }

        It 'accurately resolves spaces, %20, query strings (?raw=1), and [brackets] filenames and remains strictly read-only' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac10-norm-readonly'

            $readmeContent = @(
                '# Normalization & Read-Only',
                '[Angle Space](<docs/my guide.md#section-one>)',
                '[Encoded Space](docs/my%20guide.md#section-one)',
                '[Query String](docs/my%20guide.md?raw=1#section-one)',
                '![Asset Query](assets/my%20diagram.png?raw=1)',
                '[Bracket Angle](<docs/spec [v1].md#overview>)',
                '[Bracket Encoded](docs/spec%20%5Bv1%5D.md#overview)',
                '[Bracket Direct](docs/ref[2].md#details)'
            ) -join "`n"

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content $readmeContent
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/my guide.md' -Content "# My Guide`n## Section One"
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'assets/my diagram.png' -Content 'png-data'
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/spec [v1].md' -Content "# Spec`n## Overview"
            $null = New-CliFixtureFile -RootDir $root -RelativePath 'docs/ref[2].md' -Content "# Ref`n## Details"

            # Stamp all files with a deterministic historical UTC timestamp before scanning
            $fixedUtc = New-Object System.DateTime(2020, 1, 15, 12, 0, 0, [System.DateTimeKind]::Utc)
            $beforeFiles = @(Get-ChildItem -LiteralPath $root -Recurse -File | Sort-Object -Property FullName)
            foreach ($f in $beforeFiles) {
                [System.IO.File]::SetLastWriteTimeUtc($f.FullName, $fixedUtc)
            }
            $beforeSnapshot = @(
                foreach ($f in $beforeFiles) {
                    $info = New-Object System.IO.FileInfo($f.FullName)
                    [PSCustomObject]@{
                        FullName         = $info.FullName
                        Length           = $info.Length
                        LastWriteTimeUtc = $info.LastWriteTimeUtc.Ticks
                    }
                }
            )

            $res = Invoke-DoctorCli -Arguments @($root, '--json')
            $res.ExitCode | Should Be 0
            $res.StdErr.Trim() | Should Be ''

            $parsed = $res.StdOut | ConvertFrom-Json
            $parsed.summary.filesScanned | Should Be 4
            $parsed.summary.linksChecked | Should Be 7
            $parsed.summary.brokenLinkCount | Should Be 0
            $parsed.summary.orphanCount | Should Be 0

            # Verify zero files were created, modified, or deleted
            $afterFiles = @(Get-ChildItem -LiteralPath $root -Recurse -File | Sort-Object -Property FullName)
            $afterFiles.Count | Should Be $beforeSnapshot.Count

            for ($i = 0; $i -lt $beforeSnapshot.Count; $i++) {
                $afterInfo = New-Object System.IO.FileInfo($afterFiles[$i].FullName)
                $afterInfo.FullName | Should Be $beforeSnapshot[$i].FullName
                $afterInfo.Length | Should Be $beforeSnapshot[$i].Length
                $afterInfo.LastWriteTimeUtc.Ticks | Should Be $beforeSnapshot[$i].LastWriteTimeUtc
            }
        }
    }

    Context 'Performance Requirement (Section 6: 200 Markdown files < 2 MB in under 3 seconds)' {
        It 'scans and validates 200 valid Markdown files (< 2 MB total) well under 3 seconds' {
            $root = Join-Path -Path $TestDrive -ChildPath 'perf-200'

            $readmeLines = New-Object 'System.Collections.Generic.List[string]'
            $readmeLines.Add('# Performance Benchmark Documentation')
            $readmeLines.Add('')
            $readmeLines.Add('## Index')

            # Generate 199 linked pages across 10 sections (200 .md files total including README.md)
            for ($i = 1; $i -le 199; $i++) {
                $sectionNum = ($i % 10)
                $relPath = "section-$sectionNum/page-$i.md"
                $readmeLines.Add("- [Page $i]($relPath#section-details)")

                $nextIdx = if ($i -lt 199) { $i + 1 } else { 1 }
                $nextSection = ($nextIdx % 10)
                $pageContent = @(
                    "# Page $i",
                    '',
                    '## Overview',
                    "Documentation body for page $i with standard prose and local links.",
                    '',
                    '## Section Details',
                    "Link to [Next Page](../section-$nextSection/page-$nextIdx.md#overview) and [Home](/README.md#index).",
                    'External reference: [Example](https://example.com/docs).'
                ) -join "`n"

                $null = New-CliFixtureFile -RootDir $root -RelativePath $relPath -Content $pageContent
            }

            $null = New-CliFixtureFile -RootDir $root -RelativePath 'README.md' -Content ($readmeLines.ToArray() -join "`n")

            # Verify fixture size and count constraints (200 files, < 2 MB total)
            $allMdFiles = @(Get-ChildItem -LiteralPath $root -Recurse -File -Filter '*.md')
            $allMdFiles.Count | Should Be 200
            [long]$totalBytes = 0
            foreach ($md in $allMdFiles) {
                $totalBytes += $md.Length
            }
            ($totalBytes -lt (2 * 1024 * 1024)) | Should Be $true

            # Measure in-process Invoke-MdLinkDoctor performance
            $null = Import-Module -Name $script:ModulePath -Force -DisableNameChecking
            $opts = New-MdScanOptions -RootPath $root

            $swModule = [System.Diagnostics.Stopwatch]::StartNew()
            $report = Invoke-MdLinkDoctor -Options $opts
            $swModule.Stop()

            $report.summary.filesScanned | Should Be 200
            $report.summary.brokenLinkCount | Should Be 0
            $report.summary.orphanCount | Should Be 0
            $report.summary.exitCode | Should Be 0
            ($swModule.ElapsedMilliseconds -lt 3000) | Should Be $true

            # Also verify full CLI subprocess end-to-end execution on the 200-file tree
            # (allows modest Windows PowerShell 5.1 cold-process startup overhead beyond the 3s scan budget)
            $swCli = [System.Diagnostics.Stopwatch]::StartNew()
            $cliRes = Invoke-DoctorCli -Arguments @($root, '--json')
            $swCli.Stop()

            $cliRes.ExitCode | Should Be 0
            $cliRes.StdErr.Trim() | Should Be ''
            $cliReport = $cliRes.StdOut | ConvertFrom-Json
            $cliReport.summary.filesScanned | Should Be 200
            $cliReport.summary.brokenLinkCount | Should Be 0
            $cliReport.summary.orphanCount | Should Be 0
            ($swCli.ElapsedMilliseconds -lt 5000) | Should Be $true
        }
    }
}
