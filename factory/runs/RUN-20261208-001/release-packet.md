# Gate 2 Release Packet: `RUN-20261208-001` (`SPEC-005`)

- **Spec**: `factory/specs/SPEC-005-runtime-harness-traces-and-guards.md`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Branch / Commit Range**: `factory/spec-005-runtime-harness` (`590c2d3..working-tree`, 22 modified files + 1 new helper script `snapshot_env.py`, +1,769 / -54 lines)
- **Plugin Version**: `0.5.0` → `0.6.0`
- **Prepared At**: `2026-12-08T03:42:00Z`
- **Overall Readiness**: `READY_FOR_GATE_2`

---

## 1. Summary of Changes

1. **Redacted Raw Execution Trace Archiving (`AC-1`)**:
   - Upgraded `.agents/plugins/software-factory/hooks/post_tool_audit.py` to write secret-redacted, 16 KB-capped raw JSONL traces to `factory/runs/<run-id>/traces/events.jsonl` during active runs (including args, exit codes, and `timedOut` detection), with recursive redaction for nested args and prefixed env-var secrets (`DB_PASSWORD=`, `GITHUB_TOKEN=`, `OPENAI_API_KEY=`, `AWS_SECRET_ACCESS_KEY=`, `token=`, Bearer/PEM keys).
   - Added `factory/runs/*/traces/` to `.gitignore` and `scripts/install.ps1`.
   - Persisted per-round remediation diffs to `factory/runs/<run-id>/traces/round-<N>.diff` in `ship_feature.py`.
2. **Pre-Turn-1 Environment Bootstrapping Snapshot (`AC-2`)**:
   - Added stdlib `.agents/plugins/software-factory/skills/factory-stack-detect/scripts/snapshot_env.py` (`capture_env_snapshot`, `format_env_snapshot_text`) capturing OS/shell/Python versions, resolved toolchains, `PATH` command availability, boolean-only SDK env flags, git state, and bounded depth-2 directory tree (excluding noisy/cache dirs).
   - Added `--include-env` to `detect_stack.py` (with `detect_stack.ps1` delegating to Python 3 when available) and documented usage in `skills/factory-stack-detect/SKILL.md`.
   - Wired `ship_feature.py` to capture/reuse `factory/runs/<run-id>/env-snapshot.json` once per run and inject `[Environment Snapshot]` into Phase 1–3 prompts.
3. **Deterministic Runtime Contracts & Guards (`AC-3`, `AC-4`)**:
   - Upgraded `.agents/plugins/software-factory/hooks/stop_quality_gate.py` with `validate_verification_receipt()` enforcing JSON schema, UTF-8-BOM tolerance, strict integer `exitCode == 0`, `status == "pass"`, `specPath` parity against `gate1-approved.json`, and 100% `AC-1..N` coverage.
   - Wired deterministic pre-flight AC coverage verification (with 1 Architect repair pass before fail-fast), receipt contract validation (`VR-01`), and `inherit`-mode `owned_paths` snapshot auditing (excluding tool cache directories) into `ship_feature.py`.
   - Updated `skills/retro-synthesizer/references/routing-matrix.md` with a Deterministic-First Priority Rule.
4. **Hybrid Anti-Test-Tampering Audit (`AC-5`)**:
   - Added `audit_test_tampering()` to `ship_feature.py` (saved to `traces/test-diff-audit.json`): hard-blocks deleted pre-existing test files, `git mv` test-to-non-test renames, and newly added skip annotations unless explicitly authorized in the spec, while injecting modified pre-existing test assertion diffs into `factory_reviewer` prompts.
   - Added mandatory Test-Integrity & Anti-Tampering Audit checklist item to `agents/factory_reviewer.md`.
5. **Per-Run Efficiency Telemetry & Hang Policies (`AC-6`, `AC-7`)**:
   - Wired `ship_feature.py` to emit `factory/runs/<run-id>/metrics.json` (phase durations, tool/failure/timeout counts, remediation rounds, first-pass approval, models).
   - Extended `scripts/factory_stats.py` (with `scripts/factory_stats.ps1` delegating to Python) to aggregate `metrics.json` and `traces/events.jsonl` timeouts into an `efficiency` summary; updated `templates/release-packet.template.md` (workspace & plugin) and `factory/README.md`.
   - Documented Hang, Timeout & Non-Interactive Execution Policies in `skills/factory-qa-gate/SKILL.md` and `agents/factory_builder.md`.
   - Bumped `plugin.json` to `0.6.0`, updated `.agents/plugins/software-factory/README.md`, and expanded `tests/test_cross_platform.py`, `tests/test_workflows.py`, and `tests/test_plugin_and_hooks.ps1`.

---

## 2. Acceptance Criteria Traceability

