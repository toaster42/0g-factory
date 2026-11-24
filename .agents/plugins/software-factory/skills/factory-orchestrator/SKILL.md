---
name: factory-orchestrator
description: >-
  Master execution skill for the Software Factory. Selects the right Antigravity
  orchestration engine (run_workflow DAG, collaborative swarm, or direct subagent),
  manages factory/runs/<run-id>/ state, and delivers a verified Gate 2 Release Packet.
  Use after Gate 1 spec approval or when triaging a bug or codebase audit.
---

# Factory Orchestrator

Drive an approved specification or maintenance request through the autonomous production floor safely and deterministically.

## 1. Choose the Orchestration Engine

| Work Shape | Engine | Entry Point |
| :--- | :--- | :--- |
| Approved feature/product spec (`SPEC-NNN`) | **`run_workflow`** | `.agents/plugins/software-factory/workflows/ship_feature.py` |
| Bug report needing repro → regression test → fix | **`run_workflow`** | `.agents/plugins/software-factory/workflows/bug_triage_and_fix.py` |
| Read-only multi-module codebase audit | **`run_workflow`** | `.agents/plugins/software-factory/workflows/quality_audit.py` |
| Exploratory, cross-cutting, or visual UI co-design | **`swarm`** | Follow [references/swarm-playbook.md](./references/swarm-playbook.md) and load `swarm_pane` |
| Single focused task or research lookup | **`invoke_subagent`** | Invoke one specialized agent (`factory_architect`, `factory_reviewer`, etc.) |

## 2. Pre-Flight Checklist (Mandatory Before Coding)

1. Verify Gate 1 approval exists (`factory/runs/<run-id>/gate1-approved.json` or explicit user approval in this conversation).
2. Create `factory/runs/<run-id>/` and write `factory/runs/.active_run`:
   ```json
   {
     "runId": "RUN-YYYYMMDD-NNN",
     "specPath": "factory/specs/SPEC-NNN-<slug>.md",
     "targetProject": "projects/<name>",
     "status": "implementing",
     "ownerConversationId": "<current-conversation-id>"
   }
   ```
   This activates the `PreToolUse` Kaizen self-modification guard and scopes the `Stop` verification freshness gate to the active run's owning conversation (so read-only reviewers and side threads are never blocked).

## 3. Execute & Monitor

- Call `run_workflow` with `ScriptPath` pointing to the absolute path of the selected workflow script under `.agents/plugins/software-factory/workflows/` and pass structured `Args` (`spec_path`, `target_project`, `run_id`).
- Let the workflow run in the background; do not poll. When it finishes, inspect both `Logs:` and `Output:`.
- If `Output:` reports `ESCALATED` (remediation rounds exhausted), present `factory/runs/<run-id>/escalation-report.md` to the user and ask for guidance.

## 4. Clean Handoff to Gate 2

1. Confirm `factory/runs/<run-id>/verification-passed.json`, `factory/runs/<run-id>/release-packet.md`, and `factory/lessons/raw/<run-id>.jsonl` (if lessons were captured) exist.
2. Update `factory/runs/.active_run` `status` to `"gate2_pending"` (or remove `.active_run`).
3. Present the Release Packet (and any triggered Kaizen Promotion Proposal in `factory/proposals/`) to the user for Gate 2 approval using `factory-release`.
