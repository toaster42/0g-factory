# Software Factory Plugin

Native Antigravity plugin implementing a gated-autonomy, stack-agnostic Software Production House with a built-in **Capture → Synthesize → Promote (Kaizen)** loop.

## Bundled Components

- **Rules** (`rules/AGENTS.md`): Always-on safety gates, non-overlapping ownership, verification evidence, and no-silent-self-modification invariants.
- **Lifecycle Hooks** (`hooks.json` + `hooks/*.py` / `hooks/*.ps1`):
  - `SessionStart`: Surfaces pending specs, active runs, Gate 2 releases, raw lessons, Promotion Proposals, and global-vs-repo plugin version drift.
  - `PreToolUse`: Blocks destructive Git/shell commands and piped remote execution, enforces `force_ask` on external releases, registry overrides, and `.agents/` binaries, and guards `.agents/plugins/software-factory/` + root `AGENTS.md` against silent edits during active product runs.
  - `PostToolUse`: Logs tool execution audit trail, `SKILL.md` activation telemetry, and repeated tool failures for Kaizen capture.
  - `Stop`: Prevents premature stopping before verification receipts are current, and triggers a deduplicated one-shot Kaizen capture reminder per failure burst.
- **Custom Agents** (`agents/*.md`): `factory_pm`, `factory_architect`, `factory_builder`, `factory_reviewer`, `factory_qa`, `factory_release_manager`, `factory_process_improver`.
- **Skills** (`skills/*/SKILL.md`): `factory-intake`, `factory-stack-detect`, `factory-orchestrator`, `factory-qa-gate`, `factory-release`, `record-lesson`, `retro-synthesizer` (plus deterministic cross-platform Python & PowerShell helpers: `approve_gate1`, `detect_stack`, `append_lesson`, `check_rules_budget`, `validate_skills`, `audit_skill_package`).
- **Templates & Evals** (`templates/`, `evals/`): Bundled PRD/tech-spec/release/proposal templates, JSON schemas, and the 140-query `trigger-suite.json` so the plugin works standalone when installed globally in any workspace.
- **Dynamic Workflows** (`workflows/*.py`): `ship_feature.py`, `bug_triage_and_fix.py`, `quality_audit.py`, `kaizen_retro.py`, `eval_skills.py` (auto-resolve `<plugin-root>` and support both single-repo `"."` and monorepo `projects/<name>` workspaces).

## Global Installation

```powershell
# Windows (PowerShell) — installs standalone into ~/.gemini/config/plugins/software-factory/
.\scripts\install-plugin.ps1
```

```bash
# macOS / Linux
./scripts/install-plugin.sh
```
