# Software Factory Plugin (v0.7.1)

Native Antigravity plugin implementing a gated-autonomy, stack-agnostic Software Production House with a built-in **Capture → Synthesize → Promote (Kaizen)** loop.

> **Release v0.7.1**: Single-workspace targeting (`target_project = "."` by default) across workflows, hooks, and `scripts/install.ps1`, retiring multi-project monorepo and nested-`.git` special-casing (builds on v0.7.0 regularized Kaizen & multi-tier eval harness).

## Bundled Components

- **Rules** (`rules/AGENTS.md`): Always-on safety gates, non-overlapping ownership, verification evidence, and no-silent-self-modification invariants.
- **Lifecycle Hooks** (`hooks.json` + `hooks/*.py` / `hooks/*.ps1`):
  - `SessionStart`: Surfaces pending specs, active runs, Gate 2 releases, raw lessons, Promotion Proposals, and global-vs-repo plugin version drift.
  - `PreToolUse`: Blocks destructive Git/shell commands and piped remote execution, enforces `force_ask` on external releases, registry overrides, and `.agents/` binaries, and guards `.agents/plugins/software-factory/` + root `AGENTS.md` against silent edits during active product runs.
  - `PostToolUse`: Logs tool execution audit trail, `SKILL.md` activation telemetry, repeated tool failures, and secret-redacted 16 KB-capped raw run traces (`factory/runs/<run-id>/traces/events.jsonl`).
  - `Stop`: Prevents premature stopping before `verification-passed.json` is fresh and schema/AC-complete, and triggers a deduplicated one-shot Kaizen capture reminder per failure burst.
- **Custom Agents** (`agents/*.md`): `factory_pm`, `factory_architect`, `factory_builder`, `factory_reviewer`, `factory_qa`, `factory_release_manager`, `factory_process_improver`.
- **Skills** (`skills/*/SKILL.md`): `factory-intake`, `factory-stack-detect`, `factory-orchestrator`, `factory-qa-gate`, `factory-release`, `record-lesson`, `retro-synthesizer` (plus deterministic cross-platform Python & PowerShell helpers: `approve_gate1`, `detect_stack`, `snapshot_env`, `append_lesson`, `check_rules_budget`, `validate_skills`, `check_proposal_regularization`, `audit_skill_package`).
- **Templates & Evals** (`templates/`, `evals/`): Bundled PRD/tech-spec/release/proposal templates, JSON schemas (with `model_tier` and `trace_ref`), and the 196-query 3-way (`train`/`val`/`test`) `trigger-suite.json` so the plugin works standalone when installed globally in any workspace.
- **Dynamic Workflows** (`workflows/*.py`): `ship_feature.py`, `bug_triage_and_fix.py`, `quality_audit.py`, `kaizen_retro.py`, `eval_skills.py` (auto-resolve `<plugin-root>`, inject Pre-Turn-1 `[Environment Snapshot]`, enforce pre-flight AC coverage, `inherit`-mode `owned_paths`, hybrid anti-test-tampering audit, receipt schema checks, emit `metrics.json`, run regularized raw-trace Kaizen with Negative Memory & pruning audits, and evaluate skills with external verifiers, Pareto cost deltas, and multi-tier transfer checks).

## Global Installation

```powershell
# Windows (PowerShell) — installs standalone into ~/.gemini/config/plugins/software-factory/
.\scripts\install-plugin.ps1
```

```bash
# macOS / Linux
./scripts/install-plugin.sh
```
