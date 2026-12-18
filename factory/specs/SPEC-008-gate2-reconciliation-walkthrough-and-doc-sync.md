# SPEC-008: Gate 2 Comprehension Walkthrough, Spec Reconciliation & Public Doc-Sync Guards

- **Status**: `shipped`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-17`
- **Version Target**: `0.8.0` → `0.9.0`
- **Prerequisite**: `SPEC-007` (`v0.8.0` efficiency metrics & extended `release-packet.template.md`)

---

## 1. Problem Statement

Recent factory runs (`SPEC-005`, `SPEC-006`, `SPEC-007`) revealed two recurring gaps around human reviewability and documentation drift:

1. **Comprehension debt & silent spec drift at Gate 2**: `release-packet.template.md` captures a changelog, `AC-1..N` traceability table, verification receipts, and `$/AC` metrics, but lacks a structured **Linear Walkthrough & Key Trade-Offs** (including rejected alternatives) to help human reviewers build a mental model before Gate 2 sign-off. Likewise, `factory-release` updates a spec's status to `shipped` without a mandatory **Spec Delta / Reconciliation** step to capture any interface or edge-case divergences introduced during build/remediation rounds.
2. **Public docs & GitHub Pages drift**: Because builders are strictly constrained to `owned_paths` and intake templates (`prd.template.md`, `factory-intake/SKILL.md`, `factory_pm.md`) do not prompt for user-facing doc impact, root `README.md` and `docs/index.html` were omitted from `SPEC-005`–`SPEC-007` (leaving root `README.md` stuck at `v0.3.0` while `.agents/plugins/software-factory/README.md` stayed in sync only because `tests/test_workflows.py` asserted its version).

---

## 2. Target Users & Context

- **Users**: Developers and factory maintainers authoring specs (`factory-intake`), reviewing Gate 2 release packets (`factory-release`), and maintaining repositories with public `README.md` / `docs/` sites.
- **Stack Profile**: Detected via `detect_stack.ps1` (`languages: ["powershell", "python"]`, `commands.test: "powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1"`).
- **Verification Commands**:
  - `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`
  - `python3 -B tests/test_workflows.py`
  - `python3 -B tests/test_cross_platform.py`
  - `validate_skills.py`, `check_rules_budget.py`, `audit_skill_package.py`
- **Constraints**:
  - Keep `gate1-approved.json` `specSha256` immutable during `ship_feature.py` execution and `resume: true` (record spec deltas in `release-packet.md` during Phase 5; reconcile the spec file only at Gate 2 execution alongside `Status: shipped`).
  - Keep workspace `factory/templates/` and plugin `.agents/plugins/software-factory/templates/` byte-for-byte identical.
  - Keep the plugin catalog at `7` skills with `0` skill-lint warnings/violations and `AGENTS.md` strictly within budget.

---

## 3. Scope

### In Scope

1. **Intake Public-Docs Surface Prompt (`prd.template.md`, `factory-intake/SKILL.md`, `factory_pm.md`)**:
   - Add a `### Public Docs & Project Page Impact` subsection under `## 3. Scope` in both `.agents/plugins/software-factory/templates/prd.template.md` and `factory/templates/prd.template.md` (byte-for-byte identical), prompting authors to list affected public docs (`README.md`, `docs/`, CLI help) or explicitly state `None — internal change only`.
   - Update `.agents/plugins/software-factory/skills/factory-intake/SKILL.md` and `.agents/plugins/software-factory/agents/factory_pm.md` to confirm public doc / project page impact during codebase-first intake and include impacted doc files in spec scope and acceptance criteria so `factory_architect` assigns them to wave `owned_paths`.

2. **Gate 2 Linear Walkthrough, Spec Delta & Doc-Sync Upgrade (`release-packet.template.md`, `factory-release/SKILL.md`, `factory_release_manager.md`, `ship_feature.py`)**:
   - Update both `.agents/plugins/software-factory/templates/release-packet.template.md` and `factory/templates/release-packet.template.md` (byte-for-byte identical), keeping `## 5. Efficiency & Cost Telemetry` intact (with all SPEC-007 markers) and adding:
     - `## 6. Linear Walkthrough & Key Trade-Offs` — ordered file-by-file control-flow walkthrough, non-obvious design trade-offs, and **Rejected Alternatives**.
     - `## 7. Spec Delta & Public Docs Reconciliation` — explicit list/table of Gate-1 → implementation divergences (interfaces, edge cases, file paths) to reconcile into the spec at Gate 2 execution (or `None — matched Gate 1`), plus **Public Docs / Project Page Sync** status (`README.md`, `docs/`).
     - Renumber existing Kaizen Lessons Captured → `## 8.`, Rollback Plan → `## 9.`, and Gate 2 Approval Checklist → `## 10.` (adding checklist items for walkthrough/trade-offs reviewed and spec delta + public docs reconciled).
   - Update `.agents/plugins/software-factory/skills/factory-release/SKILL.md` and `.agents/plugins/software-factory/agents/factory_release_manager.md`:
     - During Gate 2 packaging (Phase 5): populate `Linear Walkthrough & Key Trade-Offs` and `Spec Delta & Public Docs Reconciliation` in `release-packet.md` without editing the Gate-1 spec file (preserving `specSha256` for `resume: true`).
     - During Gate 2 execution (after explicit human approval): reconcile any recorded Gate-1 divergences into `factory/specs/SPEC-NNN-<slug>.md` alongside setting `Status: shipped`.
   - Update `.agents/plugins/software-factory/workflows/ship_feature.py` Phase 5 `factory_release_manager` prompt to explicitly instruct populating `Linear Walkthrough & Key Trade-Offs` (including rejected alternatives) and `Spec Delta & Public Docs Reconciliation` without mutating the Gate-1 spec prior to Gate 2 approval.

