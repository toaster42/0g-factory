---
name: retro-synthesizer
description: >-
  Mines factory/lessons/raw/ for recurring or critical patterns, verifies
  AGENTS.md size/token budgets, and authors human-gated Kaizen Promotion
  Proposals in factory/proposals/retro-<id>.md. Use after milestones, when
  critical lessons occur, or when the user asks to run a retrospective.
---

# Kaizen Retro Synthesizer (Mine → Propose → Promote)

Synthesize raw worker lessons into safe, budget-checked, human-gated upgrades to the Software Factory or target projects.

## Hard Guardrail: No Silent Self-Modification

- Never edit `.agents/plugins/software-factory/` or any `AGENTS.md` file during synthesis.
- Always write proposed changes to `factory/proposals/retro-<id>.md` first and wait for explicit human approval before applying them.

## Steps

### Stage 2: Mine & Propose

1. **Run the workflow (preferred)** or inspect `factory/lessons/raw/` directly with `factory_process_improver`:
   - Invoke `run_workflow` with `ScriptPath` = `.agents/plugins/software-factory/workflows/kaizen_retro.py`.
   - Default model routing uses `cluster_model="flash"` for parallel scope clustering and `proposal_model="pro"` for final diff authoring and rules-budget verification (both overridable via `Args`).
2. **Cluster & apply thresholds**:
   - Keep `scope: "project"` isolated per project and separate from `scope: "process"`.
   - Promote ONLY patterns seen **>= 2 times** across lessons, OR **1x with `severity == "critical"`**.
   - Mark single low/medium one-offs for archival (`factory/lessons/archive/`).
3. **Route each pattern using [references/routing-matrix.md](./references/routing-matrix.md)**:
   - Avoid stuffing multi-step playbooks into `AGENTS.md`; use Skills for procedures and Hooks for deterministic checks.
4. **Verify rules budget**:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File ".agents/plugins/software-factory/skills/retro-synthesizer/scripts/check_rules_budget.ps1"
   ```
   Include the exact byte and token report in the proposal. If any proposed rule edit pushes a file over 24,000 bytes or crowds the 20,000-token rules budget, demote that change to a Skill.
5. **Write Proposal**: Save `factory/proposals/retro-<YYYYMMDD-HHMMSS>.md` using `factory/templates/promotion-proposal.template.md` and present a clickable link to the user for **Retro Gate approval**.

### Stage 3: Apply & Archive (Only After Explicit Human Approval)

1. Apply the approved diffs (optionally on a `kaizen/<id>` branch).
2. Re-run `check_rules_budget.ps1` and any affected hook/script tests.
3. Commit the changes and record the commit SHA.
4. Move promoted lessons from `factory/lessons/raw/` → `factory/lessons/promoted/` (adding `promoted_in_proposal` and `commit_sha` fields) and one-off lessons → `factory/lessons/archive/`.
5. Update proposal **Status** to `applied`.

## Validation

Confirm `check_rules_budget.ps1` exits `0`, `factory/proposals/retro-<id>.md` cites every supporting lesson ID, and no plugin files changed prior to approval.
