# SPEC-011: `PreToolUse` Secret & Builder-Wave Hardening + Monorepo Hygiene

- **Status**: `approved`
- **Target Project**: `.`
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-24`
- **Track**: `roadmap_now` (from `factory/knowledge/ROADMAP.md` §Now + `L-20261219-c0adeb` residual caveat + `retro-RUN-20261217-001.md` deferred hygiene)
- **Version Target**: `0.9.2` → `0.10.0`

---

## 1. Problem Statement

`SPEC-010` (`v0.9.2`) hardened `pre_tool_safety.{py,ps1}` with quote-aware tokenization, recursive shell-wrapper unwrapping, and scoped Option B elevation grants. Three remaining gaps from `factory/knowledge/ROADMAP.md` §Now and recent audits should be closed in a focused hardening release:

1. **No secret-read or hook-skip guards**: `PreToolUse` does not yet intercept `read_file`/`view_file`/`grep_search` (or shell `cat`/`Get-Content`) for `.env`, `*.pem`, and credential files *before* secrets enter context/transcripts, nor does it block `git commit --no-verify`.
2. **Residual fail-open wrapper depth & builder-wave anti-tampering gaps**:
   - Wrapper recursion in `pre_tool_safety.ps1:540` and `pre_tool_safety.py:622` returns empty tags when `depth > 3` instead of failing closed (caveat #1 from `RUN-20261219-002/release-packet.md` §4 / `L-20261219-c0adeb`).
   - `.github/workflows/*` and pre-existing acceptance tests lack read-only protection during builder waves.
   - `ship_feature.py` anti-tampering checks do not yet flag golden-snapshot regeneration (`jest -u`, `--update-snapshots`), `sys.exit(0)`/`__eq__`/self-mocking signatures, or rename-based test tampering / cache-dir false positives.
   - `factory_builder.md` lacks an explicit **"honest abort"** clause authorizing immediate abort on broken, impossible, or contradictory specs/tests.
3. **Stale monorepo hygiene & roadmap drift**:
   - Four files carried over from `retro-RUN-20261217-001.md` still contain retired `projects/` / `GlidePad` references.
   - `factory/knowledge/ROADMAP.md` §Now item 1 still lists already-applied proposals and archived JSONL lessons as open.

---

## 2. Target Users & Context

- **Users**: Factory maintainers and automated builder/reviewer/QA runs using `0g-factory` on Windows (PowerShell 5.1 / `pwsh`) and POSIX (macOS/Linux).
- **Stack Profile**: PowerShell 5.1 / `pwsh`, Python 3.8+ stdlib only, Markdown skills/agents.
- **Verification Commands**:
  - `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`
  - `python3 -B tests/test_workflows.py`
  - `python3 -B tests/test_cross_platform.py`
  - `validate_skills.ps1` / `validate_skills.py`, `check_rules_budget.ps1` / `check_rules_budget.py`, `audit_skill_package.ps1` / `audit_skill_package.py`
- **Constraints**:
  - Zero third-party dependencies (PowerShell 5.1 + Python 3.8+ stdlib only).
  - Full Windows PS 5.1 and POSIX Python parity for all `pre_tool_safety` hook rules.
  - Keep `AGENTS.md` strictly unchanged (`0` bytes added; well below the 24 KB / 20k-token rules budget).
  - Keep `is_grant_tamper_command` unchanged (no `gh pr create --body` exemption — deferred by decision).

---

## 3. Scope

### In Scope

1. **Secret-read & hook hard-deny guards (`hooks.json`, `pre_tool_safety.{py,ps1}`)**:
   - Register `read_file`, `view_file`, and `grep_search` matchers in `hooks.json` so `PreToolUse` can block secret-file access (`.env`, `.env.*` excluding safe `.env.example`/`.env.sample`/`.env.template`, `*.pem`, `*.key`, `id_rsa*`, `credentials.json`, etc.) *before* contents enter context/transcripts.
   - Block shell reads (`cat`, `type`, `Get-Content`, `head`, `tail`, `less`, `more`) targeting those same secret paths in `run_command`.
   - Hard-`deny` `git commit --no-verify` (and `-n` short flag when passed to `git commit`) in both Python and PS 5.1 tokenizer classifiers.
   - **Fail-closed wrapper depth**: When `classify_git_gh_segments` / `Get-CommandPolicyTags` exceeds `depth > 3`, emit a fail-closed `deny` tag (e.g., `wrapper_depth_exceeded`) rather than returning empty tags.

2. **Builder-wave anti-tampering, edit-scope warning & honest-abort contract (`pre_tool_safety.{py,ps1}`, `ship_feature.py`, `factory_builder.md`)**:
   - Protect `.github/workflows/*` and pre-existing acceptance tests from unauthorized writes/edits during active builder waves (gated on wave context/env or builder-role marker without blocking legitimate maintainer/human-approved edits outside a builder wave).
   - Extend `ship_feature.py` anti-tampering diff checks to catch:
     - Golden-snapshot regeneration commands/diffs (`jest -u`, `--update-snapshots`, `vitest -u`).
     - High-signal tampering signatures (`sys.exit(0)` in test modules, tautological `__eq__`, self-mocking overrides).
     - Rename-based test tampering (`git diff` rename detection) while ignoring cache-dir false positives (`__pycache__`, `.pytest_cache`, `node_modules`).
   - Emit an edit-scope / rewrite-ratio warning in `ship_feature.py` (or post-wave check) when a targeted fix needlessly rewrites most of an existing file.
   - Add a concise **"honest abort"** clause to `.agents/plugins/0g-factory/agents/factory_builder.md` authorizing immediate abort with concrete evidence on broken, impossible, or contradictory specs/tests (complementing the 3-attempt halt rule).
   - Add adversarial regression tests covering every new deny/tamper/fail-closed case in `tests/test_plugin_and_hooks.ps1`, `tests/test_cross_platform.py`, and `tests/test_workflows.py`.

3. **Deferred hygiene & roadmap sync**:
   - Remove the 4 stale `projects/` / `GlidePad` references carried over from `retro-RUN-20261217-001.md`:
     - `.agents/plugins/0g-factory/skills/retro-synthesizer/scripts/check_rules_budget.ps1:35`
     - `.agents/plugins/0g-factory/skills/factory-orchestrator/references/single-agent-mode.md:12-33`
     - `.agents/plugins/0g-factory/skills/factory-orchestrator/references/swarm-playbook.md:25`
     - `scripts/install-android-studio.ps1:21,42`
   - Update `factory/knowledge/ROADMAP.md` §Now item 1 (all 6 pre-`SPEC-011` proposals are `applied`; `RETRO-20261224-075600` cleared the `RUN-20261219-002` raw lesson queue).
   - Bump `plugin.json`, `ship_feature.py` fallback version, and public docs (`README.md`, `.agents/plugins/0g-factory/README.md`, `docs/index.html`) from `0.9.2` → `0.10.0`.

### Out of Scope (Deferred)

- **`gh pr create --body` prose exemption** (`L-20261219-8f9027`): Explicitly excluded to keep `is_grant_tamper_command` simple and zero-risk (use `--body-file` or rephrase when needed).
- **Test-oracle sufficiency / red-state checks** (`ROADMAP.md` §Now item 3) → defer to `SPEC-012`.
- **Model-upgrade `/doctor` pruning & multi-trial paired `eval_skills.py`** (`ROADMAP.md` §Now item 4) → defer to `SPEC-012`.
- **Cross-platform GUI installer** (`SPEC-007-cross-platform-gui-installer.md`, still `draft`).
- **Editing historical `applied` pre-`SPEC-006` proposals** — leave immutable as audit history.

---

## 4. Acceptance Criteria

- **AC-1 (Secret-read guards)**: `PreToolUse` denies `read_file`, `view_file`, `grep_search`, and shell read commands targeting `.env`, `*.pem`, `*.key`, and credential files while allowing `.env.example` / `.env.sample` / `.env.template` and ordinary source files. Tested in both PS 5.1 and Python suites.
- **AC-2 (`--no-verify` & fail-closed wrapper depth)**: `pre_tool_safety.{py,ps1}` unconditionally denies `git commit --no-verify` (and `-n` on `git commit`) and fails closed (`deny`) when shell-wrapper nesting exceeds `depth > 3`. Tested in both PS 5.1 and Python suites.
- **AC-3 (Builder-wave protection & anti-tampering)**: `pre_tool_safety` and `ship_feature.py` protect `.github/workflows/*` and pre-existing acceptance tests during builder waves, detect golden-snapshot regeneration (`jest -u`, `--update-snapshots`), `sys.exit(0)` / tautological `__eq__` / self-mocking signatures, and rename-based test tampering without cache-dir false positives.
- **AC-4 (Edit-scope warning & honest abort)**: Targeted-fix rewrite-ratio warnings are emitted deterministically when a small fix rewrites an existing file past threshold, and `factory_builder.md` includes the concise **honest abort** clause.
- **AC-5 (Anti-tamper boundary preserved)**: `is_grant_tamper_command` remains strict with no `gh pr create --body` exemption; all existing `SPEC-010` Option B elevation-grant and anti-tamper tests continue to pass.
- **AC-6 (Hygiene, version bump & doc sync)**: Stale `projects/` / `GlidePad` references removed from the 4 listed files; `ROADMAP.md` §Now item 1 synced; `plugin.json` (`0.10.0`), `ship_feature.py` fallback, and docs synced; `AGENTS.md` files unchanged (`0` bytes diff).
- **AC-7 (Full verification suite)**: `tests/run_all_tests.ps1`, `validate_skills.{py,ps1}`, `check_rules_budget.{py,ps1}`, and `audit_skill_package.{py,ps1}` all exit `0`.

---

## 5. Open Questions (Resolved at Gate 1)

- [x] **OQ-1 (Secret-file allowlist)**: Confirmed — allow `.env.example`, `.env.sample`, `.env.template` (case-insensitive) alongside `.env` blocking.
- [x] **OQ-2 (Rewrite-ratio threshold)**: Confirmed — default warning threshold `>= 70%` lines replaced on an existing file `>= 40` lines (warning only, non-blocking).
- [x] **OQ-3 (Builder-wave guard activation)**: Confirmed — use a lightweight env/marker check (e.g., `FACTORY_WAVE_ROLE=builder`) so human/maintainer sessions editing `.github/workflows/*` or tests outside a builder wave are unaffected.

---

## 6. Gate 1 Approval

- **Status**: `approved` (`2026-12-24`, chat approval: "Ok, lgtm")