3. **Automated Root `README.md` Version-Sync & Template-Parity Guards (`tests/test_workflows.py`)**:
   - Extend `test_json_manifests_and_eval_suite()` in `tests/test_workflows.py` to:
     - Assert `plugin.json` version is `0.9.0` and dynamically assert that both `.agents/plugins/software-factory/README.md` and root `README.md` contain `f"v{manifest['version']}"`.
     - Assert workspace and plugin `prd.template.md` are byte-for-byte identical and include `Public Docs & Project Page Impact`.
     - Assert workspace and plugin `release-packet.template.md` are byte-for-byte identical and include `## 5. Efficiency & Cost Telemetry` (all SPEC-007 markers), `## 6. Linear Walkthrough & Key Trade-Offs` (`Rejected Alternatives`), and `## 7. Spec Delta & Public Docs Reconciliation` (`Public Docs`).
   - Add a deterministic test verifying `ship_feature.py`'s Phase 5 `factory_release_manager` prompt includes Linear Walkthrough and Spec Delta / Public Docs Reconciliation instructions.

4. **Dogfooding Public Docs & `v0.9.0` Bump**:
   - Bump `.agents/plugins/software-factory/plugin.json` to `0.9.0`.
   - Update `.agents/plugins/software-factory/README.md`, root `README.md`, and `docs/index.html` to reflect `v0.9.0` and the Gate 2 walkthrough, spec-reconciliation, and doc-sync workflow.

### Public Docs & Project Page Impact

- `README.md` — Update bundled plugin tree version to `v0.9.0` and mention Gate 2 Linear Walkthrough, Spec Delta reconciliation, and doc-sync checks.
- `docs/index.html` — Update the Gate 2 Release Packet card to mention Linear Walkthrough, Spec Delta reconciliation, and public doc-sync checks.
- `.agents/plugins/software-factory/README.md` — Bump heading and release summary to `v0.9.0`.

### Non-Goals (Explicitly Out of Scope)

- `PreToolUse` secret-read guards, `--no-verify` blocking, or honest-abort builder rules (separate Roadmap Now item).
- Test-oracle sufficiency / mutation checks or model-upgrade `/doctor` pruning (separate Roadmap Now items).
- Automated GitHub Pages deployment workflows (Pages continues serving `docs/` from `main`).
- Adding new top-level skills or third-party dependencies.

---

## 4. Technical Design & Architecture

### Architecture Overview

```mermaid
flowchart LR
    Intake["factory-intake / factory_pm<br/>(+ Public Docs Impact in prd.template.md)"] --> Arch["factory_architect<br/>(assigns impacted docs to owned_paths)"]
    Arch --> Build["ship_feature.py Waves"]
    Build --> Phase5["Phase 5: factory_release_manager<br/>(Walkthrough + Rejected Alternatives +<br/>Spec Delta & Doc Sync in release-packet.md)"]
    Phase5 --> Gate2["Human Gate 2 Approval"]
    Gate2 --> Reconcile["Gate 2 Execution:<br/>Reconcile Spec Delta + Status: shipped"]
    CI["tests/test_workflows.py"] --> Guard["Dynamic vX.Y.Z Sync Guard<br/>(plugin.json == plugin README == root README)"]
```

