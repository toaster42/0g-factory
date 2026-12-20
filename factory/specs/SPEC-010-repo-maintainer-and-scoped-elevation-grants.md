# SPEC-010: `repo-maintainer` Skill/Agent & Scoped Human Elevation Grants (Option B)

- **Status**: `shipped`
- **Target Project**: `.`
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-19`
- **Track**: `minor_patch`
- **Version Target**: `0.9.1` → `0.9.2`

---

## 1. Problem Statement

Routine repository maintenance in `0G Factory` runs into two friction points:

1. **No dedicated `repo-maintainer` workflow**: Routine git and `gh` tasks (`.gitignore` hygiene, branch creation/cleanup, rebases, empty-repo bootstrap, PR creation/retargeting, CI status checks) are scattered across `factory-release` prompts and ad-hoc commands.
2. **All-or-nothing `PreToolUse` denials on recoverable HITL-approved actions**: `pre_tool_safety.ps1` and `pre_tool_safety.py` unconditionally hard-`deny` `git push ... main|master`, `gh pr merge`, and `git reset --hard`. Even when a human explicitly authorizes a specific one-off action (for example, bootstrapping `main` at an approved commit SHA on a brand-new repository), there is no safe, non-spoofable, single-use elevation mechanism — leaving the human to copy/paste commands manually or weaken the hook globally.

This spec adds the `repo-maintainer` skill and `factory_repo_maintainer` subagent paired with **Option B: scoped, short-lived, single-use human elevation grants** stored outside the workspace.

---

## 2. Target Users & Context

- **Users**: Factory maintainers and developers running `0g-factory` across Antigravity and CLI/IDE harnesses on Windows (PowerShell 5.1 / `pwsh`) and POSIX (macOS/Linux).
- **Stack Profile**: PowerShell 5.1 / `pwsh`, Python 3.8+ stdlib only, Markdown skills/agents (detected via `detect_stack.ps1`).
- **Verification Commands**:
  - `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`
  - `python3 -B tests/test_workflows.py`
  - `python3 -B tests/test_cross_platform.py`
  - `validate_skills.ps1` / `validate_skills.py`, `check_rules_budget.ps1` / `check_rules_budget.py`, `audit_skill_package.ps1` / `audit_skill_package.py`
- **Constraints**:
  - Zero third-party dependencies (PowerShell 5.1 + Python 3.8+ stdlib only).
  - Full Windows PS 5.1 and POSIX Python parity for both the grant helper and `pre_tool_safety`.
  - Keep `AGENTS.md` strictly unchanged (`0` bytes added; well under the 24 KB / 20k-token rules budget).
  - Skill catalog stays well below warning threshold (`7` → `8` skills; warn threshold is `12`).
  - Pass `audit_skill_package` with `0` blocking findings.

---

## 3. Scope

### In Scope

1. **New Skill: `.agents/plugins/0g-factory/skills/repo-maintainer/SKILL.md`**:
   - Covers routine git and `gh` hygiene (`.gitignore`, branches, commits, rebases, feature-branch pushes, `gh pr create`, PR retargeting, CI checks, empty-repo bootstrap).
   - Explains how to request a human-minted single-use elevation grant via `grant_repo_elevation` when a task requires `push_main`, `pr_merge`, or `reset_hard` — **explicitly instructing the agent never to mint, edit, or bypass grants itself**.
   - Includes `Use when...` trigger phrasing and `Don't use for...` negative boundaries (not for feature implementation, QA verification, or Gate 2 packet authoring).

2. **New Custom Subagent: `.agents/plugins/0g-factory/agents/factory_repo_maintainer.md`**:
   - Scoped VCS and GitHub maintainer subagent (`mainAgent: true`, `subagent: true`) operating under `repo-maintainer` and Gate 2 / elevation-grant invariants.

