# SPEC-012: Test-Oracle Sufficiency Checks, Model-Upgrade `/doctor` Pruning & Multi-Trial Paired Evals

- **Status**: `shipped`
- **Target Project**: `.`
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-24`
- **Track**: `feature`
- **Version Target**: `0.10.0` → `0.11.0`

---

## 1. Problem Statement

Three quality gaps remain open in `factory/knowledge/ROADMAP.md` §Now (item 1) after `SPEC-011` (`v0.10.0`):

1. **Weak newly written tests pass QA unnoticed**: `factory-qa-gate/SKILL.md` and `ship_feature.py` audit *modified/deleted pre-existing* tests, but do not verify that *newly added* tests actually exercise the feature. There is no red-state evidence (observed failure before the fix/implementation, pass after), no requirement for negative/boundary assertions per new behavior, no optional mutation spot-check on critical logic, and no deterministic receipt/gate check to reject tautological or happy-path-only tests.
2. **No model-upgrade subtraction audit (`/doctor`)**: `retro-synthesizer/SKILL.md` and `kaizen_retro.py` detect zero-load skills, but never audit `AGENTS.md`, agent prompts, or `SKILL.md` files for obsolete model-specific workarounds and stale model-version caveats that should be stripped after a model upgrade. Accumulated instructions crowd the rules budget and bias newer models with outdated constraints.
3. **Paired A/B evals are single-shot**: `eval_skills.py` `mode="paired"` executes each task/tier **once** per arm (`parallel([True, False], run_arm)`). A single noisy outcome decides `positive_lift` / `negative_regression` / `pareto_win` with no pass-rate, variance, or confidence reporting, even though the `trials` argument already exists for trigger mode.

---

## 2. Target Users & Context

- **Users**: Factory maintainers and developers running the bundled `0g-factory` plugin on Windows (PowerShell 5.1 / `pwsh`) and POSIX (macOS/Linux), plus human Gate 1 / Retro Gate / Gate 2 reviewers who consume QA receipts, Kaizen proposals, and skill-eval reports.
- **Stack Profile** (from `detect_stack.ps1 -TargetPath .`): `powershell`, `python`; package manager `powershell`.
- **Verification Commands**:
  - `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`
  - `python3 -B tests/test_workflows.py`
  - `python3 -B tests/test_cross_platform.py`
  - `validate_skills.ps1` / `validate_skills.py`, `check_rules_budget.ps1` / `check_rules_budget.py`, `audit_skill_package.ps1` / `audit_skill_package.py`
- **Constraints**:
  - Zero third-party dependencies (PowerShell 5.1 + Python 3.8+ stdlib only; paired-eval statistics must be dependency-free and deterministic).
  - No new workflow files in `.agents/plugins/0g-factory/workflows/` (the pinned workflow set in `tests/test_workflows.py::test_workflows_ast_and_portability` is `bug_triage_and_fix.py`, `eval_skills.py`, `kaizen_retro.py`, `quality_audit.py`, `ship_feature.py`).
  - Keep all `AGENTS.md` files unchanged (`0` bytes added; well below the 24 KB / 20k-token rules budget).
  - Preserve existing `verification-passed.json` and `skill-eval-report.json` consumers; new fields are additive and legacy receipts with no newly added tests remain valid.
  - `doctor_prune_audit.py` and all `/doctor` integration paths are **read-only** and must never edit `<plugin-root>/`, `AGENTS.md`, skills, or agent prompts automatically.

---

## 3. Scope

### In Scope

1. **Test-oracle sufficiency & red-state QA gate (`factory-qa-gate`, `factory_builder`, `factory_qa`, `stop_quality_gate.py`, `ship_feature.py`)**:
   - Add explicit **Test-Oracle Sufficiency & Red-State Verification** rules to `.agents/plugins/0g-factory/skills/factory-qa-gate/SKILL.md`:
     - Every newly added or materially modified test (and every new behavior lacking prior coverage) must have **red-state evidence**: the test failed before the production fix/implementation (or fails when the behavior is reverted), and passes after.
     - At least one **negative-case / boundary assertion** per new behavior or test group (not only happy-path or import/smoke checks); tautological assertions are rejected.
     - **Optional mutation spot-check** on critical logic (revert/perturb one critical line or branch and confirm the new test fails; record killed/survived).
   - Extend `.agents/plugins/0g-factory/skills/factory-qa-gate/references/review-rubric.md`, `agents/factory_qa.md`, and `agents/factory_builder.md` with matching obligations and severity guidance (newly added spec-relevant tests lacking oracle evidence are at least `high` / blocking; builder reports red-state observations).
   - Extend `verification-passed.json` with an additive `testOracles` array:
     ```json
     "testOracles": [
       {
         "file": "tests/test_example.py",
         "testName": "test_rejects_negative_case",
         "redStateObserved": true,
         "redStateEvidence": "command + observed FAIL output before fix / after revert",
         "passAfterFix": true,
         "negativeCase": "describe negative/boundary assertion",
         "mutationSpotCheck": { "performed": true, "description": "...", "killed": true }
       }
     ]
     ```
     Required per entry: `file`, `testName`, `redStateObserved: true`, non-empty `redStateEvidence`, `passAfterFix: true`, non-empty `negativeCase`; `mutationSpotCheck` is optional but validated when present (`performed`, `description`, `killed`).
   - Enforce `testOracles` deterministically in `hooks/stop_quality_gate.py` (`validate_verification_receipt`) and `workflows/ship_feature.py` (`validate_receipt_for_run`): when the run adds new test files or new test functions relative to `base_head_ref`, every new test file (and each detected new test function name) must be covered by a valid `testOracles` entry; missing/incomplete evidence yields explicit validation errors and forces `qa_approved = false`.
   - Extend `ship_feature.py` test-diff audit to record `newTestFiles` and `newTestFunctions` (from `git diff --name-status -M base_ref` + added test declaration lines) in `traces/test-diff-audit.json`, and hard-block missing/invalid oracle evidence in `apply_deterministic_verdict_gates` as a critical defect (`TO-01..N`). Include oracle requirements in initial QA/remediation QA/reviewer prompts.

2. **Model-upgrade `/doctor` subtraction audit (`retro-synthesizer`, `kaizen_retro.py`)**:
   - Add `.agents/plugins/0g-factory/skills/retro-synthesizer/scripts/doctor_prune_audit.py` (Python stdlib, cross-platform):
     - Scans `AGENTS.md` (workspace root, plugin `rules/AGENTS.md`, workspace `factory/**/AGENTS.md`), `.agents/plugins/0g-factory/agents/*.md`, and `.agents/plugins/0g-factory/skills/*/SKILL.md` (plus target-project `AGENTS.md` if present).
     - Detects **model-workaround / stale-model-reference candidates** via documented deterministic patterns: model names/versions (`gemini-*`, `gpt-*`, `claude-*`, `o<N>-*`, `flash`/`flash_lite`/`pro` tier names) adjacent to workaround/limitation cues (`workaround`, `does not support`, `fails on`, `older model`, `prior model`, `model-specific`, `downgrade`, `capability caveat`, `known limitation`, `temporary until`, `avoid ... because`, `flash needs`, `pro only`, etc.).
     - Composes the existing zero-load skill scan (`find_zero_load_prune_candidates` logic; loads local `factory/runs/audit.jsonl` + global `skill-telemetry.jsonl`).
     - Emits schema-versioned JSON (`schemaVersion: "1"`, `generatedAtUtc`, `currentModels`, `scannedFiles`, `candidates[]` with `id`, `file`, `line`, `snippet`, `kind`, `matchedModel`, `matchedCue`, `reason`, `recommendation: "review_for_removal"`, `zeroLoadSkills`, `loadCounts`, `summary`). Read-only; deterministic ordering; exit `0` even when zero candidates found.
   - Extend `workflows/kaizen_retro.py` with optional `audit_mode` argument (`"retro"` default, `"doctor"`):
     - `"doctor"`: deterministic read-only mode — runs the doctor audit + zero-load scan without requiring raw lessons or calling any LLM/agent; writes `factory/runs/<run-id>/doctor-audit.json`; prints a JSON summary (`audit_mode: "doctor"`, `candidates_found`, `zero_load_skills`, `doctor_audit_path`, `proposal_path: null`).
     - `"retro"`: existing retrospective flow, augmented with `model_upgrade_prune_candidates` in the proposal-authoring prompt/context and `proposal_out` alongside `zero_load_prune_candidates`.
   - Update `.agents/plugins/0g-factory/skills/retro-synthesizer/SKILL.md`, `agents/factory_process_improver.md`, and both the workspace and bundled copies of `promotion-proposal.template.md` to document the periodic `/doctor` audit invoked via `kaizen_retro.py` (`audit_mode="doctor"`) or standalone script, with a mandatory `### Model-Upgrade Subtraction Audit (/doctor)` section in proposals (listing candidates + audit artifact path, or explicitly "none found"). Extend `check_proposal_regularization.py` to validate that section/artifact reference without weakening existing pruning, budget, or project-leakage checks.

