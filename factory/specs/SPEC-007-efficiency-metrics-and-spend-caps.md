# SPEC-007: Quantitative Output-Efficiency Metrics ($/AC), Token Telemetry & Opt-In Spend Caps

- **Status**: `shipped`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-16`
- **Version Target**: `0.7.1` → `0.8.0`
- **Prerequisite**: `SPEC-005` (`metrics.json` & `traces/events.jsonl`), `SPEC-006` (single-workspace targeting & regularized Kaizen)

---

## 1. Problem Statement

`metrics.json` and `scripts/factory_stats.py` currently measure run duration, phase timings, tool calls, timeouts, and remediation rounds, but they cannot quantitatively measure output efficiency (`$/AC`, `tokens/AC`, cache hit rate, or `duration/AC`) as the Software Factory is refined across releases.

An empirical audit of Antigravity's runtime storage shows that the platform already records exact `model`, `input_tokens`, `cache_read_tokens`, and `output_tokens` on every `PLANNER_RESPONSE` step inside `<appDataDir>/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`, while both `agent.conversation_id` (inside `run_workflow`) and `traces/events.jsonl` capture worker conversation IDs. However, neither `ship_feature.py` nor `scripts/factory_stats.py` currently:

1. Parses worker transcripts or maps token usage to USD estimates via a configurable pricing table.
2. Normalizes cost, tokens, duration, and tool calls against passed Acceptance Criteria (`AC-1..N`).
3. Tracks cross-run / cross-version efficiency trends (`$/AC`, `tokens/AC`, cache hit rate) or gates dead-skill detection behind a minimum run count threshold.
4. Enforces optional per-run spend (`max_spend_usd`) or tool-call (`max_tool_calls`) ceilings with clean checkpointing and escalation.

---

## 2. Target Users & Context

- **Users**: Factory maintainers and developers running `software-factory` (`v0.8.0`) across Windows, macOS, and Linux.
- **Stack Profile**: Detected via `detect_stack.ps1` and `.github/workflows/ci.yml` (`ciHints`) — Python 3.8+ stdlib only (no third-party `pip` packages), PowerShell 5.1 / `pwsh`, GitHub Actions (`windows-latest`, `ubuntu-latest`, `macos-latest`).
- **Verification Commands**:
  - `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`
  - `python3 -B tests/test_workflows.py`
  - `python3 -B tests/test_cross_platform.py`
  - `validate_skills.py`, `check_rules_budget.py`, `audit_skill_package.py`
- **Constraints**:
  - Preserve strict backwards compatibility for all existing SPEC-005 `metrics.json` fields and `factory_stats.py` JSON keys.
  - Degrade gracefully when transcripts are missing or unreadable (e.g., restricted sandbox permissions or pruned brain directories) — never crash a workflow or stats report.
  - Keep the plugin catalog at `7` skills and keep `AGENTS.md` strictly within the rules budget.

---

## 3. Scope

### In Scope

1. **Configurable Model Pricing & Shared Telemetry Helper**:
   - Add `.agents/plugins/software-factory/templates/model-pricing.json` (schema v1.0, per-1M-token USD estimates for `inputPer1M`, `cacheReadPer1M`, `outputPer1M` with `models` exact-match map, regex `modelPatterns[]`, and `tierFallbacks` for `pro`/`flash`/`flash_lite`/`inherit`/`unknown`).
   - Support an optional workspace override at `factory/config/model-pricing.json` (checked before `<plugin-root>/templates/model-pricing.json`).
   - Add stdlib `.agents/plugins/software-factory/skills/factory-orchestrator/scripts/telemetry_utils.py` exposing:
     - `load_pricing_config(workspace_root, plugin_root, pricing_path=None)`
     - `resolve_model_rates(model_name, model_tier, pricing_config)`
     - `resolve_brain_dir(brain_dir=None)` (checks explicit arg → `ANTIGRAVITY_BRAIN_DIR` env → `~/.gemini/antigravity/brain`)
     - `parse_transcript_usage(transcript_path, model_tier="unknown", pricing_config=None)` (parses `PLANNER_RESPONSE` entries for `model`, `input_tokens`, `cache_read_tokens`, `output_tokens`, `turns`; computes `estimatedCostUsd`; returns `readable: False` cleanly on missing or unreadable files)
     - `collect_run_token_metrics(run_dir, agent_conversations=None, brain_dir=None, pricing_config=None)` (deduplicates worker conversation IDs from `agent_conversations` or falls back to `traces/events.jsonl` while filtering out parent `ownerConversationId` when distinct worker IDs exist; produces `tokenSource` (`"transcripts"|"partial"|"unavailable"`), `conversationsTotal`, `conversationsReadable`, `turns`, `tokens` (`input`, `cacheRead`, `output`, `total`, `cacheHitRatePct`), `estimatedCostUsd`, `byPhase`, `byModel`)
     - `extract_ac_counts(run_dir, spec_path=None, workspace_root=None)` (extracts `acTotal` and `acPassed` from `verification-passed.json` + `gate1-approved.json` / spec)
     - `compute_efficiency_ratios(total_duration_sec, tool_calls, tokens_total, estimated_cost_usd, ac_total, ac_passed)` (computes `costPerAcUsd`, `tokensPerAc`, `durationPerAcSec`, `toolCallsPerAc` using `acPassed` when `> 0`, returning `None` cleanly when `acPassed == 0`)

2. **Workflow Conversation Tracking, Extended `metrics.json` & Opt-In Hard Budget Caps (`ship_feature.py`)**:
   - Add optional workflow `Args`: `max_spend_usd` (float, default `None` = unlimited), `max_tool_calls` (int, default `None` = unlimited), `pricing_config` (str, optional), `brain_dir` (str, optional).
   - Capture `agent.conversation_id` across Phases 1–6 into `agentConversations[]` (`{ conversationId, role, phase, modelTier }`), persisted in `checkpoint.json` for resumability.
   - Extend `build_run_metrics()` to include `pluginVersion`, `acTotal`, `acPassed`, `tokenSource`, `conversationsTotal`, `conversationsReadable`, `turns`, `tokens`, `estimatedCostUsd`, `efficiencyRatios`, `byPhase`, `byModel`, `agentConversations`, and `budgetCaps` (`{ maxSpendUsd, maxToolCalls, exceeded, reason, triggeredAtPhase, spendCheckSkipped }`) while keeping all existing SPEC-005 keys intact.
   - Implement deterministic `check_budget_caps(phase_label)` called after Phase 1, after each Wave in Phase 2, after Phase 3, and after each Remediation Round in Phase 4. When exceeded: preserve `checkpoint.json`, record `budgetCaps.exceeded = True` in `metrics.json`, skip remaining waves/remediation, write `factory/runs/<run-id>/escalation-report.md` with observed vs. cap telemetry and resume instructions, set `final_run_status = "escalated"`, and finish with `readiness: "ESCALATED"`. When `max_spend_usd` is set but transcripts are unreadable, log a warning and set `spendCheckSkipped: True` rather than falsely aborting or treating spend as `$0`.
   - Update `.agents/plugins/software-factory/skills/factory-orchestrator/SKILL.md` to document `max_spend_usd`, `max_tool_calls`, and `$/AC` telemetry.

3. **Historical Backfill, Per-Run Trend Table & Dead-Skill Threshold (`scripts/factory_stats.py` & `scripts/factory_stats.ps1`)**:
   - Add CLI flags: `--brain-dir` / `-BrainDir`, `--pricing-config` / `-PricingConfig`, `--baseline` / `-Baseline` (`<run-id>` or `<version>`), `--dead-skill-min-runs` / `-DeadSkillMinRuns` (default `3`), `--no-backfill` / `-NoBackfill`, and `--write-backfill` / `-WriteBackfill` (opt-in persistence; default is read-only in-memory backfill so running `factory_stats.py` never dirties git).
   - Automatically backfill in memory for prior runs (such as `RUN-20261211-001`) whose `metrics.json` lacks token/`$/AC` fields using `traces/events.jsonl` conversation IDs + `verification-passed.json` + readable transcripts.
   - Output a chronological per-run table (`runsDetail[]` in JSON + aligned console table: Run ID, Version, ACs, Status, Rounds, Duration, Tool Calls, Tokens, Est. Cost, `$/AC`, Tok/AC).
   - Compute aggregate efficiency stats (`avgCostPerAcUsd`, `avgTokensPerAc`, `avgCacheHitRatePct`, `totalEstimatedCostUsd`, `totalTokens`) and `trends` (delta % vs. `--baseline` or earliest run with `$/AC` when `>= 2` comparable runs exist).
   - Add `deadSkillCandidates` and `deadSkillThresholdRuns` under `skillTelemetry` (only flagging zero-load skills as dead candidates when `total_runs >= dead_skill_min_runs`).
   - Forward all new CLI flags from `scripts/factory_stats.ps1` to `scripts/factory_stats.py`.

4. **Release Packet Template, Docs, Version Bump & Deterministic Tests**:
   - Update both `.agents/plugins/software-factory/templates/release-packet.template.md` and `factory/templates/release-packet.template.md` `## 5. Efficiency & Cost Telemetry` table with `ACs Passed`, `Tokens` + `Cache Hit Rate`, `Estimated Spend (USD)`, `Cost per AC ($/AC)`, `Tokens per AC`, and `Budget Cap Status`.
   - Bump `.agents/plugins/software-factory/plugin.json` to `0.8.0`, and update `.agents/plugins/software-factory/README.md` and `factory/README.md`.
   - Add deterministic offline tests in `tests/test_workflows.py` and `tests/test_cross_platform.py`.

