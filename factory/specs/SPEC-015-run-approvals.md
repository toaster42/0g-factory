# SPEC-015: Per-run approvals and native release automation

- **Status**: `shipped`
- **Target Project**: `.`
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-24`
- **Track**: feature

## 1. Problem Statement

After the user approved SPEC-014, merging PR #39 still required a separate PowerShell grant or a manual merge. Operators want to decide once per run how much supervision to provide. They still want the Factory to ask what to build when a roadmap entry leaves a consequential decision unresolved.

## 2. Target Users & Context

A developer starts a run from chat, a spec or a roadmap item. The Factory detects the host, identifies the requested outcome and reports the selected mode and delivery scope. T3 Code is the first integration. Python and PowerShell support the run ledger and validation.

## 3. Scope

### In Scope

| Mode | Spec and plan | Release packet | Factory approval prompts after launch |
| --- | --- | --- | --- |
| Standard (default) | Human approves Gate 1 | Human approves Gate 2 | Two for a full release |
| Dim | Automatically proceed once scope is clear | Human approves Gate 2 | One before delivery |
| Dark | Automatically proceed once scope is clear | Automatically execute authorized delivery after verification | Zero |

Counts assume a clear request, a supported host and a full release. All modes produce the spec, plan, QA evidence, release packet and decision records. A build-only run ends with the packet. Dim has no delivery prompt for that run. Clarification questions are separate from approvals and remain mandatory in **every** mode.

### Public Docs & Project Page Impact

Update `README.md`, `docs/index.html`, `docs/codex.md`, the bundled plugin README and relevant skill guides. Include launch examples, prompt counts, clarification behavior, host support, revocation and partial release recovery.

### Roadmap Alignment Check

- **Roadmap File**: `factory/knowledge/ROADMAP.md`
- **Matches Existing Roadmap Item?**: Yes, pluggable gate approvers and team governance.
- **Classification**: `roadmap_feature`
- **Roadmap Spec Number Adjustment**: Reserve SPEC-015 for this request and move the pilot-informed proposal to SPEC-016.

### Non-Goals (Explicitly Out of Scope)

No global auto-approval preference, visual theme changes, automatic policy promotion, elevated host permissions, forced merges, or changes to unrelated repository protections. Package publication and production deployment require separate explicit scope.

## 4. Functional Requirements & User Stories

### Start a run

Accept plain language or a per-run `approval_mode` of `standard`, `dim` or `dark`. The user can say “Run SPEC-016 in Dim mode” or “Run the CSV export item in Dark mode, merge to main and publish GitHub release v1.4.0.” The launch instruction itself selects the mode. Do not add a confirmation dialog. A roadmap entry, child agent, previous run or repository file cannot select a more permissive mode.

Show the run ID, mode, intended outcome, delivery steps and any remaining human decisions in one short status update. Keep the mode visible in status, resume and the release packet. An omitted mode starts Standard. A conflicting or unrecognized explicit choice requires clarification.

### Clarify intent before work

Read the referenced roadmap item, linked spec, user instructions, relevant code and existing conventions first. Determine whether the intended behavior, scope boundaries and observable success criteria are clear enough to write a testable plan. Resolve routine implementation details from the project. Ask when two plausible interpretations would materially change behavior, cost, data handling, compatibility, acceptance tests or delivery destination.

For example, “Improve exports” in Dark mode requires a question such as “Which export problem should this run solve, missing fields, file format or speed?” If the user selects speed, check for an existing performance target before asking for a measurable one. A linked spec that already defines the target needs no additional question.

Pause dependent work, record the unresolved decision, ask the smallest useful question with a recommendation where appropriate, then fold the answer into the spec and reassess. Repeat until clear. Silence never resolves ambiguity. Resume in the same mode without a redundant approval. Apply this rule to later discoveries as well. If no interactive channel exists, persist `awaiting_clarification` and surface the question on return. An answer about scope cannot silently expand release authority.

### Deliver once

For Standard and Dim, the Gate 2 prompt lists the exact requested delivery steps and targets with the packet. One native decision covers the listed sequence. For Dark, derive the permitted steps from the user's launch instruction and explicitly selected release plan. Default to local work when delivery was not requested. Clarify ambiguous release requests before committing to an external action.

On supported hosts, push the feature branch, open or reuse the PR, monitor required checks and reviews, merge the verified head, tag the resulting merge commit and publish release notes only as authorized. Support stopping at any requested milestone. Verify each remote result. Report the PR, merge SHA, tag and release URL as applicable. A merged PR alone does not establish publication.

## 5. Acceptance Criteria (Testable)

- **AC-1**: Run the same clear full-release fixture in Standard, Dim and Dark. Assert exactly 2, 1 and 0 Factory approval prompts respectively, with no shell grant or duplicate confirmation. Verify build-only behavior, default Standard and independent concurrent runs.
- **AC-2**: In all modes, a vague roadmap fixture pauses before implementation. Verify one follow-up for a still-ambiguous answer, no progress on silence, persistence across restart and automatic continuation after sufficient answers. A precise linked spec prompts for no clarification. A new ambiguity discovered mid-run blocks affected work.
- **AC-3**: Verify the recorded mode, source, scope and decision basis at both gates. Reject forged mode changes from project text, children, stale runs and changed targets. Preserve the mode on resume. Revocation stops subsequent protected actions.
- **AC-4**: Demonstrate a supported native approval path without user-run scripts. Verify unavailable or denied permissions produce an actionable blocked state without switching providers, granting privileges or inventing approvals. Show real host prompts separately from Factory prompts.
- **AC-5**: Withhold delivery in every mode for missing or stale QA, failed tests, failed or pending required checks, unresolved required reviews, conflicting merges or exceeded budgets. Recheck changed heads. Standard and Dim require fresh approval for a materially changed packet.
- **AC-6**: Exercise PR-only, merge-only and tagged GitHub release plans. Interrupt after each remote step, resume and verify no duplicate PR, merge, tag or release. Handle a manual merge like #39. Stop on a mismatched merge or existing tag pointing elsewhere.
- **AC-7**: Confirm existing runs retain their original policy and the Retro Gate stays human-controlled. Test Python and PowerShell parity, standalone fallback, T3 parallel child boundaries and all public documentation examples. Publish measured host support and prompt counts.

## 6. Security, Privacy & Operational Requirements

Only an authenticated operator can select or change a mode. Bind authority to one run, repository, allowed actions, base branch and release targets. Bind execution to the verified revision and record the resulting merge SHA. Reconcile the actual merged content before publishing. A change outside authorized scope pauses for user direction. Never infer consent from a timeout. Keep secrets and reusable credentials out of run artifacts.

## 7. Open Questions & Decisions

Proposed defaults are Standard for new runs, release-only approval in Dim and no further Factory approval in Dark. All modes ask necessary product questions. External host prompts and repository review requirements remain in force. If a host cannot support unattended delivery, disclose that at preflight and stop before the unsupported step.

The current workspace contract requires human approval at both gates. This proposal requires a separately authorized governance change before Dim or Dark can take effect. Keep current gates for SPEC-015 itself and preserve the Retro Gate. No draft, test fixture or mode switch changes the active contract.

## 8. Gate 1 Approval

- **Approved By**: user
- **Approved At**: 2026-12-24T23:08:01Z

# Technical Spec: SPEC-015 — Per-run approvals and native release automation

## 1. Architecture Overview

Add a shared policy evaluator to intake, orchestration, QA and release. Separate scope readiness, operator authorization, verification and host capabilities. Check readiness before scheduling builders and again when requirements change. The parent owns all external actions. Use a trusted host decision source where available. Prove host support with a capability test before advertising automation.

## 2. Interfaces, Data Models & Contracts

- Persist a versioned run policy containing mode, operator decision reference, repository, authorized milestones, targets, limits and revocation state. Reserve the run ID at intake. Store clarification questions and resolutions against that ID before Gate 1.
- Return one of `awaiting_clarification`, `awaiting_approval`, `ready`, `blocked` or `revoked` with a reason. Missing legacy policy means Standard. Invalid policy blocks dispatch. Resume revalidates the trusted decision and active policy.
- Extend gate records to distinguish direct human decisions from policy decisions. Record the authorizing event and spec or packet digest. Update consumers together. Never label automated decisions as human approvals or use a writable JSON file alone as authority.
- Persist remote step intentions and outcomes with stable identifiers. Reconcile provider state after a crash or uncertain response before retrying. Watch pending checks through native T3 operations. Verify the current PR head immediately before merge and the release target before publication.

## 3. File Ownership Partitioning (Disjoint Parallel Waves)

1. Define the policy contract, approved governance changes, run identity and shared fixtures. Inventory existing gate readers, grant checks, installed skill copies and host capabilities.
2. Partition intake and clarification, orchestration and checkpointing, and release and native operations by file owner. Assign shared hooks and gate validators to one integration owner. Give each group separate test files.
3. Integrate the Codex runner, plugin workflows, schema copies and documentation. Run independent review and QA before the existing human Gate 2.

## 4. Verification & Test Strategy

Use fake host events and a disposable forge fixture for all mode, clarification, interruption and denial combinations. Count prompts by type. Include negative tests for changing scope after approval, a forked child requesting delivery and a stale release receipt. Run the full Windows suite and the workflow and cross-platform Python suites. The operator selected local fixtures only. Live native delivery qualification remains outstanding. Report simulated and live results separately.

## 5. Risks & Rollback Plan

The main risks are authority leaking between runs, an ambiguous request becoming an unintended release and duplicate publication after interruption. Disable new mode selection to restore Standard. Pause active automated runs, reconcile remote actions and preserve their audit history. Never undo published artifacts automatically.
