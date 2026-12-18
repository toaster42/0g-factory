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
  > "Use `factory-intake` to draft a PRD and tech spec for `<your idea>`."
- **Run the autonomous build, test, review & fix loop**:
  > "Run `factory-orchestrator` for `factory/specs/SPEC-001-<slug>.md`."
- **Run with opt-in spend / tool-call limits (`ship_feature.py`)**:
  > "Run `factory-orchestrator` for `factory/specs/SPEC-001-<slug>.md` with `max_spend_usd=2.50` and `max_tool_calls=150`."
  *(If a cap triggers `ESCALATED`, re-run with the same `run_id`, `resume: true`, and raised limits.)*
- **Triage & fix a bug**:
  > "Use `factory-orchestrator` to run `bug_triage_and_fix.py` for `<bug description>`."
- **Audit an existing codebase**:
  > "Run `quality_audit.py` across the current workspace."
- **Record a worker/session lesson**:
  > "Use `record-lesson` to capture what caused `<issue>` and how to prevent it."
- **Run the Kaizen retrospective & draft a Promotion Proposal**:
  > "Run `retro-synthesizer` over `factory/lessons/raw/` and draft a Promotion Proposal."
- **Prepare & ship a Release Packet (Gate 2)**:
  > "Use `factory-release` to prepare the Gate 2 release packet for run `<run-id>`."
- **Inspect cross-run telemetry, efficiency & dead-skill stats**:
  ```powershell
  .\scripts\factory_stats.ps1
  .\scripts\factory_stats.ps1 -Json -Baseline RUN-20261211-001
  ```
  ```bash
  python3 ./scripts/factory_stats.py
  python3 ./scripts/factory_stats.py --json --baseline RUN-20261211-001
  ```

## Gate Lifecycle

1. **Gate 1 (Human)** — Review and approve `factory/specs/SPEC-NNN-<slug>.md`.
2. **Autonomous Floor** — Architect decomposes into disjoint-ownership waves → parallel Builders implement in isolated branches → stateful Reviewer & QA verify and run up to 3 remediation rounds → workers emit structured lessons to `factory/lessons/raw/`.
3. **Gate 2 (Human)** — Review `factory/runs/<run-id>/release-packet.md` before pushing/opening a PR.
4. **Kaizen Retro Gate (Human)** — Review `factory/proposals/retro-<id>.md` (exact diffs + `AGENTS.md` budget check) before promoting recurring lessons into rules, skills, hooks, agents, or workflows.

## Runtime Artifacts & Efficiency Telemetry

Each active workflow run under `factory/runs/<run-id>/` records structured runtime diagnostics:

- `env-snapshot.json` — Pre-Turn-1 environment snapshot (OS, shell, Python/toolchain versions, `PATH` command availability, boolean SDK env var flags, bounded directory tree, and git status) injected into workflow prompts to eliminate repeated environment rediscovery.
- `metrics.json` — Per-run efficiency telemetry capturing `totalDurationSec`, `phaseDurationsSec`, `toolCalls`, `toolFailures`, `timeoutEvents`, `remediationRounds`, `firstPassApproved`, `readiness`, `models`, plus token/cost efficiency and cap tracking:
  - `acTotal` / `acPassed`, `tokenSource`, `conversationsTotal` / `conversationsReadable`, `turns`, `agentConversations[]`, `byPhase`, and `byModel`.
  - `tokens` (`input`, `cacheRead`, `output`, `total`, and `cacheHitRatePct`) and `estimatedCostUsd`.
  - `efficiencyRatios` (`costPerAcUsd` / `$/AC`, `tokensPerAc` / `tokens/AC`, `durationPerAcSec`, `toolCallsPerAc`).
  - `budgetCaps` (`maxSpendUsd`, `maxToolCalls`, `exceeded`, `reason`, `triggeredAtPhase`, `spendCheckSkipped`).
- `traces/` *(gitignored)* — Local redacted raw execution trace archive (`events.jsonl` capped at 16 KB per event with secret-pattern redaction, per-round remediation diffs `round-<N>.diff`, and `test-diff-audit.json` for pre-existing test change auditing).

### Configurable Model Pricing & Opt-In Spend Caps

- **Model Pricing Table**: Estimated USD spend (`estimatedCostUsd`, `$/AC`) resolves token rates from an optional workspace override at `factory/config/model-pricing.json` first, falling back to the plugin default `.agents/plugins/software-factory/templates/model-pricing.json` (`templates/model-pricing.json` inside `<plugin-root>`).
- **Opt-In Per-Run Caps (`ship_feature.py`)**: Pass `max_spend_usd` (float USD) and/or `max_tool_calls` (int) as workflow arguments (both are unlimited by default when omitted). Caps are checked between phases, waves, and remediation rounds; when exceeded, `ship_feature.py` preserves `checkpoint.json`, records `budgetCaps.exceeded = true`, writes `factory/runs/<run-id>/escalation-report.md`, and exits cleanly with `readiness: "ESCALATED"`.

### Cross-Run Aggregation & Trend Reporting (`factory_stats`)

`scripts/factory_stats.py` (with `scripts/factory_stats.ps1` delegating to Python and forwarding flags) aggregates `metrics.json` and fallback `traces/events.jsonl` timeout events across non-`EVAL-*` runs into:

- `efficiency` — `runsWithMetrics`, `avgDurationSec`, `avgToolCalls`, `totalToolCalls`, `timeoutEvents`, `firstPassApprovedRuns`, `firstPassApprovalRatePct`, `avgPhaseDurationsSec`, plus `avgCostPerAcUsd` (`$/AC`), `avgTokensPerAc` (`tokens/AC`), `avgCacheHitRatePct`, `totalEstimatedCostUsd`, and `totalTokens`.
- `runsDetail[]` — Chronological per-run breakdown (including `$/AC`, `tokens/AC`, `cacheHitRatePct`, and `backfilled` status via read-only in-memory backfill from `traces/events.jsonl` + readable transcripts).
- `trends` — Delta percentages (`costPerAcDeltaPct`, `tokensPerAcDeltaPct`, `durationPerAcDeltaPct`) comparing the latest comparable run against `--baseline` (or earliest run with `$/AC`).
- `skillTelemetry` — Skill activation counts plus `deadSkillThresholdRuns` and `deadSkillCandidates` (zero-load skills are only flagged once `total_runs >= dead_skill_min_runs`).

CLI options (`scripts/factory_stats.py` / `scripts/factory_stats.ps1`):
- `--brain-dir` / `-BrainDir` — Override Antigravity brain directory for transcript token lookup.
- `--pricing-config` / `-PricingConfig` — Override model pricing JSON path.
- `--baseline` / `-Baseline` — Compare trends against a specific `<run-id>` or `<version>`.
- `--dead-skill-min-runs` / `-DeadSkillMinRuns` — Minimum run count before flagging `deadSkillCandidates` (default `3`).
- `--no-backfill` / `-NoBackfill` — Disable automatic in-memory backfill for historical runs.
- `--write-backfill` / `-WriteBackfill` — Opt-in persistence of backfilled token/ratio fields to `metrics.json` (disabled by default to keep runs read-only).
