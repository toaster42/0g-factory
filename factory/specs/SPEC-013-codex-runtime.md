# SPEC-013: Codex runtime integration and evaluation

- **Status**: `shipped`
- **Target Project**: `.`
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-24`
- **Track**: feature
- **Version Target**: `0.12.0` (proposed)

## 1. Problem Statement

Can a developer install 0G Factory in a clean Codex environment, complete an external change, recover from an interruption and present trustworthy evidence for human release review?

The intake workstation has Codex CLI 0.180.0 and all eight Factory skills visible in T3 Code. The user-level intake junction points into this checkout. That can conceal missing installation steps, stale versions and missing helpers. Skill discovery alone says nothing about whether the host invokes or honors Factory checks.

## 2. Target Users & Context

Developers running Codex CLI on Windows and maintainers deciding whether to include Codex in the external pilot. Check Codex through T3 Code separately. Record the actual version and host for every observation. The detected Factory stack is PowerShell and Python.

## 3. Scope

### In Scope

1. Establish a baseline in an isolated profile. Inventory skill resolution, helper paths, host approvals, hook payloads and observed effects before choosing which adapters are needed.
2. Provide one reversible project-scoped installation path, a read-only diagnostic and a Codex guide for the existing single-agent sequential workflow.
3. Integrate the four existing Factory hook responsibilities where supported. Supply explicit checks for gaps and demonstrate safe recovery and release preparation.
4. Evaluate one reproducible GlidePad regression in isolated checkouts using Codex CLI and an established Factory runtime. Run a separate T3 Code discovery and gate smoke test.

### Public Docs & Project Page Impact

Update `README.md`, `docs/index.html` and new `docs/codex.md` with setup, verification, supported hosts, limitations, recovery and removal. Include installer help and the measured support decision. Keep the existing runtime instructions available.

### Roadmap Alignment Check

- **Roadmap File**: `factory/knowledge/ROADMAP.md`
- **Matches Existing Roadmap Item?**: Yes, advance the Codex runtime evaluation ahead of external benchmarking.
- **Classification**: `roadmap_feature`
- **Roadmap Spec Number Adjustment**: Codex takes SPEC-013. The pilot-informed proposal moves to SPEC-014.

### Non-Goals (Explicitly Out of Scope)

The 18-run pilot, model ranking, parallel orchestration, a new workflow engine, marketplace publication, GUI installer, cloud runtime and full IDE parity. No changes to GlidePad's primary checkout or release. No automatic trust grants or release actions.

## 4. Functional Requirements & User Stories

- As a developer, I can identify the exact installed skill sources, verify helper access, see which checks are active and undo setup without disturbing other tools.
- As an operator, I can take an approved spec through planning, implementation, review, QA and release preparation in Codex without Antigravity-specific orchestration calls.
- As a reviewer, I can distinguish observed host enforcement, explicit Factory validation and human checks, and reproduce the decision from retained evidence.

## 5. Acceptance Criteria (Testable)

- **AC-1**: Capture a pre-install baseline and a fresh-session post-install inventory. On Windows, discover all eight bundled skills exactly once and invoke intake and stack detection from an external repository with spaces in its path. Resolve actual helper and template locations. Detect duplicate or stale sources in a separate fixture.
- **AC-2**: Install twice with identical results. A foreign skill, existing hook registration or conflicting file is preserved and reported. Uninstall removes only unchanged, owned entries. Verify clean and shared-install scenarios, including a pre-existing link into this checkout. Diagnostics make no writes and distinguish missing CLI, missing helper, unresolved trust and ready states.
- **AC-3**: For SessionStart, PreToolUse, PostToolUse and Stop, record a fixture result and a live observation or explicit unsupported reason per host. Demonstrate a harmless allowed action, a simulated prohibited release action, a redacted audit event and an incomplete verification receipt. Claim blocking only when evidence shows the attempted action did not execute. Surface any uncovered tool paths.
- **AC-4**: The Codex build entry check rejects missing, mismatched or stale Gate 1 evidence before implementation. A valid approval produces a task graph tied to the same spec, run and base revision. A missing or invalid QA receipt blocks release readiness. A valid run produces a release packet and stops for Gate 2 without push, PR, merge or publication. Exercise negative cases with inert fixtures.
- **AC-5**: Interrupt after a completed checkpoint. Resume in a fresh session with the same run ID, preserve work and skip completed steps. Reject a changed spec or conflicting worktree with a recovery instruction. Demonstrate that a failed or interrupted run cannot report a successful release review.
- **AC-6**: Repeat one independently approved external regression task on Codex CLI and the reference runtime. Retain both outcomes, including failures. Require an observed failing regression before the fix, a passing rerun, a boundary check and independent verification for each successful arm. A missing arm leaves the comparison incomplete.
- **AC-7**: Produce a run-scoped evaluation report with the comparison, T3 smoke results, capability matrix, manual steps, evidence links and a support decision per host. A missing live check cannot count as a pass. Apply the decision rules below.
- **AC-8**: Verify documented setup through the first intake prompt from a clean clone, then removal. Check public links and commands. Run existing PowerShell and Python suites plus new offline fixtures without a Codex login. Record OS coverage and any untested platforms.

## 6. Security, Privacy & Operational Requirements

Keep host approval and sandbox settings intact. No credential copying, raw session transcripts or secret values in reports. Use synthetic data for hook fixtures and a local stub for release commands. Never test a block by attempting a real publication. Separate host permission prompts from Factory approvals. A hook that can only warn must be labeled advisory.

## 7. Open Questions & Decisions

Proposed defaults for Gate 1 are Windows CLI first, T3 Code smoke coverage, Antigravity as the reference runtime and GlidePad as the external target. Use the same sequential procedure in both arms. Document unavailable environments as blockers. The external task needs its own scoped spec and Gate 1 approval before product edits. These two runs stay outside the 18-run pilot.

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-24T20:52:23Z`
- **Run ID**: `RUN-20261224-003`
---

