#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys
from pathlib import Path


def add_unique(lst, val):
    if val and val not in lst:
        lst.append(val)


def add_command(commands, key, cmd):
    if not cmd or not cmd.strip():
        return
    if not commands[key]:
        commands[key] = cmd
    elif cmd not in commands[key]:
        commands[key] = f"{commands[key]} && {cmd}"


def detect_stack(target_path):
    result = {
        "targetPath": str(target_path),
        "hostHint": "t3_code" if os.getenv("T3CODE_THREAD_ID", "").strip() else "unknown",
        "detected": False,
        "languages": [],
        "packageManager": "",
        "detectedManifests": [],
        "commands": {
            "install": "",
            "build": "",
            "lint": "",
            "typecheck": "",
            "test": "",
        },
        "ciHints": [],
    }

    target = Path(target_path)
    if not target.exists():
        return result

    langs = result["languages"]
    manifests = result["detectedManifests"]
    cmds = result["commands"]
    is_windows = os.name == "nt"

    # 1. Node / TypeScript / JavaScript
    pkg_json = target / "package.json"
    if pkg_json.is_file():
        result["detected"] = True
        add_unique(manifests, "package.json")
        if (target / "tsconfig.json").is_file():
            add_unique(manifests, "tsconfig.json")
            add_unique(langs, "typescript")
        else:
            add_unique(langs, "javascript")

        pm = "npm"
        if (target / "pnpm-lock.yaml").is_file():
            pm = "pnpm"
            add_unique(manifests, "pnpm-lock.yaml")
        elif (target / "yarn.lock").is_file():
            pm = "yarn"
            add_unique(manifests, "yarn.lock")
        elif (target / "bun.lockb").is_file() or (target / "bun.lock").is_file():
            pm = "bun"
        if not result["packageManager"]:
            result["packageManager"] = pm
        add_command(cmds, "install", f"{pm} install")

        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
            scripts = pkg.get("scripts") or {}
            if isinstance(scripts, dict):
                if "build" in scripts:
                    add_command(cmds, "build", f"{pm} run build")
                if "lint" in scripts:
                    add_command(cmds, "lint", f"{pm} run lint")
                if "typecheck" in scripts:
                    add_command(cmds, "typecheck", f"{pm} run typecheck")
                elif "check" in scripts:
                    add_command(cmds, "typecheck", f"{pm} run check")
                if "test" in scripts:
                    add_command(cmds, "test", "npm test" if pm == "npm" else f"{pm} test")
        except Exception:
            pass

    # 2. Python (Manifest-based)
    pyproject = target / "pyproject.toml"
    req_txt = target / "requirements.txt"
    if pyproject.is_file() or req_txt.is_file():
        result["detected"] = True
        add_unique(langs, "python")
        py_text = ""
        if pyproject.is_file():
            add_unique(manifests, "pyproject.toml")
            py_text += "\n" + pyproject.read_text(encoding="utf-8", errors="ignore")
        if req_txt.is_file():
            add_unique(manifests, "requirements.txt")
            py_text += "\n" + req_txt.read_text(encoding="utf-8", errors="ignore")

        py_pm = "pip"
        py_prefix = ""
        if (target / "uv.lock").is_file():
            py_pm = "uv"
            py_prefix = "uv run "
            add_unique(manifests, "uv.lock")
        elif (target / "poetry.lock").is_file():
            py_pm = "poetry"
            py_prefix = "poetry run "
            add_unique(manifests, "poetry.lock")
        if not result["packageManager"]:
            result["packageManager"] = py_pm

        if py_pm == "uv":
            add_command(cmds, "install", "uv sync")
        elif py_pm == "poetry":
            add_command(cmds, "install", "poetry install")
        elif req_txt.is_file():
            add_command(cmds, "install", "pip install -r requirements.txt")
        else:
            add_command(cmds, "install", "pip install -e .")

        if re.search(r"\bruff\b", py_text, re.I):
            add_command(cmds, "lint", py_prefix + "ruff check .")
        elif re.search(r"\bflake8\b", py_text, re.I):
            add_command(cmds, "lint", py_prefix + "flake8")
        if re.search(r"\bmypy\b", py_text, re.I):
            add_command(cmds, "typecheck", py_prefix + "mypy .")
        elif re.search(r"\bpyright\b", py_text, re.I):
            add_command(cmds, "typecheck", py_prefix + "pyright")
        if re.search(r"\bpytest\b", py_text, re.I) or (target / "pytest.ini").is_file():
            add_command(cmds, "test", py_prefix + "pytest")
        else:
            add_command(cmds, "test", py_prefix + "python -m unittest discover")

    # 3. Go
    if (target / "go.mod").is_file():
        result["detected"] = True
        add_unique(langs, "go")
        add_unique(manifests, "go.mod")
        if not result["packageManager"]:
            result["packageManager"] = "go"
        add_command(cmds, "install", "go mod download")
        add_command(cmds, "build", "go build ./...")
        add_command(cmds, "lint", "go vet ./...")
        add_command(cmds, "test", "go test ./...")

    # 4. Rust
    if (target / "Cargo.toml").is_file():
        result["detected"] = True
        add_unique(langs, "rust")
        add_unique(manifests, "Cargo.toml")
        if not result["packageManager"]:
            result["packageManager"] = "cargo"
        add_command(cmds, "build", "cargo build")
        add_command(cmds, "lint", "cargo clippy --all-targets")
        add_command(cmds, "test", "cargo test")

    # 5. Flutter / Dart
    pubspec = target / "pubspec.yaml"
    if pubspec.is_file():
        result["detected"] = True
        add_unique(manifests, "pubspec.yaml")
        pub_text = pubspec.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"(?m)^\s*flutter\s*:", pub_text):
            add_unique(langs, "flutter")
            if not result["packageManager"]:
                result["packageManager"] = "flutter"
            add_command(cmds, "install", "flutter pub get")
            add_command(cmds, "lint", "flutter analyze")
            add_command(cmds, "test", "flutter test")
        else:
            add_unique(langs, "dart")
            if not result["packageManager"]:
                result["packageManager"] = "dart"
            add_command(cmds, "install", "dart pub get")
            add_command(cmds, "lint", "dart analyze")
            add_command(cmds, "test", "dart test")

    # 6. .NET / C#
    csproj = list(target.glob("*.csproj"))
    sln = list(target.glob("*.sln"))
    if csproj or sln:
        result["detected"] = True
        add_unique(langs, "csharp")
        for f in csproj + sln:
            add_unique(manifests, f.name)
        if not result["packageManager"]:
            result["packageManager"] = "dotnet"
        add_command(cmds, "install", "dotnet restore")
        add_command(cmds, "build", "dotnet build")
        add_command(cmds, "test", "dotnet test")

    # 7. Java / Kotlin / Android (Gradle / Maven)
    gradle_kts = target / "build.gradle.kts"
    gradle_groovy = target / "build.gradle"
    app_gradle_kts = target / "app" / "build.gradle.kts"
    app_gradle_groovy = target / "app" / "build.gradle"
    libs_toml = target / "gradle" / "libs.versions.toml"

    if (target / "pom.xml").is_file():
        result["detected"] = True
        add_unique(langs, "java")
        add_unique(manifests, "pom.xml")
        if not result["packageManager"]:
            result["packageManager"] = "maven"
        add_command(cmds, "build", "mvn compile")
        add_command(cmds, "test", "mvn test")
    elif gradle_kts.is_file() or gradle_groovy.is_file():
        result["detected"] = True
        gradle_text = ""
        for mf, rel in [
            (gradle_kts, "build.gradle.kts"),
            (gradle_groovy, "build.gradle"),
            (app_gradle_kts, "app/build.gradle.kts"),
            (app_gradle_groovy, "app/build.gradle"),
            (libs_toml, "gradle/libs.versions.toml"),
        ]:
            if mf.is_file():
                add_unique(manifests, rel)
                gradle_text += "\n" + mf.read_text(encoding="utf-8", errors="ignore")

        has_app_manifest = (target / "app" / "src" / "main" / "AndroidManifest.xml").is_file()
        is_android = has_app_manifest or bool(
            re.search(r"(com\.android\.(application|library)|android\.application|android\.library|android\s*\{)", gradle_text, re.I)
        )
        has_kt = any(
            p for p in target.rglob("*.kt") if "/build/" not in str(p).replace("\\", "/") and "/.gradle/" not in str(p).replace("\\", "/")
        )
        is_kotlin = gradle_kts.is_file() or has_kt or bool(re.search(r"(kotlin|jetbrains\.kotlin)", gradle_text, re.I))
        has_java = any(
            p for p in target.rglob("*.java") if "/build/" not in str(p).replace("\\", "/") and "/.gradle/" not in str(p).replace("\\", "/")
        )

        if is_android:
            add_unique(langs, "android")
        if is_kotlin:
            add_unique(langs, "kotlin")
        if has_java or (not is_android and not is_kotlin):
            add_unique(langs, "java")

        if not result["packageManager"]:
            result["packageManager"] = "gradle"

        has_bat = (target / "gradlew.bat").is_file()
        has_sh = (target / "gradlew").is_file()
        if is_windows and has_bat:
            gradle_bin = r".\gradlew.bat"
        elif has_sh:
            gradle_bin = "./gradlew"
        elif has_bat:
            gradle_bin = r".\gradlew.bat"
        else:
            gradle_bin = "gradle"

        if is_android and (app_gradle_kts.is_file() or app_gradle_groovy.is_file() or has_app_manifest):
            add_command(cmds, "build", f"{gradle_bin} :app:assembleDebug")
            add_command(cmds, "test", f"{gradle_bin} :app:testDebugUnitTest")
        else:
            add_command(cmds, "build", f"{gradle_bin} build -x test")
            add_command(cmds, "test", f"{gradle_bin} test")

    # 8. Standalone Root *.py Scripts
    if not pyproject.is_file() and not req_txt.is_file():
        root_py = sorted(p for p in target.glob("*.py") if p.is_file())
        if root_py:
            result["detected"] = True
            add_unique(langs, "python")
            add_unique(manifests, "*.py")
            if not result["packageManager"]:
                result["packageManager"] = "python"
            add_command(
                cmds,
                "lint",
                """python -c "import ast, pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in sorted(pathlib.Path('.').glob('*.py'))]" """,
            )
            cmds["lint"] = cmds["lint"].strip()
            root_tests = [p for p in root_py if re.match(r"^(test_.*|.*_test)\.py$", p.name)]
            if root_tests:
                uses_unittest = False
                uses_pytest = False
                for pt in root_tests:
                    pt_txt = pt.read_text(encoding="utf-8", errors="ignore")
                    if re.search(r"(?m)^\s*(import\s+unittest|from\s+unittest)\b", pt_txt):
                        uses_unittest = True
                    if re.search(r"(?m)^\s*(import\s+pytest|from\s+pytest)\b", pt_txt):
                        uses_pytest = True
                if uses_pytest:
                    add_command(cmds, "test", "pytest")
                elif uses_unittest:
                    add_command(cmds, "test", "python -m unittest discover")

    # 9. Makefile / justfile
    makefile = target / "Makefile"
    if makefile.is_file():
        add_unique(manifests, "Makefile")
        mk_targets = set()
        for ln in makefile.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)\s*:", ln)
            if m:
                mk_targets.add(m.group(1).lower())
        mk_added = False
        for t_name, key in [("install", "install"), ("build", "build"), ("lint", "lint"), ("typecheck", "typecheck"), ("check", "typecheck"), ("test", "test")]:
            if t_name in mk_targets and not cmds[key]:
                add_command(cmds, key, f"make {t_name}")
                mk_added = True
        if mk_added:
            result["detected"] = True
            if not result["packageManager"]:
                result["packageManager"] = "make"

    justfile = None
    for jf_name in ("justfile", "Justfile"):
        cand = target / jf_name
        if cand.is_file():
            justfile = cand
            add_unique(manifests, jf_name)
            break
    if justfile:
        jf_recipes = set()
        for ln in justfile.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^([A-Za-z0-9][A-Za-z0-9_-]*)\b[^:=]*:", ln)
            if m:
                jf_recipes.add(m.group(1).lower())
        jf_added = False
        for t_name, key in [("install", "install"), ("build", "build"), ("lint", "lint"), ("typecheck", "typecheck"), ("check", "typecheck"), ("test", "test")]:
            if t_name in jf_recipes and not cmds[key]:
                add_command(cmds, key, f"just {t_name}")
                jf_added = True
        if jf_added:
            result["detected"] = True
            if not result["packageManager"]:
                result["packageManager"] = "just"

    # 10. CI-Aware Hints (.github/workflows/*.yml|yaml)
    gh_wf = target / ".github" / "workflows"
    if gh_wf.is_dir():
        wf_files = sorted(p for p in gh_wf.iterdir() if p.is_file() and p.suffix.lower() in (".yml", ".yaml"))
        for wf in wf_files:
            wf_lines = wf.read_text(encoding="utf-8", errors="ignore").splitlines()
            runs = []
            i = 0
            while i < len(wf_lines):
                line = wf_lines[i]
                m = re.match(r"^(\s*)(?:-\s+)?run\s*:\s*(.*)$", line)
                if m:
                    base_indent = len(m.group(1))
                    rhs = m.group(2).strip()
                    if rhs in ("|", "|-", ">", ">-"):
                        i += 1
                        while i < len(wf_lines):
                            sub = wf_lines[i]
                            if not sub.strip():
                                i += 1
                                continue
                            sub_indent = len(sub) - len(sub.lstrip())
                            if sub_indent <= base_indent:
                                break
                            trimmed_sub = sub.strip()
                            if (
                                trimmed_sub
                                and not trimmed_sub.startswith("#")
                                and not re.match(r"^(if|elif|fi|else|then|do|done|for|while|case|esac|chmod|echo|export|set)\b", trimmed_sub)
                            ):
                                add_unique(runs, trimmed_sub)
                            i += 1
                        continue
                    elif rhs:
                        clean_rhs = rhs.strip('"').strip("'")
                        if clean_rhs and not re.match(r"^(chmod|echo)\b", clean_rhs):
                            add_unique(runs, clean_rhs)
                i += 1
            if runs:
                rel_wf = f".github/workflows/{wf.name}"
                add_unique(manifests, rel_wf)
                result["ciHints"].append({"workflow": rel_wf, "runs": runs[:12]})

    # 11. PowerShell / CI / tests/ Fallback
    if not result["detected"]:
        ignored_parts = {"examples", "node_modules", ".git", ".venv", "venv", "target", "dist", "build", "tmp"}
        ps_tests = [
            p for p in target.rglob("*.Tests.ps1")
            if p.is_file() and not any(part.lower() in ignored_parts for part in p.relative_to(target).parts[:-1])
        ]
        if ps_tests:
            result["detected"] = True
            add_unique(langs, "powershell")
            result["packageManager"] = "powershell"
            if is_windows:
                cmds["test"] = "powershell -NoProfile -ExecutionPolicy Bypass -Command '$ProgressPreference = ''SilentlyContinue''; $res = Invoke-Pester -PassThru; if (-not $res -or $res.TotalCount -eq 0 -or $res.FailedCount -gt 0) { exit 1 }'"
            else:
                cmds["test"] = "pwsh -NoProfile -Command '$ProgressPreference = ''SilentlyContinue''; $res = Invoke-Pester -PassThru; if (-not $res -or $res.TotalCount -eq 0 -or $res.FailedCount -gt 0) { exit 1 }'"
        else:
            tests_dir = target / "tests"
            ps1_tests = sorted(tests_dir.glob("*.ps1")) if tests_dir.is_dir() else []
            py_tests = sorted(p for p in tests_dir.glob("*.py") if re.match(r"^(test_.*|.*_test)\.py$", p.name)) if tests_dir.is_dir() else []
            ci_runs = [
                r for h in result["ciHints"] for r in (h.get("runs") or [])
                if not re.match(r"^(?:python3?\s+-m\s+pip\s+install|pip3?\s+install|npm\s+(?:install|ci)|pnpm\s+install|yarn\s+install|uv\s+sync|poetry\s+install|apt-get\s+|brew\s+install|choco\s+install)\b", r, re.I)
            ]
            if ci_runs:
                ps_runs = [r for r in ci_runs if re.search(r"\b(?:powershell|pwsh)\b|\.ps1\b", r, re.I)]
                non_ps_runs = [r for r in ci_runs if r not in ps_runs]
                selected = ps_runs if (is_windows and ps_runs) else (non_ps_runs if (not is_windows and non_ps_runs) else ci_runs)
                result["detected"] = True
                if ps_runs or ps1_tests:
                    add_unique(langs, "powershell")
                if py_tests or any(re.search(r"\b(?:python3?|pytest)\b", r, re.I) for r in ci_runs):
                    add_unique(langs, "python")
                if not result["packageManager"]:
                    if is_windows and (ps_runs or ps1_tests):
                        result["packageManager"] = "powershell"
                    elif py_tests:
                        result["packageManager"] = "python"
                    else:
                        result["packageManager"] = "ci"
                for r in selected:
                    add_command(cmds, "test", r)
            elif py_tests:
                result["detected"] = True
                add_unique(langs, "python")
                add_unique(manifests, "tests/*.py")
                if not result["packageManager"]:
                    result["packageManager"] = "python"
                uses_pytest = any(re.search(r"(?m)^\s*(import\s+pytest|from\s+pytest)\b", pt.read_text(encoding="utf-8", errors="ignore")) for pt in py_tests)
                add_command(cmds, "test", "pytest" if uses_pytest else "python -m unittest discover -s tests")
            elif (tests_dir / "run_all_tests.ps1").is_file():
                result["detected"] = True
                add_unique(langs, "powershell")
                result["packageManager"] = "powershell"
                cmds["test"] = (
                    "powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1"
                    if is_windows else "pwsh -NoProfile -File tests/run_all_tests.ps1"
                )

    return result


def main():
    p = argparse.ArgumentParser(description="Detect languages, package managers, and verification commands.")
    p.add_argument("--target-path", "-TargetPath", required=True)
    p.add_argument("--include-env", "-IncludeEnv", action="store_true")
    args = p.parse_args()

    result = detect_stack(args.target_path)
    if args.include_env:
        sys.dont_write_bytecode = True
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from snapshot_env import capture_env_snapshot

        result["environmentSnapshot"] = capture_env_snapshot(
            args.target_path,
            stack_commands=result["commands"],
        )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
