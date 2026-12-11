$global:ProgressPreference = 'SilentlyContinue'

$projectRoot = Split-Path -Parent $PSScriptRoot
$modulePath = Join-Path -Path $projectRoot -ChildPath 'src\MdLinkDoctor.psm1'
$syntaxScript = Join-Path -Path $projectRoot -ChildPath 'scripts\check_syntax.ps1'

Import-Module -Name $modulePath -Force

Describe 'Contracts DTO Factories and Path Helpers (AC-1, AC-8, AC-10)' {

    Context 'New-MdScanOptions' {
        It 'returns default options with empty string arrays' {
            $opts = New-MdScanOptions
            $opts.RootPath | Should Be '.'
            $opts.ExcludePatterns.GetType().IsArray | Should Be $true
            $opts.ExcludePatterns.Count | Should Be 0
            $opts.EntryPoints.GetType().IsArray | Should Be $true
            $opts.EntryPoints.Count | Should Be 0
            $opts.FailOnOrphan | Should Be $false
            $opts.Json | Should Be $false
        }

        It 'preserves single-item and multi-item array wrappers' {
            $single = New-MdScanOptions -RootPath 'docs' -ExcludePatterns @('drafts') -EntryPoints @('HOME.md') -FailOnOrphan $true -Json $true
            $single.RootPath | Should Be 'docs'
            $single.ExcludePatterns.GetType().IsArray | Should Be $true
            $single.ExcludePatterns.Count | Should Be 1
            $single.ExcludePatterns[0] | Should Be 'drafts'
            $single.EntryPoints.GetType().IsArray | Should Be $true
            $single.EntryPoints.Count | Should Be 1
            $single.EntryPoints[0] | Should Be 'HOME.md'
            $single.FailOnOrphan | Should Be $true
            $single.Json | Should Be $true

            $multi = New-MdScanOptions -ExcludePatterns @('a', 'b') -EntryPoints @('x.md', 'y.md')
            $multi.ExcludePatterns.Count | Should Be 2
            $multi.EntryPoints.Count | Should Be 2
        }

        It 'normalizes null array parameters to empty string arrays' {
            $opts = New-MdScanOptions -RootPath 'docs' -ExcludePatterns $null -EntryPoints $null
            $opts.ExcludePatterns.GetType().IsArray | Should Be $true
            $opts.ExcludePatterns.Count | Should Be 0
            $opts.EntryPoints.GetType().IsArray | Should Be $true
            $opts.EntryPoints.Count | Should Be 0
        }
    }

    Context 'New-MdLinkReference' {
        It 'creates inline, image, and reference link DTOs' {
            $inline = New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget 'guides/start.md' -Kind 'inline'
            $inline.SourceRelPath | Should Be 'README.md'
            $inline.Line | Should Be 3
            $inline.RawTarget | Should Be 'guides/start.md'
            $inline.Kind | Should Be 'inline'

            $image = New-MdLinkReference -SourceRelPath 'docs/a.md' -Line 10 -RawTarget 'img/pic.png' -Kind 'image'
            $image.Kind | Should Be 'image'

            $ref = New-MdLinkReference -SourceRelPath 'docs/a.md' -Line 12 -RawTarget 'ref.md#top' -Kind 'reference'
            $ref.Kind | Should Be 'reference'
        }

        It 'rejects invalid Kind values' {
            { New-MdLinkReference -SourceRelPath 'a.md' -Line 1 -RawTarget 'b.md' -Kind 'unknown' } | Should Throw
        }
    }

    Context 'New-MdDocument' {
        It 'wraps 0, 1, and 2+ Links and Anchors as arrays' {
            $empty = New-MdDocument -FullPath 'C:\docs\a.md' -RelPath 'a.md'
            $empty.FullPath | Should Be 'C:\docs\a.md'
            $empty.RelPath | Should Be 'a.md'
            $empty.Links.GetType().IsArray | Should Be $true
            $empty.Links.Count | Should Be 0
            $empty.Anchors.GetType().IsArray | Should Be $true
            $empty.Anchors.Count | Should Be 0

            $link1 = New-MdLinkReference -SourceRelPath 'a.md' -Line 1 -RawTarget 'b.md' -Kind 'inline'
            $single = New-MdDocument -FullPath 'C:\docs\a.md' -RelPath 'a.md' -Links @($link1) -Anchors @('intro')
            $single.Links.GetType().IsArray | Should Be $true
            $single.Links.Count | Should Be 1
            $single.Anchors.GetType().IsArray | Should Be $true
            $single.Anchors.Count | Should Be 1
            $single.Anchors[0] | Should Be 'intro'

            $link2 = New-MdLinkReference -SourceRelPath 'a.md' -Line 2 -RawTarget 'c.md' -Kind 'image'
            $multi = New-MdDocument -FullPath 'C:\docs\a.md' -RelPath 'a.md' -Links @($link1, $link2) -Anchors @('intro', 'details')
            $multi.Links.Count | Should Be 2
            $multi.Anchors.Count | Should Be 2
        }

        It 'handles null Links and Anchors safely' {
            $doc = New-MdDocument -FullPath 'C:\docs\a.md' -RelPath 'a.md' -Links $null -Anchors $null
            $doc.Links.GetType().IsArray | Should Be $true
            $doc.Links.Count | Should Be 0
            $doc.Anchors.GetType().IsArray | Should Be $true
            $doc.Anchors.Count | Should Be 0
        }
    }

    Context 'New-MdBrokenLink' {
        It 'preserves null for ResolvedPath and Anchor when omitted, null, or empty' {
            $omitted = New-MdBrokenLink -Source 'a.md' -Line 5 -RawTarget '../../secret.txt' -Reason 'outside_root'
            $omitted.source | Should Be 'a.md'
            $omitted.line | Should Be 5
            $omitted.rawTarget | Should Be '../../secret.txt'
            ($null -eq $omitted.resolvedPath) | Should Be $true
            ($null -eq $omitted.anchor) | Should Be $true
            $omitted.reason | Should Be 'outside_root'

            $explicitNull = New-MdBrokenLink -Source 'a.md' -Line 6 -RawTarget 'missing.md' -ResolvedPath $null -Anchor $null -Reason 'missing_file'
            ($null -eq $explicitNull.resolvedPath) | Should Be $true
            ($null -eq $explicitNull.anchor) | Should Be $true

            $emptyStr = New-MdBrokenLink -Source 'a.md' -Line 7 -RawTarget 'missing.md' -ResolvedPath '' -Anchor '' -Reason 'missing_file'
            ($null -eq $emptyStr.resolvedPath) | Should Be $true
            ($null -eq $emptyStr.anchor) | Should Be $true
        }

        It 'preserves populated ResolvedPath and Anchor values' {
            $bl = New-MdBrokenLink -Source 'README.md' -Line 22 -RawTarget 'guides/setup.md#bad-anchor' -ResolvedPath 'guides/setup.md' -Anchor 'bad-anchor' -Reason 'missing_anchor'
            $bl.resolvedPath | Should Be 'guides/setup.md'
            $bl.anchor | Should Be 'bad-anchor'
            $bl.reason | Should Be 'missing_anchor'
        }

        It 'rejects invalid Reason values' {
            { New-MdBrokenLink -Source 'a.md' -Line 1 -RawTarget 'b.md' -Reason 'invalid_reason' } | Should Throw
        }
    }

    Context 'New-MdDoctorReport' {
        It 'produces clean report with 0 broken links and 0 orphans (AC-1, AC-8)' {
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 4 -LinksChecked 10
            $report.root | Should Be 'docs'
            $report.summary.filesScanned | Should Be 4
            $report.summary.linksChecked | Should Be 10
            $report.summary.brokenLinkCount | Should Be 0
            $report.summary.orphanCount | Should Be 0
            $report.summary.exitCode | Should Be 0
            $report.brokenLinks.GetType().IsArray | Should Be $true
            $report.brokenLinks.Count | Should Be 0
            $report.orphanedFiles.GetType().IsArray | Should Be $true
            $report.orphanedFiles.Count | Should Be 0
        }

        It 'keeps single-item brokenLinks and orphanedFiles wrapped as arrays (AC-8)' {
            $bl = New-MdBrokenLink -Source 'README.md' -Line 1 -RawTarget 'x.md' -ResolvedPath 'x.md' -Reason 'missing_file'
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 2 -LinksChecked 1 -BrokenLinks @($bl) -OrphanedFiles @('orphan.md')
            $report.brokenLinks.GetType().IsArray | Should Be $true
            $report.brokenLinks.Count | Should Be 1
            $report.orphanedFiles.GetType().IsArray | Should Be $true
            $report.orphanedFiles.Count | Should Be 1
            $report.summary.brokenLinkCount | Should Be 1
            $report.summary.orphanCount | Should Be 1
            $report.summary.exitCode | Should Be 1
        }

        It 'sorts brokenLinks deterministically by Source (ordinal ignore-case), Line (numeric), RawTarget (ordinal) (AC-8)' {
            $items = @(
                (New-MdBrokenLink -Source 'z.md' -Line 2 -RawTarget 'm.md' -ResolvedPath 'm.md' -Reason 'missing_file'),
                (New-MdBrokenLink -Source 'a.md' -Line 10 -RawTarget 'b.md' -ResolvedPath 'b.md' -Reason 'missing_file'),
                (New-MdBrokenLink -Source 'A.md' -Line 2 -RawTarget 'a.md' -ResolvedPath 'a.md' -Reason 'missing_file'),
                (New-MdBrokenLink -Source 'a.md' -Line 2 -RawTarget 'A.md' -ResolvedPath 'A.md' -Reason 'missing_file'),
                (New-MdBrokenLink -Source 'b.md' -Line 1 -RawTarget 'c.md' -ResolvedPath 'c.md' -Reason 'missing_file')
            )

            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 5 -LinksChecked 5 -BrokenLinks $items
            $report.brokenLinks.Count | Should Be 5
            $report.brokenLinks[0].line | Should Be 2
            $report.brokenLinks[0].rawTarget | Should Be 'A.md'
            $report.brokenLinks[1].line | Should Be 2
            $report.brokenLinks[1].rawTarget | Should Be 'a.md'
            $report.brokenLinks[2].line | Should Be 10
            $report.brokenLinks[2].rawTarget | Should Be 'b.md'
            $report.brokenLinks[3].source | Should Be 'b.md'
            $report.brokenLinks[4].source | Should Be 'z.md'
        }

        It 'sorts orphanedFiles deterministically using ordinal ignore-case (AC-8)' {
            $orphans = @('z/file.md', 'b/file.md', 'A/file.md', 'a/beta.md')
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 5 -LinksChecked 0 -OrphanedFiles $orphans
            $report.orphanedFiles.Count | Should Be 4
            $report.orphanedFiles[0] | Should Be 'a/beta.md'
            $report.orphanedFiles[1] | Should Be 'A/file.md'
            $report.orphanedFiles[2] | Should Be 'b/file.md'
            $report.orphanedFiles[3] | Should Be 'z/file.md'
        }

        It 'computes exitCode accurately for orphan-only vs FailOnOrphan and broken links' {
            $warnOnly = New-MdDoctorReport -Root 'docs' -FilesScanned 2 -LinksChecked 0 -OrphanedFiles @('old.md') -FailOnOrphan $false
            $warnOnly.summary.exitCode | Should Be 0

            $strictOrphan = New-MdDoctorReport -Root 'docs' -FilesScanned 2 -LinksChecked 0 -OrphanedFiles @('old.md') -FailOnOrphan $true
            $strictOrphan.summary.exitCode | Should Be 1

            $bl = New-MdBrokenLink -Source 'README.md' -Line 3 -RawTarget 'bad.md' -ResolvedPath 'bad.md' -Reason 'missing_file'
            $brokenOnly = New-MdDoctorReport -Root 'docs' -FilesScanned 2 -LinksChecked 1 -BrokenLinks @($bl) -FailOnOrphan $false
            $brokenOnly.summary.exitCode | Should Be 1
        }
    }

    Context 'Get-CanonicalPath' {
        It 'trims trailing separators on non-root paths and preserves drive root' {
            $dirPath = Join-Path -Path $TestDrive -ChildPath 'canon-dir'
            $canonical = Get-CanonicalPath -Path ($dirPath + '\')
            $canonical.EndsWith('\') | Should Be $false
            $canonical | Should Be ([System.IO.Path]::GetFullPath($dirPath))

            $driveRoot = [System.IO.Path]::GetPathRoot($TestDrive)
            (Get-CanonicalPath -Path $driveRoot) | Should Be $driveRoot
        }

        It 'resolves relative paths against PowerShell current location' {
            $subDir = Join-Path -Path $TestDrive -ChildPath 'rel-check'
            New-Item -ItemType Directory -Path $subDir -Force | Out-Null
            Push-Location -LiteralPath $subDir
            try {
                $resolvedDot = Get-CanonicalPath -Path '.'
                $resolvedDot | Should Be (Get-CanonicalPath -Path $subDir)
            } finally {
                Pop-Location
            }
        }

        It 'handles paths containing square brackets safely' {
            $bracketDir = Join-Path -Path $TestDrive -ChildPath 'spec[1]'
            $bracketFile = Join-Path -Path $bracketDir -ChildPath 'guide[v2].md'
            $canonical = Get-CanonicalPath -Path $bracketFile
            $canonical | Should Be ([System.IO.Path]::GetFullPath($bracketFile))
        }
    }

    Context 'ConvertTo-NormalizedRelPath (AC-10)' {
        It 'converts nested Windows paths to POSIX forward-slash relative paths' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs'
            $nested = Join-Path -Path $root -ChildPath 'guides\getting-started\setup.md'
            (ConvertTo-NormalizedRelPath -FullPath $nested -RootFullPath $root) | Should Be 'guides/getting-started/setup.md'
        }

        It 'returns empty string when FullPath equals RootFullPath' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs'
            (ConvertTo-NormalizedRelPath -FullPath ($root + '\') -RootFullPath $root) | Should Be ''
        }

        It 'handles filenames and directories with [brackets]' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs[root]'
            $file = Join-Path -Path $root -ChildPath 'sub[1]\notes[draft].md'
            (ConvertTo-NormalizedRelPath -FullPath $file -RootFullPath $root) | Should Be 'sub[1]/notes[draft].md'
        }

        It 'throws when FullPath is outside RootFullPath' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs'
            $outside = Join-Path -Path $TestDrive -ChildPath 'docs2\file.md'
            { ConvertTo-NormalizedRelPath -FullPath $outside -RootFullPath $root } | Should Throw
        }
    }

    Context 'Test-PathWithinRoot (AC-10)' {
        It 'returns true for files inside root and for exact root' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs'
            $inside = Join-Path -Path $root -ChildPath 'sub\page.md'
            (Test-PathWithinRoot -CandidateFullPath $inside -RootFullPath $root) | Should Be $true
            (Test-PathWithinRoot -CandidateFullPath $root -RootFullPath $root) | Should Be $true
            (Test-PathWithinRoot -CandidateFullPath ($root + '\') -RootFullPath $root) | Should Be $true
        }

        It 'returns false for parent traversal escaping root' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs'
            $escaped = Join-Path -Path $root -ChildPath '..\outside.md'
            (Test-PathWithinRoot -CandidateFullPath $escaped -RootFullPath $root) | Should Be $false

            $deepEscaped = Join-Path -Path $root -ChildPath 'a\b\..\..\..\secret.md'
            (Test-PathWithinRoot -CandidateFullPath $deepEscaped -RootFullPath $root) | Should Be $false
        }

        It 'returns false for prefix-collision sibling directories (docs vs docs2)' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs'
            $sibling = Join-Path -Path $TestDrive -ChildPath 'docs2\readme.md'
            (Test-PathWithinRoot -CandidateFullPath $sibling -RootFullPath $root) | Should Be $false

            $siblingDir = Join-Path -Path $TestDrive -ChildPath 'docs2'
            (Test-PathWithinRoot -CandidateFullPath $siblingDir -RootFullPath $root) | Should Be $false
        }

        It 'returns true for bracketed filenames inside root' {
            $root = Join-Path -Path $TestDrive -ChildPath 'docs[main]'
            $candidate = Join-Path -Path $root -ChildPath 'dir[1]\file[2].md'
            (Test-PathWithinRoot -CandidateFullPath $candidate -RootFullPath $root) | Should Be $true
        }
    }

    Context 'Module Facade & Syntax Checker' {
        It 'throws a clear error from Invoke-MdLinkDoctor when target path does not exist or is a file' {
            $missingOpts = New-MdScanOptions -RootPath (Join-Path -Path $TestDrive -ChildPath 'does-not-exist')
            { Invoke-MdLinkDoctor -Options $missingOpts } | Should Throw

            $regularFile = Join-Path -Path $TestDrive -ChildPath 'not-a-dir.md'
            [System.IO.File]::WriteAllText($regularFile, '# hello')
            $fileOpts = New-MdScanOptions -RootPath $regularFile
            { Invoke-MdLinkDoctor -Options $fileOpts } | Should Throw
        }

        It 'fails syntax check on a file with PowerShell syntax errors and passes on valid files' {
            $validDir = Join-Path -Path $TestDrive -ChildPath 'syntax-ok'
            New-Item -ItemType Directory -Path $validDir -Force | Out-Null
            [System.IO.File]::WriteAllText((Join-Path $validDir 'good.ps1'), '$x = 1 + 2')

            & powershell -NoProfile -ExecutionPolicy Bypass -File $syntaxScript -RootPath $validDir | Out-Null
            $LASTEXITCODE | Should Be 0

            $badDir = Join-Path -Path $TestDrive -ChildPath 'syntax-bad'
            New-Item -ItemType Directory -Path $badDir -Force | Out-Null
            [System.IO.File]::WriteAllText((Join-Path $badDir 'broken.ps1'), 'function Broken { $x = ')

            & powershell -NoProfile -ExecutionPolicy Bypass -File $syntaxScript -RootPath $badDir 2>$null | Out-Null
            $LASTEXITCODE | Should Be 1
        }
    }
}
