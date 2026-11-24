# Software Factory — Workspace Operating Contract

This repository is an automated, gated-autonomy **Software Production House** powered by the bundled `software-factory` Antigravity plugin (`.agents/plugins/software-factory/`).

## Directory Contract

- `factory/specs/` — Product Requirements Documents (PRDs) and Technical Specs (`SPEC-NNN-<slug>.md`).
- `factory/runs/` — Per-run artifacts: `gate1-approved.json`, `task-graph.json`, `verification-passed.json`, `release-packet.md`, `gate2-approved.json`.
- `factory/lessons/raw/` — Append-only, conflict-free worker lessons (`<run-id>.jsonl` and `<timestamp>-<slug>.json`).
- `factory/lessons/promoted/` — Lessons promoted into rules, skills, hooks, agents, or workflows (with commit back-links).
- `factory/lessons/archive/` — One-off or low-signal lessons archived out of `raw/`.
- `factory/proposals/` — Human-gated Kaizen Promotion Proposals (`retro-<id>.md`) for process/rule improvements.
- `factory/knowledge/` — Architectural decisions (ADRs) and reference notes.
- `factory/templates/` — Canonical templates and JSON schemas for specs, task graphs, lessons, proposals, and release packets.
- `projects/` — Software products manufactured by this factory (each subdirectory is an independent target codebase; standalone cloned repos such as `projects/GlidePad/` are gitignored here and use their own `.git` history and remote for branches/PRs).

## Mandatory Human Gates

1. **Gate 1 (Spec & Plan Approval)**: Do not begin implementation or launch `ship_feature.py` for a new feature/product until the user approves the spec and `factory/runs/<run-id>/gate1-approved.json` is recorded.
2. **Gate 2 (Release & Merge Approval)**: Do not push to protected branches, open PRs, merge PRs, or publish packages until the user reviews `factory/runs/<run-id>/release-packet.md` and approves Gate 2.
3. **Retro Gate (No Silent Self-Modification)**: Never directly edit `.agents/plugins/software-factory/` or this `AGENTS.md` during a product build. Capture lessons in `factory/lessons/raw/` and propose improvements via `factory/proposals/retro-<id>.md`.

## Progressive Skill Routing

Do not duplicate runbooks in prompts; load the appropriate skill on demand:
- New idea/spec/bug intake → `factory-intake`
- Detecting target project stack → `factory-stack-detect`
- Running autonomous builds (`run_workflow` or `swarm`) → `factory-orchestrator`
- Running QA & adversarial review verification → `factory-qa-gate`
- Preparing Gate 2 release packets & PRs → `factory-release`
- Recording a non-obvious failure/rework lesson → `record-lesson`
- Mining lessons into a gated Promotion Proposal → `retro-synthesizer`
