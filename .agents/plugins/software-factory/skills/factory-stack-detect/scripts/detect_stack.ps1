param(
    [Parameter(Mandatory = $true)]
    [string]$TargetPath
)

$ErrorActionPreference = "Stop"

$result = [ordered]@{
    targetPath        = $TargetPath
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

# 2. Python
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

# 7. Java / Gradle / Maven
if (Test-Path -LiteralPath (Join-Path $TargetPath "pom.xml")) {
    $result.detected = $true
    Add-Unique $langs "java"
    Add-Unique $manifests "pom.xml"
    if (-not $result.packageManager) { $result.packageManager = "maven" }
    Add-Command $result.commands "build" "mvn compile"
    Add-Command $result.commands "test" "mvn test"
} elseif ((Test-Path -LiteralPath (Join-Path $TargetPath "build.gradle")) -or (Test-Path -LiteralPath (Join-Path $TargetPath "build.gradle.kts"))) {
    $result.detected = $true
    Add-Unique $langs "java"
    Add-Unique $manifests "build.gradle"
    if (-not $result.packageManager) { $result.packageManager = "gradle" }
    $gradleBin = if ($isWindowsHost -or (Test-Path -LiteralPath (Join-Path $TargetPath "gradlew.bat"))) { ".\gradlew.bat" } else { "./gradlew" }
    Add-Command $result.commands "build" "$gradleBin build -x test"
    Add-Command $result.commands "test" "$gradleBin test"
}

# 8. PowerShell / Script project fallback
if (-not $result.detected) {
    $psTests = @(Get-ChildItem -LiteralPath $TargetPath -Filter "*.Tests.ps1" -Recurse -File -ErrorAction SilentlyContinue)
    if ($psTests.Count -gt 0) {
        $result.detected = $true
        Add-Unique $langs "powershell"
        $result.packageManager = "powershell"
        if ($isWindowsHost) {
            $result.commands.test = "powershell -NoProfile -ExecutionPolicy Bypass -Command '`$ProgressPreference = ''SilentlyContinue''; `$res = Invoke-Pester -PassThru; if (-not `$res -or `$res.TotalCount -eq 0 -or `$res.FailedCount -gt 0) { exit 1 }'"
        } else {
            $result.commands.test = "pwsh -NoProfile -Command '`$ProgressPreference = ''SilentlyContinue''; `$res = Invoke-Pester -PassThru; if (-not `$res -or `$res.TotalCount -eq 0 -or `$res.FailedCount -gt 0) { exit 1 }'"
        }
    }
}

$result.languages = @($langs)
$result.detectedManifests = @($manifests)

Write-Output ($result | ConvertTo-Json -Depth 6)
exit 0
