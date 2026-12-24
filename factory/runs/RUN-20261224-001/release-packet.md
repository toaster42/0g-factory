# Gate 2 Release Packet: RUN-20261224-001

- **Spec**: `factory/specs/SPEC-011-pretool-hardening-and-hygiene.md` (`specSha256: 218a87d765c54926c8b43b77e2b6435820acea5b67a1e4203f962fcebc95d5a8`)
- **Target Project**: `.` (`0G Factory` & bundled `0g-factory` plugin `v0.9.2` → `v0.10.0`)
- **Branch / Base**: `kaizen/retro-and-spec-011` (retro + Gate 1 committed at `80e5b87`; `SPEC-011` changes uncommitted in working tree)
- **Prepared At**: `2026-12-24T08:20:30Z`
- **Overall Readiness**: `READY_FOR_GATE_2`

## 1. Summary of Changes

Hardens `PreToolUse` and `ship_feature.py` for secret-read protection, `--no-verify` blocking, fail-closed wrapper recursion (`depth > 3`), builder-wave protection, extended anti-tampering checks, rewrite-ratio warnings, the `factory_builder.md` honest-abort clause, and deferred monorepo hygiene cleanup.

- **Secret-read & hook hard-deny guards (`hooks.json`, `pre_tool_safety.{py,ps1}`)**:
  - Added `PreToolUse` matcher for `read_file|view_file|grep_search`.
  - Blocks secret/credential files (`.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa*`, `id_ed25519*`, `id_dsa*`, `credentials.json`, `service-account*.json`, `.npmrc`, `.pypirc`, `.netrc`, `.git-credentials`, `.ssh/*` except `*.pub`) on both read/search tools and shell read commands, while allowing `.env.example`, `.env.sample`, and `.env.template` (`OQ-1`).
  - Blocks `git commit --no-verify` and short-flag `-n` (skipping `-m`/`-F`/`-C`/`-c`/`-t`/`-S` flag values so `-n` in commit messages stays allowed).
  - Changed wrapper recursion `depth > 3` to fail closed (`wrapper_depth_exceeded` → `deny`), closing the `L-20261219-c0adeb` residual caveat.
  - Kept `is_grant_tamper_command` untouched (no `gh pr create --body` exemption).
- **Builder-wave protection, anti-tampering & honest abort (`pre_tool_safety.{py,ps1}`, `ship_feature.py`, `factory_builder.md`)**:
  - When `FACTORY_WAVE_ROLE=builder` (`OQ-3`), denies edits/writes to `.github/workflows/*` and acceptance tests (`tests/acceptance/*`, `test_acceptance*`) while allowing ordinary unit tests and non-builder edits.
  - Extended `ship_feature.py` `audit_test_tampering` with `TEST_TAMPER_EXTRA_PATTERNS` (`snapshot_regeneration`, `early_exit_zero`, `tautological_eq`, `self_mock_override`) and fixed `is_test_file_path` to ignore `NOISY_SNAPSHOT_DIRS` (`__pycache__`, `.pytest_cache`, `node_modules`, etc.).
  - Added non-blocking `check_rewrite_ratio_warnings()` (`>= 70%` lines replaced on existing files `>= 40` lines, `OQ-2`).
  - Added concise **Honest Abort Clause** to `factory_builder.md`.
- **Hygiene, version bump (`v0.10.0`) & tests**:
  - Cleaned the 4 stale `projects/` / `GlidePad` references carried over from `retro-RUN-20261217-001.md` (`check_rules_budget.ps1`, `single-agent-mode.md`, `swarm-playbook.md`, `scripts/install-android-studio.ps1`).
  - Synced `plugin.json` (`0.10.0`), `ship_feature.py` fallback, `README.md`, `.agents/plugins/0g-factory/README.md`, `docs/index.html`, and `factory/knowledge/ROADMAP.md` (`SPEC-012+`).
  - Added `SPEC-011` regression tests to `tests/test_plugin_and_hooks.ps1`, `tests/test_cross_platform.py`, and `tests/test_workflows.py`; made `test_spec010_repo_maintainer_contracts` read `plugin.json["version"]` dynamically.

## 2. Acceptance Criteria Traceability

| AC ID | Requirement | Verification Evidence | Status |
| :--- | :--- | :--- | :--- |
| `AC-1` | Secret-read guards (tools + shell, allow templates) | `test_plugin_and_hooks.ps1` §8 & `test_cross_platform.py` PASS | `PASS` |
| `AC-2` | `--no-verify` / `-n` & fail-closed wrapper depth | `test_plugin_and_hooks.ps1` §8 & `test_cross_platform.py` PASS | `PASS` |
| `AC-3` | Builder-wave protection & anti-tampering extensions | `test_plugin_and_hooks.ps1` §8, `test_cross_platform.py` & `test_workflows.py` PASS | `PASS` |
| `AC-4` | Edit-scope rewrite-ratio warning & honest abort | `test_workflows.py` (`check_rewrite_ratio_warnings` & `factory_builder.md`) PASS | `PASS` |
| `AC-5` | `is_grant_tamper_command` unchanged | All `SPEC-010` PS1 & Python grant/anti-tamper tests PASS | `PASS` |
| `AC-6` | 4 hygiene edits, `ROADMAP.md`, `v0.10.0` doc sync | `test_workflows.py` & `check_rules_budget.ps1` (`0` bytes `AGENTS.md` diff) PASS | `PASS` |
| `AC-7` | Full verification suite | PS1 suite, `test_workflows.py`, `test_cross_platform.py` ALL PASS (exit `0`) | `PASS` |

## 3. Automated Verification Receipts

- **Skill Linter**: `validate_skills.ps1` — `PASS` (`8` skills, `0` warnings, `0` violations)
- **Rules Budget**: `check_rules_budget.ps1` — `PASS` (`8.24% < 50%`, `0` violations)
- **Supply-Chain Audit**: `audit_skill_package.ps1` — `PASS` (`66` files scanned, `0` blocking findings)
- **Hook & Plugin Suite**: `test_plugin_and_hooks.ps1` §§1–8 — `PASS`
- **Workflow Suite**: `python -B tests/test_workflows.py` — `PASS` (exit `0`)
- **Cross-Platform Suite**: `python -B tests/test_cross_platform.py` — `PASS` (exit `0`)
- **Receipt File**: `factory/runs/RUN-20261224-001/verification-passed.json`

## 4. Patch Risk & Rollback

- **Patch Risk**: `medium` (updates primary `PreToolUse` safety gate and `ship_feature.py` anti-tampering logic; full PS 5.1 and Python regression suites pass).
- **Rollback**: `git revert <commit>` to restore `v0.9.2` hooks and docs.

## 5. Gate 2 Approval Checklist

- [ ] Diff & changelog reviewed
- [ ] Acceptance criteria (`AC-1..AC-7`) & verification receipts verified
- [ ] Approved to reconcile `SPEC-011` → `shipped`, commit on `kaizen/retro-and-spec-011`, push, and open a PR (`gh pr create`)
