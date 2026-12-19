# SPEC-009: Explicit Serial Execution Mode, Patch-Risk Grading & Roadmap Alignment

- **Status**: `shipped`
- **Target Project**: `.` (0G Factory repository & bundled `0g-factory` plugin)
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-18`
- **Track**: `minor_patch` (not in prior `factory/knowledge/ROADMAP.md` scope)
- **Version Target**: `0.9.0` → `0.9.1`

---

## 1. Problem Statement

Three workflow gaps surfaced while reviewing multi-agent swarm practices (Theo / `t3.gg` `"/swarm is amazing (kinda)"`) against the current 0G Factory harness:

1. **Missing first-class serial execution path**: `factory-orchestrator/SKILL.md` jumps from a tiny SAS Fast Path (`≤3` files, 1 wave) straight to full parallel `run_workflow` worktree fan-out (`ship_feature.py` runs `parallel(...)` with `workspace="share"` whenever a wave has `>1` disjoint task). `references/single-agent-mode.md` is framed strictly as a fallback for IDEs lacking `run_workflow` (e.g., Android Studio). Medium/large, tightly coupled features and deep refactors lack an explicit serial mode that keeps context cohesive and prompt caches warm while preserving Gate 1, checkpoints, anti-test-tampering, and separate read-only reviewer/QA checks.
2. **Conflating problem severity with patch shipping risk (and swarm scope)**: `review-rubric.md` grades defect *severity*, but `release-packet.template.md` does not explicitly rate *patch shipping risk* (`low | medium | high`) or blast radius—and nothing states that passing CI/tests alone never auto-qualifies a patch as `low` risk. Likewise, `swarm-playbook.md` does not explicitly distinguish *unbound parallelism* (where swarms excel) from tightly coupled work (where swarms add coordination drift).
3. **Unchecked roadmap drift & missing new-project roadmap bootstrap**: `factory-intake` does not automatically review new specs against `factory/knowledge/ROADMAP.md`, classify out-of-roadmap work as a `minor_patch` while incrementing upcoming roadmap spec numbers (`SPEC-010+`), or bootstrap a starter `ROADMAP.md` when spinning up a new project.

---

## 2. Target Users & Context

- **Users**: Factory maintainers and developers running `0g-factory` in Antigravity or standalone IDEs (such as Android Studio Agent Mode).
- **Stack Profile**: Python 3.8+ stdlib only, PowerShell 5.1 / `pwsh`, Markdown skills/templates.
- **Verification Commands**:
  - `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`
  - `python3 -B tests/test_workflows.py`
  - `python3 -B tests/test_cross_platform.py`
  - `validate_skills.py`, `check_rules_budget.py`, `audit_skill_package.py`
- **Constraints**:
  - Keep workspace `factory/templates/` and plugin `.agents/plugins/0g-factory/templates/` byte-for-byte identical.
  - Keep the plugin catalog at `7` skills with `0` skill-lint warnings/violations and `AGENTS.md` strictly within budget.
  - Preserve `gate1-approved.json` `specSha256` immutability during `ship_feature.py` runs (do not mutate the spec file before Gate 2 execution).

---

## 3. Scope

### In Scope

1. **Explicit Serial Execution Mode in `ship_feature.py`**:
   - Add `execution_mode` arg (`"parallel"` default, or `"serial"`) and optional `stateful_builder` bool arg (default `False` for `"parallel"`, `True` when `execution_mode == "serial"`).
   - When `execution_mode == "serial"`, force `pipeline` + `workspace="inherit"` across all waves (no worktree creation or branch-merge churn) while retaining Gate 1 SHA checks, `checkpoint.json` resume, `progress.md`, anti-test-tampering diff audits, and separate read-only `factory_reviewer` + `factory_qa`.
   - When `stateful_builder` is enabled in serial mode, reuse a single `factory_builder` conversation handle across sequential tasks/waves (falling back to a fresh agent only if no handle exists or the handle fails) to preserve cohesion and keep prompt caches warm.
   - Record `executionMode` and `statefulBuilder` in `metrics.json` and the workflow summary JSON.

2. **Right-Sizing Gate, Serial Path & Swarm Anti-Pattern Updates**:
   - Update `.agents/plugins/0g-factory/skills/factory-orchestrator/SKILL.md`: add an explicit **Serial MAS (`ship_feature.py` with `execution_mode: "serial"`)** row for tightly coupled multi-wave specs, and promote `references/single-agent-mode.md` beyond IDE-only fallback.
   - Update `.agents/plugins/0g-factory/skills/factory-orchestrator/references/single-agent-mode.md`: broaden trigger to include tightly coupled features/deep debugging as well as standalone IDEs (e.g., Android Studio), and note the Antigravity hybrid option (serial Architect + Builder in the main thread, followed by a fresh read-only `factory_reviewer` / `factory_qa` subagent before Gate 2).
   - Update `.agents/plugins/0g-factory/skills/factory-orchestrator/references/swarm-playbook.md`: explicitly name *unbound parallelism* (sweeps, independent cleanups, loosely coupled modules) as the swarm sweet spot and add a **"Do NOT use `/swarm` for..."** callout (deep single-bug debugging, tightly coupled greenfield builds).

3. **Patch Risk vs. Problem Severity Grading**:
   - Update `.agents/plugins/0g-factory/skills/factory-qa-gate/references/review-rubric.md` to add a **Patch Risk vs. Problem Severity** section defining `low | medium | high` shipping risk separately from defect severity, stating explicitly that *"low risk" means shippable as-is with no caveats* and **green CI / passing tests alone never auto-qualify a patch as `low` risk**.
   - Update both `.agents/plugins/0g-factory/templates/release-packet.template.md` and `factory/templates/release-packet.template.md` (byte-for-byte identical) to include a **Patch Risk & Blast Radius** block (`low | medium | high`, rationale, caveats) under `## 4. Adversarial Review & Remediation Summary` (or header metadata) without breaking any existing `SPEC-007`/`SPEC-008` markers.
   - Update `.agents/plugins/0g-factory/skills/factory-release/SKILL.md`, `.agents/plugins/0g-factory/agents/factory_release_manager.md`, and `ship_feature.py`'s Phase 5 prompt to populate **Patch Risk & Blast Radius**.