### Non-Goals (Explicitly Out of Scope)

- Online mid-wave stuck-loop monitoring & warm restarts (`ROADMAP.md` Next).
- Post-merge outcome telemetry (revert rate, human review time) & automated promotion triggers (`ROADMAP.md` Later).
- `PreToolUse` secret-read guards, Gate 2 linear walkthrough / spec reconciliation, test-oracle sufficiency, or `/doctor` pruning (separate **Now** items in `ROADMAP.md`).
- Adding new top-level skills (remains at `7`) or introducing third-party Python dependencies.
- Running live LLM calls inside deterministic CI tests.

---

## 4. Technical Design & Architecture

### Architecture Overview

```mermaid
flowchart LR
    T["transcript.jsonl<br/>(PLANNER_RESPONSE tokens)"] --> U["telemetry_utils.py"]
    P["model-pricing.json<br/>(Workspace override / Plugin default)"] --> U
    E["traces/events.jsonl<br/>& verification-passed.json"] --> U
    U --> S["ship_feature.py<br/>(metrics.json + opt-in caps)"]
    S --> R["release-packet.md /<br/>escalation-report.md"]
    U --> F["scripts/factory_stats.py<br/>(in-memory backfill + trends +<br/>dead-skill threshold)"]
```

### Key Interfaces & Contracts

