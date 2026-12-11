$global:ProgressPreference = 'SilentlyContinue'

$projectRoot = Split-Path -Parent $PSScriptRoot
$modulePath = Join-Path -Path $projectRoot -ChildPath 'src\MdLinkDoctor.psm1'

Import-Module -Name $modulePath -Force

Describe 'Table and JSON Formatters (AC-8)' {

    Context 'Format-MdLinkDoctorTable' {
        It 'renders concise summary and healthy status line for a clean report' {
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 5 -LinksChecked 14
            $output = Format-MdLinkDoctorTable -Report $report

            ($output -is [string]) | Should Be $true
            $output | Should Match 'Root\s*:\s*docs'
            $output | Should Match 'Files scanned\s*:\s*5'
            $output | Should Match 'Links checked\s*:\s*14'
            $output | Should Match 'Broken links\s*:\s*0'
            $output | Should Match 'Orphaned files\s*:\s*0'
            $output | Should Match 'Exit code\s*:\s*0'
            $output | Should Match 'OK'
            $output | Should Not Match 'Broken Links:'
            $output | Should Not Match 'Orphaned Files \('
        }

        It 'renders aligned broken links table preserving deterministic order' {
            $bl1 = New-MdBrokenLink -Source 'guides/setup.md' -Line 14 -RawTarget '../missing.md' -ResolvedPath 'missing.md' -Reason 'missing_file'
            $bl2 = New-MdBrokenLink -Source 'README.md' -Line 22 -RawTarget 'guides/setup.md#bad-anchor' -ResolvedPath 'guides/setup.md' -Anchor 'bad-anchor' -Reason 'missing_anchor'
            $bl3 = New-MdBrokenLink -Source 'z.md' -Line 3 -RawTarget '../../secret.txt' -Reason 'outside_root'
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 6 -LinksChecked 20 -BrokenLinks @($bl3, $bl2, $bl1)

            $output = Format-MdLinkDoctorTable -Report $report

            $output | Should Match 'Broken Links:'
            $output | Should Match 'SOURCE\s+LINE\s+TARGET\s+REASON'
            $output | Should Match 'guides/setup\.md\s+14\s+\.\./missing\.md\s+missing_file'
            $output | Should Match 'README\.md\s+22\s+guides/setup\.md#bad-anchor\s+missing_anchor'
            $output | Should Match 'z\.md\s+3\s+\.\./\.\./secret\.txt\s+outside_root'

            $idx1 = $output.IndexOf('guides/setup.md')
            $idx2 = $output.IndexOf('README.md')
            $idx3 = $output.IndexOf('z.md')
            ($idx1 -lt $idx2) | Should Be $true
            ($idx2 -lt $idx3) | Should Be $true
        }

        It 'labels orphaned files as Warning when FailOnOrphan is false' {
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 3 -LinksChecked 2 -OrphanedFiles @('archive/old-notes.md', 'drafts/wip.md') -FailOnOrphan $false
            $output = Format-MdLinkDoctorTable -Report $report -FailOnOrphan $false

            $output | Should Match 'Orphaned Files \(Warning\):'
            $output | Should Match 'archive/old-notes\.md'
            $output | Should Match 'drafts/wip\.md'
            $output | Should Match 'Exit code\s*:\s*0'
            $output | Should Not Match 'Orphaned Files \(Error\):'
            $output | Should Not Match 'Status: OK'
        }

        It 'labels orphaned files as Error when FailOnOrphan is true' {
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 3 -LinksChecked 2 -OrphanedFiles @('archive/old-notes.md') -FailOnOrphan $true
            $output = Format-MdLinkDoctorTable -Report $report -FailOnOrphan $true

            $output | Should Match 'Orphaned Files \(Error\):'
            $output | Should Match 'archive/old-notes\.md'
            $output | Should Match 'Exit code\s*:\s*1'
            $output | Should Not Match 'Orphaned Files \(Warning\):'
        }
    }

    Context 'Format-MdLinkDoctorJson' {
        It 'emits valid JSON with empty [] arrays (never null) for 0 broken links and 0 orphans' {
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 4 -LinksChecked 9
            $json = Format-MdLinkDoctorJson -Report $report

            # Raw JSON text verification: empty arrays must serialize as []
            $json | Should Match '"brokenLinks"\s*:\s*\[\]'
            $json | Should Match '"orphanedFiles"\s*:\s*\[\]'
            $json | Should Not Match '"brokenLinks"\s*:\s*null'
            $json | Should Not Match '"orphanedFiles"\s*:\s*null'

            $parsed = $json | ConvertFrom-Json
            $parsed.root | Should Be 'docs'
            $parsed.summary.filesScanned | Should Be 4
            $parsed.summary.linksChecked | Should Be 9
            $parsed.summary.brokenLinkCount | Should Be 0
            $parsed.summary.orphanCount | Should Be 0
            $parsed.summary.exitCode | Should Be 0
            @($parsed.brokenLinks).Count | Should Be 0
            @($parsed.orphanedFiles).Count | Should Be 0
        }

        It 'emits JSON arrays (NOT unwrapped singletons) for 1 broken link and 1 orphan' {
            $bl = New-MdBrokenLink -Source 'guides/setup.md' -Line 14 -RawTarget '../missing.md' -ResolvedPath 'missing.md' -Anchor $null -Reason 'missing_file'
            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 2 -LinksChecked 3 -BrokenLinks @($bl) -OrphanedFiles @('archive/old-notes.md')
            $json = Format-MdLinkDoctorJson -Report $report

            # Raw JSON text verification: single items must be wrapped inside [ ... ]
            $json | Should Match '"brokenLinks"\s*:\s*\[\s*\{'
            $json | Should Match '"orphanedFiles"\s*:\s*\[\s*"archive/old-notes\.md"\s*\]'

            $parsed = $json | ConvertFrom-Json
            $parsed.summary.brokenLinkCount | Should Be 1
            $parsed.summary.orphanCount | Should Be 1
            $parsed.summary.exitCode | Should Be 1
            $parsed.brokenLinks[0].source | Should Be 'guides/setup.md'
            $parsed.brokenLinks[0].line | Should Be 14
            $parsed.brokenLinks[0].rawTarget | Should Be '../missing.md'
            $parsed.brokenLinks[0].resolvedPath | Should Be 'missing.md'
            ($null -eq $parsed.brokenLinks[0].anchor) | Should Be $true
            $parsed.brokenLinks[0].reason | Should Be 'missing_file'
            $parsed.orphanedFiles[0] | Should Be 'archive/old-notes.md'
        }

        It 'wraps scalar non-array report fields as JSON arrays too' {
            $scalarReport = [PSCustomObject]@{
                root          = 'docs'
                summary       = [PSCustomObject]@{
                    filesScanned    = 1
                    linksChecked    = 1
                    brokenLinkCount = 1
                    orphanCount     = 1
                    exitCode        = 1
                }
                brokenLinks   = (New-MdBrokenLink -Source 'a.md' -Line 2 -RawTarget 'b.md' -ResolvedPath 'b.md' -Reason 'missing_file')
                orphanedFiles = 'solo-orphan.md'
            }

            $json = Format-MdLinkDoctorJson -Report $scalarReport
            $json | Should Match '"brokenLinks"\s*:\s*\[\s*\{'
            $json | Should Match '"orphanedFiles"\s*:\s*\[\s*"solo-orphan\.md"\s*\]'

            $parsed = $json | ConvertFrom-Json
            $parsed.brokenLinks[0].source | Should Be 'a.md'
            $parsed.orphanedFiles[0] | Should Be 'solo-orphan.md'
        }

        It 'enforces deterministic sorting on 2+ brokenLinks and orphanedFiles even from unsorted report inputs' {
            $unsortedReport = [PSCustomObject]@{
                root          = 'docs'
                summary       = [PSCustomObject]@{
                    filesScanned    = 5
                    linksChecked    = 10
                    brokenLinkCount = 5
                    orphanCount     = 4
                    exitCode        = 1
                }
                brokenLinks   = @(
                    (New-MdBrokenLink -Source 'z.md' -Line 2 -RawTarget 'm.md' -ResolvedPath 'm.md' -Reason 'missing_file'),
                    (New-MdBrokenLink -Source 'a.md' -Line 10 -RawTarget 'b.md' -ResolvedPath 'b.md' -Reason 'missing_file'),
                    (New-MdBrokenLink -Source 'A.md' -Line 2 -RawTarget 'a.md' -ResolvedPath 'a.md' -Reason 'missing_file'),
                    (New-MdBrokenLink -Source 'a.md' -Line 2 -RawTarget 'A.md' -ResolvedPath 'A.md' -Reason 'missing_file'),
                    (New-MdBrokenLink -Source 'b.md' -Line 1 -RawTarget 'c.md' -ResolvedPath 'c.md' -Reason 'missing_file')
                )
                orphanedFiles = @('z/file.md', 'b/file.md', 'A/file.md', 'a/beta.md')
            }

            $json = Format-MdLinkDoctorJson -Report $unsortedReport
            $parsed = $json | ConvertFrom-Json

            $parsed.brokenLinks.Count | Should Be 5
            $parsed.brokenLinks[0].line | Should Be 2
            $parsed.brokenLinks[0].rawTarget | Should Be 'A.md'
            $parsed.brokenLinks[1].line | Should Be 2
            $parsed.brokenLinks[1].rawTarget | Should Be 'a.md'
            $parsed.brokenLinks[2].line | Should Be 10
            $parsed.brokenLinks[2].rawTarget | Should Be 'b.md'
            $parsed.brokenLinks[3].source | Should Be 'b.md'
            $parsed.brokenLinks[4].source | Should Be 'z.md'

            $parsed.orphanedFiles.Count | Should Be 4
            $parsed.orphanedFiles[0] | Should Be 'a/beta.md'
            $parsed.orphanedFiles[1] | Should Be 'A/file.md'
            $parsed.orphanedFiles[2] | Should Be 'b/file.md'
            $parsed.orphanedFiles[3] | Should Be 'z/file.md'
        }

        It 'serializes null and empty anchor/resolvedPath strictly as JSON null (not empty strings)' {
            $outside = New-MdBrokenLink -Source 'a.md' -Line 5 -RawTarget '../../etc/passwd' -ResolvedPath $null -Anchor $null -Reason 'outside_root'
            $emptyStrItem = [PSCustomObject]@{
                source       = 'b.md'
                line         = 8
                rawTarget    = 'missing.md'
                resolvedPath = ''
                anchor       = ''
                reason       = 'missing_file'
            }
            $withAnchor = New-MdBrokenLink -Source 'c.md' -Line 9 -RawTarget 'guide.md#missing' -ResolvedPath 'guide.md' -Anchor 'missing' -Reason 'missing_anchor'

            $report = New-MdDoctorReport -Root 'docs' -FilesScanned 3 -LinksChecked 3 -BrokenLinks @($outside, $emptyStrItem, $withAnchor)
            $json = Format-MdLinkDoctorJson -Report $report

            $json | Should Match '"resolvedPath"\s*:\s*null'
            $json | Should Match '"anchor"\s*:\s*null'
            $json | Should Not Match '"resolvedPath"\s*:\s*""'
            $json | Should Not Match '"anchor"\s*:\s*""'

            $parsed = $json | ConvertFrom-Json
            ($null -eq $parsed.brokenLinks[0].resolvedPath) | Should Be $true
            ($null -eq $parsed.brokenLinks[0].anchor) | Should Be $true
            ($null -eq $parsed.brokenLinks[1].resolvedPath) | Should Be $true
            ($null -eq $parsed.brokenLinks[1].anchor) | Should Be $true
            $parsed.brokenLinks[2].resolvedPath | Should Be 'guide.md'
            $parsed.brokenLinks[2].anchor | Should Be 'missing'
        }

        It 'emits empty [] arrays when report brokenLinks and orphanedFiles are null' {
            $nullReport = [PSCustomObject]@{
                root          = 'docs'
                summary       = [PSCustomObject]@{
                    filesScanned    = 1
                    linksChecked    = 0
                    brokenLinkCount = 0
                    orphanCount     = 0
                    exitCode        = 0
                }
                brokenLinks   = $null
                orphanedFiles = $null
            }

            $json = Format-MdLinkDoctorJson -Report $nullReport
            $json | Should Match '"brokenLinks"\s*:\s*\[\]'
            $json | Should Match '"orphanedFiles"\s*:\s*\[\]'
            $parsed = $json | ConvertFrom-Json
            @($parsed.brokenLinks).Count | Should Be 0
            @($parsed.orphanedFiles).Count | Should Be 0
        }
    }
}
