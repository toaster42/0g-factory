# Gate 2 Release Packet: RUN-20261219-002

- **Spec**: `factory/specs/SPEC-010-repo-maintainer-and-scoped-elevation-grants.md` (`specSha256: 022206bf985a4133780d85fcdf0b8554aa1ea2312d85bdea2fc528164a420116`)
- **Target Project**: `.` (`0G Factory` & bundled `0g-factory` plugin `v0.9.1` → `v0.9.2`)
- **Branch / Commit Range**: Working tree (uncommitted; no push/PR made yet)
- **Prepared At**: `2026-12-19T21:34:30Z`
- **Overall Readiness**: `READY_FOR_GATE_2`

## 1. Summary of Changes

Adds the `repo-maintainer` skill and `factory_repo_maintainer` subagent for routine git/`gh` hygiene, paired with **Option B: scoped, short-lived, single-use human elevation grants** stored outside the workspace (`%LOCALAPPDATA%\0g-factory\grants\` on Windows; `${XDG_STATE_HOME:-~/.local/state}/0g-factory/grants/` on POSIX).

- **New skill & agent (`7` → `8` skills, `7` → `8` agents)**:
  - `.agents/plugins/0g-factory/skills/repo-maintainer/SKILL.md`
  - `.agents/plugins/0g-factory/agents/factory_repo_maintainer.md`
  - `.agents/plugins/0g-factory/skills/repo-maintainer/scripts/grant_repo_elevation.{ps1,py}` (schema v1, TTL default `15` min / cap `60` min, `confirmMode` default `force_ask`, `allow_abbrev=False`, mutually exclusive CLI modes, tombstone-before-delete revoke, POSIX `0700`/`0600`, `audit.jsonl`).
- **Hardened tokenizer-based `PreToolUse` safety hooks (PS 5.1 & Python parity)**:
  - `.agents/plugins/0g-factory/hooks/pre_tool_safety.{ps1,py}` upgraded from regex prefix matching to quote-aware segment splitting + recursive shell-wrapper unwrapping (`cmd /c`, `cmd /d /c`, `powershell -Command`, `pwsh -c`, `bash -c`, `env -i`, `sudo -u`; `depth <= 3`).
  - Unconditional anti-tamper guards: blocks direct writes/access to `0g-factory/grants` (including ancestor NTFS junction resolution on Windows and macOS case-folding), self-minting `grant_repo_elevation.{ps1,py}` (strict non-compound allowlist for benign `git status|diff|log|show|add|blame|ls-files|rev-parse` with only `-C`/`--no-pager`, or `Select-String`/`rg`/`grep`), and PowerShell encoded commands (`-e`/`-en`/`-ec`/`-enc*` including colon syntax).
  - Atomic single-use grant consumption (`O_CREAT|O_EXCL` / `FileMode.CreateNew` marker in `consumed/<nonce>.used` + `.consumed` rename), strict quote/escape parsing, ASCII PR digits, `GH_REPO` check, case-sensitive `dst_ref`, max-TTL & post-dated `issuedAtUtc` checks, and `grant_consumed` / `grant_denied` audit logging.
- **Version bump (`v0.9.2`), docs & tests**:
  - Updated `plugin.json`, `.agents/plugins/0g-factory/README.md`, root `README.md`, `docs/index.html`, `factory-release/SKILL.md`, `factory_release_manager.md`, `factory/knowledge/ROADMAP.md` (bumping **Now** from `SPEC-010+` → `SPEC-011+`), and `ship_feature.py` fallback (`"0.9.1"` → `"0.9.2"`).
  - Updated `tests/test_plugin_and_hooks.ps1`, `tests/test_cross_platform.py`, and `tests/test_workflows.py` (dynamic version/zero-load counts + full Option B, wrapper, and real NTFS junction regression tests).

## 2. Acceptance Criteria Traceability

| AC ID | Requirement | Verification Evidence (Test / Command) | Status |
| :--- | :--- | :--- | :--- |
| `AC-1` | `repo-maintainer` skill & agent | `validate_skills.ps1` (`8` skills, `0` warnings, `0` violations) & `validate_skills.py` PASS | `PASS` |
| `AC-2` | Human-run grant helper parity (`PS1` + `Py`) | `test_plugin_and_hooks.ps1` §7 & `test_cross_platform.py` `test_spec010_elevation_grants_and_anti_tamper` PASS | `PASS` |
| `AC-3` | Anti-tamper & non-grantable hard denies | Write/shell/junction/self-mint/encoded-PS/quoted-wrapper/force/clean regressions PASS in PS1 & Py | `PASS` |
| `AC-4` | Scoped grant matching & compound rejection | Quote-escape, Unicode PR, `--admin`/`--auto`, `--force-with-lease`, `#` comment, wrong repo/SHA/PR/case, compound, max-TTL, `GH_REPO` PASS | `PASS` |
| `AC-5` | Atomic single-use consume & audit trail | `consumed/<nonce>.used` replay blocked; `force_ask` + `allow` decisions verified; `grant_created`/`grant_revoked`/`grant_consumed`/`grant_denied` logged | `PASS` |
| `AC-6` | Release docs, `v0.9.2` bump & doc sync | Verified by reviewer & `test_workflows.py`; `AGENTS.md` files unchanged (`0` bytes diff) | `PASS` |
| `AC-7` | Automated test & hygiene suites | `tests/run_all_tests.ps1` exit `0` (`ALL 0G FACTORY VERIFICATION SUITES PASSED!`) | `PASS` |

## 3. Automated Verification Receipts

- **Skill Linter**: `validate_skills.ps1` / `validate_skills.py` — `PASS` (`8` skills, `0` warnings, `0` violations)
- **Rules Budget**: `check_rules_budget.ps1` — `PASS` (`8.24%` < `50%`, `0` violations, `0` bytes added to `AGENTS.md`)
- **Supply-Chain Audit**: `audit_skill_package.ps1` — `PASS` (`66` files scanned, `0` blocking findings)
- **Full Suite**: `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1` — `PASS` (exit `0`)
- **Receipt File**: `factory/runs/RUN-20261219-002/verification-passed.json`

## 4. Adversarial Review & Remediation Summary

- **Reviewer Verdict**: `APPROVED` (`dd2160b6-968b-4bb6-af69-9fc43573992b`, 3 review passes, Blocking Defects Remaining: `0`)
  - **Pass 1 (`CHANGES_REQUESTED`)**: Found `gh pr merge` `\"` quote-escape parser differential, outer `git_prefix`/`clean`/`reset`/`force` regex bypasses, anti-tamper abbreviations/aliases/encoded-PS gaps, macOS case-folding & PS1 `IsPathRooted`/junction gaps, and parity items (`targetPr` coercion, `confirmMode`, `XDG_STATE_HOME`, `-List` `$_`, max-TTL, `grant_denied` audit, revoke tombstone). All fixed.
  - **Pass 2 (`CHANGES_REQUESTED`)**: Found quoted shell-wrapper regression (`cmd /c "..."`, `powershell -Command "..."`, `bash -c "..."`, `env -i`, `sudo -u`) and leaf-only ancestor NTFS junction check, plus residual `#`/encoded-PS/case-sensitivity hardening (`-ceq` for `-C` vs `-c`). All fixed with regression tests (including a real NTFS junction overwrite test).
  - **Pass 3 (`APPROVED`)**: All defects resolved; `AC-1..AC-7` verified `PASS`.
- **QA Verdict**: `APPROVED` (direct full-suite verification post-final edit, `verification-passed.json` written with exact `specSha256`)

### Patch Risk & Blast Radius

- **Patch Risk**: `medium`
- **Blast Radius**: Core `PreToolUse` safety gate (`pre_tool_safety.{py,ps1}`), new VCS maintenance skill/agent (`repo-maintainer`, `factory_repo_maintainer`), `grant_repo_elevation.{ps1,py}`, `plugin.json` (`0.9.2`), `ship_feature.py` (1-line fallback version bump), public docs, and test suites.
- **Risk Rationale**: Although all critical/high/medium/low findings were resolved and full PS1 + Python regression suites pass (including quoted wrappers, quote-escape injection, and real NTFS junction overwrites), this change modifies the primary `PreToolUse` security boundary and adds an elevation-grant channel — so it is rated `medium` rather than `low`.
- **Caveats / Residual Risk**:
  1. Wrapper recursion in `classify_git_gh_segments` / `Get-CommandPolicyTags` caps at `depth > 3` (returning empty tags beyond 4+ nested wrappers rather than failing closed — `low`, contrived nesting).
  2. Static command inspection cannot catch dynamic string construction (e.g., `'0g-' + 'factory'`) or inline `[Convert]::FromBase64String` inside `-Command` (within SPEC-010 §6's documented OS-user trust boundary; `confirmMode: "force_ask"` adds a second confirmation layer).
  3. `push_main` pins `repoPath`, `targetBranch`, and `targetSha`, not remote name (e.g., `origin`); `pr_merge` checks `GH_REPO` is unset rather than pinning to remote URL.

## 5. Efficiency & Cost Telemetry

- **Execution Mode**: Direct single-agent sequential implementation in active thread + independent `pro` adversarial security reviewer (`dd2160b6-968b-4bb6-af69-9fc43573992b`, 3 passes).
- **Metrics File**: `N/A` (not run via `ship_feature.py`).
- **Remediations**: 2 review remediation rounds (resolved all `critical`, `high`, `medium`, and `low` defects).

## 6. Linear Walkthrough & Key Trade-Offs

1. `.agents/plugins/0g-factory/skills/repo-maintainer/SKILL.md` & `agents/factory_repo_maintainer.md` — Define routine git/`gh` workflows and the human-only grant request contract (explicitly forbidding self-minting and recommending literal 40-char SHAs).
2. `.agents/plugins/0g-factory/skills/repo-maintainer/scripts/grant_repo_elevation.{py,ps1}` — Human-run CLI to mint, list, and revoke schema-v1 grants outside the workspace, enforcing exclusive modes, `allow_abbrev=False`, 1..60 min TTL, resolved 40-char SHA or positive int PR, tombstone-before-delete revoke, and `audit.jsonl`.
3. `.agents/plugins/0g-factory/hooks/pre_tool_safety.{py,ps1}` — Runs unconditional anti-tamper checks first (grants-dir writes/junctions, `grant_repo_elevation` execution, encoded PowerShell), then tokenizer-based recursive wrapper classification for permanently non-grantable hard-denies, then grant-eligible matching (`push_main`, `reset_hard`, `pr_merge`) with strict quote/escape parsing, atomic single-use `consumed/<nonce>.used` claim, and `grant_consumed`/`grant_denied` audit logging.
4. `.agents/plugins/0g-factory/skills/factory-release/SKILL.md`, `agents/factory_release_manager.md`, `plugin.json`, `README.md`, `.agents/plugins/0g-factory/README.md`, `docs/index.html`, `workflows/ship_feature.py` — Cross-reference `repo-maintainer`, bump to `v0.9.2` (`8` skills / `8` agents), and sync fallback version string.
5. `tests/test_plugin_and_hooks.ps1`, `tests/test_cross_platform.py`, `tests/test_workflows.py` — Lock in skill counts, dynamic version/zero-load checks, Option B grant lifecycle, and every security bypass regression.

- **Key Design Trade-Offs**: Kept `confirmMode` default as `"force_ask"` (two-step human confirmation) with optional human-minted `"allow"` for unattended exact-SHA/PR execution; used default-deny allowlisting on `grant_repo_elevation` and grants-dir shell mentions rather than fragile mutator denylists.
- **Rejected Alternatives**:
  - Workspace-local override file (rejected: any agent can spoof it).
  - Global `deny` → `force_ask` downgrade without grant pinning (Option A — rejected per user choice in favor of Option B).
  - Regex-only outer command detection (rejected after Pass 1 & 2 adversarial reviews exposed flag-order, global-flag, and wrapper bypasses).

## 7. Spec Delta & Public Docs Reconciliation

No Gate-1 spec edits have been made yet (`specSha256` preserved). Reconcile the small additions below into `SPEC-010` at Gate 2 alongside setting `Status` to `shipped`:

| Area (Interface / Edge Case / Path) | Gate-1 Spec Expectation | Implemented Reality | Reconcile at Gate 2? |
| :--- | :--- | :--- | :--- |
| `.agents/plugins/0g-factory/workflows/ship_feature.py` | Not listed in Wave 1 `owned_paths` | 1-line `read_plugin_version()` fallback bump (`"0.9.1"` → `"0.9.2"`) required by `test_spec009_docs_and_rubric_contracts()` | Yes — note in Gate 2 reconciliation |
| `pre_tool_safety.{ps1,py}` anti-tamper scope | Block writes/self-minting | Also denies PowerShell encoded commands (`-e`/`-en`/`-ec`/`-enc*`), non-inspection reads of `0g-factory/grants`, and `git -c` in script inspection allowlist; `SKILL.md` updated to match | Yes — note in Gate 2 reconciliation |
| Pre-existing untracked files | Outside SPEC-010 | `TODO/` and `scripts/install-opencode.ps1` remain untouched and excluded from any SPEC-010 commit/PR | No (exclude at commit time) |

- **Public Docs / Project Page Sync**: Updated `README.md`, `.agents/plugins/0g-factory/README.md`, `docs/index.html` (`v0.9.2`, `8` skills, `8` agents, `repo-maintainer` + Option B grants).

## 8. Kaizen Lessons Captured

- `factory/lessons/raw/20261219-213105-6a15a0-tooling-windows.json` (`L-20261219-6a15a0`: PS 5.1 HashSet/hashtable array unrolling & `ErrorActionPreference=Stop` stderr redirect)
- `factory/lessons/raw/20261219-213105-c0adeb-security-security.json` (`L-20261219-c0adeb`: tokenizer wrapper unwrapping & ancestor NTFS junction resolution)
- **Triggered Retro Proposal**: None created in this run (pre-existing `factory/proposals/retro-RUN-20261219-001.md` remains pending from prior run).

## 9. Rollback Plan

Revert the SPEC-010 commit (`git revert <sha>`) to restore `pre_tool_safety.{ps1,py}` and `v0.9.1` docs, and delete any unused grant files under `%LOCALAPPDATA%\0g-factory\grants\` (or `${XDG_STATE_HOME:-~/.local/state}/0g-factory/grants/`).

## 10. Gate 2 Approval Checklist

- [ ] Diff & changelog reviewed (noting `TODO/` and `scripts/install-opencode.ps1` stay excluded)
- [ ] Linear walkthrough, key trade-offs, rejected alternatives, and `medium` Patch Risk caveats reviewed
- [ ] Acceptance criteria (`AC-1..AC-7`) & verification receipts verified
- [ ] Spec delta & public docs sync status reconciled / verified
- [ ] Approved to record `gate2-approved.json`, reconcile `SPEC-010` → `shipped`, commit on a feature branch, push, and open a PR (`gh pr create`)
