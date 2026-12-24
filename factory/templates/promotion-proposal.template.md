# Kaizen Promotion Proposal: RETRO-<ID>

- **Status**: `pending_review` | `approved` | `rejected` | `rolled_back` | `applied`
- **Generated At**: `<YYYY-MM-DDTHH:MM:SSZ>`
- **Trigger**: `milestone_retro` | `critical_lesson` | `on_demand`
- **Raw Lessons Reviewed**: `<N>`

## 1. Qualifying Patterns for Promotion

Criteria: pattern seen **>= 2 times** across lessons, OR **1x with `severity == "critical"`**.

| Pattern ID | Module | Scope | Category | Count / Max Severity | Supporting Lesson IDs | Trace Ref | Export Target |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `P-01` | `intake \| orchestration \| verification \| context \| release \| kaizen` | `process` | `tooling` | `2 / high` | `L-..., L-...` | `factory/runs/<run-id>/traces/events.jsonl` | `skills/<name>/SKILL.md` |

## 2. Rules Budget, Eval & Regularization Checks

### Rules Budget Check (`check_rules_budget.py` / `check_rules_budget.ps1`)

| Rule File | Current Bytes | Proposed Bytes | Per-File Limit | Status |
| :--- | :--- | :--- | :--- | :--- |
| `AGENTS.md` | `0` | `0` | `24,000` | `PASS` |
| `.agents/plugins/0g-factory/rules/AGENTS.md` | `0` | `0` | `24,000` | `PASS` |

- **Estimated Aggregate Rules Tokens (Proposed)**: `<X> / 20,000` (`PASS` / `DEMOTE TO SKILL`)

### Skill Lint & Eval Verification (`validate_skills.py` / `eval_skills.py`)
- **Skill Packaging Linter**: `<PASS / WARN / FAIL>` (`<N>` skills, `<W>` warnings, `<V>` violations)
- **Trigger / Paired Eval Evidence** *(required when modifying skill triggers or procedures; include multi-tier `flash`/`pro` & Pareto classification)*: `<Trigger precision/recall, test-split regression floor, & paired delta summary, or N/A if no skill modified>`
- **Prune / Rollback Criteria**: `<Condition under which this promotion should be reverted or pruned if 0%-load or zero-lift>`

### Regularization & Leakage Critic (`check_proposal_regularization.py`)
- **Regularization Gate**: `<PASS / FAIL>` (`<editCount> / 3` atomic edits, `<N>` process-leakage findings, `<M>` missing sections)
- **Negative Memory Check**: `<Confirmed no previously rejected / rolled_back proposal in factory/proposals/ is being repeated without new trace or eval evidence>`
- **Pareto Cost Justification**: `<Quality/pass-rate delta vs. runtime step, token, and latency delta (prefer pareto_win; explicitly justify any quality_up_cost_up)>`

### Model-Upgrade Subtraction Audit (/doctor)

- Audit artifact: `factory/runs/<run-id>/doctor-audit.json`
- Findings: <List DOC-IDs with file, line and reason for human review, or write "None found".>

## 3. Proposed Diffs

*(Max 3 distinct atomic target edits per proposal unless justified with `--max-edits`.)*

### Change 1 — `<Target File Path>` (`P-01`)
**Rationale**: `<Why this Antigravity primitive was chosen>`

```diff
--- a/<path>
+++ b/<path>
@@ ... @@
- old line
+ new line
```

## 4. Candidates to Prune / Simplify

Zero-load skills, redundant rules, or stale instructions surfaced by `audit.jsonl` + global telemetry (prefer retiring unused complexity before adding new instructions):
- `<skill/rule/instruction or "None identified in this cycle">`: `<telemetry evidence & proposed action>`

## 5. Archival Candidates (One-Off / Low-Signal)

Lessons to move directly from `factory/lessons/raw/` to `factory/lessons/archive/`:
- `L-...`: `<reason>`

## 6. Retro Gate Approval Checklist

- [ ] Diffs reviewed and scoped accurately (`project` vs `process`, zero project/host leakage in `scope: process` diffs)
- [ ] `check_proposal_regularization.py` passes (`<= 3` atomic edits, cited lesson/trace refs, valid module tags, Pareto justification & pruning candidates present)
- [ ] Negative Memory checked against previously `rejected` / `rolled_back` proposals in `factory/proposals/`
- [ ] `AGENTS.md` files remain well under the 24 KB / 20,000-token rules budget
- [ ] No unintended weakening of safety hooks
- [ ] Approved to apply diffs and move source lessons to `factory/lessons/promoted/` (with commit SHA) or `factory/lessons/archive/`
