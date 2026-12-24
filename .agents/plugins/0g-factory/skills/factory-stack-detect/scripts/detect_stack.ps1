param(
    [Parameter(Mandatory = $true)]
    [string]$TargetPath,
    [switch]$IncludeEnv
)

$pyScript = Join-Path $PSScriptRoot "detect_stack.py"
if (Test-Path -LiteralPath $pyScript) {
    $workingPy = $null
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    foreach ($pyCandidate in @("python3", "python")) {
        $pyCmd = Get-Command $pyCandidate -ErrorAction SilentlyContinue
        if ($pyCmd) {
            & $pyCmd.Source -B -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)" *> $null
            if ($LASTEXITCODE -eq 0) {
                $workingPy = $pyCmd.Source
                break
            }
        }
    }
    $ErrorActionPreference = $prevEap
    if ($workingPy) {
        $pyArgs = @("-B", $pyScript, "--target-path", $TargetPath)
        if ($IncludeEnv) { $pyArgs += "--include-env" }
        & $workingPy @pyArgs
        exit $LASTEXITCODE
    }
}

$ErrorActionPreference = "Stop"

$result = [ordered]@{
    targetPath        = $TargetPath
    hostHint          = if ([string]::IsNullOrWhiteSpace($env:T3CODE_THREAD_ID)) { "unknown" } else { "t3_code" }
    detected          = $false
    languages         = @()
    packageManager    = ""
    detectedManifests = @()
    commands          = [ordered]@{
        install   = ""
        build     = ""
        lint      = ""
        typecheck = ""
        test      = ""
    }
    ciHints           = @()
}

if (-not (Test-Path -LiteralPath $TargetPath)) {
    Write-Output ($result | ConvertTo-Json -Depth 6)
    exit 0
}

$langs = New-Object System.Collections.Generic.List[string]
$manifests = New-Object System.Collections.Generic.List[string]

function Add-Unique {
    param($List, [string]$Value)
    if ($Value -and (-not $List.Contains($Value))) {
        $List.Add($Value)
    }
}

function Add-Command {
    param(
        [System.Collections.IDictionary]$Commands,
        [string]$Key,
        [string]$Cmd
    )
    if ([string]::IsNullOrWhiteSpace($Cmd)) { return }
    if ([string]::IsNullOrWhiteSpace($Commands[$Key])) {
        $Commands[$Key] = $Cmd
    } elseif ($Commands[$Key] -notlike "*$Cmd*") {
        $Commands[$Key] = "$($Commands[$Key]) && $Cmd"
    }
}

$isWindowsHost = ($env:OS -eq "Windows_NT")

# 1. Node / TypeScript / JavaScript
$pkgJsonPath = Join-Path $TargetPath "package.json"
if (Test-Path -LiteralPath $pkgJsonPath) {
    $result.detected = $true
    Add-Unique $manifests "package.json"
    if (Test-Path -LiteralPath (Join-Path $TargetPath "tsconfig.json")) {
        Add-Unique $manifests "tsconfig.json"
        Add-Unique $langs "typescript"
    } else {
        Add-Unique $langs "javascript"
    }

    $pm = "npm"
    if (Test-Path -LiteralPath (Join-Path $TargetPath "pnpm-lock.yaml")) { $pm = "pnpm"; Add-Unique $manifests "pnpm-lock.yaml" }
    elseif (Test-Path -LiteralPath (Join-Path $TargetPath "yarn.lock")) { $pm = "yarn"; Add-Unique $manifests "yarn.lock" }
    elseif ((Test-Path -LiteralPath (Join-Path $TargetPath "bun.lockb")) -or (Test-Path -LiteralPath (Join-Path $TargetPath "bun.lock"))) { $pm = "bun" }
    if (-not $result.packageManager) { $result.packageManager = $pm }
    Add-Command $result.commands "install" "$pm install"

    try {
        $pkg = Get-Content -LiteralPath $pkgJsonPath -Raw | ConvertFrom-Json
        if ($pkg.scripts) {
            $scriptProps = $pkg.scripts.PSObject.Properties.Name
            if ($scriptProps -contains "build") { Add-Command $result.commands "build" "$pm run build" }
            if ($scriptProps -contains "lint") { Add-Command $result.commands "lint" "$pm run lint" }
            if ($scriptProps -contains "typecheck") { Add-Command $result.commands "typecheck" "$pm run typecheck" }
            elseif ($scriptProps -contains "check") { Add-Command $result.commands "typecheck" "$pm run check" }
            if ($scriptProps -contains "test") {
                $testCmd = if ($pm -eq "npm") { "npm test" } else { "$pm test" }
                Add-Command $result.commands "test" $testCmd
            }
        }
    } catch {}
}