### File Ownership Partitioning (Disjoint Parallel Waves)

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Intake public-docs impact template & skill/agent updates | `.agents/plugins/software-factory/templates/prd.template.md`, `factory/templates/prd.template.md`, `.agents/plugins/software-factory/skills/factory-intake/SKILL.md`, `.agents/plugins/software-factory/agents/factory_pm.md` | — |
| 1 | `T-02` | Gate 2 walkthrough, spec-delta & doc-sync template & release playbooks | `.agents/plugins/software-factory/templates/release-packet.template.md`, `factory/templates/release-packet.template.md`, `.agents/plugins/software-factory/skills/factory-release/SKILL.md`, `.agents/plugins/software-factory/agents/factory_release_manager.md` | — |
| 2 | `T-03` | Phase 5 release prompt update in `ship_feature.py` | `.agents/plugins/software-factory/workflows/ship_feature.py` | `T-02` |
| 2 | `T-04` | Dogfood public docs & `v0.9.0` manifest bump | `README.md`, `docs/index.html`, `.agents/plugins/software-factory/README.md`, `.agents/plugins/software-factory/plugin.json` | `T-01`, `T-02` |
| 3 | `T-05` | Template-parity, root `README.md` version-sync & Phase 5 prompt tests | `tests/test_workflows.py` | `T-01`, `T-02`, `T-03`, `T-04` |

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (Intake Public Docs Impact)**: `.agents/plugins/software-factory/templates/prd.template.md` and `factory/templates/prd.template.md` are byte-for-byte identical and contain `### Public Docs & Project Page Impact`; `factory-intake/SKILL.md` and `factory_pm.md` explicitly instruct confirming public doc / project page impact during intake and scoping affected docs into the spec.
- **AC-2 (Gate 2 Walkthrough & Spec Delta Template)**: `.agents/plugins/software-factory/templates/release-packet.template.md` and `factory/templates/release-packet.template.md` are byte-for-byte identical, retain `## 5. Efficiency & Cost Telemetry` with all SPEC-007 markers, and add `## 6. Linear Walkthrough & Key Trade-Offs` (including `Rejected Alternatives`) and `## 7. Spec Delta & Public Docs Reconciliation` (including `Public Docs`).
- **AC-3 (Gate 2 Playbooks & Non-Mutating Phase 5 Prompt)**: `factory-release/SKILL.md`, `factory_release_manager.md`, and `ship_feature.py`'s Phase 5 prompt require populating the Linear Walkthrough and Spec Delta / Public Docs Reconciliation sections in `release-packet.md` without editing the Gate-1 spec file prior to Gate 2 approval, and instruct reconciling recorded spec divergences at Gate 2 execution alongside `Status: shipped`.
- **AC-4 (Automated Version-Sync & Template-Parity Tests)**: `tests/test_workflows.py` dynamically verifies that both `.agents/plugins/software-factory/README.md` and root `README.md` contain `f"v{manifest['version']}"`, verifies byte-for-byte parity and required sections for `prd.template.md` and `release-packet.template.md`, and asserts `ship_feature.py`'s Phase 5 prompt includes Linear Walkthrough and Spec Delta / Public Docs Reconciliation instructions.
- **AC-5 (Dogfooding Docs & `v0.9.0` Bump)**: `.agents/plugins/software-factory/plugin.json` reports `"version": "0.9.0"`, and `.agents/plugins/software-factory/README.md`, root `README.md`, and `docs/index.html` reflect `v0.9.0` and the Gate 2 walkthrough, spec-reconciliation, and doc-sync workflow.
- **AC-6 (Full Verification Suite & Plugin Hygiene)**: `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`, `python3 -B tests/test_workflows.py`, `python3 -B tests/test_cross_platform.py`, `validate_skills.py` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.py` (`PASS`), and `audit_skill_package.py` (`0` blocking findings) all exit `0`.

---

## 6. Security, Privacy & Operational Requirements

- Preserve Gate 1 `specSha256` immutability throughout `ship_feature.py` execution and `resume: true` by deferring spec-file reconciliation edits until Gate 2 execution.
- Keep `factory-intake/SKILL.md` and `factory-release/SKILL.md` well below `validate_skills.py` token and line warning thresholds (`< 2,500` est. tokens, `< 300` lines).
- Preserve all existing `PreToolUse`, `PostToolUse`, and `Stop` hook invariants without weakening any guards.

---

## 7. Open Questions & Decisions (Resolved for Gate 1)

- [x] **SPEC-008 Scope**: Bundle docs-process fixes (intake doc-surface prompt, Gate 2 doc-sync check, root `README.md` version-sync test) with Roadmap Now #4 (Gate 2 Linear Walkthrough & Spec Delta Reconciliation).
- [x] **Spec Delta Reconciliation Timing**: Record divergences in `release-packet.md` during Phase 5, and apply spec-reconciliation edits only at Gate 2 execution alongside `Status: shipped` so `gate1-approved.json` `specSha256` remains valid during `resume: true`.
- [x] **Version Target & Dogfooding**: Bump plugin to `v0.9.0` and include root `README.md` and `docs/index.html` in `SPEC-008`'s own scope to verify the new doc-sync and version-parity guards end-to-end.

---

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-18T04:45:07Z`
- **Run ID**: `RUN-20261218-001`