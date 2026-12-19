# Swarm Mode Playbook (Collaborative Multi-Agent Board)

Use Antigravity's `swarm` tool instead of `run_workflow` when the task fits **unbound parallelism** (independent cleanups, repository-wide sweeps, loosely coupled modules) or requires **live cross-worker negotiation** — such as simultaneous frontend/backend API co-design, visual UI iteration with screenshot verification, or large ambiguous refactors where workers must react to each other's discoveries.

## Do NOT use /swarm for...

Avoid `/swarm` when shared context and sequential reasoning outweigh parallel fan-out:
- **Deep single-bug debugging** — Repro → root-cause diagnosis → minimal fix loses signal when split across workers; use `bug_triage_and_fix.py` or [single-agent-mode.md](./single-agent-mode.md).
- **Tightly coupled greenfield builds** — Interdependent files cause coordination drift and merge churn; use `ship_feature.py` with `execution_mode: "serial"` or [single-agent-mode.md](./single-agent-mode.md).
- **Cohesive sequential refactors** — Sequential contract/AST changes benefit from prompt-cache warmth and one continuous thread; use `ship_feature.py` with `execution_mode: "serial"` or [single-agent-mode.md](./single-agent-mode.md).

## Setup Procedure

1. **Load `swarm_pane` skill first** so the Swarm Overview UI stays accurate.
2. **Initialize the run**: Write `factory/runs/.active_run` with `status: "implementing"`.
3. **Title the swarm & select worker models**:
   - Call `swarm(action="title", title="SPEC-NNN: <short goal>")`.
   - Keep the **coordinator** on your strongest available reasoning model.
   - To optimize efficiency across workers, call `swarm(action="models")` and pin roles deliberately:
     - `architect` and `reviewer`: leave unset (inherits coordinator's top reasoning model) or pin to a Pro/high-reasoning model.
     - Parallel `builder-*` and `qa` workers: pin to a fast Flash-tier model from `swarm(action="models")` (and switch a stuck worker to a stronger model mid-run via `swarm(action="model", name="...", model="...")` rather than killing it).
4. **Spawn specialist workers with isolated workspaces**:
   - Readers/verifiers (`architect`, `reviewer`, `qa`): `workspace="inherit"`.
   - Parallel editors (`builder-be`, `builder-fe`): `workspace="share"` (shared git repo, independent working copies) with **disjoint `owned_paths`** stated explicitly in each worker's brief.
     - **Exception — standalone nested Git repos (`projects/<name>/.git`)**: When targeting a gitignored nested repo (e.g. `projects/GlidePad/`), use `workspace="inherit"` instead of `workspace="share"` (root Git worktrees omit gitignored repos), enforce strictly disjoint `owned_paths`, forbid concurrent `git checkout` or commits inside the nested repo, and serialize full-module build/test runs (or defer them to post-wave QA) so parallel builders do not lock shared build directories or observe half-edited sibling files.
   - Include in every worker's brief:
     - Exact `owned_paths` and acceptance criteria (`AC-N`)
     - Instruction to record any non-obvious failure/rework via `record-lesson` (`append_lesson.ps1`) rather than editing shared markdown files
     - For UI work: instruction to flag full-window screenshots on their own line (`Screenshot: <abs-path> | <what changed>`) saved inside the worker's own `<appData>/brain/<conv-id>/` folder.
5. **Write `plan.json`**: Immediately after adding workers, write `<appData>/brain/<coordinator-conv-id>/.system_generated/swarm/plan.json` grouping workers into 1–6 outcome-based `threads`.
6. **Land & verify before killing**:
   - Merge each `workspace="share"` worker's branch into the main working copy before calling `swarm(action="kill", ...)` (killing deletes the worker's workspace permanently).
   - Run `factory_reviewer` and `factory_qa` to produce `verification-passed.json`.
   - Hand off to `factory-release` for Gate 2 approval.
