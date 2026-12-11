# SPEC-006: Regularized Kaizen Self-Improvement & Multi-Tier, Cost-Gated Evaluation Harness

- **Status**: `shipped`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-07`
- **Version Target**: `0.6.0` → `0.7.0`
- **Prerequisite**: `SPEC-005` (`v0.6.0` raw traces `factory/runs/<run-id>/traces/` and `metrics.json`)
- **Roadmap Pair**: Part 2 of 2 (builds on `SPEC-005` runtime traces and efficiency telemetry)

---

## 1. Problem Statement

Research from Meta-Harness, Hugging Face's 10-harness SWE-bench Pro sweep, UW/AI2's matched-compute critique, RRSI, and ModularRSI demonstrates that unregularized outer-loop harness improvement suffers from five systemic failure modes that currently affect the Software Factory's Kaizen and evaluation pipelines:

1. **Summary-only Kaizen mining (Improvement #1b)**: `kaizen_retro.py` clusters only LLM-authored lesson summaries without giving `factory_process_improver` access to raw failure traces or remediation diffs, risking confounded diagnoses.
2. **Self-graded paired skill evals (Improvement #4b)**: `eval_skills.py` `mode="paired"` trusts the evaluated agent's self-reported `{"passed": bool}` output instead of executing `assertion_command` deterministically outside the agent's control.
3. **Unregularized proposal evolution & "memory tax" (Improvement #5)**: `kaizen_retro.py` never reads past `rejected` proposals (allowing repeated dead-end ideas), imposes no atomic edit cap or project-leakage critic on `scope: process` diffs, and lacks an automated structural pruning pass to retire zero-load / zero-lift skills and rules.
4. **No Pareto cost gating or multi-tier transfer awareness (Improvements #6b & #7)**: `lesson.schema.json` does not record `model_tier`, `eval_skills.py` evaluates only on a single default `flash` tier (missing asymmetric regressions where a scaffold lifts `pro` while degrading `flash`), and paired evals / proposals do not track runtime cost deltas alongside quality deltas.
5. **No untouched holdout test split or regression floor (Improvement #8a)**: `trigger-suite.json` and `eval_skills.py` only define `train` and `val` splits—leaving no truly untouched `test` split or full-catalog regression floor to prevent trigger overfitting and continual harness forgetting.

---

## 2. Target Users & Context

- **Users**: Factory maintainers running Kaizen retrospectives (`kaizen_retro.py`, `retro-synthesizer`) and empirical skill evaluations (`eval_skills.py`) across Windows, macOS, and Linux.
- **Environment**: Python 3.8+ stdlib, Antigravity `run_workflow` / subagent engine, `factory/lessons/`, `factory/proposals/`, `factory/evals/skills/`, and `.agents/plugins/software-factory/`.
- **Constraints**:
  - **Python-canonical**: Implement all new logic in stdlib Python (`*.py`); updated `.ps1` helpers (such as `append_lesson.ps1`) delegate to their `.py` counterpart when Python is available.
  - **Preserve Retro Gate**: `kaizen_retro.py` and `factory_process_improver` never silently mutate `<plugin-root>/` or `AGENTS.md` without human approval.
  - **Keep catalog lean**: Remain at **7 skills** and keep `AGENTS.md` strictly within budget.

---

## 3. Scope

### In Scope
1. **Model-Tier & Trace-Pointer Telemetry (`lesson.schema.json` + `append_lesson` + `post_tool_audit.py` + `ship_feature.py`)**:
   - Add optional `model_tier` (`enum: ["flash_lite", "flash", "pro", "inherit", "unknown"]`) and `trace_ref` (relative path to `factory/runs/<run-id>/traces/...`) properties to both `factory/templates/lesson.schema.json` and `.agents/plugins/software-factory/templates/lesson.schema.json`.
   - Update `append_lesson.py` (`--model-tier`, `--trace-ref`; update `append_lesson.ps1` to delegate to `.py` when Python is available) and `skills/record-lesson/SKILL.md`.
   - Update `ship_feature.py`'s `harvest_lessons()` to automatically stamp `model_tier` and `trace_ref` on worker lessons, and record `modelTier` in `post_tool_audit.py` when available in hook metadata.
2. **Strict 3-Way Eval Split Hygiene (`trigger-suite.json` v2.0 + `eval_skills.py`)**:
   - Upgrade `factory/evals/skills/trigger-suite.json` and `.agents/plugins/software-factory/evals/trigger-suite.json` to `schema_version: "2.0"` with a disjoint, balanced `"test"` split (positive + near-miss negative queries for all 7 skills) reserved exclusively for pre-promotion Retro Gate checks.
   - Extend `eval_skills.py` `VALID_SPLITS` to `{"train", "val", "test", "all"}` and add a configurable full-catalog regression floor (`min_f1_floor`, default `0.85`) that flags any sibling skill regressing below floor.
3. **Deterministic External Verifier, Pareto Cost Delta & Multi-Tier Transfer in `eval_skills.py`**:
   - Refactor `eval_skills.py` `mode="paired"` so the workflow script itself deterministically executes `assertion_command` (with timeout, outside agent self-reporting) against each candidate's workspace to compute `passed`.
   - Capture per-arm efficiency metrics (`duration_sec`, `summary_chars`, and workspace audit `tool_calls` when available) for both `with_skill` and `without_skill` arms, classifying each paired task's Pareto status (`pareto_win`, `quality_up_cost_up`, `zero_lift_cost_bloat`, `neutral`, `regression`).
   - Add `eval_models` (list of tiers, e.g., `["flash", "pro"]`) to `eval_skills.py` (`triggers` and `paired` modes), reporting per-tier metrics and flagging `asymmetric_regression: true` whenever a skill improves one tier while degrading another.
4. **Regularized Kaizen Critic, Negative Memory, Raw-Trace Contrastive Mining & Structural Pruning (`check_proposal_regularization.py` + `kaizen_retro.py` + Templates/Skills)**:
   - Add stdlib `.agents/plugins/software-factory/skills/retro-synthesizer/scripts/check_proposal_regularization.py` (`--proposal <path>`, `--max-edits 3`, `--json`) enforcing:
     - **Atomic edit cap**: counts distinct target files/primitives in `## 3. Proposed Diffs` and fails when exceeding `--max-edits` (default `3`).
     - **Process-leakage critic**: scans `scope: process` diff hunks for project-specific leakage (hardcoded `projects/<name>` paths, project-specific identifiers like `GlidePad`/`md-link-doctor`, or host-specific user home paths like `C:/Users/...` or `/Users/...`).
     - **Evidence & regularization completeness**: verifies presence of cited lesson/trace IDs, module tag (`intake|orchestration|verification|context|release|kaizen`), Pareto cost justification, and Pruning/Simplification section.
   - Upgrade `kaizen_retro.py`:
     - **Phase 1**: Deterministically scan `factory/proposals/*.md` for `Status: rejected` / `rolled_back` entries to build a **Negative Memory** digest; resolve available `factory/runs/<run-id>/traces/` & `metrics.json` paths for lesson-referenced runs; and scan local + global skill telemetry to identify zero-load **Pruning Candidates**.
     - **Phase 2**: Provide Negative Memory, raw trace paths (instructing `factory_process_improver` to inspect/grep raw traces & remediation diffs directly), `model_tier` breakdowns, and Pruning Candidates to parallel clustering.
     - **Phase 3**: Require `factory_process_improver` to run `check_proposal_regularization.py` alongside `check_rules_budget.py` and `validate_skills.py`, recording `regularization_status` in `PROPOSAL_SCHEMA`.
   - Update `promotion-proposal.template.md` (workspace & plugin), `skills/retro-synthesizer/SKILL.md`, `agents/factory_process_improver.md`, and `skills/factory-orchestrator/SKILL.md` (adding lean test-time scaling / `pro` escalation vs. skill-bloat guidance).
   - Bump `plugin.json` to `0.7.0` and add deterministic unit tests in `tests/test_cross_platform.py` and `tests/test_workflows.py`.