- **`.agents/plugins/software-factory/templates/model-pricing.json`** (overridable at `factory/config/model-pricing.json`):
  ```json
  {
    "schemaVersion": "1.0",
    "currency": "USD",
    "models": {
      "gemini-3-pro": { "inputPer1M": 2.0, "cacheReadPer1M": 0.2, "outputPer1M": 12.0 }
    },
    "modelPatterns": [
      { "pattern": ".*neon.*", "inputPer1M": 2.0, "cacheReadPer1M": 0.2, "outputPer1M": 12.0 },
      { "pattern": ".*flash[_-]?lite.*", "inputPer1M": 0.1, "cacheReadPer1M": 0.01, "outputPer1M": 0.4 },
      { "pattern": ".*flash.*", "inputPer1M": 0.3, "cacheReadPer1M": 0.03, "outputPer1M": 2.5 }
    ],
    "tierFallbacks": {
      "pro": { "inputPer1M": 2.0, "cacheReadPer1M": 0.2, "outputPer1M": 12.0 },
      "flash": { "inputPer1M": 0.3, "cacheReadPer1M": 0.03, "outputPer1M": 2.5 },
      "flash_lite": { "inputPer1M": 0.1, "cacheReadPer1M": 0.01, "outputPer1M": 0.4 },
      "inherit": { "inputPer1M": 1.0, "cacheReadPer1M": 0.1, "outputPer1M": 6.0 },
      "unknown": { "inputPer1M": 1.0, "cacheReadPer1M": 0.1, "outputPer1M": 6.0 }
    }
  }
  ```