3. **Multi-trial paired A/B evals (`eval_skills.py`)**:
   - `mode="paired"` reuses the existing `trials` argument (default `3`) for **paired** arms as well as trigger mode. Each tier × task runs `trials` paired iterations; each iteration runs the `with-skill` and `no-skill` arms in parallel in isolated workspaces/worktrees with **per-trial unique branch and sandbox names** (`.../<task>/<tier>/<arm>/t<trial>`), cleaned up safely per trial.
   - Per-trial records are retained and per-task aggregates are emitted with dependency-free statistics:
     - `trials_run`, `with_skill_pass_rate`, `without_skill_pass_rate`, `pass_rate_delta`, per-arm mean/stddev duration/summary/tool-calls/cost_proxy, `success_rate_delta_variance` / `stddev` (sample, `ddof=1` when `trials_run > 1`), and `success_rate_delta_ci95` (`[low, high]` via two-sided 95% normal approximation clamped to `[-1, 1]`; `null` when `trials_run < 2`), plus cost-delta `mean`/`stddev`/`ci95`.
     - Preserves legacy per-task keys (`with_skill_passed`, `without_skill_passed`, `delta`, `classification`, `pareto_status`, `with_skill_metrics`, `without_skill_metrics`, `cost_delta`, `cost_ratio`, `verifier_disconnect`, `harness_tampering`, `with_skill_assertion`, `without_skill_assertion`) using documented aggregates: task-level pass flag = pass rate `>= 0.5`; `delta` = integer difference of task-level pass flags; when `trials == 1` every legacy field is identical to current single-trial output.
     - **Zero-sample guards**: `trials_run >= 1`, every scheduled trial produces a result and external assertion evaluation, `evaluated_pairs == trials_run`; zero/mismatched evaluated pairs fail loudly (non-zero exit / error) instead of emitting pass-looking metrics. No silent `0.0` fallback for uncomputed statistics.
   - `detect_asymmetric_paired_transfer` uses multi-trial `success_rate_delta` (or `pass_rate_delta`) when present and falls back to legacy `delta` for backward compatibility.
   - Update `eval_skills.py` docstring/args documentation and any eval coverage records (`report["paired_eval_meta"]` or equivalent sample counts/trials).

