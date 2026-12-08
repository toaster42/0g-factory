# Gate 2 Release Packet: `RUN-20261208-002` (`SPEC-006`)

- **Spec**: `factory/specs/SPEC-006-regularized-kaizen-and-eval-harness.md`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Branch / Commit Range**: `factory/spec-006-regularized-kaizen` (`e48cfd9..working-tree`, 20 modified files + new `check_proposal_regularization.py`, +1,963 / -246 lines)
- **Plugin Version**: `0.6.0` → `0.7.0`
- **Prepared At**: `2026-12-08T04:42:00Z`
- **Overall Readiness**: `READY_FOR_GATE_2`

---

## 1. Summary of Changes

1. **Model-Tier & Trace-Ref Telemetry (`AC-1`)**:
   - Added optional `model_tier` (`flash_lite | flash | pro | inherit | unknown`) and `trace_ref` fields to both `lesson.schema.json` templates (byte-for-byte parity), `append_lesson.py` (`--model-tier`, `--trace-ref`), `append_lesson.ps1` (Python 3 delegation + PowerShell fallback), and `skills/record-lesson/SKILL.md`.
   - Updated `hooks/post_tool_audit.py` to capture `modelTier` (from payload or `.active_run`) in `audit.jsonl` and `traces/events.jsonl`.
   - Updated `workflows/ship_feature.py`'s `harvest_lessons()` to stamp `model_tier` and `trace_ref` across Architect, Builder, Reviewer, QA, Visual QA, and Release Manager turns.
2. **Strict 3-Way Eval Split Hygiene (`AC-2`)**:
   - Upgraded both `trigger-suite.json` files to `schema_version: "2.0"` (`196` queries across all 7 skills: preserved `140` `train`/`val` queries + added `56` disjoint, balanced, locked `"test"` holdout queries with `split_policy`).
3. **Hardened Multi-Tier, Cost-Aware, External-Verifier `eval_skills.py` (`AC-3`)**:
   - Extended `VALID_SPLITS` to `{"train", "val", "test", "all"}`, added full-catalog F1 regression floor enforcement (`evaluate_regression_floor`, default `0.85`), and switched Phase 0 static gate to cross-platform Python helpers via `_resolve_python_exe()`.
   - Refactored `mode="paired"` to run each candidate arm in an isolated Git `share` worktree on a strictly workflow-owned branch (`eval/<run_id>/<tid>/<tier>/<arm>`), audit diffs with `--no-renames` against protected harness files (`eval_skills.py`, `trigger-suite.json`), verify `assertion_command` externally inside a detached temporary `git worktree` (or non-Git per-arm sandbox), and safely clean up only prefix-matched eval branches.
   - Added `classify_pareto()` (`pareto_win`, `quality_up_cost_up`, `zero_lift_cost_bloat`, `neutral`, `regression`), `verifier_disconnect` reporting, and `detect_asymmetric_trigger_transfer()` / `detect_asymmetric_paired_transfer()` across `eval_models` (`["flash", "pro"]`).
4. **Regularized Kaizen Critic, Negative Memory, Raw-Trace Mining & Structural Pruning (`AC-4`, `AC-5`, `AC-6`)**:
   - Added stdlib `.agents/plugins/software-factory/skills/retro-synthesizer/scripts/check_proposal_regularization.py` enforcing atomic edit caps (`--max-edits 3`), a `scope: process` leakage critic (forward/backslash `projects/` paths, `GlidePad`/`md-link-doctor`, host user paths, plugin-relative paths), and completeness checks (lesson/trace refs, allowed `Module` tags, `Pareto Cost Justification`, and `Candidates to Prune / Simplify`).
   - Upgraded `workflows/kaizen_retro.py` to ingest `rejected`/`rolled_back` proposals as Negative Memory, resolve `SPEC-005` raw traces (`events.jsonl`, `round-*.diff`, `test-diff-audit.json`) and `metrics.json`, audit zero-load pruning candidates from local + global telemetry, summarize `model_tier` distributions, and enforce `regularization_status` in `PROPOSAL_SCHEMA`.
   - Updated both `promotion-proposal.template.md` files (byte-for-byte parity), `skills/retro-synthesizer/SKILL.md`, `agents/factory_process_improver.md`, `skills/factory-orchestrator/SKILL.md` (model-tier transfer & lean escalation guidance), `plugin.json` (`0.7.0`), `.agents/plugins/software-factory/README.md`, and expanded `tests/test_cross_platform.py` & `tests/test_workflows.py`.

---

## 2. Acceptance Criteria Traceability