- **Extended `factory/runs/<run-id>/metrics.json`** (retains all SPEC-005 fields):
  ```json
  {
    "runId": "RUN-YYYYMMDD-NNN",
    "specPath": "factory/specs/SPEC-NNN-slug.md",
    "targetProject": ".",
    "pluginVersion": "0.8.0",
    "generatedAtUtc": "2026-12-16T00:00:00Z",
    "totalDurationSec": 120.5,
    "phaseDurationsSec": {},
    "toolCalls": 42,
    "toolFailures": 1,
    "timeoutEvents": 0,
    "remediationRounds": 0,
    "firstPassApproved": true,
    "readiness": "READY_FOR_GATE_2",
    "models": {},
    "acTotal": 7,
    "acPassed": 7,
    "tokenSource": "transcripts",
    "conversationsTotal": 4,
    "conversationsReadable": 4,
    "turns": 18,
    "tokens": {
      "input": 50000,
      "cacheRead": 120000,
      "output": 8000,
      "total": 178000,
      "cacheHitRatePct": 70.6
    },
    "estimatedCostUsd": 0.214,
    "efficiencyRatios": {
      "costPerAcUsd": 0.0306,
      "tokensPerAc": 25428.6,
      "durationPerAcSec": 17.21,
      "toolCallsPerAc": 6.0
    },
    "byPhase": {},
    "byModel": {},
    "agentConversations": [
      { "conversationId": "...", "role": "Architect", "phase": "phase1_architect", "modelTier": "pro" }
    ],
    "budgetCaps": {
      "maxSpendUsd": null,
      "maxToolCalls": null,
      "exceeded": false,
      "reason": "",
      "triggeredAtPhase": "",
      "spendCheckSkipped": false
    }
  }
  ```

- **`scripts/factory_stats.py --json` Extensions**:
  - `runsDetail[]`: chronological per-run objects (`runId`, `specPath`, `pluginVersion`, `readiness`, `acTotal`, `acPassed`, `remediationRounds`, `totalDurationSec`, `toolCalls`, `tokens`, `estimatedCostUsd`, `costPerAcUsd`, `tokensPerAc`, `tokenSource`, `backfilled`).
  - `efficiency` additions: `avgCostPerAcUsd`, `avgTokensPerAc`, `avgCacheHitRatePct`, `totalEstimatedCostUsd`, `totalTokens`.
  - `trends`: `{ baselineRunId, baselineVersion, latestRunId, costPerAcDeltaPct, tokensPerAcDeltaPct, durationPerAcDeltaPct }`.
  - `skillTelemetry` additions: `deadSkillThresholdRuns`, `deadSkillCandidates[]`.