4. **Intake Roadmap Alignment Check & Minor-Patch Versioning**:
   - Update both `.agents/plugins/0g-factory/templates/prd.template.md` and `factory/templates/prd.template.md` (byte-for-byte identical) to add:
     - `- **Track**: feature | minor_patch` metadata line.
     - `### Roadmap Alignment Check` subsection under `## 3. Scope` recording whether the spec matches an item in `factory/knowledge/ROADMAP.md`, its classification (`roadmap_feature` vs. `minor_patch`), and whether upcoming roadmap spec numbers were incremented.
   - Update `.agents/plugins/0g-factory/skills/factory-intake/SKILL.md` and `.agents/plugins/0g-factory/agents/factory_pm.md` to automatically review every intake spec against `factory/knowledge/ROADMAP.md`:
     - If in roadmap scope → proceed normally as a planned roadmap spec.
     - If **not** in roadmap scope → classify as `minor_patch` (patch version target), list it under `Minor Patches` in `factory/knowledge/ROADMAP.md`, and increment upcoming planned spec numbers in `ROADMAP.md` (e.g., `SPEC-009` → `SPEC-010`) so numbering never collides.

5. **New-Project Roadmap Bootstrap**:
   - Create `.agents/plugins/0g-factory/templates/roadmap.template.md` and `factory/templates/roadmap.template.md` (byte-for-byte identical) containing `Shipped`, `Minor Patches`, `Now`, `Next`, `Later`, `Risks / Dependencies`, and `Open Questions` sections.
   - Update `factory-intake/SKILL.md` and `factory_pm.md` so that whenever the factory spins up a new project (or `factory/knowledge/ROADMAP.md` does not yet exist), it automatically bootstraps `factory/knowledge/ROADMAP.md` from `roadmap.template.md` before completing Step 1 / Roadmap Alignment.

6. **Automated Tests & Public Doc Sync (`v0.9.1`)**:
   - Extend `tests/test_workflows.py` to verify:
     - `execution_mode="serial"` and `stateful_builder` handling and validation in `ship_feature.py`.
     - Byte-for-byte template parity and required markers for `prd.template.md`, `release-packet.template.md`, and `roadmap.template.md`.
     - `Patch Risk` instructions in `review-rubric.md`, `release-packet.template.md`, and `ship_feature.py`'s Phase 5 prompt.
     - `Roadmap Alignment` and new-project roadmap bootstrap instructions in `factory-intake/SKILL.md` and `factory_pm.md`.
     - Dynamic `v0.9.1` version sync across `plugin.json`, plugin `README.md`, and root `README.md`.
   - Bump `.agents/plugins/0g-factory/plugin.json` to `0.9.1` and sync `README.md`, `.agents/plugins/0g-factory/README.md`, and `docs/index.html`.

