---
name: factory-stack-detect
description: >-
  Use when inspecting a target repository to detect languages,
  package managers, and normalized install/build/lint/typecheck/test commands
  before planning, building, or QA. Don't use for authoring PRDs (use
  factory-intake), running full QA verification (use factory-qa-gate), or
  modifying source code directly.
---

# Polyglot Stack Detection

Detect the exact toolchain and verification commands for a target directory without guessing.

## Steps

1. Run the stack detector script ([scripts/detect_stack.py](./scripts/detect_stack.py) or [scripts/detect_stack.ps1](./scripts/detect_stack.ps1), which delegates to `detect_stack.py` when Python 3 is available) against `<target_project>` (`"."`, the current workspace root):
   ```bash
   python -B "<plugin-root>/skills/factory-stack-detect/scripts/detect_stack.py" --target-path "." --include-env
   ```
   Or on Windows PowerShell:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "<plugin-root>/skills/factory-stack-detect/scripts/detect_stack.ps1" -TargetPath "." -IncludeEnv
   ```
   You can also capture the standalone `[Environment Snapshot]` directly with [scripts/snapshot_env.py](./scripts/snapshot_env.py):
   ```bash
   python -B "<plugin-root>/skills/factory-stack-detect/scripts/snapshot_env.py" --target-path "." --json
   ```
2. Inspect the JSON output (`detected`, `languages`, `packageManager`, `commands`, `detectedManifests`, `ciHints`, and optional `environmentSnapshot` with OS/shell/Python versions, resolved toolchains, `PATH` command availability, boolean SDK/CI env flags, git status, and a bounded depth-2 directory tree).
   - `detect_stack.py` automatically recognizes Android/Kotlin Gradle modules (`:app:assembleDebug` / `:app:testDebugUnitTest`), standalone root `*.py` scripts (using read-only `ast.parse` + `unittest`), `Makefile`/`justfile` targets, and `.github/workflows/*.yml` CI commands (`ciHints`).
3. If `detected` is `false` (greenfield project), record the planned stack profile in the Technical Spec before Wave 1 scaffolding.
4. **Honor explicit user/spec overrides**: If the user, Gate-1 spec, or repo CI workflow specifies explicit build, lint, or test commands (or disables an offline-broken task), prefer those explicit commands over heuristic defaults from `detect_stack.ps1`.
5. Pass the resulting `stack_profile` into `task-graph.json` so `factory_builder`, `factory_reviewer`, and `factory_qa` use identical commands.
   - Copy top-level `hostHint` to `stack_profile.host_hint` even for greenfield projects. A nonblank `T3CODE_THREAD_ID` yields `t3_code`. Otherwise use `unknown`, including for older profiles. Never copy the raw ID.
   - Follow `factory-orchestrator` to confirm the active session and available operations before dispatch and on resume. A terminal can inherit a marker, and a T3 session can lack one.
6. For PowerShell / Pester projects, ensure `stack_profile` commands:
   - Wrap nested `powershell -Command` scripts in single quotes (`'...'`, escaping inner single quotes as `''`) or invoke a `-File` script so outer PowerShell shells never expand inner `$variables`.
   - Set `$ProgressPreference = 'SilentlyContinue'` before `Invoke-Pester` (avoids Pester 3.4.0 `Write-Progress` console buffer failures on headless Windows) and verify `-PassThru` (`TotalCount -gt 0` and `FailedCount -eq 0`) so test failures return a non-zero exit code.
7. For any custom or chained `stack_profile` command executed in PowerShell on Windows:
   - Never wrap native CLI commands in `try { ... } finally { Pop-Location }` without saving and re-exiting with `$LASTEXITCODE` (`Pop-Location` resets exit status to `0` even after a failed build). Prefer `if (-not (Test-Path '<marker>')) { Set-Location '<target>' }; <cmd>; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }` after each chained native command.
   - Avoid chaining inline `python -c "..."` containing escaped double quotes inside a single-line PowerShell command string; run each step on its own line or use a single-quoted PowerShell here-string (`@' ... '@`) or dedicated script file.
8. For read-only Python syntax checks in `stack_profile` (especially in repos that do not gitignore `__pycache__/`):
   - Use `ast.parse(...)` or `compile(source, path, 'exec')` instead of `py_compile.compile(...)` (`python -B` only suppresses `.pyc` emission on imports, `py_compile.compile` still writes `__pycache__/*.pyc`, and `cfile=os.devnull` fails on Windows with `FileExistsError: nul is a non-regular file`).

## Validation

Verify the command exits `0` and outputs valid JSON containing a `commands` object.
