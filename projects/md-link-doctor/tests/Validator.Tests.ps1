$global:ProgressPreference = 'SilentlyContinue'

$projectRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path -Path $projectRoot -ChildPath 'src\Contracts.ps1')
. (Join-Path -Path $projectRoot -ChildPath 'src\Validator.ps1')

function New-TestFixtureFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FullPath,

        [string]$Content = 'fixture'
    )

    $dir = [System.IO.Path]::GetDirectoryName($FullPath)
    if (-not [string]::IsNullOrEmpty($dir) -and (-not (Test-Path -LiteralPath $dir -PathType Container))) {
        [System.IO.Directory]::CreateDirectory($dir) | Out-Null
    }
    [System.IO.File]::WriteAllText($FullPath, $Content)
}

Describe 'Invoke-MdValidation (AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-10)' {

    Context 'AC-1: Clean scan, valid links, valid assets, valid anchors, empty docs' {
        It 'returns exitCode 0 and brokenLinkCount 0 when all local links, assets, and anchors resolve' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac1-clean'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            $guidePath = Join-Path -Path $root -ChildPath 'guides\setup.md'
            $logoPath = Join-Path -Path $root -ChildPath 'assets\logo.png'

            New-TestFixtureFile -FullPath $readmePath -Content '# Home'
            New-TestFixtureFile -FullPath $guidePath -Content '# Setup'
            New-TestFixtureFile -FullPath $logoPath -Content 'png-bytes'

            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Anchors @('home') -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget 'guides/setup.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 4 -RawTarget 'guides/setup.md#install' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 5 -RawTarget 'assets/logo.png' -Kind 'image'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 6 -RawTarget '/guides/setup.md' -Kind 'reference'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 7 -RawTarget 'assets/' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 8 -RawTarget '#' -Kind 'inline')
            )
            $guideDoc = New-MdDocument -FullPath $guidePath -RelPath 'guides/setup.md' -Anchors @('setup', 'install') -Links @(
                (New-MdLinkReference -SourceRelPath 'guides/setup.md' -Line 2 -RawTarget '../README.md#home' -Kind 'inline')
            )

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc, $guideDoc) -Options $opts -DisplayRoot 'docs'

            $report.root | Should Be 'docs'
            $report.summary.filesScanned | Should Be 2
            $report.summary.linksChecked | Should Be 7
            $report.summary.brokenLinkCount | Should Be 0
            $report.summary.orphanCount | Should Be 0
            $report.summary.exitCode | Should Be 0
            $report.brokenLinks.GetType().IsArray | Should Be $true
            $report.brokenLinks.Count | Should Be 0
            $report.orphanedFiles.GetType().IsArray | Should Be $true
            $report.orphanedFiles.Count | Should Be 0
        }

        It 'returns clean exitCode 0 report for empty or null Documents list and defaults DisplayRoot to Options.RootPath' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac1-empty'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            $opts = New-MdScanOptions -RootPath $root
            $reportEmpty = Invoke-MdValidation -Documents @() -Options $opts
            $reportEmpty.root | Should Be $root
            $reportEmpty.summary.filesScanned | Should Be 0
            $reportEmpty.summary.linksChecked | Should Be 0
            $reportEmpty.summary.brokenLinkCount | Should Be 0
            $reportEmpty.summary.orphanCount | Should Be 0
            $reportEmpty.summary.exitCode | Should Be 0
            $reportEmpty.brokenLinks.GetType().IsArray | Should Be $true
            $reportEmpty.orphanedFiles.GetType().IsArray | Should Be $true

            $reportNull = Invoke-MdValidation -Documents $null -Options $opts
            $reportNull.summary.filesScanned | Should Be 0
            $reportNull.summary.exitCode | Should Be 0
        }

        It 'throws ArgumentException when Options.RootPath is blank' {
            $badOpts = New-MdScanOptions -RootPath ''
            { Invoke-MdValidation -Documents @() -Options $badOpts } | Should Throw
        }
    }

    Context 'AC-2: Broken local file and non-Markdown asset detection' {
        It 'reports missing .md, missing .png/.json assets, and missing root-relative targets with exact metadata and exitCode 1' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac2-missing'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            $nestedPath = Join-Path -Path $root -ChildPath 'docs\guide.md'

            New-TestFixtureFile -FullPath $readmePath
            New-TestFixtureFile -FullPath $nestedPath

            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 2 -RawTarget 'docs/guide.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 5 -RawTarget 'docs/missing.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 8 -RawTarget 'img/diagram.png' -Kind 'image'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 11 -RawTarget 'data/schema.json' -Kind 'reference'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 14 -RawTarget 'docs/absent.md#intro' -Kind 'inline')
            )
            $nestedDoc = New-MdDocument -FullPath $nestedPath -RelPath 'docs/guide.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'docs/guide.md' -Line 3 -RawTarget '/root-missing.md' -Kind 'inline')
            )

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc, $nestedDoc) -Options $opts

            $report.summary.linksChecked | Should Be 6
            $report.summary.brokenLinkCount | Should Be 5
            $report.summary.exitCode | Should Be 1

            # Sorted by source (ordinal ignore-case), line, rawTarget: docs/guide.md comes before README.md
            $b0 = $report.brokenLinks[0]
            $b0.source | Should Be 'docs/guide.md'
            $b0.line | Should Be 3
            $b0.rawTarget | Should Be '/root-missing.md'
            $b0.resolvedPath | Should Be 'root-missing.md'
            ($null -eq $b0.anchor) | Should Be $true
            $b0.reason | Should Be 'missing_file'

            $b1 = $report.brokenLinks[1]
            $b1.source | Should Be 'README.md'
            $b1.line | Should Be 5
            $b1.rawTarget | Should Be 'docs/missing.md'
            $b1.resolvedPath | Should Be 'docs/missing.md'
            ($null -eq $b1.anchor) | Should Be $true
            $b1.reason | Should Be 'missing_file'

            $b2 = $report.brokenLinks[2]
            $b2.source | Should Be 'README.md'
            $b2.line | Should Be 8
            $b2.rawTarget | Should Be 'img/diagram.png'
            $b2.resolvedPath | Should Be 'img/diagram.png'
            $b2.reason | Should Be 'missing_file'

            $b3 = $report.brokenLinks[3]
            $b3.source | Should Be 'README.md'
            $b3.line | Should Be 11
            $b3.rawTarget | Should Be 'data/schema.json'
            $b3.resolvedPath | Should Be 'data/schema.json'
            $b3.reason | Should Be 'missing_file'

            $b4 = $report.brokenLinks[4]
            $b4.source | Should Be 'README.md'
            $b4.line | Should Be 14
            $b4.rawTarget | Should Be 'docs/absent.md#intro'
            $b4.resolvedPath | Should Be 'docs/absent.md'
            $b4.anchor | Should Be 'intro'
            $b4.reason | Should Be 'missing_file'
        }

        It 'handles illegal Windows path characters cleanly without crashing' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac2-illegal'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            New-TestFixtureFile -FullPath $readmePath

            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 4 -RawTarget 'bad|name.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 5 -RawTarget 'C:\bad|path.md' -Kind 'inline')
            )

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc) -Options $opts

            $report.summary.brokenLinkCount | Should Be 2
            $report.summary.exitCode | Should Be 1
            $report.brokenLinks[0].reason | Should Be 'missing_file'
            $report.brokenLinks[0].rawTarget | Should Be 'bad|name.md'
            $report.brokenLinks[1].reason | Should Be 'outside_root'
            $report.brokenLinks[1].rawTarget | Should Be 'C:\bad|path.md'
            ($null -eq $report.brokenLinks[1].resolvedPath) | Should Be $true
        }
    }

    Context 'AC-3: Same-file and cross-file anchor validation' {
        It 'validates same-file and cross-file anchors including case-insensitivity and percent-decoding' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac3-anchors'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            $guidePath = Join-Path -Path $root -ChildPath 'guides\setup.md'
            $svgPath = Join-Path -Path $root -ChildPath 'assets\diagram.svg'

            New-TestFixtureFile -FullPath $readmePath
            New-TestFixtureFile -FullPath $guidePath
            New-TestFixtureFile -FullPath $svgPath -Content '<svg/>'

            $cafeAnchor = 'caf' + [char]0x00E9
            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Anchors @('overview', 'faq') -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 2 -RawTarget '#overview' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget '#FAQ' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 4 -RawTarget '#missing-local' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 5 -RawTarget 'guides/setup.md#install' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 6 -RawTarget 'guides/setup.md#install-1' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 7 -RawTarget 'guides/setup.md#caf%C3%A9' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 8 -RawTarget 'guides/setup.md#bad%20anchor' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 9 -RawTarget 'guides/setup.md#' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 10 -RawTarget 'assets/diagram.svg#layer1' -Kind 'inline')
            )
            $guideDoc = New-MdDocument -FullPath $guidePath -RelPath 'guides/setup.md' -Anchors @('install', 'install-1', $cafeAnchor) -Links @()

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc, $guideDoc) -Options $opts

            $report.summary.linksChecked | Should Be 9
            $report.summary.brokenLinkCount | Should Be 2
            $report.summary.exitCode | Should Be 1
            $report.summary.orphanCount | Should Be 0

            $report.brokenLinks[0].source | Should Be 'README.md'
            $report.brokenLinks[0].line | Should Be 4
            $report.brokenLinks[0].rawTarget | Should Be '#missing-local'
            $report.brokenLinks[0].resolvedPath | Should Be 'README.md'
            $report.brokenLinks[0].anchor | Should Be 'missing-local'
            $report.brokenLinks[0].reason | Should Be 'missing_anchor'

            $report.brokenLinks[1].source | Should Be 'README.md'
            $report.brokenLinks[1].line | Should Be 8
            $report.brokenLinks[1].rawTarget | Should Be 'guides/setup.md#bad%20anchor'
            $report.brokenLinks[1].resolvedPath | Should Be 'guides/setup.md'
            $report.brokenLinks[1].anchor | Should Be 'bad anchor'
            $report.brokenLinks[1].reason | Should Be 'missing_anchor'
        }

        It 'invokes DocumentParser on demand and caches anchors for existing unscanned .md files inside root' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac3-ondemand'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            $excludedMdPath = Join-Path -Path $root -ChildPath 'vendor\extra.md'

            New-TestFixtureFile -FullPath $readmePath
            New-TestFixtureFile -FullPath $excludedMdPath -Content '# Valid Section'

            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 2 -RawTarget 'vendor/extra.md#valid-section' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget 'vendor/extra.md#missing-section' -Kind 'inline')
            )

            $parseState = @{ CallCount = 0 }
            $parser = {
                param($fp, $rp)
                $parseState.CallCount++
                return New-MdDocument -FullPath $fp -RelPath $rp -Anchors @('valid-section')
            }

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc) -Options $opts -DocumentParser $parser

            $parseState.CallCount | Should Be 1
            $report.summary.brokenLinkCount | Should Be 1
            $report.summary.exitCode | Should Be 1
            $report.brokenLinks[0].resolvedPath | Should Be 'vendor/extra.md'
            $report.brokenLinks[0].anchor | Should Be 'missing-section'
            $report.brokenLinks[0].reason | Should Be 'missing_anchor'
        }
    }

    Context 'AC-4: Ignore external URIs and protocol-relative URLs' {
        It 'ignores http, https, mailto, tel, data, javascript, ftp, protocol-relative URLs, and empty targets' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac4-external'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            New-TestFixtureFile -FullPath $readmePath

            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 1 -RawTarget 'http://example.com' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 2 -RawTarget 'https://example.com/docs#top' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget 'HTTPS://UPPER.EXAMPLE.COM/path' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 4 -RawTarget 'mailto:team@example.com' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 5 -RawTarget 'tel:+15551234567' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 6 -RawTarget 'data:image/png;base64,iVBORw0KGgo=' -Kind 'image'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 7 -RawTarget 'javascript:void(0)' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 8 -RawTarget 'ftp://files.example.com/archive.zip' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 9 -RawTarget '//cdn.example.com/script.js' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 10 -RawTarget '' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 11 -RawTarget '   ' -Kind 'inline')
            )

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc) -Options $opts

            $report.summary.linksChecked | Should Be 0
            $report.summary.brokenLinkCount | Should Be 0
            $report.summary.exitCode | Should Be 0
        }
    }

    Context 'AC-5: Orphan detection, self-link exclusion, default and custom entrypoints' {
        It 'detects unlinked files, ignores self-links, excludes root README.md/index.md, flags nested sub/README.md, and honors custom EntryPoints' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac5-orphans'
            $readmePath = Join-Path -Path $root -ChildPath 'readme.md'
            $indexPath = Join-Path -Path $root -ChildPath 'INDEX.MD'
            $linkedPath = Join-Path -Path $root -ChildPath 'guides\linked.md'
            $selfOnlyPath = Join-Path -Path $root -ChildPath 'guides\self.md'
            $nestedReadmePath = Join-Path -Path $root -ChildPath 'sub\README.md'
            $orphanPath = Join-Path -Path $root -ChildPath 'archive\old.md'
            $customEntry1Path = Join-Path -Path $root -ChildPath 'docs\portal.md'
            $customEntry2Path = Join-Path -Path $root -ChildPath 'special\start.md'

            foreach ($p in @($readmePath, $indexPath, $linkedPath, $selfOnlyPath, $nestedReadmePath, $orphanPath, $customEntry1Path, $customEntry2Path)) {
                New-TestFixtureFile -FullPath $p
            }

            $docs = @(
                (New-MdDocument -FullPath $readmePath -RelPath 'readme.md' -Links @(
                    (New-MdLinkReference -SourceRelPath 'readme.md' -Line 1 -RawTarget 'GUIDES/LINKED.MD' -Kind 'inline')
                )),
                (New-MdDocument -FullPath $indexPath -RelPath 'INDEX.MD' -Links @()),
                (New-MdDocument -FullPath $linkedPath -RelPath 'guides/linked.md' -Links @()),
                (New-MdDocument -FullPath $selfOnlyPath -RelPath 'guides/self.md' -Anchors @('top') -Links @(
                    (New-MdLinkReference -SourceRelPath 'guides/self.md' -Line 2 -RawTarget 'self.md' -Kind 'inline'),
                    (New-MdLinkReference -SourceRelPath 'guides/self.md' -Line 3 -RawTarget './self.md#top' -Kind 'inline'),
                    (New-MdLinkReference -SourceRelPath 'guides/self.md' -Line 4 -RawTarget '#top' -Kind 'inline')
                )),
                (New-MdDocument -FullPath $nestedReadmePath -RelPath 'sub/README.md' -Links @()),
                (New-MdDocument -FullPath $orphanPath -RelPath 'archive/old.md' -Links @()),
                (New-MdDocument -FullPath $customEntry1Path -RelPath 'docs/portal.md' -Links @()),
                (New-MdDocument -FullPath $customEntry2Path -RelPath 'special/start.md' -Links @())
            )

            $opts = New-MdScanOptions -RootPath $root -EntryPoints @('.\docs\PORTAL.md', '/special/start.md')
            $report = Invoke-MdValidation -Documents $docs -Options $opts

            $report.summary.brokenLinkCount | Should Be 0
            $report.summary.orphanCount | Should Be 3
            $report.orphanedFiles[0] | Should Be 'archive/old.md'
            $report.orphanedFiles[1] | Should Be 'guides/self.md'
            $report.orphanedFiles[2] | Should Be 'sub/README.md'
        }
    }

    Context 'AC-6: Orphan warning exitCode 0 vs FailOnOrphan exitCode 1' {
        It 'exits 0 when only orphans exist and FailOnOrphan is false, and exits 1 when FailOnOrphan is true' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac6-fail-on-orphan'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            $orphanPath = Join-Path -Path $root -ChildPath 'lonely.md'

            New-TestFixtureFile -FullPath $readmePath
            New-TestFixtureFile -FullPath $orphanPath

            $docs = @(
                (New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @()),
                (New-MdDocument -FullPath $orphanPath -RelPath 'lonely.md' -Links @())
            )

            $warnOpts = New-MdScanOptions -RootPath $root -FailOnOrphan $false
            $warnReport = Invoke-MdValidation -Documents $docs -Options $warnOpts
            $warnReport.summary.brokenLinkCount | Should Be 0
            $warnReport.summary.orphanCount | Should Be 1
            $warnReport.summary.exitCode | Should Be 0
            $warnReport.orphanedFiles[0] | Should Be 'lonely.md'

            $strictOpts = New-MdScanOptions -RootPath $root -FailOnOrphan $true
            $strictReport = Invoke-MdValidation -Documents $docs -Options $strictOpts
            $strictReport.summary.brokenLinkCount | Should Be 0
            $strictReport.summary.orphanCount | Should Be 1
            $strictReport.summary.exitCode | Should Be 1
        }
    }

    Context 'AC-10: Path traversal security guard and path normalization' {
        It 'rejects parent traversal, sibling prefix collision, Windows drive paths, UNC paths, and percent-encoded traversal as outside_root with null resolvedPath' {
            $baseDir = Join-Path -Path $TestDrive -ChildPath 'ac10-sec'
            $root = Join-Path -Path $baseDir -ChildPath 'docs'
            $sibling = Join-Path -Path $baseDir -ChildPath 'docs2'

            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            $nestedPath = Join-Path -Path $root -ChildPath 'sub\page.md'
            $outsideFile = Join-Path -Path $baseDir -ChildPath 'outside.md'
            $siblingFile = Join-Path -Path $sibling -ChildPath 'secret.md'

            # Create files outside root to prove boundary check rejects them rather than resolving them
            New-TestFixtureFile -FullPath $readmePath
            New-TestFixtureFile -FullPath $nestedPath
            New-TestFixtureFile -FullPath $outsideFile
            New-TestFixtureFile -FullPath $siblingFile

            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 1 -RawTarget 'sub/page.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 2 -RawTarget '../outside.md#leak' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget '../docs2/secret.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 4 -RawTarget 'C:\Windows\win.ini' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 5 -RawTarget 'C:/Windows/win.ini' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 6 -RawTarget '\\invalid-unc-host.local\share\file.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 7 -RawTarget '%2e%2e/outside.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 8 -RawTarget '/../outside.md' -Kind 'inline')
            )
            $nestedDoc = New-MdDocument -FullPath $nestedPath -RelPath 'sub/page.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'sub/page.md' -Line 2 -RawTarget '../../outside.md' -Kind 'inline')
            )

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc, $nestedDoc) -Options $opts

            $report.summary.linksChecked | Should Be 9
            $report.summary.brokenLinkCount | Should Be 8
            $report.summary.exitCode | Should Be 1

            foreach ($bl in $report.brokenLinks) {
                $bl.reason | Should Be 'outside_root'
                ($null -eq $bl.resolvedPath) | Should Be $true
            }

            $withAnchor = $report.brokenLinks | Where-Object { $_.rawTarget -eq '../outside.md#leak' }
            $withAnchor.anchor | Should Be 'leak'
            $withAnchor.reason | Should Be 'outside_root'
            ($null -eq $withAnchor.resolvedPath) | Should Be $true
        }

        It 'accurately resolves spaces, %20, query strings (?raw=1), malformed percent sequences, and [brackets] filenames' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac10-norm'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            $spaceMdPath = Join-Path -Path $root -ChildPath 'guides\my guide.md'
            $bracketMdPath = Join-Path -Path $root -ChildPath 'spec[1]\notes [v2].md'
            $assetPath = Join-Path -Path $root -ChildPath 'assets\diagram [1].png'
            $malformedPctPath = Join-Path -Path $root -ChildPath 'docs\literal%ZZ.md'

            New-TestFixtureFile -FullPath $readmePath
            New-TestFixtureFile -FullPath $spaceMdPath
            New-TestFixtureFile -FullPath $bracketMdPath
            New-TestFixtureFile -FullPath $assetPath -Content 'png'
            New-TestFixtureFile -FullPath $malformedPctPath

            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 2 -RawTarget 'guides/my guide.md' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget 'guides/my%20guide.md?raw=1' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 4 -RawTarget 'guides/my%20guide.md?raw=1#intro' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 5 -RawTarget 'spec[1]/notes%20[v2].md#details' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 6 -RawTarget 'assets/diagram%20[1].png?v=42' -Kind 'image'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 7 -RawTarget 'docs/literal%ZZ.md' -Kind 'inline')
            )
            $spaceDoc = New-MdDocument -FullPath $spaceMdPath -RelPath 'guides/my guide.md' -Anchors @('intro')
            $bracketDoc = New-MdDocument -FullPath $bracketMdPath -RelPath 'spec[1]/notes [v2].md' -Anchors @('details')
            $malformedDoc = New-MdDocument -FullPath $malformedPctPath -RelPath 'docs/literal%ZZ.md'

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc, $spaceDoc, $bracketDoc, $malformedDoc) -Options $opts

            $report.summary.linksChecked | Should Be 6
            $report.summary.brokenLinkCount | Should Be 0
            $report.summary.orphanCount | Should Be 0
            $report.summary.exitCode | Should Be 0
        }

        It 'rejects malformed root-relative targets with rooted drive or backslash remainders as outside_root even when targeting inside root' {
            $root = Join-Path -Path $TestDrive -ChildPath 'ac10-rooted-remainder'
            $readmePath = Join-Path -Path $root -ChildPath 'README.md'
            New-TestFixtureFile -FullPath $readmePath

            $slashInsideDrive = '/' + ($readmePath.Replace('\', '/'))
            $readmeDoc = New-MdDocument -FullPath $readmePath -RelPath 'README.md' -Links @(
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 2 -RawTarget $slashInsideDrive -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 3 -RawTarget '/C:/Windows/win.ini' -Kind 'inline'),
                (New-MdLinkReference -SourceRelPath 'README.md' -Line 4 -RawTarget '/\server\share\doc.md' -Kind 'inline')
            )

            $opts = New-MdScanOptions -RootPath $root
            $report = Invoke-MdValidation -Documents @($readmeDoc) -Options $opts

            $report.summary.linksChecked | Should Be 3
            $report.summary.brokenLinkCount | Should Be 3
            $report.summary.exitCode | Should Be 1
            foreach ($bl in $report.brokenLinks) {
                $bl.reason | Should Be 'outside_root'
                ($null -eq $bl.resolvedPath) | Should Be $true
            }
        }
    }
}
