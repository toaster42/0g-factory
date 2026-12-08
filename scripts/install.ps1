<#
.SYNOPSIS
    Installs or bootstraps the Antigravity Software Factory plugin and workspace scaffold.

.DESCRIPTION
    Supports three installation modes:
      - Workspace  : Installs the software-factory plugin (.agents/plugins/software-factory/),
                     factory/ backlog & Kaizen ledger directories, templates, and root AGENTS.md
                     into a target repository directory.
      - GlobalLink : Registers this repository's .agents/plugins folder in ~/.gemini/config/plugins.json
                     (include_only: ["software-factory"]) so the plugin is active across all workspaces
                     while keeping a single Git-tracked source of truth.
      - GlobalCopy : Copies the software-factory plugin standalone into ~/.gemini/config/plugins/software-factory/.

.PARAMETER Mode
    Installation mode: Workspace (default), GlobalLink, or GlobalCopy.

.PARAMETER TargetWorkspace
    Target repository path for Workspace mode. Defaults to the current working directory.

.PARAMETER ConfigDir
    Antigravity global config directory (defaults to ~/.gemini/config). Used by GlobalLink and GlobalCopy.

.PARAMETER InitGit
    In Workspace mode, initialize a Git repository (`git init -b main`) if `.git` does not exist.

.PARAMETER Force
    Overwrite existing root AGENTS.md / plugin files if they already exist.

.EXAMPLE
    # Bootstrap Software Factory into another repository
    .\scripts\install.ps1 -Mode Workspace -TargetWorkspace "C:\Projects\MyApp" -InitGit

.EXAMPLE
    # Preview changes without writing any files
    .\scripts\install.ps1 -Mode Workspace -TargetWorkspace "C:\Projects\MyApp" -WhatIf

.EXAMPLE
    # Register the plugin globally across all Antigravity workspaces (linked to this repo)
    .\scripts\install.ps1 -Mode GlobalLink

.EXAMPLE
    # Copy the plugin standalone into ~/.gemini/config/plugins/software-factory/
    .\scripts\install.ps1 -Mode GlobalCopy -Force
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet("Workspace", "GlobalLink", "GlobalCopy")]
    [string]$Mode = "Workspace",

    [string]$TargetWorkspace = "",

    [string]$ConfigDir = "",

    [switch]$InitGit,

    [switch]$Force
)

$ErrorActionPreference = "Stop"

$SourceRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SourcePluginsParent = Join-Path $SourceRoot ".agents\plugins"
$SourcePluginDir = Join-Path $SourcePluginsParent "software-factory"

if (-not (Test-Path -LiteralPath (Join-Path $SourcePluginDir "plugin.json"))) {
    throw "Cannot locate source plugin at '$SourcePluginDir'. Run install.ps1 from the Software Factory repository."
}

if (-not $ConfigDir) {
    $ConfigDir = Join-Path $HOME ".gemini\config"
}

function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $parent = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Content, $utf8NoBom)
}

