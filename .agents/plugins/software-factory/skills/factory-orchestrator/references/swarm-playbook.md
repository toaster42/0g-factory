# Swarm Mode Playbook (Collaborative Multi-Agent Board)

Use Antigravity's `swarm` tool instead of `run_workflow` when the task requires **live cross-worker negotiation** — such as simultaneous frontend/backend API co-design, visual UI iteration with screenshot verification, or large ambiguous refactors where workers must react to each other's discoveries.

## Setup Procedure

1. **Load `swarm_pane` skill first** so the Swarm Overview UI stays accurate.
2. **Initialize the run**: Write `factory/runs/.active_run` with `status: "implementing"`.
3. **Title the swarm**: Call `swarm(action="title", title="SPEC-NNN: <short goal>")`.
4. **Spawn specialist workers with isolated workspaces**:
   - Readers/verifiers (`architect`, `reviewer`, `qa`): `workspace="inherit"`.
   - Parallel editors (`builder-be`, `builder-fe`): `workspace="share"` (shared git repo, independent working copies) with **disjoint `owned_paths`** stated explicitly in each worker's brief.
   - Include in every worker's brief:
     - Exact `owned_paths` and acceptance criteria (`AC-N`)
     - Instruction to record any non-obvious failure/rework via `record-lesson` (`append_lesson.ps1`) rather than editing shared markdown files
     - For UI work: instruction to flag full-window screenshots on their own line (`Screenshot: <abs-path> | <what changed>`) saved inside the worker's own `<appData>/brain/<conv-id>/` folder.
5. **Write `plan.json`**: Immediately after adding workers, write `<appData>/brain/<coordinator-conv-id>/.system_generated/swarm/plan.json` grouping workers into 1–6 outcome-based `threads`.
6. **Land & verify before killing**:
   - Merge each `workspace="share"` worker's branch into the main working copy before calling `swarm(action="kill", ...)` (killing deletes the worker's workspace permanently).
   - Run `factory_reviewer` and `factory_qa` to produce `verification-passed.json`.
   - Hand off to `factory-release` for Gate 2 approval.
