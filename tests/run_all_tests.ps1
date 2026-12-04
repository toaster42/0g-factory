$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $repoRoot
$exitCode = 0
try {
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host " Running Software Factory Verification Suite  " -ForegroundColor Cyan
    Write-Host "==============================================" -ForegroundColor Cyan

    powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "test_plugin_and_hooks.ps1")
    if ($LASTEXITCODE -ne 0) {
        $exitCode = $LASTEXITCODE
        throw "test_plugin_and_hooks.ps1 failed with exit code $exitCode"
    }

    Write-Host ""
    python -B (Join-Path $PSScriptRoot "test_workflows.py")
    if ($LASTEXITCODE -ne 0) {
        $exitCode = $LASTEXITCODE
        throw "test_workflows.py failed with exit code $exitCode"
    }

    Write-Host ""
    python -B (Join-Path $PSScriptRoot "test_cross_platform.py")
    if ($LASTEXITCODE -ne 0) {
        $exitCode = $LASTEXITCODE
        throw "test_cross_platform.py failed with exit code $exitCode"
    }

    Write-Host "`nALL SOFTWARE FACTORY VERIFICATION SUITES PASSED!" -ForegroundColor Green
} catch {
    Write-Error $_
    if ($exitCode -eq 0) { $exitCode = 1 }
} finally {
    Pop-Location
}
exit $exitCode
