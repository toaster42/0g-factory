---
name: factory-stack-detect
description: >-
  Detects languages, package managers, and normalized build/lint/test/typecheck
  commands for any target project directory. Use before architecture planning,
  implementation, or QA verification on any repository under projects/.
---

# Polyglot Stack Detection

Detect the exact toolchain and verification commands for a target directory without guessing.

## Steps

1. Run the stack detector script:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File ".agents/plugins/software-factory/skills/factory-stack-detect/scripts/detect_stack.ps1" -TargetPath "projects/<name>"
   ```
2. Inspect the JSON output (`detected`, `languages`, `packageManager`, `commands`, `detectedManifests`).
3. If `detected` is `false` (greenfield project), record the planned stack profile in the Technical Spec before Wave 1 scaffolding.
4. Pass the resulting `stack_profile` into `task-graph.json` so `factory_builder`, `factory_reviewer`, and `factory_qa` use identical commands.
5. For PowerShell / Pester projects, ensure `stack_profile` commands:
   - Wrap nested `powershell -Command` scripts in single quotes (`'...'`, escaping inner single quotes as `''`) or invoke a `-File` script so outer PowerShell shells never expand inner `$variables`.
   - Set `$ProgressPreference = 'SilentlyContinue'` before `Invoke-Pester` (avoids Pester 3.4.0 `Write-Progress` console buffer failures on headless Windows) and verify `-PassThru` (`TotalCount -gt 0` and `FailedCount -eq 0`) so test failures return a non-zero exit code.

## Validation

Verify the command exits `0` and outputs valid JSON containing a `commands` object.
