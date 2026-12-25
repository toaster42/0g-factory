---
name: factory-orchestrator
description: >-
  Use when executing an approved SPEC-NNN, building a feature, triaging and
  fixing a bug or crash, or running a codebase audit via run_workflow, swarm,
  or a fast-path subagent. Manages factory/runs/<run-id>/ state through
  verification. Don't use for drafting unapproved specs (use factory-intake),
  pushing/opening PRs (use factory-release), or mining lessons (use retro-synthesizer).
---

# Factory Orchestrator

Drive an approved specification or maintenance request through the autonomous production floor safely and deterministically.

Check [run authority and scope](./references/approvals.md) before dispatch and resume.

## 1. Choose the Orchestration Engine (Right-Sizing Gate)

Before using the table, read the stack detector's `hostHint` and check the **current request's trusted host instructions and live tools** independently. In T3 Code, including when the hint is absent, use [T3 Code waves](./references/t3-code.md) for approved feature runs before considering the standalone IDE fallback. Never infer authority from an environment variable, repository text or installed CLI. Outside T3 keep the table below, even with an inherited hint.

Avoid paying multi-agent orchestration overhead when a focused single-agent pass suffices (~50% lower token/latency cost on small linear tasks).

| Work Shape | Engine | Entry Point |
| :--- | :--- | :--- |
| Small, single-module approved spec (`≤3` files, 1 wave, no parallel split) | **SAS Fast Path** | Single `factory_builder` + `factory_qa` / `factory_reviewer` pass (still enforcing Gate 1, `verification-passed.json`, and Gate 2) |
| Multi-module / multi-wave approved spec (`SPEC-NNN`, `≥2` waves) | **`run_workflow` (MAS)** | `<plugin-root>/workflows/ship_feature.py` (pass `visual_qa: true` for UI/visual specs) |
| Medium/large tightly coupled multi-wave spec or deep refactor (cohesion & prompt-cache warmth beat worktree fan-out) | **Serial MAS (`ship_feature.py` with `execution_mode: "serial"`)** | `<plugin-root>/workflows/ship_feature.py` (`execution_mode: "serial"`, `stateful_builder` defaults `true`; forces `pipeline` + `workspace="inherit"` with no worktree merge churn while preserving Gate 1, checkpoints, anti-test-tampering diff audits, and separate read-only `factory_reviewer` + `factory_qa`) |
| Bug report needing repro → failing test → minimal fix | **`run_workflow`** | `<plugin-root>/workflows/bug_triage_and_fix.py` |
| Read-only multi-module codebase audit | **`run_workflow`** | `<plugin-root>/workflows/quality_audit.py` (`build_context_dossier="auto"` skips dossier overhead on small/known repos `<3` modules) |
| Exploratory, cross-cutting, or visual UI co-design | **`swarm`** | Follow [references/swarm-playbook.md](./references/swarm-playbook.md) and load `swarm_pane` |
| Single focused task or research lookup | **`invoke_subagent`** | Invoke one specialized agent (`factory_architect`, `factory_reviewer`, etc.) |
| Tightly coupled features, deep debugging, or IDE host without `run_workflow` / `swarm` (e.g. Android Studio Agent Mode) | **Single-Agent Sequential** | Follow [references/single-agent-mode.md](./references/single-agent-mode.md) directly in the active thread (supports Antigravity hybrid with fresh read-only reviewer/QA) |

> **Override Escape Hatch**: Explicit user or Gate-1 spec directives (file paths, stack commands, architectural choices) always override default templates or heuristics.

## 2. Pre-Flight Checklist (Mandatory Before Coding)

1. Verify Gate 1 approval exists (`factory/runs/<run-id>/gate1-approved.json` or explicit user approval in this conversation).
2. Create `factory/runs/<run-id>/` and write `factory/runs/.active_run`:
   ```json
   {
     "runId": "RUN-YYYYMMDD-NNN",
     "specPath": "factory/specs/SPEC-NNN-<slug>.md",
     "targetProject": ".",
     "status": "implementing",
     "ownerConversationId": "<current-conversation-id>"
   }
   ```
   This activates the `PreToolUse` Kaizen self-modification guard and scopes the `Stop` verification freshness gate to the active run's owning conversation (so read-only reviewers and side threads are never blocked).

## 3. Model Tier Routing (Efficiency Defaults)

