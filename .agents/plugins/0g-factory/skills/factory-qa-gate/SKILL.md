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

Bind QA to the exact revision and receipt in the trusted host. A mode never waives a failed test, stale result or budget. Follow the [per-run approval guide](../factory-orchestrator/references/approvals.md) for policy runs.

## Steps

### Optional lint ratchet

Enable before a run by reviewing and committing `factory/config/lint-baseline.json`, a JSON array of existing findings. Each entry has exactly three nonempty strings, for example `{"rule":"no-cast","path":"src/app.ts","identity":"parseOrder/userId"}`. Use repository-relative paths with forward slashes and stable, unique occurrence identities derived from symbols and syntax. Line numbers alone are unstable. Use [] for zero findings.

In every mode run the complete configured lint command and independently verify its normalized JSON report in the same format. Keep the report inside the run directory. Reject incomplete scans, failed commands and duplicate identities. From the repository root run these commands with the skill's script path and actual run ID.

```text
python -B <skill>/scripts/quality.py capture <run-id> factory/runs/<run-id>/report.json
python -B <skill>/scripts/quality.py check <run-id>
```

Record both commands and the lint command in QA evidence. Recapture after changes. The Git checkout fingerprint covers tracked and nonignored files except `factory/runs/` and the generated `factory/lessons/raw/<run-id>.jsonl` for this run. Unsupported symlinks or submodules block capture. The runners pin the baseline at start and reject missing, invalid or stale evidence and any new identity before a passing packet, even if totals drop.

After accepting the reviewed cleanup, the operator can run `python -B <skill>/scripts/quality.py accept <run-id>` on that same checkout and commit the tightened baseline as a separate maintenance change before the next run. This only removes resolved findings. Never call it during automated delivery or use it to grant approval.

- **IRON LAW**: **NO COMPLETION OR PASS CLAIM WITHOUT FRESH EXECUTED COMMAND OUTPUT.**

1. **Load review rubric**: Consult [references/review-rubric.md](./references/review-rubric.md) for security, correctness, epistemic honesty, and architecture criteria.
2. **Execute stack commands cleanly**: Run every non-empty command from `stack_profile` (`build`, `lint`, `typecheck`, `test`) and record exact commands and exit codes.
   - **Preserve PowerShell exit codes & quoting**: Never wrap native verification commands in `try { ... } finally { Pop-Location }` without preserving `$LASTEXITCODE`, and run multi-command or inline `python -c` checks on separate lines or inside a single-quoted script block (`@' ... '@`) rather than chained escaped-quote one-liners.
   - **Read-only Python syntax checks**: Use `ast.parse(...)` or `compile(source, path, 'exec')` rather than `py_compile.compile` (which writes untracked `__pycache__/*.pyc` even under `python -B`, while `cfile=os.devnull` raises `FileExistsError` on Windows `nul`).
3. **Verify `AC-1..N` traceability**: Map every numbered acceptance criterion in the spec to an executed automated test or deterministic check. Flag any untested `AC-N` as a blocking defect.
4. **Fresh-Eye Visual QA (UI / rendered outputs only)**: When the spec modifies user-facing UI or visual documents (`visual_qa=true`), follow [references/visual-qa-checklist.md](./references/visual-qa-checklist.md) and inspect rendered screenshots/previews in a fresh read-only subagent context.
5. **Write the verification receipt**: When all checks exit `0` and all `AC-N` pass, write `factory/runs/<run-id>/verification-passed.json` (deterministically schema-validated by `stop_quality_gate.py` and `ship_feature.py`: every `commands[].exitCode == 0`, every `acceptanceCriteria[].status == "pass"`, and 100% of spec `AC-1..N` present):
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

## Hang, Timeout & Non-Interactive Execution Policy

- **Non-interactive CLI flags**: Always pass non-interactive / CI flags on build, lint, and test commands (`CI=true`, `--no-daemon`, `--non-interactive`, `-NonInteractive`, `--yes` where applicable) so runs never hang on confirmation prompts or lingering background daemons.
- **Explicit timeout bounds**: Bound long-running commands with explicit timeouts; if a command hangs or times out, classify it explicitly as a timeout defect/trace event rather than blindly retrying the exact same invocation.

## Red Flags (Anti-Rationalization)

| Excuse | Required Action |
| :--- | :--- |
| "It's a trivial one-line edit; it should pass." | Run the stack test/build command and observe exit `0`. |
| "The previous run passed before my last tweak." | Re-run verification after the final edit so `verification-passed.json` is fresh. |
| "I verified the logic by reading the code." | Execute automated tests or a deterministic repro check; reading is not verification. |
| "Fix the bug first, add the regression test later." | Write and observe the failing regression test *before* applying the bug fix. |

## Validation

Confirm `verification-passed.json` is valid JSON, passes deterministic schema/exit-code/AC-coverage validation in `stop_quality_gate.py` (and `ship_feature.py`), and has a timestamp newer than `factory/runs/<run-id>/.last_edit_utc` so `stop_quality_gate.py` / `stop_quality_gate.ps1` passes cleanly.

## Test-Oracle Sufficiency & Red-State Verification

Require and verify red-state evidence for each new or materially changed test and previously uncovered behavior. Run the test before the fix (or against a temporary revert), confirm failure for the intended reason, then observe a pass with the fix. Include a negative or boundary assertion per behavior or test group. Tautological or happy-path-only tests and missing evidence are blocking findings of at least high severity.

Record in verification-passed.json one testOracles entry per detected new test function and at least one per new test file. Match file and testName from traces/test-diff-audit.json. Supply redStateObserved and passAfterFix as true, redStateEvidence with command and failure output, and negativeCase describing the assertion. For critical logic, consider an optional mutation spot-check in isolation. If performed, record mutationSpotCheck with performed=true, description of the change and killed=true if the test failed, false if it survived.