4. **Tests, version bump & docs sync**:
   - Extend `tests/test_workflows.py` and `tests/test_cross_platform.py` (and `tests/test_plugin_and_hooks.ps1` if receipt/hook validation is exercised there) with deterministic coverage for all three areas:
     - Oracle audit: new test file/function detection, receipt validation pass/fail cases, deterministic `TO-*` hard block, legacy receipt compatibility, skill/rubric contracts.
     - `/doctor`: scanner candidates/clean fixture/line evidence/zero-load composition, offline `kaizen_retro.py` doctor mode (no agent calls, writes `doctor-audit.json`), retro-mode prompt/out includes model-upgrade candidates, proposal regularization section check.
     - Paired trials: mocked 3-trial runs assert pass rates, variance/stddev/CI, per-trial branch uniqueness, zero-sample guard failure, and explicit `trials: 1` backward compatibility; update existing `test_eval_skills_spec006` fixtures for the new default.
   - Bump `.agents/plugins/0g-factory/plugin.json` and `ship_feature.py` `read_plugin_version()` fallback from `0.10.0` → `0.11.0`; sync `README.md`, `.agents/plugins/0g-factory/README.md`, `docs/index.html`, and `factory/knowledge/ROADMAP.md` (mark only Roadmap Now item 1 shipped under `SPEC-012` / `v0.11.0`).