### Public Docs & Project Page Impact

- `README.md` — Bump bundled plugin version to `v0.9.1` and note serial execution mode, patch-risk grading, and roadmap alignment.
- `.agents/plugins/0g-factory/README.md` — Bump heading/summary to `v0.9.1`.
- `docs/index.html` — Note serial execution mode / patch-risk grading where relevant.

### Roadmap Alignment Check

- **Roadmap File**: `factory/knowledge/ROADMAP.md`
- **Matches Existing Roadmap Item?**: `No` — derived from an external workflow review (`t3.gg` `/swarm` video) plus user-requested intake/roadmap governance.
- **Classification**: `minor_patch` (`v0.9.0` → `v0.9.1`).
- **Roadmap Spec Number Adjustment**: Upcoming roadmap **Now** spec target bumped from `SPEC-007` (stale) / `SPEC-009` to **`SPEC-010+`**.

### Non-Goals (Explicitly Out of Scope)

- Automated multi-PR `pr-sweep` subagent/workflow (deferred until multi-branch swarms are used regularly on external repos).
- `PreToolUse` secret-read guards, `--no-verify` blocking, or honest-abort builder rules (tracked in Roadmap **Now**, `SPEC-010+`).
- Test-oracle sufficiency checks or model-upgrade `/doctor` pruning (tracked in Roadmap **Now**, `SPEC-010+`).
- Adding new top-level skills or third-party dependencies.

---

## 4. Technical Design & Architecture