### Non-Goals (Explicitly Out of Scope)
- Runtime hooks, `snapshot_env.py`, `metrics.json` generation, or anti-test-tampering guards (delivered in `SPEC-005`).
- RL LoRA Harness Adapter weight training (inapplicable while operating on hosted closed-weight models).
- Running live LLM-backed `eval_skills.py` trials inside GitHub Actions CI (CI tests the deterministic helpers, schemas, critics, and parsers offline).

---

## 4. Technical Design & Architecture

### Architecture Overview

```mermaid
flowchart LR
    Raw["factory/lessons/raw/<br/>(+ model_tier, trace_ref)"] --> Ingest["kaizen_retro.py Phase 1"]
    Traces["factory/runs/*/traces/<br/>& metrics.json (SPEC-005)"] --> Ingest
    Rejected["factory/proposals/*.md<br/>(Negative Memory)"] --> Ingest
    Tel["audit.jsonl + Global Telemetry<br/>(Zero-Load Prune Candidates)"] --> Ingest
    Ingest --> Improver["factory_process_improver<br/>(Contrastive Trace Mining)"]
    Improver --> Critics["Deterministic Gates:<br/>check_proposal_regularization.py<br/>check_rules_budget.py<br/>validate_skills.py"]
    Critics --> Eval["eval_skills.py<br/>(3-Way Split, External Verifier,<br/>Multi-Tier & Pareto Cost)"]
    Eval --> Gate["Human Retro Gate<br/>factory/proposals/retro-*.md"]
```