### Public Docs & Project Page Impact

- `README.md` — bump bundled plugin version to `v0.11.0` and mention test-oracle/red-state QA checks, `/doctor` model-upgrade pruning, and multi-trial paired evals.
- `.agents/plugins/0g-factory/README.md` — bump header/release blurb to `v0.11.0` and summarize the three features.
- `docs/index.html` — bump version badge to `v0.11.0` and update feature highlights accordingly.
- `factory/knowledge/ROADMAP.md` — sync the shipped table and Now item 1 through `SPEC-012` / `v0.11.0`.

### Roadmap Alignment Check

- **Roadmap File**: `factory/knowledge/ROADMAP.md`
- **Matches Existing Roadmap Item?**: `Yes` — Roadmap **Now** item 1 covers all three capabilities. External validation and the 18-run pilot remain separate deliverables.
- **Classification**: `roadmap_feature` (`Track: feature`, `v0.10.0` → `v0.11.0`).
- **Roadmap Spec Number Adjustment**: `None` — roadmap **Now** already targets `SPEC-012`; `SPEC-012` is assigned as requested.

### Non-Goals (Explicitly Out of Scope)

- Full mutation-testing framework, coverage thresholds, or LLM-as-judge test-quality scoring beyond receipt evidence and optional mutation spot-checks.
- Automatically deleting or editing instructions during `/doctor`; all removals remain human-gated through Promotion Proposals / explicit approval.
- Changing default model routing, pricing config, or trigger-mode `trials` semantics.
- Adding new workflow files to `workflows/` or new hooks.
- Enforcing oracle evidence on pre-existing unchanged tests or legacy receipts with no new tests.
- Editing historical specs/proposals or any `AGENTS.md` file.

---

## 4. Functional Requirements & User Stories

1. As a **QA reviewer**, I want deterministic `testOracles` receipt checks and clear red-state/negative-case rules so weak or tautological new tests cannot pass Gate QA.
2. As a **factory maintainer**, I want a read-only `/doctor` model-upgrade audit that lists stale model workarounds and zero-load skills so I can safely subtract obsolete guidance in a human-gated proposal.
3. As an **eval engineer**, I want `eval_skills.py` paired mode to run multiple isolated trials and report pass rates, variance, and confidence intervals so A/B skill decisions are not driven by a single noisy run.
4. As a **release reviewer**, I want version numbers, roadmap status, and public docs synced to `v0.11.0` so shipped capabilities are discoverable and consistent.

---

## 5. Technical Design & Architecture

```mermaid
flowchart LR
    A[Builder/QA writes new tests] --> B[ship_feature.py audit_test_tampering<br/>newTestFiles + newTestFunctions]
    B --> C[traces/test-diff-audit.json]
    C --> D[apply_deterministic_verdict_gates<br/>TO-* hard block + receipt validation]
    E[verification-passed.json + testOracles] --> D
    D --> F[stop_quality_gate.py<br/>validate_verification_receipt]
    G[kaizen_retro.py audit_mode=doctor] --> H[doctor_prune_audit.py<br/>AGENTS/agents/skills scan + zero-load]
    H --> I[factory/runs/run-id/doctor-audit.json]
    I --> J[retro proposal: Model-Upgrade Subtraction Audit]
    K[eval_skills.py mode=paired trials=N] --> L[per-trial isolated arms t1..tN]
    L --> M[variance/stddev/95% CI + zero-sample guards]
```

### Test-Oracle Receipt Contract (`verification-passed.json`)

```json
"testOracles": [
  {
    "file": "tests/test_example.py",
    "testName": "test_negative_boundary",
    "redStateObserved": true,
    "redStateEvidence": "pytest ... -> FAILED before fix; PASSED after fix",
    "passAfterFix": true,
    "negativeCase": "invalid input raises ValueError",
    "mutationSpotCheck": { "performed": false, "description": "", "killed": null }
  }
]
```