| AC ID | Requirement | Verification Evidence (Test / Command) | Status |
| :--- | :--- | :--- | :--- |
| `AC-1` | Model-tier & trace-ref telemetry | `tests/test_workflows.py` (schema parity + `ship_feature.py` `harvest_lessons()` tagging), `tests/test_cross_platform.py` (`append_lesson.py`, `post_tool_audit.py` `modelTier`) | `PASS` |
| `AC-2` | 3-way `trigger-suite.json` v2.0 | `tests/test_workflows.py` (196 balanced queries across `train`/`val`/`test` for all 7 skills, 0 dup IDs/queries, byte-for-byte parity) | `PASS` |
| `AC-3` | External verifier, Pareto cost & multi-tier transfer | `tests/test_workflows.py` (real temp Git worktree paired eval, `verifier_disconnect`, `git mv` tampering hard-reject, `protected-branch` preservation, `classify_pareto`, `split="test"` regression floor, asymmetric transfer) | `PASS` |
| `AC-4` | Proposal regularization & leakage critic | `tests/test_cross_platform.py` (`check_proposal_regularization.py` PASS on compliant proposal; FAIL on 4+ edits, `projects/GlidePad`, `projects\win-app`, `C:/Users/...`, plugin-relative `skills/` in mixed proposal, missing Pareto/Prune sections) | `PASS` |
| `AC-5` | Regularized raw-trace `kaizen_retro.py` | `tests/test_workflows.py` (Negative Memory parsing, `events.jsonl`/`round-1.diff`/`metrics.json` trace locator, zero-load pruning candidates, `regularization_status` schema) | `PASS` |
| `AC-6` | Multi-OS suite, plugin hygiene & `v0.7.0` | `tests/run_all_tests.ps1` exit `0`, `validate_skills.py` (`7` skills, `0` warnings/violations), `check_rules_budget.py` (`15.35%`, `PASS`), `audit_skill_package.py` (`58` files, `0` blocking) | `PASS` |

---

## 3. Automated Verification Receipts

- **Full Verification Suite**: `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1` — `PASS` (exit `0`)
- **Python Workflow Suite**: `python -B tests/test_workflows.py` — `PASS` (exit `0`)
- **Cross-Platform Suite**: `python -B tests/test_cross_platform.py` — `PASS` (exit `0`)
- **Skill Linter / Rules Budget / Supply-Chain Audit**: `validate_skills.py` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.py` (`15.35%`, `PASS`), `audit_skill_package.py` (`58` files, `0` blocking) — `PASS` (exit `0`)
- **Receipt File**: `factory/runs/RUN-20261208-002/verification-passed.json`

---

## 4. Adversarial Review & Remediation Summary

- **Reviewer Verdict**: `APPROVED` (Remediation Rounds: `2`, Blocking Defects Remaining: `0`)
  - Round 1 caught and resolved `REV-01` (per-arm isolated Git worktree / sandbox external verification in `eval_skills.py`) and `ADV-01`–`ADV-05` (backslash/plugin-relative leakage paths & direct Section 4 requirement in `check_proposal_regularization.py`; complete `model_tier`/`trace_ref` tagging in `ship_feature.py`).
  - Round 2 caught and resolved `REV-02` (never trusting untrusted candidate `branch_or_commit` for checkout or `git branch -D`; strictly prefix-gated workflow-owned eval branches), `ADV-08` (`--no-renames` tampering detection), and `ADV-09` (`_resolve_python_exe()` avoiding Windows Store `python3` alias stubs).
- **QA Verdict**: `APPROVED` (Blocking Defects Remaining: `0`)

---

## 5. Efficiency & Cost Telemetry

- **Source**: Executed via 3 parallel Wave 1 `factory_builder` subagents (`flash`), parallel Wave 2 (`T-04` `pro` builder + `T-05`), Wave 3 tests, and stateful `factory_reviewer` (`pro`, 2 remediation rounds).
- **Rules & Skill Budget Impact**: `AGENTS.md` unchanged (`15.35%` utilization); skill catalog unchanged (`7` skills, `0` warnings).

---

## 6. Kaizen Lessons Captured

- **Raw Lessons File**: `factory/lessons/raw/RUN-20261208-002.jsonl` (`2` verified-fix process lessons from `REV-01` and `ADV-01`/`ADV-02`; total unclustered raw lessons now eligible for a future Kaizen retrospective)
- **Triggered Retro Proposal**: `None`

---

## 7. Rollback Plan

- **Before merge**: Delete or reset branch `factory/spec-006-regularized-kaizen` (`git checkout main; git branch -D factory/spec-006-regularized-kaizen`).
- **After merge**: `git revert -m 1 <merge-commit-sha>` on `main` and re-run `.\scripts\install-plugin.ps1` to restore `v0.6.0` globally.

---

## 8. Gate 2 Approval Checklist

- [ ] Diff & changelog reviewed
- [ ] Acceptance criteria & verification receipts verified (`AC-1`–`AC-6`)
- [ ] Approved to commit on `factory/spec-006-regularized-kaizen`, push branch, open PR (`gh pr create`), and sync `v0.7.0` globally via `.\scripts\install-plugin.ps1`
