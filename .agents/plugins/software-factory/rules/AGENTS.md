# Software Factory Plugin Rules

These invariants are always active when the `software-factory` plugin is enabled (workspace or global). Detailed procedures live in progressively disclosed skills — load the relevant skill rather than guessing. `<plugin-root>` resolves to `.agents/plugins/software-factory` when bundled in the workspace or `~/.gemini/config/plugins/software-factory` (or the directory two levels above any loaded factory `SKILL.md`) when installed globally. `<target_project>` is `"."` for standalone single-repo workspaces or `projects/<name>` in multi-project monorepos.

## 1. Human Gate Enforcement

- **Gate 1 (Spec & Plan)**: Never launch `ship_feature.py` or implement a new feature spec until the human has explicitly approved the spec (recorded in `factory/runs/<run-id>/gate1-approved.json` or explicit chat approval).
- **Gate 2 (Release & Merge)**: Never push to `main`/`master`, merge PRs, or publish packages autonomously. Compile `factory/runs/<run-id>/release-packet.md` and wait for explicit Gate 2 approval.
- **Retro Gate (No Silent Self-Modification)**: Never directly edit `<plugin-root>/` or root `AGENTS.md` while executing a product delivery run. Record lessons into `factory/lessons/raw/` (or global plugin data via `append_lesson.ps1 -GlobalLedger`) and propose process changes only via `factory/proposals/retro-<id>.md`.

## 2. Parallel Execution & Quality Invariants

- **Disjoint Ownership**: Every task in a parallel build wave must have non-overlapping `owned_paths`. Builders must stay within their assigned `owned_paths`.
- **Standalone Nested Git Repos (`projects/<name>/.git`)**: When a target subproject has its own `.git` directory (gitignored by the parent workspace, e.g. `projects/GlidePad/`), run `ship_feature.py` and `swarm` builders with `workspace: "inherit"` (root Git worktrees omit gitignored repos), never switch branches or commit inside parallel waves, and run all VCS diffs, feature-branch commits, pushes, and Gate 2 PRs inside `projects/<name>` against its own remote.
- **Stack-Agnostic Verification**: Never hardcode language commands; detect them with `factory-stack-detect` (`detect_stack.ps1`) or read `stack_profile` from `task-graph.json`.
- **Spec & User Override Precedence**: Explicit user or Gate-1 spec directives (file paths, directory layouts, frameworks, CLI commands) always take precedence over default skill templates, boilerplate scaffolds, or heuristic stack guesses.
- **Evidence Before Completion**: An active implementation run is not complete until tests/lint/build pass and `factory/runs/<run-id>/verification-passed.json` is written after the final edit.
- **Bounded Fix Loops**: Automated review/QA remediation loops are capped (default 3 rounds). If blocking defects remain after the cap, write `factory/runs/<run-id>/escalation-report.md` and escalate to the user.

## 3. Kaizen Lesson Capture Discipline

- Capture only **high-signal** lessons (non-obvious failures, retry loops, OS/tooling quirks, spec ambiguities, security/architecture pitfalls) — skip typos and trivial syntax errors.
- Always classify `scope` accurately: `"project"` (specific codebase under `projects/`) vs `"process"` (reusable factory workflow, skill, hook, or rule).
- In `run_workflow`, emit lessons via the structured `lessons` field of `finish`. In `swarm` or interactive runs, use the `record-lesson` skill (`append_lesson.ps1`) so parallel workers never conflict.
- Keep all `AGENTS.md` rule files compact (well below the 24 KB per-file cap and 20,000-token aggregate rules budget); prefer Skills for multi-step playbooks and Hooks for deterministic guards.