### Key Interfaces & Contracts

- **`check_proposal_regularization.py`**:
  - CLI: `python check_proposal_regularization.py --proposal <path> [--max-edits 3] [--json]`
  - Output JSON: `{ status: "PASS"|"FAIL", proposalPath, editCount, maxEdits, leakageFindings: [{ line, pattern, snippet }], missingSections: [], violations: [] }`; exits `0` on `PASS`, `1` on `FAIL`.
- **`eval_skills.py` Args Extensions**:
  - `split`: `"val"` (default), `"train"`, `"test"`, or `"all"`.
  - `eval_models`: `list[str]` (default `[eval_model]`, supports e.g. `["flash", "pro"]`).
  - `min_f1_floor`: `float` (default `0.85`).
  - External paired assertion execution: `run_external_assertion(cmd, cwd, timeout=60) -> {"passed": bool, "exit_code": int, "duration_sec": float, "output_preview": str}`.
  - Pareto classifier: `classify_pareto(with_pass, without_pass, with_cost, without_cost) -> "pareto_win"|"quality_up_cost_up"|"zero_lift_cost_bloat"|"neutral"|"regression"`.
- **`kaizen_retro.py` Phase 1 Context Additions**:
  - `negative_memory`: list of `{ proposal_file, status, rejected_patterns_summary }` parsed deterministically from `factory/proposals/*.md`.
  - `available_traces`: map of `run_id -> { events_jsonl, round_diffs[], metrics_json }`.
  - `prune_candidates`: list of zero-load skills from local + global telemetry.

