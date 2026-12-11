---
name: record-lesson
description: >-
  Use when a Swarm worker or interactive session hits a non-obvious failure,
  retry loop, OS/tooling quirk, or discovers a verified working fix or procedure
  worth capturing in factory/lessons/raw/. Don't use inside run_workflow workers
  (emit via finish.lessons[]), for trivial typos, or for mining/promoting
  proposals (use retro-synthesizer).
---

# Record Kaizen Lesson (Conflict-Free Capture)

Capture high-signal lessons into `factory/lessons/raw/` as individual timestamped JSON files so parallel workers never collide on shared files.

## When to Record (and When Not To)

- **Record (`-Outcome failure`)**: Non-obvious tool/OS constraints, multi-attempt retry loops, flaky test root causes, missing spec contracts, or recurring security/review defects.
- **Record (`-Outcome verified_fix` or `verified_procedure`)**: Winning command sequences, flags, or fixes *proven* to resolve a tricky failure — pairing annotated successes with failures (~3:2 mix) dramatically improves Kaizen skill distillation. Include `-VerifiedPattern` and `-EvidenceRef`.
- **Skip**: Typos, trivial syntax mistakes, or transient network hiccups with no preventive action.
- **Ad-hoc personal preferences**: For quick one-off user style preferences in a single session, Antigravity's built-in `/learn` slash command also complements this ledger.

## Scope Classification (Critical)

- `"project"`: Applies only to a specific codebase under `projects/<name>` (pass `-Project "projects/<name>"`).
- `"process"`: Applies to the Software Factory itself (skills, hooks, agents, rules, workflows, or cross-project Windows/tooling patterns).

## Steps

1. Run [scripts/append_lesson.ps1](./scripts/append_lesson.ps1) (or cross-platform [scripts/append_lesson.py](./scripts/append_lesson.py) with `--kebab-case` flags) including all required fields plus optional `-Outcome`, `-VerifiedPattern`, `-EvidenceRef`, `-ModelTier` / `--model-tier` (`flash_lite`, `flash`, `pro`, `inherit`, `unknown`), `-TraceRef` / `--trace-ref` (e.g., `factory/runs/<run-id>/traces/events.jsonl`), and `-GlobalLedger` / `--global-ledger`:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "<plugin-root>/skills/record-lesson/scripts/append_lesson.ps1" `
     -AgentRole "factory_builder" `
     -Scope "process" `
     -Category "tooling" `
     -Severity "high" `
     -Outcome "verified_fix" `
     -Symptom "Hook script failed when invoked by cmd /c on Windows" `
     -RootCause "Windows Store python3 alias returned Access is denied in sandbox" `
     -Recommendation "Use PowerShell (.ps1) handlers for Windows hooks.json commands" `
     -VerifiedPattern "powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File ./hooks/pre_tool_safety.ps1" `
     -EvidenceRef "Pester hook harness exit 0" `
     -ModelTier "flash" `
     -TraceRef "factory/runs/RUN-20261123-001/traces/events.jsonl" `
     -Tags "windows,hooks,powershell" `
     -RunId "RUN-20261123-001"
   ```
   On macOS/Linux (or directly via Python):
   ```bash
   python3 -B "<plugin-root>/skills/record-lesson/scripts/append_lesson.py" \
     --agent-role factory_builder --scope process --category tooling --severity high \
     --outcome verified_fix --symptom "..." --root-cause "..." --recommendation "..." \
     --model-tier flash --trace-ref "factory/runs/RUN-20261123-001/traces/events.jsonl" \
     --tags "windows,hooks,powershell" --run-id "RUN-20261123-001"
   ```
2. Verify the script prints the written file path under `factory/lessons/raw/` and exits `0`.

## Validation

Confirm the generated JSON file exists in `factory/lessons/raw/` and contains valid JSON matching `factory/templates/lesson.schema.json`.