# Technical Spec: SPEC-013 — Codex runtime integration and evaluation

- **Linked PRD**: `factory/specs/SPEC-013-codex-runtime.md` (above)
- **Target Project**: `.`
- **Stack Profile**: PowerShell 5.1 and Python 3.8+ standard library. Codex CLI is required for live qualification only.

## 1. Architecture Overview

Use [Codex skill discovery](https://developers.openai.com/codex/skills/) and [Codex hooks](https://developers.openai.com/codex/hooks/) as the starting contracts. Verify them against the installed client. Use project-local `.agents/skills/` and opt-in trusted project hook configuration where supported. Reuse matching shared registrations. Keep the plugin tree intact so sibling scripts and templates resolve. Avoid duplicate skill copies.

Follow the existing `factory-orchestrator/references/single-agent-mode.md` sequence with the workspace's stricter receipt requirement. Explicitly invoke the existing gate validators at phase boundaries. Do not depend on a Stop event to prevent an earlier action. Adapt event inputs and decisions at the host boundary, keeping Factory policy in the existing validators. If a policy cannot be reused safely, report the gap and restrict support.

## 2. Interfaces, Data Models & Contracts

- Proposed entry point `scripts/install-codex.ps1 -TargetProject <path>` with `-Check`, `-EnableHooks` and `-Uninstall`. Check mode returns a machine-readable status and nonzero exit for missing prerequisites or conflicts. Track ownership by destination and source or content digest. Restore partial installations on failure.
- Retain the existing Gate 1, task graph, verification and release packet formats. Persist progress in the run directory. On resume validate approval hash, base revision, completed task evidence and expected working changes before continuing.
- Write `factory/runs/<run-id>/codex-evaluation.md`. For each capability list host/version, expected effect, actual effect, enforcement mechanism, evidence path and fallback. Distinguish unsupported, untested and failed cases.
- Freeze the external commit, brief, acceptance checks, tool access and budget before either arm starts. Match model and effort where possible and disclose differences. Use independent clean checkouts and separate run records. Record criteria passed, defects, elapsed and human time, interventions, retries, cost when available and release readiness. Mark missing metrics unavailable. One pair supports a feasibility decision only.

### Support decision

- **Ready for pilot** requires demonstrated install, gate checks, recovery, independent QA, a successful external task and verified enforcement of required controls on the declared paths.
- **Supervised only** requires a successful task and valid receipts, with demonstrated human procedures for each enforcement gap.
- **Blocked** applies to failed mandatory checks, missing evidence or an untested substitute. T3 smoke coverage alone cannot qualify T3 for the pilot. A blocked result is a valid evaluation finding and leaves unmet integration criteria open.

## 3. File Ownership Partitioning (Disjoint Parallel Waves)

1. Baseline and setup own `scripts/install-codex.ps1` and installer fixtures in `tests/`.
2. Runtime integration owns host adapters under `scripts/codex/` and gate, hook and recovery fixtures in `tests/`. Reuse existing plugin code read-only. Keep `AGENTS.md` and the bundled plugin unchanged.
3. Qualification owns run evidence, `README.md`, `docs/index.html` and `docs/codex.md`. Publish support claims only to the level demonstrated.

## 4. Verification & Test Strategy

- **Unit tests**: AC-1–3 cover temporary project roots, collisions, rollback, event translation, malformed input and redaction. AC-4–5 cover receipts and interrupted checkpoints. Include failing-before and passing-after evidence for new behavior.
- **Integration / E2E tests**: AC-1–7 use fresh CLI sessions, a T3 smoke session and the approved external pair. Capture manual observations separately from offline fixtures.
- **Regression and static checks**: AC-8 runs `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`, `python3 -B tests/test_workflows.py` and `python3 -B tests/test_cross_platform.py` using the available Python 3 launcher. Register new offline tests in the suite. Check documentation links and installer help.

## 5. Risks & Rollback Plan

Shared skill links may mask setup failures. Repeat discovery in a clean profile. Host event semantics and trust settings may differ across versions. Retest after upgrades. On rollback remove owned registrations, preserve changed files and evaluation evidence, and verify prior runtime discovery still works.

## Gate 2 delivery scope

Approved for branch push and PR submission on 2026-12-24. The Windows CLI requires supervision. T3 Code passed the current-session smoke check only. Version 0.12.0 remains proposed. See the [evaluation](../runs/RUN-20261224-003/codex-evaluation.md).