# 2. Python (Manifest-based)
$pyprojectPath = Join-Path $TargetPath "pyproject.toml"
$reqPath = Join-Path $TargetPath "requirements.txt"
if ((Test-Path -LiteralPath $pyprojectPath) -or (Test-Path -LiteralPath $reqPath)) {
    $result.detected = $true
    Add-Unique $langs "python"
    $pyManifestText = ""
    if (Test-Path -LiteralPath $pyprojectPath) {
        Add-Unique $manifests "pyproject.toml"
        $pyManifestText += "`n" + (Get-Content -LiteralPath $pyprojectPath -Raw -ErrorAction SilentlyContinue)
    }
    if (Test-Path -LiteralPath $reqPath) {
        Add-Unique $manifests "requirements.txt"
        $pyManifestText += "`n" + (Get-Content -LiteralPath $reqPath -Raw -ErrorAction SilentlyContinue)
    }

    $pyPm = "pip"
    $pyRunPrefix = ""
    if (Test-Path -LiteralPath (Join-Path $TargetPath "uv.lock")) {
        $pyPm = "uv"
        $pyRunPrefix = "uv run "
        Add-Unique $manifests "uv.lock"
    } elseif (Test-Path -LiteralPath (Join-Path $TargetPath "poetry.lock")) {
        $pyPm = "poetry"
        $pyRunPrefix = "poetry run "
        Add-Unique $manifests "poetry.lock"
    }
    if (-not $result.packageManager) { $result.packageManager = $pyPm }

    if ($pyPm -eq "uv") { Add-Command $result.commands "install" "uv sync" }
    elseif ($pyPm -eq "poetry") { Add-Command $result.commands "install" "poetry install" }
    elseif (Test-Path -LiteralPath $reqPath) { Add-Command $result.commands "install" "pip install -r requirements.txt" }
    else { Add-Command $result.commands "install" "pip install -e ." }

    if ($pyManifestText -match '(?i)\bruff\b') {
        Add-Command $result.commands "lint" ($pyRunPrefix + "ruff check .")
    } elseif ($pyManifestText -match '(?i)\bflake8\b') {
        Add-Command $result.commands "lint" ($pyRunPrefix + "flake8")
    }
    if ($pyManifestText -match '(?i)\bmypy\b') {
        Add-Command $result.commands "typecheck" ($pyRunPrefix + "mypy .")
    } elseif ($pyManifestText -match '(?i)\bpyright\b') {
        Add-Command $result.commands "typecheck" ($pyRunPrefix + "pyright")
    }
    if ($pyManifestText -match '(?i)\bpytest\b' -or (Test-Path -LiteralPath (Join-Path $TargetPath "pytest.ini"))) {
        Add-Command $result.commands "test" ($pyRunPrefix + "pytest")
    } else {
        Add-Command $result.commands "test" ($pyRunPrefix + "python -m unittest discover")
    }
}

