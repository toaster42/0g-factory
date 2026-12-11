$global:ProgressPreference = 'SilentlyContinue'

$projectRoot = Split-Path -Parent $PSScriptRoot
$modulePath = Join-Path -Path $projectRoot -ChildPath 'src\MdLinkDoctor.psm1'

Import-Module -Name $modulePath -Force

Describe 'Markdown/GFM Parser (AC-2, AC-3, AC-4)' {

    Context 'ConvertTo-GfmSlug (AC-3)' {
        It 'normalizes case, punctuation, and whitespace per GFM rules' {
            (ConvertTo-GfmSlug -HeadingText 'Hello, World!') | Should Be 'hello-world'
            (ConvertTo-GfmSlug -HeadingText 'A & B') | Should Be 'a--b'
            (ConvertTo-GfmSlug -HeadingText '2.1 CLI & Flags (v2)') | Should Be '21-cli--flags-v2'
            (ConvertTo-GfmSlug -HeadingText '   Trimmed   ') | Should Be 'trimmed'
            (ConvertTo-GfmSlug -HeadingText '') | Should Be ''
            (ConvertTo-GfmSlug -HeadingText '   ') | Should Be ''
        }

        It 'strips inline Markdown formatting (bold, italic, strike, code, links, images, HTML tags)' {
            (ConvertTo-GfmSlug -HeadingText 'Using **Bold**, *Italic*, and ~~Strike~~') | Should Be 'using-bold-italic-and-strike'
            (ConvertTo-GfmSlug -HeadingText 'Run `Invoke-Pester` Now') | Should Be 'run-invoke-pester-now'
            (ConvertTo-GfmSlug -HeadingText 'See [API Guide](docs/api.md) and ![Icon](icon.png)') | Should Be 'see-api-guide-and-icon'
            (ConvertTo-GfmSlug -HeadingText 'HTML <span class="badge">Label</span> Heading') | Should Be 'html-label-heading'
            (ConvertTo-GfmSlug -HeadingText 'Using `<div>` Elements') | Should Be 'using-div-elements'
            (ConvertTo-GfmSlug -HeadingText '**[`Get-MdScanFiles`](api.md)**') | Should Be 'get-mdscanfiles'
        }

        It 'preserves underscores inside identifiers while stripping boundary emphasis underscores' {
            (ConvertTo-GfmSlug -HeadingText 'Function foo_bar_baz') | Should Be 'function-foo_bar_baz'
            (ConvertTo-GfmSlug -HeadingText 'An _italic_ and __bold__ word with my_var') | Should Be 'an-italic-and-bold-word-with-my_var'
            (ConvertTo-GfmSlug -HeadingText '`snake_case_id` Reference') | Should Be 'snake_case_id-reference'
        }
    }

    Context 'Link Extraction - Inline, Image, Angle-Bracket, Titles, and Reference Links (AC-2)' {
        It 'extracts inline links, image links, angle-bracket paths with spaces, and optional titles with exact 1-based line numbers' {
            $md = @(
                '# Title',
                'Read [Setup](docs/setup.md) first.',
                'Image: ![Logo](assets/logo.png "Site Logo")',
                'Spaces: [My Guide](<docs/my guide.md> ''Single Title'')',
                'Paren title: [FAQ](faq.md (FAQ Page)) and [Wiki](docs/foo_(bar).md)',
                'Linked badge: [![Build](img/badge.svg)](docs/ci.md)'
            ) -join "`r`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\README.md' -RelPath 'README.md'

            $doc.RelPath | Should Be 'README.md'
            $doc.Links.Count | Should Be 7

            $doc.Links[0].Line | Should Be 2
            $doc.Links[0].RawTarget | Should Be 'docs/setup.md'
            $doc.Links[0].Kind | Should Be 'inline'
            $doc.Links[0].SourceRelPath | Should Be 'README.md'

            $doc.Links[1].Line | Should Be 3
            $doc.Links[1].RawTarget | Should Be 'assets/logo.png'
            $doc.Links[1].Kind | Should Be 'image'

            $doc.Links[2].Line | Should Be 4
            $doc.Links[2].RawTarget | Should Be 'docs/my guide.md'
            $doc.Links[2].Kind | Should Be 'inline'

            $doc.Links[3].Line | Should Be 5
            $doc.Links[3].RawTarget | Should Be 'faq.md'
            $doc.Links[3].Kind | Should Be 'inline'

            $doc.Links[4].Line | Should Be 5
            $doc.Links[4].RawTarget | Should Be 'docs/foo_(bar).md'
            $doc.Links[4].Kind | Should Be 'inline'

            $doc.Links[5].Line | Should Be 6
            $doc.Links[5].RawTarget | Should Be 'docs/ci.md'
            $doc.Links[5].Kind | Should Be 'inline'

            $doc.Links[6].Line | Should Be 6
            $doc.Links[6].RawTarget | Should Be 'img/badge.svg'
            $doc.Links[6].Kind | Should Be 'image'
        }

        It 'resolves full, collapsed, and shortcut reference links case-insensitively from definitions at bottom of file' {
            $md = @(
                'Full: [Read the Guide][GUIDE-REF]',
                'Collapsed: [Api Spec][]',
                'Shortcut: [Quick Start]',
                'Image ref: ![Diagram][arch-img]',
                'Unrelated brackets [TODO] and [x] should be ignored.',
                '',
                '[guide-ref]: docs/guide.md "Guide"',
                '[API SPEC]: <docs/api spec.md>',
                '[quick start]: start.md#intro',
                '[ARCH-IMG]: assets/arch.png'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\index.md' -RelPath 'index.md'

            $doc.Links.Count | Should Be 4

            $doc.Links[0].Line | Should Be 1
            $doc.Links[0].RawTarget | Should Be 'docs/guide.md'
            $doc.Links[0].Kind | Should Be 'reference'

            $doc.Links[1].Line | Should Be 2
            $doc.Links[1].RawTarget | Should Be 'docs/api spec.md'
            $doc.Links[1].Kind | Should Be 'reference'

            $doc.Links[2].Line | Should Be 3
            $doc.Links[2].RawTarget | Should Be 'start.md#intro'
            $doc.Links[2].Kind | Should Be 'reference'

            $doc.Links[3].Line | Should Be 4
            $doc.Links[3].RawTarget | Should Be 'assets/arch.png'
            $doc.Links[3].Kind | Should Be 'reference'
        }

        It 'does not double-count inline links when a reference definition shares the same text' {
            $md = @(
                'Use [Guide](inline.md) and [Guide]',
                '',
                '[guide]: ref.md'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\a.md' -RelPath 'a.md'

            $doc.Links.Count | Should Be 2
            $doc.Links[0].RawTarget | Should Be 'inline.md'
            $doc.Links[0].Kind | Should Be 'inline'
            $doc.Links[1].RawTarget | Should Be 'ref.md'
            $doc.Links[1].Kind | Should Be 'reference'
        }
    }

    Context 'Heading Slugs, Duplicate Suffixes, and Explicit HTML Anchors (AC-3)' {
        It 'extracts ATX headings (#..######), duplicate -1/-2 suffixes, and avoids collisions with literal -1 headings' {
            $md = @(
                '# Setup',
                '## Setup',
                '### Setup',
                '#### Notes ##',
                '##### C#',
                '###### Deep **Heading** with `code`',
                '## Overview',
                '## Overview 1',
                '## Overview'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\doc.md' -RelPath 'doc.md'

            ($doc.Anchors -contains 'setup') | Should Be $true
            ($doc.Anchors -contains 'setup-1') | Should Be $true
            ($doc.Anchors -contains 'setup-2') | Should Be $true
            ($doc.Anchors -contains 'notes') | Should Be $true
            ($doc.Anchors -contains 'c') | Should Be $true
            ($doc.Anchors -contains 'deep-heading-with-code') | Should Be $true
            ($doc.Anchors -contains 'overview') | Should Be $true
            ($doc.Anchors -contains 'overview-1') | Should Be $true
            ($doc.Anchors -contains 'overview-2') | Should Be $true
            $doc.Anchors.Count | Should Be 9
        }

        It 'extracts explicit <a id="..."> and <a name="..."> anchors case-insensitively' {
            $md = @(
                '<a id="Custom-Anchor"></a>',
                '<A NAME=''Legacy_Section''>Legacy</A>',
                '<a class="x" id="FirstAnchor" name="SecondAnchor"></a>',
                '## Heading <a id="inline-anchor"></a>'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\anchors.md' -RelPath 'anchors.md'

            ($doc.Anchors -contains 'custom-anchor') | Should Be $true
            ($doc.Anchors -contains 'legacy_section') | Should Be $true
            ($doc.Anchors -contains 'firstanchor') | Should Be $true
            ($doc.Anchors -contains 'secondanchor') | Should Be $true
            ($doc.Anchors -contains 'heading') | Should Be $true
            ($doc.Anchors -contains 'inline-anchor') | Should Be $true
        }
    }

    Context 'Ignoring Fenced Code Blocks, Inline Code Spans, and HTML Comments (AC-4)' {
        It 'ignores links, headings, and HTML anchors inside backtick and tilde fenced code blocks' {
            $md = @(
                '# Real Heading',
                '```markdown',
                '# Fake Heading Inside Backticks',
                '[broken](missing-in-backticks.md)',
                '<a id="fake-backtick-anchor"></a>',
                '```',
                '~~~~markdown',
                '```',
                '# Fake Heading Inside Tildes',
                '![img](missing-in-tildes.png)',
                '~~~~',
                'After fences: [Valid](real.md)'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\code.md' -RelPath 'code.md'

            $doc.Links.Count | Should Be 1
            $doc.Links[0].Line | Should Be 12
            $doc.Links[0].RawTarget | Should Be 'real.md'

            $doc.Anchors.Count | Should Be 1
            $doc.Anchors[0] | Should Be 'real-heading'
        }

        It 'ignores links and HTML anchors inside single-backtick and multi-backtick inline code spans' {
            $md = @(
                'Inline `[not-a-link](fake1.md)` and `<a id="fake-inline"></a>` then [Real](ok1.md)',
                'Multi-tick ``[not-a-link](fake2.md) with `inner` tick`` then ![RealImg](ok2.png)'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\inline.md' -RelPath 'inline.md'

            $doc.Links.Count | Should Be 2
            $doc.Links[0].Line | Should Be 1
            $doc.Links[0].RawTarget | Should Be 'ok1.md'
            $doc.Links[1].Line | Should Be 2
            $doc.Links[1].RawTarget | Should Be 'ok2.png'
            $doc.Anchors.Count | Should Be 0
        }

        It 'ignores single-line and multi-line HTML comments without shifting line numbers' {
            $md = @(
                'Line 1 <!-- [fake](comment1.md) --> [Real1](ok1.md)',
                '<!--',
                '# Fake Comment Heading',
                '[fake](comment2.md)',
                '<a id="fake-comment-anchor"></a>',
                '[fake-ref]: comment3.md',
                '--> [Real2](ok2.md)',
                'Line 8 [fake-ref] and [Real3](ok3.md)'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\comments.md' -RelPath 'comments.md'

            $doc.Anchors.Count | Should Be 0
            $doc.Links.Count | Should Be 3

            $doc.Links[0].Line | Should Be 1
            $doc.Links[0].RawTarget | Should Be 'ok1.md'

            $doc.Links[1].Line | Should Be 7
            $doc.Links[1].RawTarget | Should Be 'ok2.md'

            $doc.Links[2].Line | Should Be 8
            $doc.Links[2].RawTarget | Should Be 'ok3.md'
        }

        It 'does not misparse prose starting with [Label]: as a reference definition and still extracts inline links on that line' {
            $md = @(
                '[Note]: see [broken guide](missing.md) for details',
                '[valid-ref]: ./ok.md "Optional Title"',
                '[single-ref]: ./ok2.md ''Single Title''',
                '[paren-ref]: <./with spaces.md> (Paren Title)',
                'Use [valid-ref], [single-ref], and [paren-ref].'
            ) -join "`n"

            $doc = ConvertFrom-MdContent -Content $md -FullPath 'C:\repo\prose.md' -RelPath 'prose.md'

            $doc.Links.Count | Should Be 4
            $doc.Links[0].Line | Should Be 1
            $doc.Links[0].RawTarget | Should Be 'missing.md'
            $doc.Links[0].Kind | Should Be 'inline'
            $doc.Links[1].RawTarget | Should Be './ok.md'
            $doc.Links[2].RawTarget | Should Be './ok2.md'
            $doc.Links[3].RawTarget | Should Be './with spaces.md'
        }
    }

    Context 'ConvertFrom-MdDocument file reading and bracketed paths' {
        It 'reads and parses a Markdown file with [brackets] in its path safely' {
            $dir = Join-Path -Path $TestDrive -ChildPath 'parser-dir[1]'
            [System.IO.Directory]::CreateDirectory($dir) | Out-Null
            $file = Join-Path -Path $dir -ChildPath 'guide[v2].md'
            $content = "# Bracket Guide`r`n`r`nSee [Home](../README.md)."
            [System.IO.File]::WriteAllText($file, $content)

            $doc = ConvertFrom-MdDocument -FullPath $file -RelPath 'parser-dir[1]/guide[v2].md'

            $doc.FullPath | Should Be $file
            $doc.RelPath | Should Be 'parser-dir[1]/guide[v2].md'
            $doc.Anchors.Count | Should Be 1
            $doc.Anchors[0] | Should Be 'bracket-guide'
            $doc.Links.Count | Should Be 1
            $doc.Links[0].Line | Should Be 3
            $doc.Links[0].RawTarget | Should Be '../README.md'
        }

        It 'throws when the target file does not exist' {
            $missing = Join-Path -Path $TestDrive -ChildPath 'missing.md'
            { ConvertFrom-MdDocument -FullPath $missing -RelPath 'missing.md' } | Should Throw
        }
    }
}
