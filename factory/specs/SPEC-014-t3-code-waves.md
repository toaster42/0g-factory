# SPEC-014: T3 Code detection and parallel waves

- **Status**: `shipped`
- **Target Project**: `.`
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-24`
- **Track**: feature
- **Version Target**: `0.13.0` (proposed)

## 1. Problem Statement

The stack detector identifies the project toolchain. A developer running Factory through T3 Code also needs the planner to recognize the active host and use its available operations for parallel work.

## 2. Target Users & Context

Factory operators in T3 Code, standalone Codex, Antigravity and CI. This checkout uses Python and PowerShell.

## 3. Scope

### In Scope

Detect request origin, select a supported execution path, coordinate independent builders and read-only checks, and preserve recovery evidence.

### Public Docs & Project Page Impact

Update `README.md`, `docs/codex.md` and `docs/index.html` with detection, execution choices, recovery and tested limitations.

### Roadmap Alignment Check

- **Roadmap File**: `factory/knowledge/ROADMAP.md`
- **Matches Existing Roadmap Item?**: Yes, extends SPEC-013's T3 Code evaluation.
- **Classification**: `roadmap_feature`
- **Roadmap Spec Number Adjustment**: Move the pilot-informed proposal to SPEC-015.

### Non-Goals (Explicitly Out of Scope)

No new top-level threads, scheduled jobs, provider changes, automatic publishing or changes to approval policy.

## 4. Functional Requirements & User Stories

As an operator, I can see which host and execution mode Factory selected and why. Independent work within a wave can overlap. Dependent work waits for verified inputs. I can resume without duplicating active builders.

## 5. Acceptance Criteria (Testable)

- **AC-1**: Python and PowerShell, including the no-Python path, return matching host hints with and without environment snapshots. Test absent, blank and populated T3 thread markers, CLI-only installs and greenfield targets. Preserve existing stack fields and commands.
- **AC-2**: Confirm T3 through trusted active session context and available host tools. Handle missing markers, inherited markers outside T3, unavailable tools and denied probes. Record the selected route and reason. Preserve existing non-T3 behavior and explicit serial mode.
- **AC-3**: After Gate 1, demonstrate two independent builders running concurrently in T3 and a dependent task starting only after both changes pass ownership and integration checks. Respect concurrency limits, path conflicts and host delegation rules. Keep small single-agent tasks on the fast path.
- **AC-4**: Exercise completion, failure, cancellation and interrupted resume. Persist task references and outcomes in run checkpoints. Reconcile outstanding work before retry. Block dependents on failure, ambiguous state or merge conflict. Never silently rerun dispatched work locally.
- **AC-5**: Run independent read-only review and QA concurrently when supported against the same integrated revision. Preserve existing audits, budgets, verification receipts and both human gates. A failed check blocks release preparation.
- **AC-6**: Pass regression tests and document a live T3 smoke run separately from simulated coverage in the listed public docs. Include the fallback reason and recovery steps.

## 6. Security, Privacy & Operational Requirements

Expose only normalized host hints. Keep raw environment values, thread IDs and tool catalogs out of stack profiles. Store necessary child references in run state. Inherit permissions and honor denials.

## 7. Open Questions & Decisions

Proposed default is automatic selection for eligible waves. When parallel execution is unavailable before dispatch, retain the supported sequential path and explain why. Honor explicit host or model constraints.

## 8. Gate 1 Approval

- **Approved By**: pending
- **Approved At**: pending

# Technical Spec: SPEC-014 — T3 Code detection and parallel waves

## 1. Architecture Overview

The detector checks for a nonempty T3CODE_THREAD_ID. The calling agent resolves the host at planning and resume time. Only the agent can see session tools. Keep tool calls out of standalone detector processes.

## 2. Interfaces, Data Models & Contracts

Add optional stack metadata for the host hint. Validate task graph round trips and older profiles. Record resolved mode separately. Use native same-provider agents where directed by T3. For isolated checkouts use T3 delegate_task with worktree isolation after orchestrator_capabilities, following returned completion instructions and task_cancel for cancellation. Confirm each checkout includes prerequisite commits. Integrate reviewed changes in graph order.

## 3. File Ownership Partitioning (Disjoint Parallel Waves)

1. Define detector and graph contracts, fixtures and stack skill guidance.
2. Split orchestrator dispatch and checkpoints from public documentation. Assign each test file to one owner.
3. Integrate, run regression and live smoke checks, and reconcile documentation with observed behavior.

## 4. Verification & Test Strategy

Use synthetic environments and fake host operations for AC-1 through AC-5. Run `tests/run_all_tests.ps1`, `python -B tests/test_workflows.py` and `python -B tests/test_cross_platform.py`. Use a disposable fixture for AC-6 and record actual overlap, dependency ordering and final tree contents.

## 5. Risks & Rollback Plan

Inherited environment variables can misidentify the host. Recheck live capabilities before dispatch. On interrupted integration, preserve child work, reconcile outstanding tasks and resume from the last verified checkpoint. Disable automatic routing to restore prior execution behavior.
