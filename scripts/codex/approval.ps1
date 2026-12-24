# Read-only standalone preflight. Host decisions cannot be supplied on the command line.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$RunId)

$ErrorActionPreference = "Stop"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Output '{"status":"blocked","reason":"Install Python 3 to validate Factory approvals"}'
    exit 1
}
python -B (Join-Path $PSScriptRoot "run.py") status $RunId
exit $LASTEXITCODE