- Validation rejects missing `testOracles` entries for detected new test files/functions, `redStateObserved != true`, empty `redStateEvidence`/`negativeCase`, or `passAfterFix != true`.
- `mutationSpotCheck` when `performed: true` must include a non-empty `description` and boolean `killed`.

### `/doctor` Audit Contract (`doctor-audit.json`)

```json
{
  "schemaVersion": "1",
  "generatedAtUtc": "2026-12-24T00:00:00Z",
  "auditMode": "doctor",
  "currentModels": [],
  "scannedFiles": ["AGENTS.md", ".agents/plugins/0g-factory/rules/AGENTS.md"],
  "candidates": [
    {
      "id": "DOC-01",
      "file": ".agents/plugins/0g-factory/skills/example/SKILL.md",
      "line": 12,
      "snippet": "...",
      "kind": "model_workaround",
      "matchedModel": "flash",
      "matchedCue": "workaround",
      "reason": "Possible obsolete model-specific workaround; verify before removal.",
      "recommendation": "review_for_removal"
    }
  ],
  "zeroLoadSkills": ["factory-release"],
  "loadCounts": { "factory-intake": 1, "factory-release": 0 },
  "summary": { "filesScanned": 2, "candidatesFound": 1, "zeroLoadSkillsFound": 1 }
}
```

### Paired Multi-Trial Result Contract (`skill-eval-report.json`)

Each item in `paired_eval` / `paired_by_tier[tier]` includes legacy fields plus:
- `trials_run`, `trials[]` (per-trial `trial`, arm pass booleans, durations, costs, assertions, `verifier_disconnect`, `harness_tampering`),
- `with_skill_pass_rate`, `without_skill_pass_rate`, `pass_rate_delta`, `success_rate_delta`,
- `success_rate_delta_variance`, `success_rate_delta_stddev`, `success_rate_delta_ci95` (`null` when `trials_run < 2`), `ci_method: "normal_approx_95"`,
- `with_skill_metrics` / `without_skill_metrics` with mean `duration_sec`, `summary_chars`, `tool_calls`, `cost_proxy` plus `duration_sec_stddev` / `cost_proxy_stddev`,
- `cost_delta`, `cost_delta_stddev`, `cost_ratio`, `evaluated_pairs`, `evaluated_trials`.

### File Ownership Partitioning (Disjoint Parallel Waves)

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | QA oracle rules, rubric/agent guidance & receipt validation | `.agents/plugins/0g-factory/skills/factory-qa-gate/**`, `.agents/plugins/0g-factory/agents/factory_qa.md`, `.agents/plugins/0g-factory/agents/factory_builder.md`, `.agents/plugins/0g-factory/hooks/stop_quality_gate.py` | — |
| 1 | `T-02` | `ship_feature.py` new-test oracle audit, deterministic gate & prompts | `.agents/plugins/0g-factory/workflows/ship_feature.py` | — |
| 1 | `T-03` | `/doctor` scanner, `kaizen_retro.py` audit mode, retro skill/template/regularization updates | `.agents/plugins/0g-factory/skills/retro-synthesizer/**`, `.agents/plugins/0g-factory/workflows/kaizen_retro.py`, `factory/templates/promotion-proposal.template.md`, `.agents/plugins/0g-factory/templates/promotion-proposal.template.md`, `.agents/plugins/0g-factory/agents/factory_process_improver.md` | — |
| 1 | `T-04` | `eval_skills.py` multi-trial paired execution, statistics & zero-sample guards | `.agents/plugins/0g-factory/workflows/eval_skills.py` | — |
| 1 | `T-05` | Version bump `0.11.0`, roadmap sync & public docs | `.agents/plugins/0g-factory/plugin.json`, `README.md`, `.agents/plugins/0g-factory/README.md`, `docs/index.html`, `factory/knowledge/ROADMAP.md` | — |
| 2 | `T-06` | Automated tests for oracle gate, `/doctor`, multi-trial paired evals & version contracts | `tests/test_workflows.py`, `tests/test_cross_platform.py`, `tests/test_plugin_and_hooks.ps1` | `T-01`, `T-02`, `T-03`, `T-04`, `T-05` |

