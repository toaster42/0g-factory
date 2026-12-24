<#
.SYNOPSIS
Link Factory skills into a Codex project. Run -Check for diagnostics.
.DESCRIPTION
-EnableHooks creates a new project hooks.json for manual trust review.
-Uninstall removes only unchanged registrations created by this installer.
#>
[CmdletBinding(DefaultParameterSetName="Install")]
param(
    [Parameter(Mandatory=$true)][string]$TargetProject,
    [Parameter(ParameterSetName="Check")][switch]$Check,
    [Parameter(ParameterSetName="Install")][switch]$EnableHooks,
    [Parameter(ParameterSetName="Remove")][switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$options = @()
if ($Check) { $options += '--check' }
if ($EnableHooks) { $options += '--hooks' }
if ($Uninstall) { $options += '--remove' }
python -B (Join-Path $PSScriptRoot 'codex/install.py') $TargetProject @options
exit $LASTEXITCODE
