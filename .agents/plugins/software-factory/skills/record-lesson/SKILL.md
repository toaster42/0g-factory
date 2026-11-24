---
name: record-lesson
description: >-
  Records a conflict-free, schema-validated lesson learned into factory/lessons/raw/
  whenever a worker or interactive agent hits a non-obvious failure, retry loop,
  OS/tooling constraint, or architectural pitfall. Use in Swarm or interactive runs
  (run_workflow workers emit lessons via their structured finish.lessons[] field).
---

# Record Kaizen Lesson (Conflict-Free Capture)

Capture high-signal lessons into `factory/lessons/raw/` as individual timestamped JSON files so parallel workers never collide on shared files.

## When to Record (and When Not To)

- **Record**: Non-obvious tool/OS constraints, multi-attempt retry loops, flaky test root causes, missing spec contracts, security/review findings that could recur, or workflow friction.
- **Skip**: Typos, trivial syntax mistakes, or transient network hiccups with no preventive action.
- **Ad-hoc personal preferences**: For quick one-off user style preferences in a single session, Antigravity's built-in `/learn` slash command also complements this ledger.

## Scope Classification (Critical)

- `"project"`: Applies only to a specific codebase under `projects/<name>` (pass `-Project "projects/<name>"`).
- `"process"`: Applies to the Software Factory itself (skills, hooks, agents, rules, workflows, or cross-project Windows/tooling patterns).

## Steps

1. Run [scripts/append_lesson.ps1](./scripts/append_lesson.ps1) with all required fields:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File ".agents/plugins/software-factory/skills/record-lesson/scripts/append_lesson.ps1" `
     -AgentRole "factory_builder" `
     -Scope "process" `
     -Category "tooling" `
     -Severity "high" `
     -Symptom "Hook script failed when invoked by cmd /c on Windows" `
     -RootCause "Windows Store python3 alias returned Access is denied in sandbox" `
     -Recommendation "Use PowerShell (.ps1) handlers for Windows hooks.json commands" `
     -Tags "windows,hooks,powershell" `
     -RunId "RUN-20261123-001"
   ```
2. Verify the script prints the written file path under `factory/lessons/raw/` and exits `0`.

## Validation

Confirm the generated JSON file exists in `factory/lessons/raw/` and contains valid JSON matching `factory/templates/lesson.schema.json`.