---

## 6. Acceptance Criteria (Testable)

- **AC-1 (QA oracle rules & guidance)**: `.agents/plugins/0g-factory/skills/factory-qa-gate/SKILL.md` and `references/review-rubric.md` require red-state-before-fix/pass-after-fix evidence, at least one negative/boundary assertion per new behavior/test group, rejection of tautological/happy-path-only new tests, and an optional mutation spot-check on critical logic; `agents/factory_qa.md` and `agents/factory_builder.md` document matching receipt reporting and red-state observation duties. Skill validation passes with `0` violations.
- **AC-2 (`testOracles` receipt schema & fail-closed validation)**: `verification-passed.json` accepts the documented `testOracles[]` shape; `hooks/stop_quality_gate.py::validate_verification_receipt` and `ship_feature.py::validate_receipt_for_run` return validation errors (and `ship_feature.py` forces `qa_approved = false`) when newly added test files/functions lack complete valid evidence (`redStateObserved: true`, non-empty `redStateEvidence`, `passAfterFix: true`, non-empty `negativeCase`), while legacy receipts with no newly added tests continue to validate successfully.
- **AC-3 (Deterministic new-test oracle audit & hard block in `ship_feature.py`)**: `ship_feature.py` detects `newTestFiles` and `newTestFunctions` relative to `base_head_ref`, records them in `traces/test-diff-audit.json`, and `apply_deterministic_verdict_gates` hard-blocks missing/invalid oracle evidence as critical `TO-*` defects; initial/remediation QA and reviewer prompts include the oracle audit obligations. Covered by deterministic mock/unit tests.
- **AC-4 (`/doctor` deterministic subtraction scanner)**: `.agents/plugins/0g-factory/skills/retro-synthesizer/scripts/doctor_prune_audit.py` is read-only, stdlib-only, cross-platform, and emits schema-versioned JSON with file/line/snippet evidence for model-workaround/stale-model candidates across scanned `AGENTS.md`, `agents/*.md`, and `skills/*/SKILL.md` files plus zero-load skill candidates; clean fixtures yield zero candidates; results are deterministic and exit `0`.
- **AC-5 (`kaizen_retro.py` `audit_mode` integration)**: `kaizen_retro.py` accepts `audit_mode="retro"` (default) or `"doctor"`; doctor mode runs without raw lessons or LLM calls, writes `factory/runs/<run-id>/doctor-audit.json`, and prints a JSON summary with `audit_mode: "doctor"`; retro mode includes model-upgrade subtraction candidates in the proposal context/`proposal_out` alongside `zero_load_prune_candidates`; existing SPEC-006 retro behavior remains green.
- **AC-6 (`/doctor` skill guidance & proposal regularization)**: `retro-synthesizer/SKILL.md` documents the periodic `/doctor` model-upgrade subtraction workflow (invocation via `kaizen_retro.py audit_mode="doctor"` or the standalone script) and keeps edits strictly human-gated; both workspace and bundled copies of `promotion-proposal.template.md` include the `### Model-Upgrade Subtraction Audit (/doctor)` section; `check_proposal_regularization.py` validates that section/audit artifact reference; `agents/factory_process_improver.md` reflects the audit responsibility.
- **AC-7 (Multi-trial paired eval execution & statistics)**: `eval_skills.py` `mode="paired"` runs `trials` iterations (default `3`) per tier × task, each trial executing both arms in isolated per-trial branches/worktrees with unique names and safe cleanup; report entries include per-trial records, pass rates, `pass_rate_delta`, sample variance/stddev, `success_rate_delta_ci95` (`null` when `trials_run < 2`, otherwise 95% normal-approximation clamped to `[-1, 1]`), cost/duration aggregates with stddev, and `evaluated_pairs == trials_run`.
- **AC-8 (Zero-sample guards, multi-tier transfer & eval test coverage)**: Paired eval aborts/fails loudly on zero or mismatched evaluated trials/pairs and never emits placeholder `0.0` statistics; `detect_asymmetric_paired_transfer` uses multi-trial success-rate delta with legacy `delta` fallback; existing `test_eval_skills_spec006` passes with explicit single-trial fixtures and new mocked tests verify 3-trial variance/CI, pass rates, branch uniqueness, zero-sample rejection, and `trials: 1` backward compatibility.
- **AC-9 (Version bump `v0.11.0`, roadmap/doc sync & full suite)**: `plugin.json` reports `"version": "0.11.0"`; `ship_feature.py` fallback version is `0.11.0`; `README.md`, `.agents/plugins/0g-factory/README.md`, and `docs/index.html` reflect `v0.11.0` and describe the three features; `factory/knowledge/ROADMAP.md` marks only Roadmap Now item 1 shipped under `SPEC-012` / `v0.11.0`; `AGENTS.md` files are unchanged (`0` bytes diff); `tests/run_all_tests.ps1`, `tests/test_workflows.py`, `tests/test_cross_platform.py`, `validate_skills.{py,ps1}`, `check_rules_budget.{py,ps1}`, and `audit_skill_package.{py,ps1}` all exit `0`.

