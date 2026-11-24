# Software Factory Plugin

Native Antigravity plugin implementing a gated-autonomy, stack-agnostic Software Production House with a built-in **Capture → Synthesize → Promote (Kaizen)** loop.

## Bundled Components

- **Rules** (`rules/AGENTS.md`): Always-on safety gates, non-overlapping ownership, verification evidence, and no-silent-self-modification invariants.
- **Lifecycle Hooks** (`hooks.json` + `hooks/*.ps1`):
  - `SessionStart`: Surfaces pending specs, active runs, Gate 2 releases, raw lessons, and Promotion Proposals.
  - `PreToolUse`: Blocks destructive Git/shell commands, enforces `force_ask` on external release commands, and guards `.agents/plugins/software-factory/` + root `AGENTS.md` against silent edits during active product runs.
  - `PostToolUse`: Logs tool execution audit trail and tracks repeated tool failures for Kaizen capture.
  - `Stop`: Prevents premature stopping before verification receipts are current, and triggers a one-shot Kaizen capture reminder after repeated failures.
- **Custom Agents** (`agents/*.md`): `factory_pm`, `factory_architect`, `factory_builder`, `factory_reviewer`, `factory_qa`, `factory_release_manager`, `factory_process_improver`.
- **Skills** (`skills/*/SKILL.md`): `factory-intake`, `factory-stack-detect`, `factory-orchestrator`, `factory-qa-gate`, `factory-release`, `record-lesson`, `retro-synthesizer`.
- **Dynamic Workflows** (`workflows/*.py`): `ship_feature.py`, `bug_triage_and_fix.py`, `quality_audit.py`, `kaizen_retro.py`.
