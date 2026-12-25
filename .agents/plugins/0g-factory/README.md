# 0G Factory Plugin (v0.13.0)

Native Antigravity plugin implementing a gated-autonomy, stack-agnostic Software Production House with a built-in **Capture → Synthesize → Promote (Kaizen)** loop.

## Per-run approvals

`Run SPEC-016 in Dim mode` stops at the local packet. `Run SPEC-016 in Dark mode, merge factory/spec-016 into main` requests unattended delivery. The local fixture exercises 2, 1 and 0 Factory prompts for Standard, Dim and Dark. Standard is the default. This Factory workspace allows Dim and Dark for new runs through the authenticated T3 parent. Standalone runs keep human approvals. Questions about ambiguous scope and host permission prompts are counted separately.

See the [parent run guide](skills/factory-orchestrator/references/approvals.md) for launch, revocation and recovery after partial delivery.

## Discovery and quality

Intake checks terms against scenarios and records glossary decisions. Use [factory-prototype](skills/factory-prototype/SKILL.md) for uncertain interactions. Verify discovery authority before executing experiments. Pause for material decisions in every mode. Workers receive pinned context, QA can [block new lint identities](skills/factory-qa-gate/SKILL.md), and independent review classifies comment changes. [Redacted feedback](skills/retro-synthesizer/SKILL.md) can support human-approved project improvements.

The authenticated T3 parent supports [ordered PR plans](skills/factory-release/references/stack.md) when the transport can pin every layer. Standard and Dim require human approval of the exact delivery packet. Dark requires explicit launch scope. A stack grants no authority to merge or activate a feature.

## Release v0.11.0

- **QA evidence.** For each new test, record the file and test name, red-state failure output, the passing result after the fix and a negative or boundary case in `verification-passed.json` under `testOracles`. Missing evidence blocks approval.
- **Read-only `/doctor` audit.** Run `kaizen_retro.py` with `audit_mode="doctor"` to review model-specific workarounds and unused skills in `doctor-audit.json`. This mode uses no model calls. Review candidates before proposing removals through the Retro Gate.
- **Paired evaluations.** Use `mode="paired"` in `eval_skills.py`. Each task and tier runs three pairs by default (six arm executions). Inspect the individual outcomes alongside pass rates and cost differences. The approximate 95% intervals can be unreliable for small samples. Set `trials=1` for the previous single-pair behavior.

> **Release v0.10.0**: Hardens `PreToolUse` with secret-read guards (`read_file`/`view_file`/`grep_search` and shell reads, allowing `.env.example`/`.env.sample`/`.env.template`), `git commit --no-verify` / `-n` blocking, fail-closed wrapper recursion (`depth > 3`), builder-wave `.github/workflows/*` & acceptance-test write protection, extended `ship_feature.py` anti-tampering + rewrite-ratio warnings, the `factory_builder.md` honest-abort clause, and monorepo hygiene cleanup. Builds on v0.9.2's `repo-maintainer` skill & Option B elevation grants.

## Bundled Components

- **Rules** (`rules/AGENTS.md`): Always-on safety gates, non-overlapping ownership, verification evidence, and no-silent-self-modification invariants.
- **Lifecycle Hooks** (`hooks.json` + `hooks/*.py` / `hooks/*.ps1`):
  - `SessionStart`: Surfaces pending specs, active runs, Gate 2 releases, raw lessons, Promotion Proposals, and global-vs-repo plugin version drift.
  - `PreToolUse`: Blocks destructive Git/shell commands, piped remote execution, self-minting/tampering with elevation grants, and supports Option B single-use human-minted grants (`push_main`, `pr_merge`, `reset_hard`), enforces `force_ask` on external releases, registry overrides, and `.agents/` binaries, and guards `.agents/plugins/0g-factory/` + root `AGENTS.md` against silent edits during active product runs.
  - `PostToolUse`: Logs tool execution audit trail, `SKILL.md` activation telemetry, repeated tool failures, and secret-redacted 16 KB-capped raw run traces (`factory/runs/<run-id>/traces/events.jsonl`).
  - `Stop`: Prevents premature stopping before `verification-passed.json` is fresh and schema/AC-complete, and triggers a deduplicated one-shot Kaizen capture reminder per failure burst.
- **Custom Agents** (`agents/*.md`): `factory_pm`, `factory_architect`, `factory_builder`, `factory_reviewer`, `factory_qa`, `factory_release_manager`, `factory_repo_maintainer`, `factory_process_improver`.
- **Skills** (`skills/*/SKILL.md`): 9 skills (`factory-intake`, `factory-prototype`, `factory-stack-detect`, `factory-orchestrator`, `factory-qa-gate`, `factory-release`, `repo-maintainer`, `record-lesson`, `retro-synthesizer`) plus deterministic cross-platform Python & PowerShell helpers (`approve_gate1`, `detect_stack`, `snapshot_env`, `telemetry_utils`, `grant_repo_elevation`, `append_lesson`, `check_rules_budget`, `validate_skills`, `check_proposal_regularization`, `audit_skill_package`).
- **Templates & Evals** (`templates/`, `evals/`): Bundled PRD/tech-spec/roadmap/release/proposal templates, `model-pricing.json` default USD rate catalog, JSON schemas (with `model_tier` and `trace_ref`), and the 196-query 3-way (`train`/`val`/`test`) `trigger-suite.json` so the plugin works standalone when installed globally in any workspace.
- **Dynamic Workflows** (`workflows/*.py`): `ship_feature.py`, `bug_triage_and_fix.py`, `quality_audit.py`, `kaizen_retro.py`, `eval_skills.py` (auto-resolve `<plugin-root>`, inject Pre-Turn-1 `[Environment Snapshot]`, support `execution_mode="parallel"|"serial"` + `stateful_builder`, enforce pre-flight AC coverage, `inherit`-mode `owned_paths`, hybrid anti-test-tampering audit, receipt schema checks, emit extended `metrics.json` with `$/AC` efficiency ratios and opt-in `max_spend_usd`/`max_tool_calls` budget caps, run regularized raw-trace Kaizen with Negative Memory & pruning audits, and evaluate skills with external verifiers, Pareto cost deltas, and multi-tier transfer checks).

## Global Installation

The global installers copy (or link via `~/.gemini/config/plugins.json`) the plugin **and** create direct 1-hop junctions/symlinks for all 9 skills (`factory-intake`, `factory-prototype`, `factory-stack-detect`, `factory-orchestrator`, `factory-qa-gate`, `factory-release`, `repo-maintainer`, `record-lesson`, `retro-synthesizer`) in both `~/.gemini/config/skills/` and `~/.agents/skills/` (required by T3 Code / Antigravity skill picker and new threads). They also warn if a legacy `software-factory` entry is present in `plugins.json`.

```powershell
# Windows (PowerShell) — installs standalone into ~/.gemini/config/plugins/0g-factory/ + dual skill junctions
.\scripts\install-plugin.ps1
# Or live-link to this repo:
.\scripts\install-plugin.ps1 -Mode Link
```

```bash
# macOS / Linux
./scripts/install-plugin.sh
./scripts/install-plugin.sh --mode link
```