# 3. Go
$goModPath = Join-Path $TargetPath "go.mod"
if (Test-Path -LiteralPath $goModPath) {
    $result.detected = $true
    Add-Unique $langs "go"
    Add-Unique $manifests "go.mod"
    if (-not $result.packageManager) { $result.packageManager = "go" }
    Add-Command $result.commands "install" "go mod download"
    Add-Command $result.commands "build" "go build ./..."
    Add-Command $result.commands "lint" "go vet ./..."
    Add-Command $result.commands "test" "go test ./..."
}

# 4. Rust
$cargoPath = Join-Path $TargetPath "Cargo.toml"
if (Test-Path -LiteralPath $cargoPath) {
    $result.detected = $true
    Add-Unique $langs "rust"
    Add-Unique $manifests "Cargo.toml"
    if (-not $result.packageManager) { $result.packageManager = "cargo" }
    Add-Command $result.commands "build" "cargo build"
    Add-Command $result.commands "lint" "cargo clippy --all-targets"
    Add-Command $result.commands "test" "cargo test"
}

# 5. Flutter / Dart
$pubspecPath = Join-Path $TargetPath "pubspec.yaml"
if (Test-Path -LiteralPath $pubspecPath) {
    $result.detected = $true
    Add-Unique $manifests "pubspec.yaml"
    $pubText = Get-Content -LiteralPath $pubspecPath -Raw -ErrorAction SilentlyContinue
    $isFlutter = $pubText -match '(?m)^\s*flutter\s*:'
    if ($isFlutter) {
        Add-Unique $langs "flutter"
        if (-not $result.packageManager) { $result.packageManager = "flutter" }
        Add-Command $result.commands "install" "flutter pub get"
        Add-Command $result.commands "lint" "flutter analyze"
        Add-Command $result.commands "test" "flutter test"
    } else {
        Add-Unique $langs "dart"
        if (-not $result.packageManager) { $result.packageManager = "dart" }
        Add-Command $result.commands "install" "dart pub get"
        Add-Command $result.commands "lint" "dart analyze"
        Add-Command $result.commands "test" "dart test"
    }
}

# 6. .NET / C#
$csproj = @(Get-ChildItem -LiteralPath $TargetPath -Filter "*.csproj" -File -ErrorAction SilentlyContinue)
$sln = @(Get-ChildItem -LiteralPath $TargetPath -Filter "*.sln" -File -ErrorAction SilentlyContinue)
if ($csproj.Count -gt 0 -or $sln.Count -gt 0) {
    $result.detected = $true
    Add-Unique $langs "csharp"
    foreach ($f in $csproj) { Add-Unique $manifests $f.Name }
    foreach ($f in $sln) { Add-Unique $manifests $f.Name }
    if (-not $result.packageManager) { $result.packageManager = "dotnet" }
    Add-Command $result.commands "install" "dotnet restore"
    Add-Command $result.commands "build" "dotnet build"
    Add-Command $result.commands "test" "dotnet test"
}

# 7. Java / Kotlin / Android (Gradle / Maven)
$gradleRootKts = Join-Path $TargetPath "build.gradle.kts"
$gradleRootGroovy = Join-Path $TargetPath "build.gradle"
$appGradleKts = Join-Path $TargetPath "app\build.gradle.kts"
$appGradleGroovy = Join-Path $TargetPath "app\build.gradle"
$libsTomlPath = Join-Path $TargetPath "gradle\libs.versions.toml"

