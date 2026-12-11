$global:ProgressPreference = 'SilentlyContinue'

$projectRoot = Split-Path -Parent $PSScriptRoot
$modulePath = Join-Path -Path $projectRoot -ChildPath 'src\MdLinkDoctor.psm1'

Import-Module -Name $modulePath -Force

function New-TestFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$BaseDir,

        [Parameter(Mandatory = $true)]
        [string]$RelPath,

        [string]$Content = '# Test'
    )

    $fullPath = Join-Path -Path $BaseDir -ChildPath ($RelPath.Replace('/', '\'))
    $parentDir = [System.IO.Path]::GetDirectoryName($fullPath)
    if (-not [string]::IsNullOrEmpty($parentDir)) {
        [System.IO.Directory]::CreateDirectory($parentDir) | Out-Null
    }
    [System.IO.File]::WriteAllText($fullPath, $Content)
    return $fullPath
}

Describe 'Directory Scanner - Get-MdScanFiles (AC-7)' {

    Context 'Default exclusions and Markdown extension filtering' {
        It 'skips default excluded directories (.git, node_modules, .venv, bin, obj) at any depth case-insensitively' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-defaults'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            New-TestFile -BaseDir $root -RelPath 'README.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/Guide.MD' | Out-Null
            New-TestFile -BaseDir $root -RelPath '.github/CONTRIBUTING.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/notes.txt' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/logo.png' | Out-Null

            # Default excluded directories at root and nested depths (mixed case)
            New-TestFile -BaseDir $root -RelPath '.git/HEAD.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'sub/.GIT/info.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'node_modules/pkg/README.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'apps/web/NODE_MODULES/lib/doc.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath '.venv/lib/readme.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'py/.Venv/doc.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'bin/Debug/notes.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'src/app/BIN/out.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'obj/Release/temp.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'src/app/Obj/gen.md' | Out-Null

            $files = @(Get-MdScanFiles -RootPath $root)
            $relPaths = @($files | ForEach-Object { $_.RelPath })

            $files.Count | Should Be 3
            $relPaths[0] | Should Be '.github/CONTRIBUTING.md'
            $relPaths[1] | Should Be 'docs/Guide.MD'
            $relPaths[2] | Should Be 'README.md'
            ($relPaths -contains 'docs/notes.txt') | Should Be $false
            ($relPaths -contains 'node_modules/pkg/README.md') | Should Be $false
            ($relPaths -contains '.git/HEAD.md') | Should Be $false
            ($relPaths -contains '.venv/lib/readme.md') | Should Be $false
            ($relPaths -contains 'bin/Debug/notes.md') | Should Be $false
            ($relPaths -contains 'obj/Release/temp.md') | Should Be $false
        }
    }

    Context 'Custom ExcludePatterns matching (segment, prefix, glob, comma-separated)' {
        It 'excludes exact segment names at any depth without affecting partial segment matches' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-segment'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            New-TestFile -BaseDir $root -RelPath 'README.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'drafts/one.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/Drafts/two.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/drafts-keep/three.md' | Out-Null

            $files = @(Get-MdScanFiles -RootPath $root -ExcludePatterns @('drafts'))
            $relPaths = @($files | ForEach-Object { $_.RelPath })

            $files.Count | Should Be 2
            ($relPaths -contains 'README.md') | Should Be $true
            ($relPaths -contains 'docs/drafts-keep/three.md') | Should Be $true
            ($relPaths -contains 'drafts/one.md') | Should Be $false
            ($relPaths -contains 'docs/Drafts/two.md') | Should Be $false
        }

        It 'excludes relative path prefixes with trailing slash, backslashes, or leading ./' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-prefix'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            New-TestFile -BaseDir $root -RelPath 'README.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/archive/old.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/archive/2025/deep.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/archive-new/keep.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'other/docs/archive/keep.md' | Out-Null

            $filesA = @(Get-MdScanFiles -RootPath $root -ExcludePatterns @('docs/archive'))
            $relA = @($filesA | ForEach-Object { $_.RelPath })
            $filesA.Count | Should Be 3
            ($relA -contains 'docs/archive/old.md') | Should Be $false
            ($relA -contains 'docs/archive/2025/deep.md') | Should Be $false
            ($relA -contains 'docs/archive-new/keep.md') | Should Be $true
            ($relA -contains 'other/docs/archive/keep.md') | Should Be $true

            $filesB = @(Get-MdScanFiles -RootPath $root -ExcludePatterns @('.\docs\archive\'))
            $relB = @($filesB | ForEach-Object { $_.RelPath })
            $filesB.Count | Should Be 3
            ($relB -contains 'docs/archive/old.md') | Should Be $false

            $filesC = @(Get-MdScanFiles -RootPath $root -ExcludePatterns @('/docs/archive/'))
            $filesC.Count | Should Be 3
        }

        It 'supports wildcard globs (*.draft.md, archive/*, docs/*/temp.md, docs/**/legacy.md)' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-globs'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            New-TestFile -BaseDir $root -RelPath 'README.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'root.draft.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/nested.draft.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/draft.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'archive/a.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'archive/sub/b.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/v1/temp.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/v1/sub/temp.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/v2/guide.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/a/b/legacy.md' | Out-Null

            $files = @(Get-MdScanFiles -RootPath $root -ExcludePatterns @('*.draft.md', 'archive/*', 'docs/*/temp.md', 'docs/**/legacy.md'))
            $relPaths = @($files | ForEach-Object { $_.RelPath })

            $files.Count | Should Be 4
            $relPaths[0] | Should Be 'docs/draft.md'
            $relPaths[1] | Should Be 'docs/v1/sub/temp.md'
            $relPaths[2] | Should Be 'docs/v2/guide.md'
            $relPaths[3] | Should Be 'README.md'
        }

        It 'splits and trims comma-separated ExcludePatterns entries' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-csv'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            New-TestFile -BaseDir $root -RelPath 'README.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'drafts/a.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/notes.wip.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/old/b.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/keep.md' | Out-Null

            $files = @(Get-MdScanFiles -RootPath $root -ExcludePatterns @(' drafts , *.wip.md , ./docs/old/ '))
            $relPaths = @($files | ForEach-Object { $_.RelPath })

            $files.Count | Should Be 2
            $relPaths[0] | Should Be 'docs/keep.md'
            $relPaths[1] | Should Be 'README.md'
        }
    }

    Context 'Deterministic sorting, edge counts, bracketed paths, and errors' {
        It 'returns forward-slash relative paths sorted deterministically (ordinal ignore-case)' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-sort'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            New-TestFile -BaseDir $root -RelPath 'z/last.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'B/mid.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'a/first.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'A/alpha.md' | Out-Null

            $files = @(Get-MdScanFiles -RootPath $root)
            $files.Count | Should Be 4
            $files[0].RelPath | Should Be 'A/alpha.md'
            $files[1].RelPath | Should Be 'a/first.md'
            $files[2].RelPath | Should Be 'B/mid.md'
            $files[3].RelPath | Should Be 'z/last.md'

            foreach ($f in $files) {
                ($f.RelPath.IndexOf('\') -lt 0) | Should Be $true
                (Test-Path -LiteralPath $f.FullPath -PathType Leaf) | Should Be $true
            }
        }

        It 'handles empty directories and single-file directories cleanly' {
            $emptyRoot = Join-Path -Path $TestDrive -ChildPath 'scan-empty'
            [System.IO.Directory]::CreateDirectory($emptyRoot) | Out-Null
            $emptyFiles = @(Get-MdScanFiles -RootPath $emptyRoot)
            $emptyFiles.Count | Should Be 0

            $singleRoot = Join-Path -Path $TestDrive -ChildPath 'scan-single'
            [System.IO.Directory]::CreateDirectory($singleRoot) | Out-Null
            New-TestFile -BaseDir $singleRoot -RelPath 'only.md' | Out-Null
            $singleFiles = @(Get-MdScanFiles -RootPath $singleRoot)
            $singleFiles.Count | Should Be 1
            $singleFiles[0].RelPath | Should Be 'only.md'
        }

        It 'handles directories and filenames containing [brackets] safely' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-brackets[root]'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null

            New-TestFile -BaseDir $root -RelPath 'spec[1]/guide[v2].md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'spec[1]/ignore[draft].md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'index.md' | Out-Null

            $allFiles = @(Get-MdScanFiles -RootPath $root)
            $allRels = @($allFiles | ForEach-Object { $_.RelPath })
            $allFiles.Count | Should Be 3
            ($allRels -contains 'spec[1]/guide[v2].md') | Should Be $true
            ($allRels -contains 'spec[1]/ignore[draft].md') | Should Be $true

            $filtered = @(Get-MdScanFiles -RootPath $root -ExcludePatterns @('spec[1]/ignore[draft].md'))
            $filteredRels = @($filtered | ForEach-Object { $_.RelPath })
            $filtered.Count | Should Be 2
            ($filteredRels -contains 'spec[1]/guide[v2].md') | Should Be $true
            ($filteredRels -contains 'spec[1]/ignore[draft].md') | Should Be $false
        }

        It 'skips directory reparse points (junctions/symlinks) to prevent cycles and duplicate scans' {
            $root = Join-Path -Path $TestDrive -ChildPath 'scan-reparse'
            [System.IO.Directory]::CreateDirectory($root) | Out-Null
            New-TestFile -BaseDir $root -RelPath 'README.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/guide.md' | Out-Null
            New-TestFile -BaseDir $root -RelPath 'docs/loop-back/cycled.md' | Out-Null

            # Verify bitmask helper directly on real DirectoryInfo and reparse-point attribute flag
            $normalDir = New-Object System.IO.DirectoryInfo((Join-Path -Path $root -ChildPath 'docs'))
            $mod = Get-Module -Name MdLinkDoctor
            (& $mod { param($d) Test-MdDirectoryReparsePoint -Directory $d } $normalDir) | Should Be $false
            ((([System.IO.FileAttributes]::Directory -bor [System.IO.FileAttributes]::ReparsePoint) -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) | Should Be $true

            # Verify Get-MdScanFiles skips any subdirectory identified as a reparse point
            Mock -ModuleName MdLinkDoctor -CommandName Test-MdDirectoryReparsePoint -MockWith {
                param($Directory)
                return [string]::Equals($Directory.Name, 'loop-back', [System.StringComparison]::OrdinalIgnoreCase)
            }

            $files = @(Get-MdScanFiles -RootPath $root)
            $rels = @($files | ForEach-Object { $_.RelPath })

            $files.Count | Should Be 2
            ($rels -contains 'README.md') | Should Be $true
            ($rels -contains 'docs/guide.md') | Should Be $true
            ($rels -contains 'docs/loop-back/cycled.md') | Should Be $false
        }

        It 'throws when RootPath does not exist or points to a file' {
            $missing = Join-Path -Path $TestDrive -ChildPath 'no-such-dir'
            { Get-MdScanFiles -RootPath $missing } | Should Throw

            $filePath = Join-Path -Path $TestDrive -ChildPath 'not-a-dir.md'
            [System.IO.File]::WriteAllText($filePath, '# File')
            { Get-MdScanFiles -RootPath $filePath } | Should Throw
        }
    }
}
