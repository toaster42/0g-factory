---
name: retro-synthesizer
description: >-
  Use when running a Kaizen retrospective, mining factory/lessons/raw/ for
  recurring or critical patterns, checking AGENTS.md and SKILL.md budgets, or
  drafting/applying a human-gated Promotion Proposal in factory/proposals/.
  Don't use for recording a single raw lesson (use record-lesson) or implementing
  product features in the target workspace (use factory-orchestrator).
---

# Kaizen Retro Synthesizer (Mine → Propose → Promote)

Synthesize raw worker lessons into safe, budget-checked, human-gated upgrades to the Software Factory or target projects.

## Hard Guardrail: No Silent Self-Modification

- Never edit `<plugin-root>/` or any `AGENTS.md` file during synthesis.
- Always write proposed changes to `factory/proposals/retro-<id>.md` first and wait for explicit human approval before applying them.

## Steps

### Stage 2: Mine & Propose

1. **Run the workflow (preferred)** or inspect `factory/lessons/raw/` (plus `~/.gemini/config/plugin-data/software-factory/lessons/raw/` if present) directly with `factory_process_improver`:
   - Invoke `run_workflow` with `ScriptPath` = `<plugin-root>/workflows/kaizen_retro.py`.
   - Default model routing uses `cluster_model="flash"` for parallel scope clustering and `proposal_model="pro"` for final diff authoring and rules-budget verification (both overridable via `Args`).
2. **Cluster & apply thresholds (annotated success + failure distillation)**:
   - Keep `scope: "project"` isolated per project and separate from `scope: "process"`.
   - Promote ONLY patterns seen **>= 2 times** across lessons, OR **1x with `severity == "critical"`**.
   - Pair `outcome: "failure"` lessons with `outcome: "verified_fix"` / `"verified_procedure"` lessons (targeting ~3:2 success-to-failure evidence) and flag any recommendation without verified execution evidence.
   - **Procedural Anchoring & Anti-Blank-Page Guard**: Distill skill updates into concise ordered steps, exact verified commands/flags, pitfall warnings, and validation checklists — never verbose factual essays or speculative skills ungrounded in real runs.
   - Mark single low/medium one-offs for archival (`factory/lessons/archive/`).
3. **Route each pattern using [references/routing-matrix.md](./references/routing-matrix.md)**:
   - Avoid stuffing multi-step playbooks into `AGENTS.md`; use Skills for procedures and Hooks for deterministic checks.
4. **Verify rules & skill budgets** ([scripts/check_rules_budget.ps1](./scripts/check_rules_budget.ps1) and [scripts/validate_skills.ps1](./scripts/validate_skills.ps1)):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "<plugin-root>/skills/retro-synthesizer/scripts/check_rules_budget.ps1"
   powershell -NoProfile -ExecutionPolicy Bypass -File "<plugin-root>/skills/retro-synthesizer/scripts/validate_skills.ps1"
   ```
   Include both reports in the proposal. If any proposed rule edit pushes a file over 24,000 bytes or crowds the 20,000-token rules budget, demote that change to a Skill. If a skill edit changes routing triggers or procedures, plan/run `<plugin-root>/workflows/eval_skills.py` to verify positive lift and zero sibling collision.
5. **Write Proposal**: Save `factory/proposals/retro-<YYYYMMDD-HHMMSS>.md` using `factory/templates/promotion-proposal.template.md` (or `<plugin-root>/templates/promotion-proposal.template.md`) and present a clickable link to the user for **Retro Gate approval**.

### Stage 3: Apply & Archive (Only After Explicit Human Approval)

1. Apply the approved diffs (optionally on a `kaizen/<id>` branch).
2. Re-run `check_rules_budget.ps1`, `validate_skills.ps1`, and any affected hook/script/eval tests.
3. Commit the changes and record the commit SHA.
4. Move promoted lessons from `factory/lessons/raw/` → `factory/lessons/promoted/` (adding `promoted_in_proposal` and `commit_sha` fields) and one-off lessons → `factory/lessons/archive/`.
5. Update proposal **Status** to `applied`.

## Validation

Confirm `check_rules_budget.ps1` and `validate_skills.ps1` exit `0`, `factory/proposals/retro-<id>.md` cites every supporting lesson ID, and no plugin files changed prior to approval.
