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

Synthesize raw worker lessons and execution traces into safe, regularized, budget-checked, human-gated upgrades to 0G Factory or target projects.

## Hard Guardrail: No Silent Self-Modification

- Never edit `<plugin-root>/` or any `AGENTS.md` file during synthesis.
- Always write proposed changes to `factory/proposals/retro-<id>.md` first and wait for explicit human approval before applying them.

## Steps

### Periodic model review (`/doctor`)

After a model upgrade, run `kaizen_retro.py` with `audit_mode="doctor"` and a unique `run_id`.
This offline scan needs no lessons or agents. It writes only `factory/runs/<run-id>/doctor-audit.json`.
For JSON on stdout, run `python -B .agents/plugins/0g-factory/skills/retro-synthesizer/scripts/doctor_prune_audit.py --workspace-root .`.
Use `--current-model` once per model to record the review context.

Review each model or tier mentioned within 100 characters of a limitation or workaround on the same line.
Check zero-load skills against available telemetry. Missing data alone cannot establish disuse.
Every retro proposal must include `### Model-Upgrade Subtraction Audit (/doctor)`, cite the artifact and list
candidate IDs or state "None found". All removals require explicit Retro Gate approval.

### Human feedback (optional)

Before writing evidence, obtain it through authorized sources and redact secrets, personal identifiers, URLs and chat text. Use an actor alias and a stable source ID per observation. Append only short, de-identified summaries to `factory/lessons/feedback.jsonl`. Never save raw review threads. Example:

```jsonl
{"source":"pr42-c7","actor":"reviewer-1","kind":"review","classification":"preference","summary":"Prefer a shorter method name."}
{"source":"incident-8","actor":"operator","kind":"escaped_defect","classification":"verified_defect","summary":"Retry counted an upload twice.","trace_ref":"factory/runs/RUN-20261225-004/traces/repro.txt"}
```

Use `review`, `correction`, `gate_rejection` or `escaped_defect` for a preference or verified defect. A `manual_fix` requires `verified_fix`. Cite a non-empty local, redacted reproduction or passing verification trace for every verified record. The [feedback loader](scripts/feedback.py) rejects mismatched labels, invalid evidence paths and conflicting duplicate IDs. It excludes preferences from counts and strips common sensitive tokens from summaries before clustering. Inspect traces to confirm claims and group related observations as a single occurrence. Feedback remains project scoped. In Standard, Dim and Dark the human Retro Gate still applies.

### Stage 2: Mine & Propose

1. **Run the workflow (preferred)** or inspect `factory/lessons/raw/` (plus `~/.gemini/config/plugin-data/0g-factory/lessons/raw/` if present) directly with `factory_process_improver`:
   - Invoke `run_workflow` with `ScriptPath` = `<plugin-root>/workflows/kaizen_retro.py`.
   - Default model routing uses `cluster_model="flash"` for parallel scope clustering and `proposal_model="pro"` for final diff authoring and regularization verification (both overridable via `Args`).
2. **Contrastive Raw-Trace & Negative Memory Ingest**:
   - Inspect referenced raw failure traces and remediation diffs (`factory/runs/<run-id>/traces/events.jsonl`, `round_diffs`, `metrics.json`) directly alongside lesson summaries—never rely on LLM lesson summaries alone when raw traces exist.
   - Check `factory/proposals/*.md` for past `Status: rejected` or `rolled_back` entries (**Negative Memory**); never repeat a rejected proposal without new trace or eval evidence.
   - Scan `audit.jsonl` + global telemetry for zero-load skills, redundant rules, or stale instructions to populate **Candidates to Prune / Simplify** before proposing new instructions.
3. **Cluster, Tag & Apply Thresholds**:
   - Keep `scope: "project"` isolated per project and separate from `scope: "process"`.
   - Tag every pattern with a module (`intake | orchestration | verification | context | release | kaizen`) and preserve `model_tier` + `trace_ref` context.
   - Promote ONLY patterns seen **>= 2 times** across lessons, OR **1x with `severity == "critical"`**.
   - Pair `outcome: "failure"` lessons with `outcome: "verified_fix"` / `"verified_procedure"` lessons (targeting ~3:2 success-to-failure evidence) and flag any recommendation without verified execution evidence.
   - **Procedural Anchoring & Anti-Blank-Page Guard**: Distill skill updates into concise ordered steps, exact verified commands/flags, pitfall warnings, and validation checklists — never verbose factual essays or speculative skills ungrounded in real runs.
   - Mark single non-critical one-offs for archival (`factory/lessons/archive/`).
4. **Route & Justify Pareto Cost** using [references/routing-matrix.md](./references/routing-matrix.md):
   - Avoid stuffing multi-step playbooks into `AGENTS.md`; use Skills for procedures and Hooks for deterministic checks.
   - Include a **Pareto Cost Justification** (quality/pass-rate delta vs. runtime step, token, and latency delta); prefer `pareto_win` and flag when `flash` failures warrant `pro` escalation rather than shared skill bloat.
5. **Run Deterministic Gates** ([scripts/check_rules_budget.py](./scripts/check_rules_budget.py), [scripts/validate_skills.py](./scripts/validate_skills.py), and [scripts/check_proposal_regularization.py](./scripts/check_proposal_regularization.py)):
   ```powershell
   python -B "<plugin-root>/skills/retro-synthesizer/scripts/check_rules_budget.py"
   python -B "<plugin-root>/skills/retro-synthesizer/scripts/validate_skills.py"
   python -B "<plugin-root>/skills/retro-synthesizer/scripts/check_proposal_regularization.py" --proposal "factory/proposals/retro-<id>.md" --json
   ```
   Include all three reports in the proposal. `check_proposal_regularization.py` enforces `<= 3` atomic edits, blocks project/host leakage (`projects/<name>`, `GlidePad`, `md-link-doctor`, user home paths) in `scope: process` diffs, and verifies cited lessons/traces, module tags, Pareto justification, and pruning candidates. If a rule edit crowds the 24 KB / 20,000-token budget, demote it to a Skill. If a skill edit modifies triggers or procedures, run `<plugin-root>/workflows/eval_skills.py` (against `split="test"` before promotion) across `["flash", "pro"]`.
6. **Write Proposal**: Save `factory/proposals/retro-<YYYYMMDD-HHMMSS>.md` using `factory/templates/promotion-proposal.template.md` and present a clickable link to the user for **Retro Gate approval**.

### Stage 3: Apply & Archive (Only After Explicit Human Approval)

1. Apply the approved diffs (optionally on a `kaizen/<id>` branch).
2. Re-run `check_rules_budget.py`, `validate_skills.py`, `check_proposal_regularization.py`, and any affected hook/script/eval tests.
3. Commit the changes and record the commit SHA.
4. Move promoted lessons from `factory/lessons/raw/` → `factory/lessons/promoted/` (adding `promoted_in_proposal` and `commit_sha` fields) and one-off lessons → `factory/lessons/archive/`.
5. Update proposal **Status** to `applied`.

## Validation

Confirm `check_rules_budget.py`, `validate_skills.py`, and `check_proposal_regularization.py` all exit `0`, `factory/proposals/retro-<id>.md` cites every supporting lesson/trace ID, and no plugin files changed prior to approval.
