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

## Validation

Verify the command exits `0` and outputs valid JSON containing a `commands` object.