if (Test-Path -LiteralPath (Join-Path $TargetPath "pom.xml")) {
    $result.detected = $true
    Add-Unique $langs "java"
    Add-Unique $manifests "pom.xml"
    if (-not $result.packageManager) { $result.packageManager = "maven" }
    Add-Command $result.commands "build" "mvn compile"
    Add-Command $result.commands "test" "mvn test"
} elseif ((Test-Path -LiteralPath $gradleRootGroovy) -or (Test-Path -LiteralPath $gradleRootKts)) {
    $result.detected = $true
    $gradleText = ""
    if (Test-Path -LiteralPath $gradleRootKts) {
        Add-Unique $manifests "build.gradle.kts"
        $gradleText += "`n" + (Get-Content -LiteralPath $gradleRootKts -Raw -ErrorAction SilentlyContinue)
    }
    if (Test-Path -LiteralPath $gradleRootGroovy) {
        Add-Unique $manifests "build.gradle"
        $gradleText += "`n" + (Get-Content -LiteralPath $gradleRootGroovy -Raw -ErrorAction SilentlyContinue)
    }
    if (Test-Path -LiteralPath $appGradleKts) {
        Add-Unique $manifests "app/build.gradle.kts"
        $gradleText += "`n" + (Get-Content -LiteralPath $appGradleKts -Raw -ErrorAction SilentlyContinue)
    }
    if (Test-Path -LiteralPath $appGradleGroovy) {
        Add-Unique $manifests "app/build.gradle"
        $gradleText += "`n" + (Get-Content -LiteralPath $appGradleGroovy -Raw -ErrorAction SilentlyContinue)
    }
    if (Test-Path -LiteralPath $libsTomlPath) {
        Add-Unique $manifests "gradle/libs.versions.toml"
        $gradleText += "`n" + (Get-Content -LiteralPath $libsTomlPath -Raw -ErrorAction SilentlyContinue)
    }

    $hasAppManifest = (Test-Path -LiteralPath (Join-Path $TargetPath "app\src\main\AndroidManifest.xml"))
    $isAndroid = $hasAppManifest -or ($gradleText -match '(?i)(com\.android\.(application|library)|android\.application|android\.library|android\s*\{)')
    $hasKotlinSources = @(Get-ChildItem -LiteralPath $TargetPath -Filter "*.kt" -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '(\\|/)(build|\.gradle)(\\|/)' } | Select-Object -First 1).Count -gt 0
    $isKotlin = (Test-Path -LiteralPath $gradleRootKts) -or $hasKotlinSources -or ($gradleText -match '(?i)(kotlin|jetbrains\.kotlin)')
    $hasJavaSources = @(Get-ChildItem -LiteralPath $TargetPath -Filter "*.java" -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '(\\|/)(build|\.gradle)(\\|/)' } | Select-Object -First 1).Count -gt 0

    if ($isAndroid) { Add-Unique $langs "android" }
    if ($isKotlin) { Add-Unique $langs "kotlin" }
    if ($hasJavaSources -or (-not $isAndroid -and -not $isKotlin)) { Add-Unique $langs "java" }

    if (-not $result.packageManager) { $result.packageManager = "gradle" }
    $hasGradBat = Test-Path -LiteralPath (Join-Path $TargetPath "gradlew.bat")
    $hasGradSh = Test-Path -LiteralPath (Join-Path $TargetPath "gradlew")
    $gradleBin = if ($isWindowsHost -and $hasGradBat) {
        ".\gradlew.bat"
    } elseif ($hasGradSh) {
        "./gradlew"
    } elseif ($hasGradBat) {
        ".\gradlew.bat"
    } else {
        "gradle"
    }

    if ($isAndroid -and ((Test-Path -LiteralPath $appGradleKts) -or (Test-Path -LiteralPath $appGradleGroovy) -or $hasAppManifest)) {
        Add-Command $result.commands "build" "$gradleBin :app:assembleDebug"
        Add-Command $result.commands "test" "$gradleBin :app:testDebugUnitTest"
    } else {
        Add-Command $result.commands "build" "$gradleBin build -x test"
        Add-Command $result.commands "test" "$gradleBin test"
    }
}