3. **Human-Run Scoped Grant Helper (`PS1` + `Python` parity)**:
   - `.agents/plugins/0g-factory/skills/repo-maintainer/scripts/grant_repo_elevation.ps1`
   - `.agents/plugins/0g-factory/skills/repo-maintainer/scripts/grant_repo_elevation.py`
   - Stores grant files **outside the workspace**:
     - Windows: `%LOCALAPPDATA%\0g-factory\grants\` (fallback: `%USERPROFILE%\.local\state\0g-factory\grants\`)
     - POSIX: `${XDG_STATE_HOME:-~/.local/state}/0g-factory/grants/`
     - Test-only override: `FACTORY_GRANTS_DIR` (same pattern as `FACTORY_GLOBAL_PLUGIN_DIR` in `session_start.ps1`).
   - Supports minting (`push_main`, `pr_merge`, `reset_hard`), listing (`-List` / `--list`), and revoking (`-Revoke <grantId>` / `--revoke <grantId>`).
   - Default TTL `15` minutes (hard maximum `60` minutes).
   - Validates `repoPath` is an existing git repository, resolves target commit SHAs to full 40-char lowercase hex via `git rev-parse --verify <ref>^{commit}`, generates a cryptographically random `nonce` (>= 128 bits), writes with exclusive creation and restrictive POSIX permissions (`0o700` dir, `0o600` file), and appends an entry to `<grants_dir>/audit.jsonl`.

4. **`PreToolUse` Hook Integration & Anti-Tamper Guards (`pre_tool_safety.ps1` & `pre_tool_safety.py`)**:
   - **Unconditional anti-tamper hard-`deny`s** (never grantable):
     - Any file write/edit tool targeting the grants directory (`0g-factory/grants` / `0g-factory\grants`, or resolved `FACTORY_GRANTS_DIR` when set).
     - Any `run_command` invoking `grant_repo_elevation.ps1` / `grant_repo_elevation.py` or redirecting/writing into the grants directory.
   - **Permanently non-grantable hard-`deny`s** (never relaxed by any grant):
     - `git push --force` / `-f` without `--force-with-lease`
     - `git clean -fdx` (and flag variants)
     - Destructive root/wildcard `rm -rf` / `Remove-Item -Recurse -Force`
     - Piped remote script execution (`curl|bash`, `wget|sh`, `iwr|iex`, `irm|iex`, WebClient `iex`)
   - **Grant-eligible actions** (`push_main`, `pr_merge`, `reset_hard`):
     - Reject compound, chained, or injected commands (`;`, `&&`, `||`, `|`, backticks, `$(...)`, `\r`, `\n`, redirections `<` / `>`) before matching any grant.
     - Match exact `repoPath` (both normalized workspace root and `git rev-parse --show-toplevel`), `action`, non-expired `expiresAtUtc`, and unconsumed `nonce`.
     - Action-specific pinning:
       - `push_main`: matches single target branch (`main` or `master` == `grant.targetBranch`); rejects `--force`, `-f`, `--force-with-lease`, `+refspec`, `--all`, `--mirror`, `--tags`, `--delete`, and multiple refspecs; resolves pushed source ref (default `HEAD`, or explicit `<src>` / `<src>:<dst>`) via `git -C <ws> rev-parse --verify <ref>^{commit}` and requires exact equality with `grant.targetSha`.
       - `pr_merge`: requires explicit positive integer PR number (`gh pr merge <N>`) matching `grant.targetPr`; rejects `--admin` and `--auto`.
       - `reset_hard`: requires explicit commit ref (`git reset --hard <ref>`), resolves via `git -C <ws> rev-parse --verify <ref>^{commit}`, and requires exact equality with `grant.targetSha`.
     - **Atomic single-use consumption**: exclusively creates `<grants_dir>/consumed/<nonce>.used` (Python `O_CREAT | O_EXCL` / PowerShell `FileMode.CreateNew`) and removes or renames the grant file to `.consumed` so concurrent calls cannot replay it.
     - **Fail-closed**: malformed JSON, missing fields, expired grants, mismatches, git resolution failures, or I/O errors leave the decision as `deny` without consuming valid unrelated grants.
     - **Decision emitted on valid consumed grant**: respects `grant.confirmMode` — `"force_ask"` (default, recommended) or `"allow"` (only if explicitly minted with `-ConfirmMode allow` / `--confirm-mode allow`). Reason includes `grantId` and `action`.
     - Appends consumption/denial audit record to `<grants_dir>/audit.jsonl`.

5. **Release Skill Reference, Tests & `v0.9.2` Public Doc Sync**:
   - Update `factory-release/SKILL.md` and `factory_release_manager.md` to reference `repo-maintainer` and Option B elevation grants when a human approves a blocked VCS action (preserving existing Gate 2 invariants).
   - Update `tests/test_plugin_and_hooks.ps1` (skill count `7` → `8`, `zeroLoadSkills` `5` → `6`, comprehensive PS1 grant helper + hook + anti-tamper tests).
   - Update `tests/test_cross_platform.py` (skill count `7` → `8`, comprehensive Python grant helper + hook parity tests).
   - Update `tests/test_workflows.py` (semver/version parity remains green; verify `repo-maintainer` skill & agent presence if appropriate).
   - Bump `.agents/plugins/0g-factory/plugin.json` to `0.9.2` and sync `.agents/plugins/0g-factory/README.md`, root `README.md`, and `docs/index.html`.

### Public Docs & Project Page Impact

- `README.md` — Bump bundled plugin version to `v0.9.2` and mention `repo-maintainer` skill/agent and scoped human elevation grants.
- `.agents/plugins/0g-factory/README.md` — Update version to `v0.9.2`, skill count `7` → `8`, agent count `7` → `8`, and list `repo-maintainer` / `factory_repo_maintainer`.
- `docs/index.html` — Bump version badge to `v0.9.2` and note `repo-maintainer` / scoped elevation grants where appropriate.

### Roadmap Alignment Check

- **Roadmap File**: `factory/knowledge/ROADMAP.md`
- **Matches Existing Roadmap Item?**: `No` — user-requested capability following `FlashAlign` empty-repo `main` bootstrap friction.
- **Classification**: `minor_patch` (`v0.9.1` → `v0.9.2`).
- **Roadmap Spec Number Adjustment**: Added `SPEC-010` under `Minor Patches` and bumped upcoming roadmap **Now** items from `SPEC-010+` → `SPEC-011+` (and Open Questions `SPEC-010` → `SPEC-011`).

### Non-Goals (Explicitly Out of Scope)

- OS-level cryptographic signing / TPM / hardware-key attestation of grants.
- Relaxing permanently hard-denied destructive commands (`git push --force`, `git clean -fdx`, root deletes, piped remote scripts).
- Secret-read guards, `--no-verify` blocking, test-tampering expansions, or honest-abort builder rules (remain in Roadmap **Now**, `SPEC-011+`).
- Multi-action or wildcard/reusable grants (strictly single-use, single-action, single-repo).
- Subagent cryptographic identity attestation (not exposed in the hook payload; protection relies on out-of-workspace human-only minting, anti-tamper rules, exact SHA/PR pinning, short TTL, and single-use consumption).

---

## 4. Technical Design & Architecture

```mermaid
flowchart LR
    Human["Human Terminal"] -->|"grant_repo_elevation.{ps1,py}"| Store["OS State Dir\n0g-factory/grants/<id>.json\n+ consumed/<nonce>.used\n+ audit.jsonl"]
    Agent["repo-maintainer / Subagent"] -->|"run_command: git/gh"| Hook["pre_tool_safety.{ps1,py}"]
    Agent -.->|"blocked (hard deny)"| HelperBlock["Self-mint / grants-dir edit"]
    Hook -->|"verify + atomic consume"| Store
    Hook -->|"valid match: force_ask (default)\nor allow (if opted in)"| Decision["Tool Execution Gate"]
    Hook -->|"mismatch / expired / compound / replay"| Deny["deny (fail-closed)"]