---

## 7. Security, Privacy & Operational Requirements

- **Fail-closed QA validation**: Malformed JSON, missing `testOracles` fields, or evidence mismatches for new tests must produce blocking receipt errors; never default missing evidence to pass.
- **Read-only `/doctor`**: `doctor_prune_audit.py` and `kaizen_retro.py audit_mode="doctor"` perform no writes outside `factory/runs/<run-id>/doctor-audit.json` and never edit plugin files, `AGENTS.md`, skills, or prompts.
- **No silent metric fallbacks**: Paired-eval statistics must assert non-zero evaluated pairs/trials and keep uncomputed CIs as `null` rather than fabricating `0.0`.
- **Isolation & cleanup**: Multi-trial paired arms use per-trial unique branches/worktrees and existing harness-tampering checks/cleanup; parent checkout remains untouched; pre-existing branches are never deleted.
- **Cross-platform paths & stdlib only**: Normalize paths for Windows/POSIX comparisons; zero third-party dependencies; JSON output encoded UTF-8.
- **Human-gated pruning**: `/doctor` candidates are advisory inputs to proposals; all removals remain subject to Retro Gate human approval and rules-budget checks.
- **No regression to existing guards**: `pre_tool_safety`, Option B elevation grants, anti-test-tampering rules, and `AGENTS.md` budgets remain unchanged.

---

## 8. Open Questions & Decisions

- [x] **OQ-1 (Release scope & version)**: Bundle all three Roadmap Now areas into one `Track: feature` spec and bump the plugin `0.10.0` → `0.11.0` (public docs synced). *(Resolved via user selection.)*
- [x] **OQ-2 (Test-oracle enforcement level)**: Use the hybrid deterministic gate — require per-new-test receipt `testOracles` evidence (red-state, negative/boundary case, pass-after-fix) with hard blocks when missing; mutation spot-check optional/recommended for critical logic and validated when recorded. *(Resolved via user selection.)*
- [x] **OQ-3 (`/doctor` implementation shape)**: Extend `kaizen_retro.py` with `audit_mode` (`"retro"` default | `"doctor"`) plus deterministic `retro-synthesizer/scripts/doctor_prune_audit.py`; no new workflow files; read-only audit artifact + human-gated proposal section. *(Resolved via user selection.)*
- [x] **OQ-4 (Paired eval trials & statistics)**: Reuse `trials` (default `3`) for paired arms; dependency-free mean/stddev/pass-rate/cost aggregates and 95% normal-approximation CI (clamped, `null` when `< 2` trials); preserve legacy fields; deterministic zero-sample guards; `trials: 1` reproduces single-trial behavior. *(Resolved via user selection.)*
- [x] **OQ-5 (Roadmap classification)**: `roadmap_feature` (`Track: feature`); `SPEC-012` matches Roadmap Now item 1, so no roadmap spec-number adjustment is needed at intake. *(Resolved per roadmap.)*

---

## 9. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-24T19:28:35Z`
- **Run ID**: `RUN-20261224-002`