### File Ownership Partitioning (Disjoint Parallel Waves)

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Model-tier & trace-ref schema, `append_lesson` & `post_tool_audit` metadata | `.agents/plugins/software-factory/templates/lesson.schema.json`, `factory/templates/lesson.schema.json`, `.agents/plugins/software-factory/skills/record-lesson/scripts/append_lesson.py`, `.agents/plugins/software-factory/skills/record-lesson/scripts/append_lesson.ps1`, `.agents/plugins/software-factory/skills/record-lesson/SKILL.md`, `.agents/plugins/software-factory/hooks/post_tool_audit.py` | — |
| 1 | `T-02` | 3-way `trigger-suite.json` v2.0 (`train` / `val` / untouched `test`) | `factory/evals/skills/trigger-suite.json`, `.agents/plugins/software-factory/evals/trigger-suite.json` | — |
| 1 | `T-03` | Regularization critic script, proposal template, retro & orchestrator docs | `.agents/plugins/software-factory/skills/retro-synthesizer/scripts/check_proposal_regularization.py`, `.agents/plugins/software-factory/templates/promotion-proposal.template.md`, `factory/templates/promotion-proposal.template.md`, `.agents/plugins/software-factory/skills/retro-synthesizer/SKILL.md`, `.agents/plugins/software-factory/agents/factory_process_improver.md`, `.agents/plugins/software-factory/skills/factory-orchestrator/SKILL.md` | — |
| 2 | `T-04` | Hardened `eval_skills.py` (3-way splits, external verifier, Pareto cost, multi-tier) | `.agents/plugins/software-factory/workflows/eval_skills.py` | `T-02` |
| 2 | `T-05` | Regularized `kaizen_retro.py`, `ship_feature.py` lesson tagging & `v0.7.0` bump | `.agents/plugins/software-factory/workflows/kaizen_retro.py`, `.agents/plugins/software-factory/workflows/ship_feature.py`, `.agents/plugins/software-factory/plugin.json`, `.agents/plugins/software-factory/README.md` | `T-01`, `T-03` |
| 3 | `T-06` | Deterministic test suite for critics, schemas, eval helpers & Kaizen parsers | `tests/test_cross_platform.py`, `tests/test_workflows.py` | `T-04`, `T-05` |

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (Model-Tier & Trace-Ref Telemetry)**: Both `lesson.schema.json` files define `model_tier` and `trace_ref`; `append_lesson.py --model-tier flash --trace-ref factory/runs/RUN-1/traces/events.jsonl` writes valid JSON containing both fields; and `ship_feature.py`'s `harvest_lessons()` deterministically attaches `model_tier` and `trace_ref` without breaking backwards compatibility when omitted.
- **AC-2 (3-Way Eval Split Hygiene)**: Both `trigger-suite.json` files (`schema_version: "2.0"`) contain non-empty, balanced positive and negative queries across `train`, `val`, and `test` splits for all 7 skills with zero duplicate query IDs or duplicate query strings across splits.
- **AC-3 (External Verifier, Pareto Cost & Multi-Tier Detection in `eval_skills.py`)**: `eval_skills.py` accepts `split="test"` and `eval_models=["flash", "pro"]`; its paired external verifier executes `assertion_command` deterministically (ignoring a mocked agent's self-reported `passed: true` when the assertion exits non-zero); its Pareto classifier accurately labels `pareto_win`, `quality_up_cost_up`, `zero_lift_cost_bloat`, and `regression`; and its multi-tier aggregator flags `asymmetric_regression: true` on synthetic diverging tier scores.
- **AC-4 (Proposal Regularization & Leakage Critic)**: `check_proposal_regularization.py` exits `0` on compliant proposals (`<= 3` atomic edits, zero process leakage, Pareto cost & prune sections present) and exits `1` on synthetic violations (4+ edits, `scope: process` diff referencing `projects/GlidePad` or `C:/Users/...`, or missing Pareto/pruning sections).
- **AC-5 (Regularized Raw-Trace Kaizen Workflow)**: `kaizen_retro.py` deterministically parses `rejected`/`rolled_back` proposals from `factory/proposals/` into negative memory, resolves `factory/runs/<run-id>/traces/` & `metrics.json` paths for lesson-linked runs, surfaces zero-load pruning candidates, and includes `regularization_status` in `PROPOSAL_SCHEMA`.
- **AC-6 (Multi-OS Suite, Plugin Hygiene & Budget)**: `tests/run_all_tests.ps1`, `python -B tests/test_workflows.py`, `python -B tests/test_cross_platform.py`, `validate_skills.py` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.py` (`PASS`), and `audit_skill_package.py` (`0` blocking findings) all exit `0`, with `plugin.json` bumped to `0.7.0`.

---

## 6. Security, Privacy & Operational Requirements

- `eval_skills.py`'s external verifier must execute `assertion_command` with an explicit timeout (`timeout=60` default) and never grant the evaluated candidate write access to `trigger-suite.json` or `eval_skills.py`.
- `check_proposal_regularization.py` must flag hardcoded user paths and project-specific identifiers in `process` diffs to prevent private workspace data or project quirks from leaking into global factory skills/rules.
- All Python helpers remain stdlib-only (`>= 3.8`) and cross-platform across Windows, macOS, and Linux.

---

## 7. Open Questions & Decisions

- [x] Spec split and ordering (Resolved: `SPEC-006` follows `SPEC-005` as Part 2 of 2, targeting `v0.7.0`).
- [x] Python-canonical parity strategy (Resolved: stdlib `*.py` source of truth with `.ps1` delegation for existing `.ps1` helpers).
- [x] Atomic edit budget default for `check_proposal_regularization.py` (Resolved: default `--max-edits 3` targeted primitives per proposal, configurable via CLI flag).

---

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-08T04:08:30Z`
- **Run ID**: `RUN-20261208-002`
