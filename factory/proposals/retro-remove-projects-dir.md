# Kaizen Promotion Proposal: RETRO-remove-projects-dir

- **Status**: `applied` (Section 3A applied 2026-12-11; Section 3B shipped in `SPEC-006` / `RUN-20261211-001`)
- **Generated At**: 2026-12-11T18:45:00Z
- **Trigger**: `on_demand` (user directive: the factory runs as an installed plugin; `projects/` is obsolete)
- **Raw Lessons Reviewed**: `0` (direction change, not lesson-driven)

## 1. Context

The user removed `projects/` from the workspace. GlidePad was moved out to its own repo (`C:\Users\micha\Documents\Projects\GlidePad`). `md-link-doctor` was relocated to `factory/examples/md-link-doctor/`. The root `AGENTS.md` and `.gitignore` were already updated directly (workspace contract, not plugin-owned).

The factory now runs as a global plugin against **whatever workspace is open**. `<target_project>` therefore always means `"."` (the current workspace root). The `projects/<name>` multi-project monorepo layout is no longer supported.

## 2. Qualifying Patterns for Promotion

| Pattern ID | Scope | Category | Count / Max Severity | Supporting Lesson IDs | Export Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P-01` | `process` | `workflow` | `n/a / directive` | none (user directive) | rules, skills, agents, templates, workflows, installers, READMEs |

## 3. Scope of Required Changes (inventory of `projects/` / `target_project` references)

### A. Text-only (rules, skills, agents, templates, docs) — safe to apply via this proposal
| File | Refs | Change |
| :--- | :--- | :--- |
| `plugin/rules/AGENTS.md` | 3 | Drop `<target_project>` multi-project wording and the "Standalone Nested Git Repos" invariant; target is the workspace root. |
| `plugin/skills/factory-intake`, `factory-orchestrator`, `factory-release`, `factory-stack-detect`, `record-lesson`, `retro-synthesizer` `SKILL.md` | 1–5 each | Replace `projects/<name>` with workspace root; remove nested-repo release steps. |
| `plugin/agents/factory_architect`, `factory_pm`, `factory_release_manager` | 1–2 each | Same. |
| `plugin/templates/prd`, `tech-spec`, `release-packet` | 1–2 each | Replace `target_project: projects/<name>` default with `.`. |
| Root `README.md` | 7 | Remove `projects/` tree entry, nested-repo note, GlidePad examples and Android Studio `-TargetProject .\projects\GlidePad` examples. |
| `factory/README.md` | 4 | Replace `projects/<name>` quick-start prompts. |

### B. Code (workflows, hooks, installers, tests) — needs a spec and verification, NOT proposal-only
| File | Refs | Change |
| :--- | :--- | :--- |
| `workflows/ship_feature.py` | 49 | Default `target_project` to `.`; remove nested-`.git` special-casing and `projects/` path assumptions. |
| `workflows/bug_triage_and_fix.py` | 17 | Same. |
| `workflows/quality_audit.py` | 9 | Same. |
| `hooks/post_tool_audit.py` | 4 | Remove `projects/` path heuristics. |
| `scripts/install.ps1` | 2 | Stop scaffolding a `projects/` dir; update verification message. |
| `tests/` | — | Update fixtures that assume `projects/<name>`; add regression test that `target_project="."` works end to end. |

## 4. Rules Budget Check

Net effect is a **reduction** in rules text (removing the nested-repo invariant), so both `AGENTS.md` files stay well under the 24,000-byte cap (`PASS`, to be confirmed with `check_rules_budget.ps1` at apply time).

- **Skill Lint & Eval**: Re-run `validate_skills.ps1` and `eval_skills.py` after Section 3A edits (trigger text unchanged, expected delta: none).
- **Prune / Rollback Criteria**: Revert if any workflow still requires `projects/` after v0.6.1 verification, or if users with monorepo layouts report breakage.

## 5. Proposed Implementation Path

1. **Approve this proposal** (Retro Gate).
2. **Apply Section 3A** text edits via `retro-synthesizer` (rules/skills/agents/templates/READMEs). No Gate 1 spec needed.
3. **Section 3B code changes go in a small dedicated spec** — proposed `SPEC-006` = "Single-workspace targeting (remove `projects/`)", released as **v0.6.1**; Regularized Kaizen & Eval Harness shifts to `SPEC-007` / v0.7.0. This keeps the breaking cleanup separately verifiable and avoids bloating the eval-harness spec.
4. Apply Section 3A in the same release as 3B so docs and code never disagree.

## 6. Retro Gate Approval Checklist

- [x] Diffs reviewed and scoped accurately (`process`)
- [x] `AGENTS.md` files remain well under the 24 KB / 20,000-token rules budget
- [x] No unintended weakening of safety hooks (note: `post_tool_audit.py` and `pre_tool_safety` path guards must keep protecting the workspace root after `projects/` heuristics are removed)
- [x] Approved to apply Section 3A and to draft the Section 3B spec