### File Ownership Partitioning (Disjoint Parallel Waves)

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Intake roadmap alignment, minor-patch rule & `roadmap.template.md` | `.agents/plugins/0g-factory/templates/prd.template.md`, `factory/templates/prd.template.md`, `.agents/plugins/0g-factory/templates/roadmap.template.md`, `factory/templates/roadmap.template.md`, `.agents/plugins/0g-factory/skills/factory-intake/SKILL.md`, `.agents/plugins/0g-factory/agents/factory_pm.md` | — |
| 1 | `T-02` | Orchestrator serial mode, single-agent & swarm playbook updates | `.agents/plugins/0g-factory/skills/factory-orchestrator/SKILL.md`, `.agents/plugins/0g-factory/skills/factory-orchestrator/references/single-agent-mode.md`, `.agents/plugins/0g-factory/skills/factory-orchestrator/references/swarm-playbook.md` | — |
| 1 | `T-03` | Patch risk vs. severity rubric & Gate 2 release packet updates | `.agents/plugins/0g-factory/skills/factory-qa-gate/references/review-rubric.md`, `.agents/plugins/0g-factory/templates/release-packet.template.md`, `factory/templates/release-packet.template.md`, `.agents/plugins/0g-factory/skills/factory-release/SKILL.md`, `.agents/plugins/0g-factory/agents/factory_release_manager.md` | — |
| 2 | `T-04` | `execution_mode="serial"`, `stateful_builder` & Phase 5 patch-risk prompt in `ship_feature.py` | `.agents/plugins/0g-factory/workflows/ship_feature.py` | `T-02`, `T-03` |
| 2 | `T-05` | Bump `plugin.json` to `0.9.1` & sync public docs | `.agents/plugins/0g-factory/plugin.json`, `.agents/plugins/0g-factory/README.md`, `README.md`, `docs/index.html` | `T-01`, `T-02`, `T-03` |
| 3 | `T-06` | Automated unit/contract tests for serial mode, patch risk, roadmap templates & `v0.9.1` sync | `tests/test_workflows.py` | `T-01`, `T-02`, `T-03`, `T-04`, `T-05` |

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (Serial Execution Mode in `ship_feature.py`)**: `ship_feature.py` accepts `execution_mode` (`"parallel"` default, or `"serial"`; invalid values raise `ValueError`) and optional `stateful_builder` (bool, defaulting to `True` in `"serial"` mode and `False` in `"parallel"` mode). In `"serial"` mode, all waves run via `pipeline` with `workspace="inherit"` without creating/merging worktree branches, while preserving Gate 1 SHA verification, checkpoints, `progress.md`, anti-test-tampering diff audits, and separate read-only `factory_reviewer` + `factory_qa`. `executionMode` and `statefulBuilder` are recorded in `metrics.json` and the summary output.
- **AC-2 (Right-Sizing Gate, Single-Agent & Swarm Playbooks)**: `factory-orchestrator/SKILL.md` lists the explicit serial `ship_feature.py` path; `references/single-agent-mode.md` is broadened to tightly coupled specs and documents the Antigravity hybrid fresh-reviewer option; `references/swarm-playbook.md` specifies *unbound parallelism* as the swarm sweet spot and includes an explicit "Do NOT use `/swarm` for..." guard.
- **AC-3 (Patch Risk vs. Problem Severity Grading)**: `review-rubric.md` separates defect severity from shipping `Patch Risk` (`low | medium | high`) and states that passing tests/CI alone never auto-qualifies a patch as `low` risk; both `release-packet.template.md` copies remain byte-for-byte identical, retain all `SPEC-007`/`SPEC-008` sections, and include a `Patch Risk` block; `factory-release/SKILL.md`, `factory_release_manager.md`, and `ship_feature.py`'s Phase 5 prompt require populating it.
- **AC-4 (Intake Roadmap Alignment & Minor-Patch Rule)**: Both `prd.template.md` copies remain byte-for-byte identical and include `- **Track**:` and `### Roadmap Alignment Check`; `factory-intake/SKILL.md` and `factory_pm.md` automatically review new specs against `factory/knowledge/ROADMAP.md`, classify out-of-roadmap work as `minor_patch`, and increment upcoming planned spec numbers in `ROADMAP.md` to prevent collisions.
- **AC-5 (New-Project Roadmap Bootstrap)**: Both `.agents/plugins/0g-factory/templates/roadmap.template.md` and `factory/templates/roadmap.template.md` exist, are byte-for-byte identical, and include `Shipped`, `Minor Patches`, `Now`, `Next`, `Later`, `Risks / Dependencies`, and `Open Questions`; `factory-intake/SKILL.md` and `factory_pm.md` instruct bootstrapping `factory/knowledge/ROADMAP.md` from `roadmap.template.md` whenever spinning up a new project or when the file is missing.
- **AC-6 (Public Docs & `v0.9.1` Bump)**: `.agents/plugins/0g-factory/plugin.json` reports `"version": "0.9.1"`, and `.agents/plugins/0g-factory/README.md`, root `README.md`, and `docs/index.html` reflect `v0.9.1` and the serial-mode, patch-risk, and roadmap-alignment updates.
- **AC-7 (Automated Tests & Plugin Hygiene)**: `tests/test_workflows.py` covers `AC-1`–`AC-6`, and `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`, `python3 -B tests/test_workflows.py`, `python3 -B tests/test_cross_platform.py`, `validate_skills.py` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.py`, and `audit_skill_package.py` all exit `0`.

---

## 6. Security, Privacy & Operational Requirements

- Keep `execution_mode="serial"` in `workspace="inherit"` safe by preserving anti-test-tampering diff audits and `audit_inherit_ownership` checks.
- Preserve Gate 1 `specSha256` immutability throughout `ship_feature.py` execution and `resume: true`.

---

## 7. Open Questions & Decisions

- [x] **OQ-1**: Should `SPEC-009` default `stateful_builder` to `True` when `execution_mode="serial"`? *(Resolved: Yes — reuses a single builder conversation across sequential waves for cohesion and prompt-cache hits, while keeping reviewer/QA fresh and read-only.)*
- [x] **OQ-2**: Should `SPEC-009` be tracked as a `minor_patch` and bump upcoming Roadmap **Now** items to `SPEC-010+`? *(Resolved: Yes — per user instruction.)*

---

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-19T05:28:03Z`
- **Run ID**: `RUN-20261219-001`

---

## 9. Gate 2 Reconciliation

- **Approved By**: `user` (`2026-12-19T07:32:00Z`)
- **Implementation Delta (`REV-003`)**: Added `is_branch_merged_into_head()` (`git merge-base --is-ancestor`) in `.agents/plugins/0g-factory/workflows/ship_feature.py` and gated parallel wave checkpoint advancement on both integrator status and branch ancestry so unmerged task branches cannot be silently dropped.
- **Roadmap Sync**: Updated `factory/knowledge/ROADMAP.md` to mark `SPEC-009` (`v0.9.1`) as `shipped`.
