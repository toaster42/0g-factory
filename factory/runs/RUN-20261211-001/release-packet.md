# Gate 2 Release Packet: RUN-20261211-001

- **Spec**: `factory/specs/SPEC-006-single-workspace-targeting.md`
- **Target Project**: `.`
- **Branch / Commit Range**: `docs/0g-factory-branding` (`b2a1c84..7e20df4`)
- **Prepared At**: `2026-12-11T19:35:14Z`
- **Overall Readiness**: `READY_FOR_GATE_2`

## 1. Summary of Changes

This release delivers **SPEC-006: Single-Workspace Targeting**, retiring the legacy `projects/` monorepo layout and `is_nested_git_repo` heuristic across the Software Factory plugin and repository:
- **Workflows**: Removed `is_nested_git_repo` detection and nested-repo `git -C` prompt branches from `ship_feature.py`, `bug_triage_and_fix.py`, and `quality_audit.py`. All workflows now cleanly default `target_project` to `"."` (workspace root) while retaining robust snapshot, ownership guard, and test-tampering checks.
- **Hooks**: Cleaned up `.agents/plugins/software-factory/hooks/post_tool_audit.py` by removing the retired `projects/` fallback while preserving `is_factory_meta` exclusions (`factory/`, `.agents/`, `.git/`) and correct dot-prefix path normalization.
- **Installer**: Updated `scripts/install.ps1` to omit bootstrapping the legacy `projects/` directory.
- **Tests & Manifest**: Added comprehensive regression tests in `tests/test_workflows.py`, `tests/test_cross_platform.py`, and `tests/test_plugin_and_hooks.ps1` verifying single-workspace targeting and path normalization. Bumped plugin version from `0.6.0` to `0.6.1` in `.agents/plugins/software-factory/plugin.json` and README.md.

## 2. Acceptance Criteria Traceability

| AC ID | Requirement | Verification Evidence (Test / Command) | Status |
| :--- | :--- | :--- | :--- |
| `AC-1` | Zero `projects/` code references in workflows, hooks, installer, tests | `powershell -Command "Select-String -Path .agents/plugins/software-factory/workflows/*.py, .agents/plugins/software-factory/hooks/*.py, scripts/install.ps1, tests/*.py, tests/*.ps1 -Pattern 'projects/'"` -> 0 matches | `PASS` |
| `AC-2` | Single-workspace workflow default (`target_project="."`) | `python3 -B tests/test_workflows.py` (10/10 PASS) | `PASS` |
| `AC-3` | Hook & ownership guard integrity (`post_tool_audit.py`, `is_factory_meta`, path normalization) | `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/test_plugin_and_hooks.ps1` (PASS) | `PASS` |
| `AC-4` | Installer cleanliness (`scripts/install.ps1 -Mode Workspace` omits `projects/`) | Code review & workflow verification | `PASS` |
| `AC-5` | Full verification suite & regression test (`test_all_tests.ps1`, `test_workflows.py`, `test_cross_platform.py`) | `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1` (exit code 0) | `PASS` |
| `AC-6` | Version bump (`0.6.0` -> `0.6.1` in `plugin.json` & `README.md`) | Verified via `git diff` and manifest inspection | `PASS` |

## 3. Automated Verification Receipts

- **Build / Static Analysis**: `python3 -B -m py_compile .agents/plugins/software-factory/workflows/*.py .agents/plugins/software-factory/hooks/*.py` — `PASS`
- **Lint / Plugin Audit**: `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File .agents/plugins/software-factory/scripts/audit_skill_package.ps1` (57 files scanned) — `PASS (0 blocking findings)`
- **Test Suite**: `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1` — `PASS (Exit 0; test_plugin_and_hooks.ps1 PASS, test_workflows.py 10/10 PASS, test_cross_platform.py 3 PASS / 1 expected Windows SKIP)`
- **Receipt File**: `factory/runs/RUN-20261211-001/verification-passed.json` (Validated via `stop_quality_gate.py::validate_verification_receipt` -> `VALID: True, ERRORS: []`)

## 4. Adversarial Review & Remediation Summary

- **Reviewer Verdict**: `APPROVED` (Rounds: `0`, Blocking Defects Remaining: `0`, Advisory notes on secondary docs/scripts handled or deferred to SPEC-007).
- **QA Verdict**: `APPROVED` (Rounds: `0`, Blocking Defects Remaining: `0`).
- **Visual QA Verdict**: `APPROVED` (Visual QA disabled, `visual_qa=False`).

## 5. Efficiency & Cost Telemetry

- **Metrics File**: `factory/runs/RUN-20261211-001/metrics.json`

| Metric | Value |
| :--- | :--- |
| **Total Duration** | `1109.02s` |
| **Phase Durations** | Architect: `194.21s`, Waves: `737.92s`, Verify: `170.18s`, Remediation: `0.0s` |
| **Tool Calls / Failures** | `65` total / `1` failed |
| **Timeout Events** | `0` |
| **Remediation Rounds** | `0` |
| **First-Pass Approval** | `true` |
| **Model Routing** | Architect: `pro`, Builder: `flash`, Fix/Escalation: `pro`, Reviewer: `pro`, QA: `flash`, Visual QA: `pro`, Release: `flash_lite`, Retro: `pro` |

## 6. Kaizen Lessons Captured

- **Raw Lessons File**: `factory/lessons/raw/RUN-20261211-001.jsonl` (`1` high-signal lesson captured on scope-wide deprecation hygiene)
- **Triggered Retro Proposal**: `factory/proposals/retro-20261211-190003.md`

## 7. Rollback Plan

If an issue surfaces post-merge:
1. Revert the commit range on `main`/`master` via `git revert`.
2. Re-install the previous plugin version (`0.6.0`) using `scripts/install-plugin.ps1`.

## 8. Gate 2 Approval Checklist

- [x] Diff & changelog reviewed (`git diff --stat`)
- [x] Acceptance criteria & verification receipts verified (`verification-passed.json`, `run_all_tests.ps1`)
- [ ] Approved to push branch / open PR (`gh pr create`) / tag release (Waiting for Human Gate 2 approval)
