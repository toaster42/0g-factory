# Gate 2 release packet for SPEC-012

**RUN-20261224-002** · v0.11.0 · `factory/spec-012-quality-evals` against `d8f4b3c` · [Gate 2 approved](gate2-approved.json) for PR submission

[Approved specification](../../specs/SPEC-012-test-oracles-doctor-pruning-and-paired-trials.md) · [Gate 1](gate1-approved.json) · [Task graph](task-graph.json) · [Verification](verification-passed.json)

Prepared at 2026-12-24T19:36:57.319428+00:00 for workspace `.`.

## 1. Summary of Changes

The Factory now requires evidence that new tests can fail, flags potentially obsolete model guidance for human review and evaluates skills over repeated pairs. No changes to AGENTS.md or automatic rule removal.

## 2. Acceptance Criteria Traceability

| Criterion | Evidence |
|---|---|
| AC-1 | QA and builder instructions and review rubric require red-state evidence, boundary coverage and optional mutation checks. Skill validators passed. |
| AC-2 | test_spec012_test_oracles verifies legacy receipts, invalid mutation data, missing evidence and mismatched test names. |
| AC-3 | test_spec012_test_oracles exercises new files/functions and critical TO defects. The live diff audit identified both new Python tests. |
| AC-4 | test_doctor_spec012 checks deterministic file/line evidence, clean scans and zero-load telemetry. |
| AC-5 | test_doctor_spec012 and test_kaizen_retro_spec006 cover offline mode, write scope, retro output and default behavior. |
| AC-6 | test_python_skill_helpers_and_stats rejects proposals lacking the required audit section, reference or findings. Both templates match. |
| AC-7 | test_eval_skills_spec006 verifies six isolated arms, pass rates, variance, confidence bounds, cleanup and protection of existing branches. |
| AC-8 | test_eval_skills_spec006 checks missing branches, zero trials, absent assertions, fractional transfer and trials=1 compatibility. |
| AC-9 | run_all_tests.ps1 verifies manifest, fallback and public release text. Package audit, skill validation and rules budget passed. No AGENTS.md changes. |

## 3. Automated Verification Receipts

The [verification receipt](verification-passed.json) records commands, outcomes and observed failures before fixes. The Windows suite includes PowerShell verification, Python workflow and cross-platform tests. Python skill, budget and package checks also ran directly. Independent review checked the project page in Edge at 420, 600 and 1300 pixels.

## 4. Adversarial Review & Remediation Summary

Review found that a missing evaluation branch could silently substitute the parent commit. The verifier now rejects the missing branch, and branch collision tests confirm existing branches survive. The first full run exposed an implicit import in the new oracle test. Explicitly importing `importlib.util` fixed clean-process execution.

### Patch Risk & Blast Radius

- **Patch Risk** is **medium**. The changes affect build approval, proposal validation and the default cost of paired evaluations.
- **Blast Radius** includes workflow callers, QA receipt authors and new promotion proposals. A proposal prepared with an older template needs the doctor section before validation.
- **Risk Rationale**. Shared validation code keeps stop and workflow checks aligned. Real Git fixtures cover isolation and cleanup. The host orchestration and agent outputs were simulated during workflow tests.
- **Caveats / Residual Risk**. Declaration detection uses patterns. Reviewers must check dynamically generated cases and the substance of failure evidence. Audit findings can be false positives. Three pairs give imprecise estimates, even when observed variance is zero. Windows verification does not establish macOS/Linux runtime parity.

## 5. Efficiency & Cost Telemetry

No live model cost or token telemetry was available for this run. The default is six arm executions per task and tier. Use `trials=1` for a single pair. The external 18-run pilot remains on the roadmap.

## 6. Linear Walkthrough & Key Trade-Offs

1. Builder and QA instructions describe red-state and boundary evidence. `ship_feature.py` inspects test changes and refreshes its audit after QA. `stop_quality_gate.py` matches the receipt to files and functions. Missing evidence produces blocking TO defects.
2. `doctor_prune_audit.py` scans guidance and telemetry. `kaizen_retro.py` writes the audit report and supplies candidates to the normal retro process. Both templates and `check_proposal_regularization.py` require an explicit finding or a clean result with the report reference.
3. `eval_skills.py` runs isolated pairs, collects external verdicts and summarizes within-pair differences. Task pass flags use the 50% threshold for compatibility. Inspect fractional deltas and trial records for close results.
4. The manifest, fallback, READMEs, project page and roadmap describe v0.11.0.

**Rejected Alternatives** included automatic deletion of old instructions, mandatory mutation testing and treating unavailable pairs as zero lift. Each could either discard useful guidance, increase routine QA cost or hide missing evidence.

## 7. Spec Delta & Public Docs Reconciliation

The native workflow host was unavailable. The approved tasks were coordinated directly with separate implementation and review agents. The roadmap lists the v0.11.0 capabilities with Gate 2 approval. The external pilot remains open. Public docs and both copies of the proposal template are synchronized.

## 8. Kaizen Lessons Captured

No promotion proposal accompanies this release. The missing-arm and clean-process cases have regression coverage.

## 9. Rollback Plan

Before merge, withhold the branch. After merge, revert the SPEC-012 changes together so the manifest, workflows, validator and templates stay aligned. Preserve historical receipts. Re-run the full suite before redeploying.

## 10. Gate 2 Approval Checklist

- [x] Gate 1 hash and acceptance evidence verified.
- [x] Independent review and automated verification passed.
- [x] Human review of risk, operational changes and delivery authorization.