function Copy-DirectoryClean {
    param([string]$Source, [string]$Destination, [switch]$AllowOverwrite)
    $resolvedSrc = (Resolve-Path -LiteralPath $Source).Path.TrimEnd('\')
    if (Test-Path -LiteralPath $Destination) {
        $resolvedDst = (Resolve-Path -LiteralPath $Destination).Path.TrimEnd('\')
        if ($resolvedSrc.Equals($resolvedDst, [System.StringComparison]::OrdinalIgnoreCase)) {
            Write-Host "[SKIP] Source and destination are identical: $Destination" -ForegroundColor Yellow
            return
        }
        if (-not $AllowOverwrite) {
            throw "Destination '$Destination' already exists. Re-run with -Force to update it."
        }
    }

    if ($PSCmdlet.ShouldProcess($Destination, "Copy directory from '$Source'")) {
        if (Test-Path -LiteralPath $Destination) {
            Remove-Item -LiteralPath $Destination -Recurse -Force
        }
        $parent = Split-Path -Parent $Destination
        if (-not (Test-Path -LiteralPath $parent)) {
            New-Item -ItemType Directory -Force -Path $parent | Out-Null
        }
        Copy-Item -LiteralPath $Source -Destination $Destination -Recurse -Force
        Write-Host "[OK] Installed directory -> $Destination" -ForegroundColor Green
    }
}

Write-Host "Software Factory Installer (Mode: $Mode)" -ForegroundColor Cyan
Write-Host "Source Repository: $SourceRoot"

switch ($Mode) {
    "Workspace" {
        if (-not $TargetWorkspace) {
            $TargetWorkspace = (Get-Location).Path
        }
        if (-not (Test-Path -LiteralPath $TargetWorkspace)) {
            if ($PSCmdlet.ShouldProcess($TargetWorkspace, "Create target workspace directory")) {
                New-Item -ItemType Directory -Force -Path $TargetWorkspace | Out-Null
            }
        }
        $TargetRoot = if (Test-Path -LiteralPath $TargetWorkspace) {
            (Resolve-Path -LiteralPath $TargetWorkspace).Path
        } else {
            $TargetWorkspace
        }

        Write-Host "Target Workspace : $TargetRoot"

        # 1. Install plugin bundle into .agents/plugins/software-factory/
        $destPluginDir = Join-Path $TargetRoot ".agents\plugins\software-factory"
        Copy-DirectoryClean -Source $SourcePluginDir -Destination $destPluginDir -AllowOverwrite:$Force

        # 2. Create factory/ backlog & Kaizen ledger directories + .gitkeep
        $factorySubdirs = @(
            "factory\specs",
            "factory\runs",
            "factory\lessons\raw",
            "factory\lessons\promoted",
            "factory\lessons\archive",
            "factory\proposals",
            "factory\knowledge",
            "projects"
        )
        foreach ($sub in $factorySubdirs) {
            $fullSub = Join-Path $TargetRoot $sub
            $keepFile = Join-Path $fullSub ".gitkeep"
            if (-not (Test-Path -LiteralPath $keepFile)) {
                if ($PSCmdlet.ShouldProcess($keepFile, "Create tracked factory directory")) {
                    New-Item -ItemType Directory -Force -Path $fullSub | Out-Null
                    New-Item -ItemType File -Force -Path $keepFile | Out-Null
                }
            }
        }
        Write-Host "[OK] Verified factory/ backlog, Kaizen ledger, and projects/ directories" -ForegroundColor Green

        # 3. Install templates & factory/README.md
        $srcTemplates = Join-Path $SourceRoot "factory\templates"
        $dstTemplates = Join-Path $TargetRoot "factory\templates"
        Copy-DirectoryClean -Source $srcTemplates -Destination $dstTemplates -AllowOverwrite:$true

        $srcFactoryReadme = Join-Path $SourceRoot "factory\README.md"
        $dstFactoryReadme = Join-Path $TargetRoot "factory\README.md"
        if ((-not (Test-Path -LiteralPath $dstFactoryReadme)) -or $Force) {
            if (-not $srcFactoryReadme.Equals($dstFactoryReadme, [System.StringComparison]::OrdinalIgnoreCase)) {
                if ($PSCmdlet.ShouldProcess($dstFactoryReadme, "Copy factory/README.md")) {
                    Copy-Item -LiteralPath $srcFactoryReadme -Destination $dstFactoryReadme -Force
                    Write-Host "[OK] Installed factory/README.md" -ForegroundColor Green
                }
            }
        }

        # 4. Install root AGENTS.md (non-destructive unless -Force)
        $srcAgents = Join-Path $SourceRoot "AGENTS.md"
        $dstAgents = Join-Path $TargetRoot "AGENTS.md"
        if (-not $srcAgents.Equals($dstAgents, [System.StringComparison]::OrdinalIgnoreCase)) {
            if ((-not (Test-Path -LiteralPath $dstAgents)) -or $Force) {
                if ($PSCmdlet.ShouldProcess($dstAgents, "Install root AGENTS.md")) {
                    Copy-Item -LiteralPath $srcAgents -Destination $dstAgents -Force
                    Write-Host "[OK] Installed root AGENTS.md" -ForegroundColor Green
                }
            } else {
                Write-Host "[KEEP] Existing AGENTS.md preserved at '$dstAgents' (pass -Force to replace)" -ForegroundColor Yellow
            }
        }

        # 5. Ensure transient factory run state is ignored in .gitignore
        $dstGitignore = Join-Path $TargetRoot ".gitignore"
        $ignoreMarker = "# Software Factory transient run state"
        $ignoreBlock = @"

$ignoreMarker
factory/runs/.active_run
factory/runs/.session-failures-*.jsonl
factory/runs/.kaizen-reminded-*.json
factory/runs/*/tool-failures.jsonl
factory/runs/*/traces/
factory/runs/**/.last_edit_utc
factory/runs/audit.jsonl
"@
        if (-not (Test-Path -LiteralPath $dstGitignore)) {
            if ($PSCmdlet.ShouldProcess($dstGitignore, "Copy .gitignore")) {
                Copy-Item -LiteralPath (Join-Path $SourceRoot ".gitignore") -Destination $dstGitignore -Force
                Write-Host "[OK] Created .gitignore" -ForegroundColor Green
            }
        } else {
            $existingIgnore = Get-Content -LiteralPath $dstGitignore -Raw -ErrorAction SilentlyContinue
            if ($existingIgnore -notmatch 'factory/runs/\.active_run') {
                if ($PSCmdlet.ShouldProcess($dstGitignore, "Append Software Factory ignore entries")) {
                    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
                    [System.IO.File]::AppendAllText($dstGitignore, $ignoreBlock, $utf8NoBom)
                    Write-Host "[OK] Appended Software Factory rules to existing .gitignore" -ForegroundColor Green
                }
            }
        }

        # 6. Optional Git init
        if ($InitGit -and (-not (Test-Path -LiteralPath (Join-Path $TargetRoot ".git")))) {
            if ($PSCmdlet.ShouldProcess($TargetRoot, "Initialize Git repository (branch: main)")) {
                git -C $TargetRoot init -b main | Out-Null
                Write-Host "[OK] Initialized Git repository on branch 'main'" -ForegroundColor Green
            }
        }

        # 7. Run rules budget & skill packaging validation if target exists and not -WhatIf
        $budgetScript = Join-Path $destPluginDir "skills\retro-synthesizer\scripts\check_rules_budget.ps1"
        if (-not $WhatIfPreference -and (Test-Path -LiteralPath $budgetScript)) {
            $budgetOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $budgetScript -WorkspaceRoot $TargetRoot
            if ($LASTEXITCODE -ne 0) {
                Write-Warning "Rules budget check reported a violation:`n$($budgetOut -join "`n")"
            } else {
                $b = ($budgetOut -join "`n") | ConvertFrom-Json
                Write-Host "[PASS] Rules budget verified: $($b.totalBytes) bytes (~$($b.totalEstimatedTokens) tokens, $($b.budgetUtilizationPct)% of 20k budget)" -ForegroundColor Green
            }
        }
        $validateSkillsScript = Join-Path $destPluginDir "skills\retro-synthesizer\scripts\validate_skills.ps1"
        $skillsDir = Join-Path $destPluginDir "skills"
        if (-not $WhatIfPreference -and (Test-Path -LiteralPath $validateSkillsScript)) {
            $skillOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $validateSkillsScript -SkillsRoot $skillsDir
            if ($LASTEXITCODE -ne 0) {
                Write-Warning "Skill packaging check reported a violation:`n$($skillOut -join "`n")"
            } else {
                $s = ($skillOut -join "`n") | ConvertFrom-Json
                Write-Host "[PASS] Skill packaging verified: $($s.skillCount) skills, $($s.warnings.Count) warning(s)" -ForegroundColor Green
            }
        }
        $auditPkgScript = Join-Path $destPluginDir "skills\factory-qa-gate\scripts\audit_skill_package.ps1"
        if (-not $WhatIfPreference -and (Test-Path -LiteralPath $auditPkgScript)) {
            $auditOut = powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $auditPkgScript -TargetPath $skillsDir
            if ($LASTEXITCODE -ne 0) {
                Write-Warning "Skill supply-chain audit reported a finding:`n$($auditOut -join "`n")"
            } else {
                $a = ($auditOut -join "`n") | ConvertFrom-Json
                Write-Host "[PASS] Skill supply-chain audit verified: $($a.filesScanned) file(s) scanned, 0 blocking findings" -ForegroundColor Green
            }
        }

        Write-Host "`nDone! Open '$TargetRoot' in Antigravity — the 'software-factory' plugin will be discovered automatically." -ForegroundColor Cyan
    }

    "GlobalLink" {
        $pluginsJsonPath = Join-Path $ConfigDir "plugins.json"
        $absParent = $SourcePluginsParent.Replace('\', '/').TrimEnd('/')
        $normHome = $HOME.Replace('\', '/').TrimEnd('/')
        $normalizedParent = if ($absParent.StartsWith($normHome + "/", [System.StringComparison]::OrdinalIgnoreCase)) {
            "~/" + $absParent.Substring($normHome.Length + 1)
        } else {
            $absParent
        }

        $configObj = [ordered]@{}
        if (Test-Path -LiteralPath $pluginsJsonPath) {
            $rawJson = Get-Content -LiteralPath $pluginsJsonPath -Raw -ErrorAction SilentlyContinue
            if (-not [string]::IsNullOrWhiteSpace($rawJson)) {
                $parsed = $rawJson | ConvertFrom-Json
                foreach ($prop in $parsed.PSObject.Properties) {
                    if ($prop.Name -eq "entries" -or $prop.Name -eq "inherits") {
                        $configObj[$prop.Name] = @($prop.Value)
                    } else {
                        $configObj[$prop.Name] = $prop.Value
                    }
                }
            }
        }
        if (-not $configObj.Contains("entries")) {
            $configObj["entries"] = @()
        }

        $matchedEntry = $null
        foreach ($entry in $configObj["entries"]) {
            if ($entry.path -and ($entry.path.Replace('\', '/').TrimEnd('/').Equals($normalizedParent.TrimEnd('/'), [System.StringComparison]::OrdinalIgnoreCase))) {
                $matchedEntry = $entry
                break
            }
        }

        $needsWrite = $false
        if ($null -eq $matchedEntry) {
            $newEntry = [ordered]@{
                path         = $normalizedParent
                include_only = @("software-factory")
            }
            $configObj["entries"] = @($configObj["entries"]) + @($newEntry)
            $needsWrite = $true
        } elseif ($matchedEntry.PSObject.Properties.Name -contains "include_only" -and $null -ne $matchedEntry.include_only) {
            $inc = @($matchedEntry.include_only)
            if ($inc -notcontains "software-factory") {
                $matchedEntry.include_only = @($inc + @("software-factory"))
                $needsWrite = $true
            }
        }

        if ($needsWrite) {
            if ($PSCmdlet.ShouldProcess($pluginsJsonPath, "Register '$normalizedParent' in global plugins.json")) {
                $jsonOut = ($configObj | ConvertTo-Json -Depth 8) + "`n"
                Write-Utf8NoBom -Path $pluginsJsonPath -Content $jsonOut
                Write-Host "[OK] Registered software-factory in $pluginsJsonPath" -ForegroundColor Green
            }
        } else {
            Write-Host "[SKIP] 'software-factory' under '$normalizedParent' is already registered in $pluginsJsonPath" -ForegroundColor Yellow
        }

        Write-Host "`nDone! 'software-factory' is now globally linked across all Antigravity workspaces." -ForegroundColor Cyan
        Write-Host "Note: For full backlog/Kaizen ledger & workspace-relative workflow scripts in another repo, also run '-Mode Workspace -TargetWorkspace <path>'." -ForegroundColor DarkGray
    }

    "GlobalCopy" {
        $globalTarget = Join-Path $ConfigDir "plugins\software-factory"
        Copy-DirectoryClean -Source $SourcePluginDir -Destination $globalTarget -AllowOverwrite:$Force
        Write-Host "`nDone! 'software-factory' is installed globally at '$globalTarget'." -ForegroundColor Cyan
        Write-Host "Note: For full backlog/Kaizen ledger & workspace-relative workflow scripts in another repo, also run '-Mode Workspace -TargetWorkspace <path>'." -ForegroundColor DarkGray
    }
}
exit 0
