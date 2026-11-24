---
name: factory-qa-gate
description: >-
  Use when verifying acceptance criteria (AC-1..N), running build/lint/test
  suites, performing adversarial security or code review, running fresh-eye
  visual UI QA, or writing verification-passed.json receipts. Don't use for
  initial feature implementation (use factory-orchestrator), drafting PRDs
  (use factory-intake), or pushing branches/PRs (use factory-release).
---

# Factory QA & Verification Gate

Ensure every change leaving the production floor has real, executed verification evidence and zero unresolved critical/high defects.

## Steps

- **IRON LAW**: **NO COMPLETION OR PASS CLAIM WITHOUT FRESH EXECUTED COMMAND OUTPUT.**

1. **Load review rubric**: Consult [references/review-rubric.md](./references/review-rubric.md) for security, correctness, epistemic honesty, and architecture criteria.
2. **Execute stack commands cleanly**: Run every non-empty command from `stack_profile` (`build`, `lint`, `typecheck`, `test`) and record exact commands and exit codes.
   - **Preserve PowerShell exit codes & quoting**: Never wrap native verification commands in `try { ... } finally { Pop-Location }` without preserving `$LASTEXITCODE`, and run multi-command or inline `python -c` checks on separate lines or inside a single-quoted script block (`@' ... '@`) rather than chained escaped-quote one-liners.
   - **Read-only Python syntax checks**: Use `ast.parse(...)` or `compile(source, path, 'exec')` rather than `py_compile.compile` (which writes untracked `__pycache__/*.pyc` even under `python -B`, while `cfile=os.devnull` raises `FileExistsError` on Windows `nul`).
3. **Verify `AC-1..N` traceability**: Map every numbered acceptance criterion in the spec to an executed automated test or deterministic check. Flag any untested `AC-N` as a blocking defect.
4. **Fresh-Eye Visual QA (UI / rendered outputs only)**: When the spec modifies user-facing UI or visual documents (`visual_qa=true`), follow [references/visual-qa-checklist.md](./references/visual-qa-checklist.md) and inspect rendered screenshots/previews in a fresh read-only subagent context.
5. **Write the verification receipt**: When all checks exit `0` and all `AC-N` pass, write `factory/runs/<run-id>/verification-passed.json`:
   ```json
   {
     "runId": "RUN-YYYYMMDD-NNN",
     "specPath": "factory/specs/SPEC-NNN-<slug>.md",
     "verifiedAtUtc": "<ISO-8601 UTC>",
     "commands": [
       { "name": "build", "command": "...", "exitCode": 0 },
       { "name": "test", "command": "...", "exitCode": 0 }
     ],
     "acceptanceCriteria": [
       { "id": "AC-1", "status": "pass", "evidence": "..." }
     ],
     "reviewerApproved": true,
     "qaApproved": true
   }
   ```
6. **Handle failures**: Never fabricate passing output. Emit actionable `blocking_defects` with file/line/repro command and trigger a remediation round.

## Red Flags (Anti-Rationalization)

| Excuse | Required Action |
| :--- | :--- |
| "It's a trivial one-line edit; it should pass." | Run the stack test/build command and observe exit `0`. |
| "The previous run passed before my last tweak." | Re-run verification after the final edit so `verification-passed.json` is fresh. |
| "I verified the logic by reading the code." | Execute automated tests or a deterministic repro check; reading is not verification. |
| "Fix the bug first, add the regression test later." | Write and observe the failing regression test *before* applying the bug fix. |

## Validation

Confirm `verification-passed.json` is valid JSON and its timestamp is newer than `factory/runs/<run-id>/.last_edit_utc` so `stop_quality_gate.ps1` passes cleanly.