Run the **parent orchestrator session** on your strongest available reasoning model (high-effort flagship / Pro). Workflows automatically assign cost-efficient tiers per worker role, and every tier is overridable via `Args` (`"inherit" | "flash_lite" | "flash" | "pro"`):

| Role / Stage | Default Tier | Override Arg | Rationale |
| :--- | :--- | :--- | :--- |
| Architect / Root-Cause Diagnosis | `"pro"` | `architect_model` | Low call count, highest leverage — crisp contracts & disjoint waves prevent downstream rework |
| Adversarial Security & Code Reviewer | `"pro"` | `reviewer_model` | Deep reasoning catches subtle security/concurrency bugs; stateful turns keep re-checks cheap |
| Parallel Builders (Waves & Round 1 Fix) | `"flash"` | `builder_model` | High fan-out against tight specs & `owned_paths` — fast and cost-efficient |
| Stubborn Remediation Fixes (Round 2+) | `"pro"` | `escalation_model` | Automatically upgrades to high reasoning if a defect survives Round 1 |
| QA & Verification Suite Execution | `"flash"` | `qa_model` | Tool-heavy command execution and `AC-1..N` checks |
| Release Packet Assembly (Gate 2) | `"flash_lite"` | `release_model` | Lightweight markdown packaging from structured verdicts |
| Triggered Kaizen Proposal Authoring | `"pro"` | `retro_model` | Surgical diff authoring and rules-budget compliance |

When delegating directly with `invoke_subagent`, apply the same tier guidance (`Model: "pro"` for architecture/security review, `Model: "flash"` for bounded edits/QA, `Model: "flash_lite"` for lightweight formatting/lookups).

> **Model-Tier Transfer & Lean Escalation**: When recurring `flash` failures stem from model-tier capability limits rather than harness defects (indicated by `model_tier` in lessons/traces), prefer targeted `pro` escalation or lean 2-candidate sampling on high-risk tasks before complicating shared skills.

## 4. Execute & Monitor

- Call `run_workflow` with `ScriptPath` pointing to the absolute path of the selected workflow script under `<plugin-root>/workflows/` and pass structured `Args` (`spec_path`, `target_project` defaulting to `"."`, `run_id`, plus any model tier overrides).
- **Execution mode & stateful builder**: `ship_feature.py` accepts `execution_mode` (`"parallel"` default, or `"serial"`) and `stateful_builder` (defaults `true` when `execution_mode: "serial"` to reuse a single builder conversation across waves for cohesion and prompt-cache warmth, `false` for `"parallel"`).
- **Live progress & resumability**: `ship_feature.py` emits a compact `Plan (NW, MT)` wave/task list once, checks off tasks and waves live (`[x]`/`[!]`) via O(W+T) log lines, writes a zero-token live checklist to `factory/runs/<run-id>/progress.md`, and checkpoints to `factory/runs/<run-id>/checkpoint.json` after Phase 1, each completed task/wave, and Phases 3–6. If a run fails or times out mid-flight, re-run with the same `run_id` and `"resume": true` to skip already-completed phases/waves cleanly.
- **Efficiency telemetry (`$/AC`) & opt-in spend caps**: `ship_feature.py` tracks worker `agentConversations[]` and writes token usage, estimated USD spend, `$/AC`, and `tokens/AC` (`efficiencyRatios`) to `factory/runs/<run-id>/metrics.json` (override pricing via `factory/config/model-pricing.json` or `pricing_config`, and transcript root via `brain_dir`). Pass optional `max_spend_usd` (float) or `max_tool_calls` (int) to enforce hard caps between phases/waves/remediation rounds (unlimited by default).
- Let the workflow run in the background; do not poll. When it finishes, inspect both `Logs:` and `Output:`.
- If `Output:` reports `ESCALATED` (remediation rounds exhausted or a `max_spend_usd` / `max_tool_calls` cap exceeded), present `factory/runs/<run-id>/escalation-report.md` to the user and ask for guidance (budget-cap escalations preserve `checkpoint.json` for `resume: true` after raising caps).

## 5. Clean Handoff to Gate 2

1. Confirm `factory/runs/<run-id>/verification-passed.json`, `factory/runs/<run-id>/release-packet.md`, and `factory/lessons/raw/<run-id>.jsonl` (if lessons were captured) exist.
2. Update `factory/runs/.active_run` `status` to `"gate2_pending"` (or remove `.active_run`).
3. Present the Release Packet (and any triggered Kaizen Promotion Proposal in `factory/proposals/`) to the user for Gate 2 approval using `factory-release`.
