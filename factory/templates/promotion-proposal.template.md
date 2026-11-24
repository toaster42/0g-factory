# Kaizen Promotion Proposal: RETRO-<ID>

- **Status**: `pending_review` | `approved` | `rejected` | `applied`
- **Generated At**: `<YYYY-MM-DDTHH:MM:SSZ>`
- **Trigger**: `milestone_retro` | `critical_lesson` | `on_demand`
- **Raw Lessons Reviewed**: `<N>`

## 1. Qualifying Patterns for Promotion

Criteria: pattern seen **>= 2 times** across lessons, OR **1x with `severity == "critical"`**.

| Pattern ID | Scope | Category | Count / Max Severity | Supporting Lesson IDs | Export Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P-01` | `process` | `tooling` | `2 / high` | `L-..., L-...` | `skills/<name>/SKILL.md` |

## 2. Rules Budget Check (`check_rules_budget.ps1`)

| Rule File | Current Bytes | Proposed Bytes | Per-File Limit | Status |
| :--- | :--- | :--- | :--- | :--- |
| `AGENTS.md` | `0` | `0` | `24,000` | `PASS` |
| `.agents/plugins/software-factory/rules/AGENTS.md` | `0` | `0` | `24,000` | `PASS` |

- **Estimated Aggregate Rules Tokens (Proposed)**: `<X> / 20,000` (`PASS` / `DEMOTE TO SKILL`)

### Skill Lint & Eval Verification (`validate_skills.ps1` / `eval_skills.py`)
- **Skill Packaging Linter**: `<PASS / WARN / FAIL>` (`<N>` skills, `<W>` warnings, `<V>` violations)
- **Trigger / Paired Eval Evidence** *(required when modifying skill triggers or procedures)*: `<Trigger precision/recall & paired delta summary, or N/A if no skill modified>`
- **Prune / Rollback Criteria**: `<Condition under which this promotion should be reverted or pruned if 0%-load or zero-lift>`

## 3. Proposed Diffs

### Change 1 — `<Target File Path>` (`P-01`)
**Rationale**: `<Why this Antigravity primitive was chosen>`

```diff
--- a/<path>
+++ b/<path>
@@ ... @@
- old line
+ new line
```

## 4. Archival Candidates (One-Off / Low-Signal)

Lessons to move directly from `factory/lessons/raw/` to `factory/lessons/archive/`:
- `L-...`: `<reason>`

## 5. Retro Gate Approval Checklist

- [ ] Diffs reviewed and scoped accurately (`project` vs `process`)
- [ ] `AGENTS.md` files remain well under the 24 KB / 20,000-token rules budget
- [ ] No unintended weakening of safety hooks
- [ ] Approved to apply diffs and move source lessons to `factory/lessons/promoted/` (with commit SHA) or `factory/lessons/archive/`
