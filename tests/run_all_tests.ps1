$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $repoRoot
$exitCode = 0
try {
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host " Running 0G Factory Verification Suite  " -ForegroundColor Cyan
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

    python -B -m unittest discover -s (Join-Path $repoRoot "tests") -p "test_codex*.py"
    if ($LASTEXITCODE -ne 0) {
        $exitCode = $LASTEXITCODE
        throw "Codex tests failed with exit code $exitCode"
    }
    python -B -m unittest discover -s (Join-Path $repoRoot "tests") -p "test_t3*.py"
    if ($LASTEXITCODE -ne 0) { throw "T3 tests failed with exit code $LASTEXITCODE" }
    foreach ($suite in "test_approvals.py", "test_delivery.py", "test_policy_runner.py", "test_discovery.py", "test_quality.py", "test_stack.py") {
        python -B (Join-Path $PSScriptRoot $suite)
        if ($LASTEXITCODE -ne 0) { throw "$suite failed with exit code $LASTEXITCODE" }
    }
    Write-Host "`nALL 0G FACTORY VERIFICATION SUITES PASSED!" -ForegroundColor Green
} catch {
    Write-Error $_
    if ($exitCode -eq 0) { $exitCode = 1 }
} finally {
    Pop-Location
}
exit $exitCode