```

### Grant JSON Schema (`schemaVersion: "1"`)

```json
{
  "schemaVersion": "1",
  "grantId": "grant-20261219T211500Z-a1b2c3d4",
  "nonce": "<32+ hex chars>",
  "action": "push_main",
  "repoPath": "C:/Users/micha/Documents/Projects/FlashAlign",
  "targetBranch": "main",
  "targetSha": "2bdcf42...",
  "targetPr": null,
  "confirmMode": "force_ask",
  "issuedAtUtc": "2026-12-19T21:15:00Z",
  "expiresAtUtc": "2026-12-19T21:30:00Z",
  "issuedBy": "micha",
  "reason": "Bootstrap main at approved SPEC-001 commit"
}
```

### File Ownership Partitioning (Disjoint Parallel Waves)

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | `repo-maintainer` skill, `grant_repo_elevation.{ps1,py}` & `factory_repo_maintainer` agent | `.agents/plugins/0g-factory/skills/repo-maintainer/**`, `.agents/plugins/0g-factory/agents/factory_repo_maintainer.md` | — |
| 1 | `T-02` | Option B grant verification, atomic consume & anti-tamper guards in `pre_tool_safety.{ps1,py}` | `.agents/plugins/0g-factory/hooks/pre_tool_safety.ps1`, `.agents/plugins/0g-factory/hooks/pre_tool_safety.py` | — |
| 1 | `T-03` | Release doc cross-references, `plugin.json` `0.9.2` bump & public docs sync | `.agents/plugins/0g-factory/skills/factory-release/SKILL.md`, `.agents/plugins/0g-factory/agents/factory_release_manager.md`, `.agents/plugins/0g-factory/plugin.json`, `.agents/plugins/0g-factory/README.md`, `README.md`, `docs/index.html` | — |
| 2 | `T-04` | Automated PS1 & Python unit/parity tests and skill-count updates | `tests/test_plugin_and_hooks.ps1`, `tests/test_cross_platform.py`, `tests/test_workflows.py` | `T-01`, `T-02`, `T-03` |

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (`repo-maintainer` Skill & Agent)**: `.agents/plugins/0g-factory/skills/repo-maintainer/SKILL.md` and `.agents/plugins/0g-factory/agents/factory_repo_maintainer.md` exist; `SKILL.md` covers routine git/`gh` hygiene and human-gated elevation grant requests (forbidding self-minting), includes `Use when...` and `Don't use for...`, and passes `validate_skills.ps1` / `validate_skills.py` with `8` skills, `0` warnings, and `0` violations.
- **AC-2 (Human-Run Grant Helper Parity)**: Both `grant_repo_elevation.ps1` and `grant_repo_elevation.py` write schema-v1 grant files outside the workspace (`%LOCALAPPDATA%\0g-factory\grants\` on Windows, `${XDG_STATE_HOME:-~/.local/state}/0g-factory/grants/` on POSIX, honoring `FACTORY_GRANTS_DIR` for tests), enforce closed `action` enum (`push_main | pr_merge | reset_hard`), default TTL `15` min (hard cap `60` min), validate `repoPath` and 40-char resolved git commit SHA (or positive integer `targetPr`), generate >=128-bit random `nonce`, support list & revoke, and append creation/revocation entries to `audit.jsonl`.
- **AC-3 (Anti-Tamper & Non-Grantable Hard Denies)**: Both `pre_tool_safety.ps1` and `pre_tool_safety.py` unconditionally hard-`deny` (a) file writes/edits targeting the grants directory, (b) `run_command` invoking `grant_repo_elevation` or writing into the grants directory, and (c) permanently non-grantable commands (`git push --force` without lease, `git clean -fdx`, destructive root deletes, piped remote scripts) even when a valid grant exists in the grants directory.
- **AC-4 (Scoped Grant Matching, Pinned SHA/PR & Compound-Command Rejection)**: Both `pre_tool_safety.ps1` and `pre_tool_safety.py` evaluate grants for `push_main`, `pr_merge`, and `reset_hard` only on single non-compound commands (rejecting `;`, `&&`, `||`, `|`, backticks, `$(...)`, newlines, and redirections), validate `repoPath` (workspace + git toplevel), `expiresAtUtc`, exact `targetBranch` + resolved 40-char `targetSha` (for `push_main`, rejecting `--force`/`-f`/`--force-with-lease`/`+refspec`/`--all`/`--mirror`/`--tags`/`--delete`), exact positive integer `targetPr` (for `pr_merge`, rejecting `--admin`/`--auto`), and exact resolved 40-char `targetSha` (for `reset_hard`). Any mismatch, malformed JSON, or git lookup error fails closed (`deny`).
- **AC-5 (Atomic Single-Use Consumption & Audit Trail)**: On a valid grant match, both hooks atomically create `consumed/<nonce>.used` exclusively, mark/remove the grant file so a second identical invocation is denied (replay blocked), emit `force_ask` by default (or `allow` only when `confirmMode == "allow"` on the grant) with `grantId` and `action` in `reason`, and append an audit record to `<grants_dir>/audit.jsonl`.
- **AC-6 (Release Docs, `v0.9.2` Bump & Public Doc Sync)**: `plugin.json` reports `"version": "0.9.2"`; `README.md`, `.agents/plugins/0g-factory/README.md`, and `docs/index.html` reflect `v0.9.2` (`8` skills, `8` agents, `repo-maintainer` + Option B grants); `factory-release/SKILL.md` and `factory_release_manager.md` reference `repo-maintainer` and human-minted grants; `AGENTS.md` files are unchanged (`0` bytes added).
- **AC-7 (Automated Test & Hygiene Suites)**: `tests/test_plugin_and_hooks.ps1` and `tests/test_cross_platform.py` update skill-count assertions (`7` → `8`) and test grant creation/list/revoke, happy-path single-use consumption (`force_ask` and `allow`), replay denial, expiry denial, wrong-repo denial, wrong-SHA/wrong-PR denial, compound-command injection denial, anti-tamper denial, and permanently non-grantable denial across both PowerShell and Python. `tests/run_all_tests.ps1`, `validate_skills.py`, `check_rules_budget.py`, and `audit_skill_package.py` all exit `0`.

---

## 6. Security, Privacy & Operational Requirements

- **Fail-closed posture**: Every error path in grant parsing, timestamp parsing, git SHA resolution, or atomic consumption keeps the decision at `deny`.
- **Path containment & symlink/normalization safety**: Canonicalize `repoPath` and workspace root before comparison; reject relative paths in grant files.
- **No secret leakage**: Grant files contain no tokens, credentials, or GitHub PATs — only action scope, repo path, ref/SHA/PR pin, nonce, expiry, and reason.
- **Zero workspace pollution**: Grant state and audit logs stay in the OS user-profile state dir outside the repository.
- **Documented trust boundary**: A malicious process running as the same OS user outside the agent harness could access `%LOCALAPPDATA%`; Option B specifically protects against autonomous or prompt-injected *agent* actions inside the harness, and `confirmMode: "force_ask"` adds a second confirmation layer at execution time.

---

## 7. Open Questions & Decisions

- [x] **OQ-1 (Confirm mode default)**: Default `confirmMode` to `"force_ask"` (human confirms the exact matched command in the harness UI in addition to minting the grant), while allowing explicit `-ConfirmMode allow` / `--confirm-mode allow` on the human-run helper for unattended pinned execution. *(Recommended default — confirm or revise at Gate 1.)*
- [x] **OQ-2 (TTL bounds)**: Default grant TTL `15` minutes, hard maximum `60` minutes. *(Recommended default — confirm or revise at Gate 1.)*
- [x] **OQ-3 (`pr_merge` flags)**: Reject `--admin` and `--auto` under `pr_merge` grants so elevated merges still respect branch protection and CI checks. *(Recommended default — confirm or revise at Gate 1.)*
- [x] **OQ-4 (Roadmap classification)**: Track as `minor_patch` (`v0.9.1` → `v0.9.2`), shifting upcoming **Now** specs from `SPEC-010+` → `SPEC-011+`. *(Resolved per user instruction.)*

---

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-19T21:14:57Z`
- **Run ID**: `RUN-20261219-002`

---

## 9. Gate 2 Reconciliation

- **Approved By**: `user` (`2026-12-19T23:54:00Z`)
- **Implementation Deltas Reconciled**:
  1. `.agents/plugins/0g-factory/workflows/ship_feature.py`: 1-line `read_plugin_version()` fallback bump (`"0.9.1"` → `"0.9.2"`) required by `test_spec009_docs_and_rubric_contracts()`.
  2. `pre_tool_safety.{ps1,py}` anti-tamper scope: also denies PowerShell encoded commands (`-e`/`-en`/`-ec`/`-enc*` including colon syntax), non-inspection shell access to `0g-factory/grants` / `FACTORY_GRANTS_DIR`, and `git -c` in `is_benign_script_inspection` (case-sensitive `-ceq` / `Ordinal` in PS1); `repo-maintainer/SKILL.md` updated to match.
  3. Tokenizer-based wrapper unwrapping (`depth <= 3`) added for `cmd /c`, `cmd /d /c`, `powershell -Command`, `pwsh -c`, `bash -c`, `env -i`, and `sudo -u`; PS1 `Normalize-PathKey` resolves ancestor NTFS junctions (`<= 8` hops).
- **Roadmap Sync**: Updated `factory/knowledge/ROADMAP.md` to mark `SPEC-010` (`v0.9.2`) as `shipped`.
- **Excluded Pre-Existing / Unrelated Files**: `TODO/`, `scripts/install-opencode.ps1`, and `.agents/plugins/0g-factory/skills/factory-qa-gate/references/review-rubric.md`.