### File Ownership Partitioning (Disjoint Parallel Waves)

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Configurable pricing catalog & shared `telemetry_utils.py` helper | `.agents/plugins/software-factory/templates/model-pricing.json`, `.agents/plugins/software-factory/skills/factory-orchestrator/scripts/telemetry_utils.py` | — |
| 1 | `T-02` | Release packet efficiency rows & factory docs | `.agents/plugins/software-factory/templates/release-packet.template.md`, `factory/templates/release-packet.template.md`, `factory/README.md` | — |
| 2 | `T-03` | `ship_feature.py` conversation tracking, extended metrics & opt-in spend caps | `.agents/plugins/software-factory/workflows/ship_feature.py`, `.agents/plugins/software-factory/skills/factory-orchestrator/SKILL.md` | `T-01` |
| 2 | `T-04` | `factory_stats.py` / `.ps1` backfill, trend table & dead-skill gating | `scripts/factory_stats.py`, `scripts/factory_stats.ps1` | `T-01` |
| 3 | `T-05` | Offline regression tests, `v0.8.0` version bump & plugin README | `tests/test_workflows.py`, `tests/test_cross_platform.py`, `.agents/plugins/software-factory/plugin.json`, `.agents/plugins/software-factory/README.md` | `T-01`, `T-02`, `T-03`, `T-04` |

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (Configurable Pricing & Transcript Token Parser)**: `.agents/plugins/software-factory/templates/model-pricing.json` is valid JSON; `telemetry_utils.py` resolves `factory/config/model-pricing.json` overrides over plugin defaults, accurately aggregates `input_tokens`, `cache_read_tokens`, `output_tokens`, `turns`, `cacheHitRatePct`, `byModel`, and `estimatedCostUsd` from synthetic `transcript.jsonl` files, handles missing/unreadable transcripts gracefully without exceptions, and computes `costPerAcUsd`, `tokensPerAc`, `durationPerAcSec`, and `toolCallsPerAc` safely (returning `null` when `acPassed == 0`).
- **AC-2 (Per-Run Conversation Tracking & Extended `metrics.json`)**: `ship_feature.py` captures worker `agentConversations[]` (`conversationId`, `role`, `phase`, `modelTier`) across phases (persisted across checkpoints) and emits a backwards-compatible `metrics.json` containing all prior SPEC-005 fields plus `pluginVersion`, `acTotal`, `acPassed`, `tokenSource`, `conversationsTotal`, `conversationsReadable`, `turns`, `tokens`, `estimatedCostUsd`, `efficiencyRatios`, `byPhase`, `byModel`, `agentConversations`, and `budgetCaps`.
- **AC-3 (Opt-In Hard Budget Caps & Clean Escalation)**: `ship_feature.py` accepts optional `max_spend_usd` and `max_tool_calls` args (unlimited when omitted); when either cap is exceeded between phases/waves/remediation rounds, it preserves `checkpoint.json`, records `budgetCaps.exceeded = true` and `triggeredAtPhase` in `metrics.json`, writes `factory/runs/<run-id>/escalation-report.md` with observed vs. cap details and resume instructions, and exits cleanly with `readiness: "ESCALATED"`. When `max_spend_usd` is set but transcripts are unreadable, it logs a warning and sets `budgetCaps.spendCheckSkipped = true` instead of falsely halting or reporting `$0`.
- **AC-4 (Historical Backfill, Trend Table & Dead-Skill Threshold in `factory_stats`)**: `scripts/factory_stats.py` (with `scripts/factory_stats.ps1` forwarding the new flags) backfills token and `$/AC` metrics in memory for historical runs from `traces/events.jsonl` + `verification-passed.json` + readable transcripts (excluding parent `ownerConversationId` when distinct worker IDs exist, without mutating files unless `--write-backfill` is passed), outputs a chronological per-run efficiency table (`runsDetail[]`) and `--baseline` delta summary (`trends`), and gates `deadSkillCandidates` by `--dead-skill-min-runs` (default `3`).
- **AC-5 (Release Packet Efficiency & Cost Section)**: Both `.agents/plugins/software-factory/templates/release-packet.template.md` and `factory/templates/release-packet.template.md` include `ACs Passed`, `Tokens` + `Cache Hit Rate`, `Estimated Spend (USD)`, `Cost per AC ($/AC)`, `Tokens per AC`, and `Budget Cap Status` in `## 5. Efficiency & Cost Telemetry`.
- **AC-6 (Cross-Platform Deterministic Tests & Plugin Hygiene)**: Deterministic offline tests in `tests/test_workflows.py` and `tests/test_cross_platform.py` verify the behaviors above with synthetic transcripts and runs (no live LLM calls); `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1`, `python3 -B tests/test_workflows.py`, `python3 -B tests/test_cross_platform.py`, `validate_skills.py`, `check_rules_budget.py`, and `audit_skill_package.py` all exit `0`.
- **AC-7 (Version Bump & Docs)**: `.agents/plugins/software-factory/plugin.json` reports `"version": "0.8.0"`, `.agents/plugins/software-factory/README.md` and `factory/README.md` document `$/AC` telemetry and opt-in spend caps, and the plugin catalog stays at `7` skills.

---

## 6. Security, Privacy & Operational Requirements

- Never copy raw prompt or transcript content into `metrics.json` or `factory_stats.py` output — extract numeric token counts, turn counts, and model identifiers only.
- Read-only default in `factory_stats.py`: never mutate historical run directories unless `--write-backfill` is explicitly passed.
- Cross-platform Python 3.8+ stdlib only, UTF-8 encoding, and Windows/POSIX path safety across all new scripts and tests.

---

## 7. Open Questions & Decisions (Resolved for Gate 1)

- [x] **SPEC-007 Scope**: Tightly scoped to quantitative output-efficiency metrics ($/AC), token telemetry, and opt-in spend caps so we establish a clean baseline before landing subsequent Roadmap Now items.
- [x] **$/AC Calculation**: Exact token counts from Antigravity `transcript.jsonl` files combined with a configurable pricing table (`factory/config/model-pricing.json` override over plugin default `model-pricing.json`), reporting both exact `tokensPerAc` and estimated `costPerAcUsd` (`$/AC`).
- [x] **Budget Cap Enforcement**: Opt-in hard caps via workflow `Args` (`max_spend_usd`, `max_tool_calls`; unlimited by default), checked between phases/waves/remediation rounds with checkpoint preservation and clean `ESCALATED` handoff on breach.
- [x] **Historical Backfill & Trend Reporting**: Automatic read-only in-memory backfill for prior runs via `traces/events.jsonl` + readable transcripts, plus chronological per-run trend table and `--baseline` delta comparison in `scripts/factory_stats.py`.

---

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-17T12:47:10Z`
- **Run ID**: `RUN-20261217-001`