# 0G Factory Plugin (v0.9.1)

Native Antigravity plugin implementing a gated-autonomy, stack-agnostic Software Production House with a built-in **Capture → Synthesize → Promote (Kaizen)** loop.

> **Release v0.9.1**: Explicit serial execution mode (`execution_mode="serial"` + `stateful_builder` in `ship_feature.py` for tightly coupled multi-wave specs with prompt-cache warmth, plus broadened `single-agent-mode.md` & unbound-parallelism `/swarm` guards), Gate 2 **Patch Risk vs. Problem Severity** grading (`low | medium | high`, where passing CI/tests alone never auto-qualifies `low` risk), automatic intake **Roadmap Alignment** (`minor_patch` classification + upcoming spec-number bump in `factory/knowledge/ROADMAP.md`), and new-project `ROADMAP.md` bootstrap via `roadmap.template.md`.

## Bundled Components

- **Rules** (`rules/AGENTS.md`): Always-on safety gates, non-overlapping ownership, verification evidence, and no-silent-self-modification invariants.
- **Lifecycle Hooks** (`hooks.json` + `hooks/*.py` / `hooks/*.ps1`):
  - `SessionStart`: Surfaces pending specs, active runs, Gate 2 releases, raw lessons, Promotion Proposals, and global-vs-repo plugin version drift.
  - `PreToolUse`: Blocks destructive Git/shell commands and piped remote execution, enforces `force_ask` on external releases, registry overrides, and `.agents/` binaries, and guards `.agents/plugins/0g-factory/` + root `AGENTS.md` against silent edits during active product runs.
  - `PostToolUse`: Logs tool execution audit trail, `SKILL.md` activation telemetry, repeated tool failures, and secret-redacted 16 KB-capped raw run traces (`factory/runs/<run-id>/traces/events.jsonl`).
  - `Stop`: Prevents premature stopping before `verification-passed.json` is fresh and schema/AC-complete, and triggers a deduplicated one-shot Kaizen capture reminder per failure burst.
- **Custom Agents** (`agents/*.md`): `factory_pm`, `factory_architect`, `factory_builder`, `factory_reviewer`, `factory_qa`, `factory_release_manager`, `factory_process_improver`.
- **Skills** (`skills/*/SKILL.md`): 7 skills (`factory-intake`, `factory-stack-detect`, `factory-orchestrator`, `factory-qa-gate`, `factory-release`, `record-lesson`, `retro-synthesizer`) plus deterministic cross-platform Python & PowerShell helpers (`approve_gate1`, `detect_stack`, `snapshot_env`, `telemetry_utils`, `append_lesson`, `check_rules_budget`, `validate_skills`, `check_proposal_regularization`, `audit_skill_package`).
- **Templates & Evals** (`templates/`, `evals/`): Bundled PRD/tech-spec/roadmap/release/proposal templates, `model-pricing.json` default USD rate catalog, JSON schemas (with `model_tier` and `trace_ref`), and the 196-query 3-way (`train`/`val`/`test`) `trigger-suite.json` so the plugin works standalone when installed globally in any workspace.
- **Dynamic Workflows** (`workflows/*.py`): `ship_feature.py`, `bug_triage_and_fix.py`, `quality_audit.py`, `kaizen_retro.py`, `eval_skills.py` (auto-resolve `<plugin-root>`, inject Pre-Turn-1 `[Environment Snapshot]`, support `execution_mode="parallel"|"serial"` + `stateful_builder`, enforce pre-flight AC coverage, `inherit`-mode `owned_paths`, hybrid anti-test-tampering audit, receipt schema checks, emit extended `metrics.json` with `$/AC` efficiency ratios and opt-in `max_spend_usd`/`max_tool_calls` budget caps, run regularized raw-trace Kaizen with Negative Memory & pruning audits, and evaluate skills with external verifiers, Pareto cost deltas, and multi-tier transfer checks).

## Global Installation

```powershell
# Windows (PowerShell) — installs standalone into ~/.gemini/config/plugins/0g-factory/
.\scripts\install-plugin.ps1
```

```bash
# macOS / Linux
./scripts/install-plugin.sh
```