| AC ID | Requirement | Verification Evidence (Test / Command) | Status |
| :--- | :--- | :--- | :--- |
| `AC-1` | Redacted 16 KB-capped raw traces & gitignore | `tests/test_cross_platform.py` (secret redaction incl. `token=`/`*_PASSWORD=`/nested args, 16 KB cap incl. 20 KB metadata, `timedOut`, `.gitignore`) | `PASS` |
| `AC-2` | Pre-Turn-1 environment bootstrapping snapshot | `tests/test_cross_platform.py`, `tests/test_plugin_and_hooks.ps1` (`snapshot_env.py`, `detect_stack.py --include-env`, `detect_stack.ps1 -IncludeEnv`), `tests/test_workflows.py` (`env-snapshot.json` & prompt injection) | `PASS` |
| `AC-3` | Strict receipt & pre-flight AC contracts | `tests/test_cross_platform.py` (`stop_quality_gate.py` non-zero/bool `exitCode`, forged `specPath`, missing AC, UTF-8 BOM pass), `tests/test_workflows.py` (AC repair + `VR-01` block) | `PASS` |
| `AC-4` | `inherit`-mode `owned_paths` guard | `tests/test_workflows.py` (`rogue.py` violation block, `.pytest_cache`/`.ruff_cache` exclusion, `./` normalization) | `PASS` |
| `AC-5` | Hybrid anti-test-tampering audit | `tests/test_workflows.py` (deleted test, newly added skips, assertion diffs, spec authorization, real temp Git repo `git mv` test->non-test block) | `PASS` |
| `AC-6` | Efficiency telemetry & hang/timeout policies | `tests/test_workflows.py` (`metrics.json`), `tests/test_cross_platform.py` & `tests/test_plugin_and_hooks.ps1` (`factory_stats.py`/`.ps1` `efficiency` block), updated skills/agents/templates | `PASS` |
| `AC-7` | Multi-OS suite, plugin hygiene & `v0.6.0` | `tests/run_all_tests.ps1` exit `0`, `validate_skills.py` (`7` skills, `0` warnings/violations), `check_rules_budget.py` (`15.35%`, `PASS`), `audit_skill_package.py` (`57` files, `0` blocking) | `PASS` |

---

## 3. Automated Verification Receipts

- **Full Verification Suite**: `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1` — `PASS` (exit `0`)
- **Python Workflow Suite**: `python -B tests/test_workflows.py` — `PASS` (exit `0`)
- **Cross-Platform Suite**: `python -B tests/test_cross_platform.py` — `PASS` (exit `0`)
- **Skill Linter / Rules Budget / Supply-Chain Audit**: `validate_skills.py` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.py` (`15.35%` of 20k budget, `PASS`), `audit_skill_package.py` (`57` files, `0` blocking) — `PASS` (exit `0`)
- **Receipt File**: `factory/runs/RUN-20261208-001/verification-passed.json`

---

## 4. Adversarial Review & Remediation Summary

- **Reviewer Verdict**: `APPROVED` (Remediation Rounds: `1`, Blocking Defects Remaining: `0`)
  - Round 1 caught and resolved 3 high-severity defects (`REV-01` secret redaction of `token=`/`*_PASSWORD=`/nested JSON, `REV-02` `git mv` test-to-non-test rename bypass in `audit_test_tampering`, `REV-03` `.pytest_cache`/cache dir false positives + `./` normalization in `inherit`-mode ownership guard) plus 2 medium advisories (`stop_quality_gate.py` UTF-8 BOM & forged `specPath` check; `ship_feature.py` inline receipt fallback hardening).
- **QA Verdict**: `APPROVED` (Blocking Defects Remaining: `0`)

---

## 5. Efficiency & Cost Telemetry

- **Source**: Executed via 4 parallel Wave 1 `factory_builder` subagents (`flash`), Wave 2 orchestrator hardening (`T-05`), Wave 3 verification tests (`T-06`), and stateful `factory_reviewer` (`pro`, 1 remediation round).
- **Remediation Rounds**: `1` (`firstPassApproved: false` due to adversarial review Round 1 catches; `0` test failures on final run)
- **Model Routing**: `builders=flash`, `reviewer=pro`, `coordinator=high-reasoning`
- **Rules & Skill Budget Impact**: `AGENTS.md` unchanged (`15.35%` utilization); skill catalog unchanged (`7` skills, `0` warnings).

---

## 6. Kaizen Lessons Captured

- **Raw Lessons File**: `factory/lessons/raw/RUN-20261208-001.jsonl` (`2` verified-fix process lessons captured from `REV-01` and `REV-02`/`REV-03`)
- **Triggered Retro Proposal**: `None` (raw lessons below threshold; eligible for next Kaizen retrospective)

---

## 7. Rollback Plan

- **Before merge**: Delete or reset branch `factory/spec-005-runtime-harness` (`git checkout main; git branch -D factory/spec-005-runtime-harness`).
- **After merge**: `git revert -m 1 <merge-commit-sha>` on `main` and re-run `.\scripts\install-plugin.ps1` to restore `v0.5.0` globally.

---

## 8. Gate 2 Approval Checklist

- [ ] Diff & changelog reviewed (note: `factory/specs/SPEC-006-regularized-kaizen-and-eval-harness.md` is an untracked draft spec — confirm whether to leave it untracked for the next branch or commit it with `SPEC-005`)
- [ ] Acceptance criteria & verification receipts verified (`AC-1`–`AC-7`)
- [ ] Approved to commit on `factory/spec-005-runtime-harness`, push branch, open PR (`gh pr create`), and sync `v0.6.0` globally via `.\scripts\install-plugin.ps1`
