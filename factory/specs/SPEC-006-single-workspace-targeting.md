# SPEC-006: Single-Workspace Targeting (Retire `projects/` Monorepo Layout)

- **Status**: `shipped`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-11`
- **Version Target**: `0.6.0` → `0.6.1`
- **Related Proposal**: `factory/proposals/retro-remove-projects-dir.md` (Section 3B)

---

## 1. Problem Statement

The Software Factory now operates as an installed Antigravity plugin against whatever repository/workspace is open (`target_project = "."`). The `projects/` monorepo directory has been removed from the workspace (`GlidePad` moved to its own repository; `md-link-doctor` relocated to `factory/examples/md-link-doctor/`), and Section 3A of `factory/proposals/retro-remove-projects-dir.md` updated all rules, skills, agents, templates, and READMEs.

However, the plugin's runtime Python workflows, hook heuristics, workspace installer, and test fixtures still contain `projects/` path assumptions and `is_nested_git_repo` special-casing:

1. **Workflows (`ship_feature.py`, `bug_triage_and_fix.py`, `quality_audit.py`)**: Still document `projects/my-app` examples, compute `is_nested_git_repo` (`target_project_path != workspace_root and (target_project_path / ".git").exists()`), and inject nested-repo `git -C` instructions into Architect, Builder, Reviewer, and Release prompts.
2. **Post-Tool Audit Hook (`hooks/post_tool_audit.py`)**: Line 341 still falls back to `elif rel_path.startswith("projects/") or rel_path == "projects": edited_project = True`, which is dead code once `projects/` is retired and should not mask workspace-root project tracking.
3. **Workspace Installer (`scripts/install.ps1`)**: Lines 145 and 157 still scaffold a `projects/` directory with `.gitkeep` when bootstrapping a standalone workspace.
4. **Tests & Manifest (`tests/`, `plugin.json`, `.agents/plugins/software-factory/README.md`)**: Test fixtures and assertions need to verify single-workspace targeting (`target_project="."`) end-to-end without `projects/`, and the plugin version should be bumped to `0.6.1`.

---

## 2. Target Users & Context

- **Users**: Developers and autonomous factory workflows running `software-factory` (`v0.6.1`) in any standalone repository workspace.
- **Environment**: Python 3.8+ (stdlib only), Windows PowerShell 5.1 / `pwsh`, GitHub Actions (`windows-latest`, `ubuntu-latest`, `macos-latest`).
- **Constraints**:
  - Preserve all safety invariants (`pre_tool_safety.py`, `post_tool_audit.py` secret redaction & `editedProject` detection, `stop_quality_gate.py` verification freshness, `ship_feature.py` `inherit`-mode `owned_paths` guard and `audit_test_tampering`).
  - Keep `target_project` defaulting to `"."` (workspace root) and preserve backwards-compatible optional `target_project` arg handling where callers or tests pass `"."` (or a subdirectory within a workspace), without `projects/` or nested-`.git` special-casing.

---

## 3. Scope

### In Scope
1. **Workflow Cleanup (`ship_feature.py`, `bug_triage_and_fix.py`, `quality_audit.py`)**:
   - Remove `is_nested_git_repo` detection and all nested-repo `git -C` prompt branches in `ship_feature.py` (line 142 and call sites at lines 1308–1316, 1439–1442, 1697–1700, 1972–1974) and `bug_triage_and_fix.py` (line 90 and call sites at lines 295–300, 360–361).
   - Update module docstrings and prompt text in `ship_feature.py`, `bug_triage_and_fix.py`, and `quality_audit.py` to default `target_project` to `"."` (workspace root) with zero `projects/` references.
   - Keep `snapshot_workspace_files`, `audit_inherit_ownership`, `audit_test_tampering`, and `capture_round_diff` operating cleanly on `workspace_root` (`target_rel="."`).
2. **Hook Cleanup (`hooks/post_tool_audit.py`)**:
   - Remove the `elif rel_path.startswith("projects/") or rel_path == "projects":` fallback at line 341 while preserving `is_factory_meta` exclusions (`factory/`, `.agents/`, `.git/`) and `editedProject` detection for workspace-root edits during active runs (and non-meta edits when `active_run_id` is set or `norm_active_target` is `"."` / empty).
   - Verify `pre_tool_safety.py` / `stop_quality_gate.py` continue to protect workspace-root paths and `owned_paths` identically.
3. **Installer Cleanup (`scripts/install.ps1`)**:
   - Remove `"projects"` from `$factorySubdirs` (line 145) and update the verification log message at line 157 (`[OK] Verified factory/ backlog and Kaizen ledger directories`).
4. **Tests & Version Bump (`tests/`, `plugin.json`, `.agents/plugins/software-factory/README.md`)**:
   - Update any test fixtures or assertions in `tests/` that reference `projects/`.
   - Add a regression test in `tests/test_workflows.py` (and/or `tests/test_cross_platform.py`) verifying `target_project="."` works end-to-end across `ship_feature.py` / `post_tool_audit.py` without `projects/` or `is_nested_git_repo`.
   - Bump `.agents/plugins/software-factory/plugin.json` `version` from `0.6.0` to `0.6.1` and update `.agents/plugins/software-factory/README.md`.

### Non-Goals (Explicitly Out of Scope)
- **SPEC-007 / v0.7.0 scope**: Upgrading `kaizen_retro.py`, `eval_skills.py`, `trigger-suite.json`, or `lesson.schema.json` (`model_tier` / regularized Kaizen / multi-tier evals).
- Re-introducing multi-project monorepo or nested `.git` submodule support.
- Adding new top-level skills or third-party dependencies.

---

## 4. Acceptance Criteria

- **AC-1 (Zero `projects/` Code References)**: Searching `.agents/plugins/software-factory/workflows/`, `.agents/plugins/software-factory/hooks/`, `scripts/install.ps1`, and `tests/` for `projects/` or `is_nested_git_repo` returns zero matches (excluding historical comments/docs explicitly stating `projects/` is retired, if any).
- **AC-2 (Single-Workspace Workflow Default)**: `ship_feature.py`, `bug_triage_and_fix.py`, and `quality_audit.py` default `target_project` to `"."` and execute their phase/prompt/audit logic cleanly without nested-`.git` branching.
- **AC-3 (Hook & Ownership Guard Integrity)**: `post_tool_audit.py` sets `editedProject: true` for non-meta workspace edits when `targetProject` is `"."` (or empty) without relying on `projects/`, while `is_factory_meta` exclusions (`factory/`, `.agents/`, `.git/`) and `ship_feature.py` `audit_inherit_ownership` / `audit_test_tampering` guards remain intact.
- **AC-4 (Installer Cleanliness)**: `scripts/install.ps1 -Mode Workspace` does not create a `projects/` directory or `projects/.gitkeep`, and exits `0`.
- **AC-5 (Full Verification Suite & Regression Test)**: All existing CI test suites pass (`powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`, `python3 -B tests/test_workflows.py`, `python3 -B tests/test_cross_platform.py`), including a new regression test verifying `target_project="."` end-to-end.
- **AC-6 (Version Bump)**: `.agents/plugins/software-factory/plugin.json` reports `"version": "0.6.1"` and `.agents/plugins/software-factory/README.md` reflects `v0.6.1`.

---

## 5. Technical Design & Task Breakdown

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Remove `projects/` and `is_nested_git_repo` from workflows | `.agents/plugins/software-factory/workflows/ship_feature.py`, `.agents/plugins/software-factory/workflows/bug_triage_and_fix.py`, `.agents/plugins/software-factory/workflows/quality_audit.py` | — |
| 1 | `T-02` | Clean up `post_tool_audit.py` and `scripts/install.ps1` | `.agents/plugins/software-factory/hooks/post_tool_audit.py`, `scripts/install.ps1` | — |
| 2 | `T-03` | Update tests, add `target_project="."` regression test, bump `0.6.1` | `tests/`, `.agents/plugins/software-factory/plugin.json`, `.agents/plugins/software-factory/README.md` | `T-01`, `T-02` |

---

## 6. Open Questions (Resolved for Gate 1)

- [x] **Backwards compatibility for `target_project` argument**: Keep optional `target_project` argument defaulting to `"."` in workflow `Args` so existing callers/tests passing `target_project="."` continue to work without breaking signatures. *(Recommended)*
- [x] **Version target**: Release as patch version `0.6.1` (`SPEC-006`), keeping Regularized Kaizen & Eval Harness cleanly scoped to `SPEC-007` (`v0.7.0`). *(Recommended)*
