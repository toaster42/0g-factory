# Gate 2 Release Packet — `RUN-20261204-001` (`SPEC-003`)

- **Spec**: `factory/specs/SPEC-003-factory-v04-hardening-and-telemetry.md`
- **Branch**: `factory/spec-003-v04-hardening`
- **Plugin Version**: `0.3.0` → `0.4.0`
- **Issues Addressed**: `Closes #4`, `Closes #5`, `Closes #6`, `Closes #7`, `Closes #10`
- **Verification Receipt**: `factory/runs/RUN-20261204-001/verification-passed.json` (`qaApproved: true`, `reviewerApproved: true`)

## Summary of Changes

1. **Tracked Verification Suite & GitHub Actions CI (`#4`)**:
   - Added `tests/run_all_tests.ps1`, `tests/test_plugin_and_hooks.ps1`, `tests/test_workflows.py`, and `.github/workflows/ci.yml` (`windows-latest`).
2. **One-Shot Kaizen Reminder Deduplication (`#5`)**:
   - Updated `.agents/plugins/software-factory/hooks/stop_quality_gate.ps1` with `.kaizen-reminded-<safeConv>.json` (`acknowledgedCount`) so reminders fire once per failure burst and re-arm only on new failures.
   - Added `factory/runs/.kaizen-reminded-*.json` to `.gitignore` and `scripts/install.ps1`.
3. **Global-vs-Repo Version Sync Warning & SVG Logo (`#6`)**:
   - Updated `.agents/plugins/software-factory/hooks/session_start.ps1` to warn when workspace and global plugin versions diverge.
   - Added `.agents/plugins/software-factory/assets/logo.svg` (`viewBox="0 0 128 128"`), wired `"logo": "assets/logo.svg"` and bumped `version` to `"0.4.0"` in `plugin.json`.
4. **Deterministic Gate 1 Spec Linter & Stamper (`#7`)**:
   - Added `.agents/plugins/software-factory/skills/factory-intake/scripts/approve_gate1.ps1` (`-ValidateOnly` lint mode + `gate1-approved.json` SHA-256 stamper) and updated `skills/factory-intake/SKILL.md`.
5. **Cross-Run Telemetry Metrics & Dead-Skill Summary (`#10`)**:
   - Added `scripts/factory_stats.ps1` (console + `-Json`) aggregating run verification, remediation rounds, tool failures, and local+global `skillLoaded` telemetry; documented in `factory/README.md`.

## Verification Evidence

- `tests/run_all_tests.ps1`: **PASS** (exit `0`) — 26 PowerShell assertions + 5 Python workflow `ast.parse` checks + schema/140-query trigger-suite check + mocked `ship_feature.py` checkpoint/resume test.
- `approve_gate1.ps1 -ValidateOnly` on `SPEC-003`: **PASS** (exit `0`, `AC-1..AC-7`, 0 open questions).
- `scripts/factory_stats.ps1` & `-Json`: **PASS** (exit `0`).
- `scripts/install-plugin.ps1`: **PASS** (exit `0`, synced `v0.4.0` globally).

## Gate 2 Decision

Awaiting explicit human approval to commit on `factory/spec-003-v04-hardening`, push to `origin`, and open a Pull Request targeting `main`.
