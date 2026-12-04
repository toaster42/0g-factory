# Gate 2 Release Packet — `RUN-20261204-002` (`SPEC-004`)

- **Spec**: `factory/specs/SPEC-004-cross-platform-python-parity.md`
- **Branch**: `factory/spec-004-cross-platform`
- **Plugin Version**: `0.4.0` → `0.5.0`
- **Issue Addressed**: Closes #11
- **Verification Receipt**: `factory/runs/RUN-20261204-002/verification-passed.json` (`qaApproved: true`, `reviewerApproved: true`)

## Summary of Changes

1. **Cross-Platform Python Hooks & `hooks.json` (`#11`)**:
   - Added stdlib Python 3 ports: `session_start.py`, `pre_tool_safety.py`, `post_tool_audit.py`, and `stop_quality_gate.py` under `.agents/plugins/software-factory/hooks/`.
   - Updated `.agents/plugins/software-factory/hooks.json` to run `python3 ./hooks/<name>.py || python ./hooks/<name>.py` across Windows, macOS, and Linux without `powershell` or `nul` side effects.
2. **Cross-Platform Python Skill Helpers & Stats (`#11`)**:
   - Added stdlib Python 3 ports alongside existing `.ps1` scripts: `approve_gate1.py`, `audit_skill_package.py`, `detect_stack.py`, `append_lesson.py`, `check_rules_budget.py`, `validate_skills.py`, and `scripts/factory_stats.py`.
   - Bumped `.agents/plugins/software-factory/plugin.json` to `0.5.0` and updated `.agents/plugins/software-factory/README.md` + `factory/README.md`.
3. **Cross-Platform Tests & Multi-OS CI Matrix (`#11`)**:
   - Added `tests/test_cross_platform.py` and wired it into `tests/run_all_tests.ps1`.
   - Expanded `.github/workflows/ci.yml` to `windows-latest`, `ubuntu-latest`, and `macos-latest`.

## Verification Evidence

- `tests/run_all_tests.ps1`: **PASS** (exit `0`) — PowerShell plugin/hook suite + Python workflow suite + `tests/test_cross_platform.py`.
- `scripts/install-plugin.ps1`: **PASS** (exit `0`) — synced `v0.5.0` globally.

## Gate 2 Decision

Awaiting explicit human approval to commit on `factory/spec-004-cross-platform`, push to `origin`, and open a Pull Request targeting `main`.
