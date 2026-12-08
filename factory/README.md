# Software Factory

An automated, stack-agnostic, self-improving software production house built natively on Antigravity customizations (`plugins`, `skills`, `agents`, `rules`, `hooks`) and orchestrations (`run_workflow`, `swarm`).

## Install Globally as an Antigravity Plugin

Install all 7 skills, 7 custom agents, rules, lifecycle hooks, workflows, templates, and evals across every Antigravity workspace:

```powershell
# Windows (PowerShell) — standalone copy into ~/.gemini/config/plugins/software-factory/
.\scripts\install-plugin.ps1

# Or link directly to this repo (git pulls update globally)
.\scripts\install-plugin.ps1 -Mode Link

# Uninstall globally
.\scripts\install-plugin.ps1 -Uninstall
```

```bash
# macOS / Linux
./scripts/install-plugin.sh
```

## Install Skills for Android Studio (Built-in Gemini Agent Mode)

```powershell
# Link all factory skills into ~/.agents/skills/ for Android Studio Agent Mode
.\scripts\install-android-studio.ps1
```

## Quick-Start Prompts

- **Start a new product or feature (Gate 1 Intake)**:
  > "Use `factory-intake` to draft a PRD and tech spec for `<your idea>` targeting `projects/<name>`."
- **Run the autonomous build, test, review & fix loop**:
  > "Run `factory-orchestrator` for `factory/specs/SPEC-001-<slug>.md` targeting `projects/<name>`."
- **Triage & fix a bug**:
  > "Use `factory-orchestrator` to run `bug_triage_and_fix.py` for `<bug description>` in `projects/<name>`."
- **Audit an existing codebase**:
  > "Run `quality_audit.py` across `projects/<name>`."
- **Record a worker/session lesson**:
  > "Use `record-lesson` to capture what caused `<issue>` and how to prevent it."
- **Run the Kaizen retrospective & draft a Promotion Proposal**:
  > "Run `retro-synthesizer` over `factory/lessons/raw/` and draft a Promotion Proposal."
- **Prepare & ship a Release Packet (Gate 2)**:
  > "Use `factory-release` to prepare the Gate 2 release packet for run `<run-id>`."
- **Inspect cross-run telemetry, efficiency & dead-skill stats**:
  ```powershell
  .\scripts\factory_stats.ps1
  .\scripts\factory_stats.ps1 -Json
  ```
  ```bash
  python3 ./scripts/factory_stats.py
  python3 ./scripts/factory_stats.py --json
  ```

## Gate Lifecycle

1. **Gate 1 (Human)** — Review and approve `factory/specs/SPEC-NNN-<slug>.md`.
2. **Autonomous Floor** — Architect decomposes into disjoint-ownership waves → parallel Builders implement in isolated branches → stateful Reviewer & QA verify and run up to 3 remediation rounds → workers emit structured lessons to `factory/lessons/raw/`.
3. **Gate 2 (Human)** — Review `factory/runs/<run-id>/release-packet.md` before pushing/opening a PR.
4. **Kaizen Retro Gate (Human)** — Review `factory/proposals/retro-<id>.md` (exact diffs + `AGENTS.md` budget check) before promoting recurring lessons into rules, skills, hooks, agents, or workflows.

## Runtime Artifacts & Efficiency Telemetry

Each active workflow run under `factory/runs/<run-id>/` records structured runtime diagnostics:

- `env-snapshot.json` — Pre-Turn-1 environment snapshot (OS, shell, Python/toolchain versions, `PATH` command availability, boolean SDK env var flags, bounded directory tree, and git status) injected into workflow prompts to eliminate repeated environment rediscovery.
- `metrics.json` — Per-run efficiency telemetry capturing `totalDurationSec`, `phaseDurationsSec`, `toolCalls`, `toolFailures`, `timeoutEvents`, `remediationRounds`, `firstPassApproved`, `readiness`, and `models`.
- `traces/` *(gitignored)* — Local redacted raw execution trace archive (`events.jsonl` capped at 16 KB per event with secret-pattern redaction, per-round remediation diffs `round-<N>.diff`, and `test-diff-audit.json` for pre-existing test change auditing).

`scripts/factory_stats.py` (with `scripts/factory_stats.ps1` delegating to Python when available) aggregates `metrics.json` and fallback `traces/events.jsonl` timeout events across non-`EVAL-*` runs into the `efficiency` summary block (`runsWithMetrics`, `avgDurationSec`, `avgToolCalls`, `totalToolCalls`, `timeoutEvents`, `firstPassApprovedRuns`, `firstPassApprovalRatePct`, and `avgPhaseDurationsSec`).