# 8. Standalone Root *.py Scripts (when no pyproject.toml / requirements.txt exists)
if (-not ((Test-Path -LiteralPath $pyprojectPath) -or (Test-Path -LiteralPath $reqPath))) {
    $rootPyFiles = @(Get-ChildItem -LiteralPath $TargetPath -Filter "*.py" -File -ErrorAction SilentlyContinue)
    if ($rootPyFiles.Count -gt 0) {
        $result.detected = $true
        Add-Unique $langs "python"
        Add-Unique $manifests "*.py"
        if (-not $result.packageManager) { $result.packageManager = "python" }
        Add-Command $result.commands "lint" "python -c `"import ast, pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in sorted(pathlib.Path('.').glob('*.py'))]`""
        $rootPyTests = @($rootPyFiles | Where-Object { $_.Name -match '^(test_.*|.*_test)\.py$' })
        if ($rootPyTests.Count -gt 0) {
            $usesUnittest = $false
            $usesPytest = $false
            foreach ($pt in $rootPyTests) {
                $ptText = Get-Content -LiteralPath $pt.FullName -Raw -ErrorAction SilentlyContinue
                if ($ptText -match '(?m)^\s*(import\s+unittest|from\s+unittest)\b') { $usesUnittest = $true }
                if ($ptText -match '(?m)^\s*(import\s+pytest|from\s+pytest)\b') { $usesPytest = $true }
            }
            if ($usesPytest) {
                Add-Command $result.commands "test" "pytest"
            } elseif ($usesUnittest) {
                Add-Command $result.commands "test" "python -m unittest discover"
            }
        }
    }
}

# 9. Makefile / justfile Task Runner Detection (fills empty command slots or acts as fallback)
$makefilePath = Join-Path $TargetPath "Makefile"
if (Test-Path -LiteralPath $makefilePath) {
    Add-Unique $manifests "Makefile"
    $mkLines = Get-Content -LiteralPath $makefilePath -ErrorAction SilentlyContinue
    $mkTargets = New-Object System.Collections.Generic.HashSet[string]([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($ln in $mkLines) {
        if ($ln -match '^([A-Za-z0-9][A-Za-z0-9_.-]*)\s*:') {
            [void]$mkTargets.Add($matches[1])
        }
    }
    $mkAdded = $false
    foreach ($pair in @(
        @{ target = "install"; key = "install" },
        @{ target = "build"; key = "build" },
        @{ target = "lint"; key = "lint" },
        @{ target = "typecheck"; key = "typecheck" },
        @{ target = "check"; key = "typecheck" },
        @{ target = "test"; key = "test" }
    )) {
        if ($mkTargets.Contains($pair.target) -and [string]::IsNullOrWhiteSpace($result.commands[$pair.key])) {
            Add-Command $result.commands $pair.key "make $($pair.target)"
            $mkAdded = $true
        }
    }
    if ($mkAdded) {
        $result.detected = $true
        if (-not $result.packageManager) { $result.packageManager = "make" }
    }
}

$justfilePath = $null
foreach ($jfName in @("justfile", "Justfile")) {
    $candJf = Join-Path $TargetPath $jfName
    if (Test-Path -LiteralPath $candJf) { $justfilePath = $candJf; Add-Unique $manifests $jfName; break }
}
if ($justfilePath) {
    $jfLines = Get-Content -LiteralPath $justfilePath -ErrorAction SilentlyContinue
    $jfRecipes = New-Object System.Collections.Generic.HashSet[string]([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($ln in $jfLines) {
        if ($ln -match '^([A-Za-z0-9][A-Za-z0-9_-]*)\b[^:=]*:') {
            [void]$jfRecipes.Add($matches[1])
        }
    }
    $jfAdded = $false
    foreach ($pair in @(
        @{ target = "install"; key = "install" },
        @{ target = "build"; key = "build" },
        @{ target = "lint"; key = "lint" },
        @{ target = "typecheck"; key = "typecheck" },
        @{ target = "check"; key = "typecheck" },
        @{ target = "test"; key = "test" }
    )) {
        if ($jfRecipes.Contains($pair.target) -and [string]::IsNullOrWhiteSpace($result.commands[$pair.key])) {
            Add-Command $result.commands $pair.key "just $($pair.target)"
            $jfAdded = $true
        }
    }
    if ($jfAdded) {
        $result.detected = $true
        if (-not $result.packageManager) { $result.packageManager = "just" }
    }
}

# 9. CI-Aware Hints (.github/workflows/*.yml|yaml)
$ciHints = New-Object System.Collections.Generic.List[object]
$ghWfDir = Join-Path $TargetPath ".github\workflows"
if (Test-Path -LiteralPath $ghWfDir) {
    $wfFiles = @(Get-ChildItem -LiteralPath $ghWfDir -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in @(".yml", ".yaml") } | Sort-Object Name)
    foreach ($wf in $wfFiles) {
        $wfLines = Get-Content -LiteralPath $wf.FullName -ErrorAction SilentlyContinue
        $runs = New-Object System.Collections.Generic.List[string]
        $i = 0
        while ($i -lt $wfLines.Count) {
            $line = $wfLines[$i]
            if ($line -match '^(\s*)(?:-\s+)?run\s*:\s*(.*)$') {
                $baseIndent = $matches[1].Length
                $rhs = $matches[2].Trim()
                if ($rhs -in @('|', '|-', '>', '>-')) {
                    $i++
                    while ($i -lt $wfLines.Count) {
                        $sub = $wfLines[$i]
                        if ([string]::IsNullOrWhiteSpace($sub)) { $i++; continue }
                        $subIndent = ($sub -replace '^(\s*).*$', '$1').Length
                        if ($subIndent -le $baseIndent) { break }
                        $trimmedSub = $sub.Trim()
                        if ($trimmedSub -and (-not $trimmedSub.StartsWith("#")) -and ($trimmedSub -notmatch '^(if|elif|fi|else|then|do|done|for|while|case|esac|chmod|echo|export|set)\b')) {
                            Add-Unique $runs $trimmedSub
                        }
                        $i++
                    }
                    continue
                } elseif (-not [string]::IsNullOrWhiteSpace($rhs)) {
                    $cleanRhs = $rhs.Trim('"').Trim("'")
                    if ($cleanRhs -and ($cleanRhs -notmatch '^(chmod|echo)\b')) {
                        Add-Unique $runs $cleanRhs
                    }
                }
            }
            $i++
        }
        if ($runs.Count -gt 0) {
            $relWf = ".github/workflows/$($wf.Name)"
            Add-Unique $manifests $relWf
            $cappedRuns = @($runs | Select-Object -First 12)
            $ciHints.Add([ordered]@{
                workflow = $relWf
                runs     = $cappedRuns
            })
        }
    }
}

# 10. PowerShell / CI / tests/ Fallback
if (-not $result.detected) {
    $resolvedTarget = (Resolve-Path -LiteralPath $TargetPath).Path.TrimEnd('\', '/')
    $ignoredSubdirs = @("examples", "node_modules", ".git", ".venv", "venv", "target", "dist", "build", "tmp")
    $psTests = @(Get-ChildItem -LiteralPath $TargetPath -Filter "*.Tests.ps1" -Recurse -File -ErrorAction SilentlyContinue | Where-Object {
        $rel = $_.FullName.Substring($resolvedTarget.Length).TrimStart('\', '/')
        $parts = @($rel -split '[\\/]')
        if ($parts.Count -le 1) { return $true }
        $parentParts = $parts[0..($parts.Count - 2)]
        foreach ($pp in $parentParts) {
            if ($ignoredSubdirs -contains $pp.ToLowerInvariant()) { return $false }
        }
        return $true
    })
    if ($psTests.Count -gt 0) {
        $result.detected = $true
        Add-Unique $langs "powershell"
        $result.packageManager = "powershell"
        if ($isWindowsHost) {
            $result.commands.test = "powershell -NoProfile -ExecutionPolicy Bypass -Command '`$ProgressPreference = ''SilentlyContinue''; `$res = Invoke-Pester -PassThru; if (-not `$res -or `$res.TotalCount -eq 0 -or `$res.FailedCount -gt 0) { exit 1 }'"
        } else {
            $result.commands.test = "pwsh -NoProfile -Command '`$ProgressPreference = ''SilentlyContinue''; `$res = Invoke-Pester -PassThru; if (-not `$res -or `$res.TotalCount -eq 0 -or `$res.FailedCount -gt 0) { exit 1 }'"
        }
    } else {
        $testsDir = Join-Path $TargetPath "tests"
        $ps1Tests = if (Test-Path -LiteralPath $testsDir) { @(Get-ChildItem -LiteralPath $testsDir -Filter "*.ps1" -File -ErrorAction SilentlyContinue | Sort-Object Name) } else { @() }
        $pyTests = if (Test-Path -LiteralPath $testsDir) { @(Get-ChildItem -LiteralPath $testsDir -Filter "*.py" -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(test_.*|.*_test)\.py$' } | Sort-Object Name) } else { @() }
        $ciRuns = New-Object System.Collections.Generic.List[string]
        foreach ($h in $ciHints) {
            foreach ($r in $h.runs) {
                if ($r -notmatch '^(?i)(?:python3?\s+-m\s+pip\s+install|pip3?\s+install|npm\s+(?:install|ci)|pnpm\s+install|yarn\s+install|uv\s+sync|poetry\s+install|apt-get\s+|brew\s+install|choco\s+install)\b') {
                    [void]$ciRuns.Add($r)
                }
            }
        }
        if ($ciRuns.Count -gt 0) {
            $psRuns = @($ciRuns | Where-Object { $_ -match '(?i)\b(?:powershell|pwsh)\b|\.ps1\b' })
            $nonPsRuns = @($ciRuns | Where-Object { $psRuns -notcontains $_ })
            $selected = if ($isWindowsHost -and $psRuns.Count -gt 0) { $psRuns } elseif ((-not $isWindowsHost) -and $nonPsRuns.Count -gt 0) { $nonPsRuns } else { @($ciRuns) }
            $result.detected = $true
            if ($psRuns.Count -gt 0 -or $ps1Tests.Count -gt 0) { Add-Unique $langs "powershell" }
            if ($pyTests.Count -gt 0 -or (@($ciRuns | Where-Object { $_ -match '(?i)\b(?:python3?|pytest)\b' }).Count -gt 0)) { Add-Unique $langs "python" }
            if (-not $result.packageManager) {
                if ($isWindowsHost -and ($psRuns.Count -gt 0 -or $ps1Tests.Count -gt 0)) { $result.packageManager = "powershell" }
                elseif ($pyTests.Count -gt 0) { $result.packageManager = "python" }
                else { $result.packageManager = "ci" }
            }
            foreach ($r in $selected) { Add-Command $result.commands "test" $r }
        } elseif ($pyTests.Count -gt 0) {
            $result.detected = $true
            Add-Unique $langs "python"
            Add-Unique $manifests "tests/*.py"
            if (-not $result.packageManager) { $result.packageManager = "python" }
            $usesPytest = $false
            foreach ($pt in $pyTests) {
                $ptText = Get-Content -LiteralPath $pt.FullName -Raw -ErrorAction SilentlyContinue
                if ($ptText -match '(?m)^\s*(import\s+pytest|from\s+pytest)\b') { $usesPytest = $true }
            }
            Add-Command $result.commands "test" $(if ($usesPytest) { "pytest" } else { "python -m unittest discover -s tests" })
        } elseif (Test-Path -LiteralPath (Join-Path $testsDir "run_all_tests.ps1")) {
            $result.detected = $true
            Add-Unique $langs "powershell"
            $result.packageManager = "powershell"
            $result.commands.test = if ($isWindowsHost) {
                "powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1"
            } else {
                "pwsh -NoProfile -File tests/run_all_tests.ps1"
            }
        }
    }
}

$result.languages = @($langs)
$result.detectedManifests = @($manifests)
$result.ciHints = $ciHints.ToArray()

Write-Output ($result | ConvertTo-Json -Depth 6)
exit 0
