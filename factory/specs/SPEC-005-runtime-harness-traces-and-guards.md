# SPEC-005: Runtime Harness Hardening — Raw Traces, Environment Bootstrapping, Verifier Integrity & Efficiency Telemetry

- **Status**: `shipped`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-07`
- **Version Target**: `0.5.0` → `0.6.0`
- **Roadmap Pair**: Part 1 of 2 (followed by `SPEC-006` for Regularized Kaizen & Multi-Tier Eval Harness)

---

## 1. Problem Statement

Empirical findings from 2026 Meta-Harness and Hugging Face harness research show that agent reliability and cost depend heavily on deterministic runtime scaffolding rather than prompt prose alone. Auditing the current `software-factory` plugin (`v0.5.0`) reveals five runtime execution gaps that must be closed before upgrading the outer-loop Kaizen/evaluation harness in `SPEC-006`:

1. **Lossy execution feedback (Improvement #1a)**: `post_tool_audit.py` truncates errors to 240–400 chars and drops tool arguments, command strings, exit codes, and timeout signals—preventing future Kaizen retrospectives from inspecting raw failure traces.
2. **Repeated environment rediscovery (Improvement #2)**: `detect_stack.py` detects project manifests and guessed commands, but does not capture an upfront `[Environment Snapshot]` (installed runtimes/versions, `PATH` command verification, OS/shell specifics, truncated directory tree, git status). Parallel builders and QA agents waste early turns rediscovering the environment.
3. **Prompt-only runtime contracts (Improvement #3)**: Several critical invariants lack deterministic code enforcement:
   - `stop_quality_gate.py` checks `verification-passed.json` existence and timestamp freshness, but does not validate its schema, verify all command `exitCode == 0`, or confirm every spec `AC-1..N` is marked `pass`.
   - `ship_feature.py` does not deterministically verify 100% `AC-1..N` coverage in `task-graph.json` before Wave 1 starts, nor does it enforce `owned_paths` for `workspace="inherit"` builders (used in nested Git repos such as `projects/GlidePad/`).
4. **Unchecked test tampering during remediation (Improvement #4a)**: Builders have full write access to pre-existing tests during remediation loops with no automated guard catching deleted test files, newly skipped tests, or weakened assertions.
5. **Missing runtime efficiency telemetry & hang policies (Improvements #6a & #8b)**: Static `AGENTS.md`/`SKILL.md` budgets are tracked, but runs emit zero runtime efficiency telemetry (phase durations, tool-call counts, retries, timeouts), and builder/QA skills lack explicit non-interactive CLI and hang/timeout policies.

---

## 2. Target Users & Context

- **Users**: Developers and autonomous factory workflows operating `software-factory` on Windows, macOS, and Linux.
- **Environment**: Python 3.8+ (stdlib only, zero third-party packages), Windows PowerShell 5.1 / `pwsh` for legacy `.ps1` entrypoints, GitHub Actions (`windows-latest`, `ubuntu-latest`, `macos-latest`).
- **Constraints**:
  - **Python-canonical**: Implement all new logic in stdlib Python (`*.py`); existing `*.ps1` helpers updated in this spec delegate to their `*.py` counterpart when Python is available (preserving backwards compatibility).
  - **Keep catalog lean**: Remain at **7 skills** (zero new top-level skills) and keep aggregate `AGENTS.md` rules strictly below 24 KB/file and 20,000 tokens.
  - **Git hygiene & privacy**: Raw execution traces stay local and gitignored under `factory/runs/<run-id>/traces/`, with deterministic secret-pattern redaction and a 16 KB per-event payload cap.

---

## 3. Scope

### In Scope
1. **Raw Execution Trace Archive (`post_tool_audit.py` + `ship_feature.py` + `.gitignore`)**:
   - Extend `.agents/plugins/software-factory/hooks/post_tool_audit.py` to append structured trace events to `factory/runs/<run-id>/traces/events.jsonl` during active runs, recording `timestampUtc`, `conversationId`, `stepIdx`, `tool`, redacted `args` (command line / target path), `exitCode` (when present), `timedOut` boolean, `hasError`, and redacted output/error preview capped at **16,384 bytes (16 KB)**.
   - Apply deterministic secret-pattern redaction (Bearer/Authorization headers, API key prefixes such as `sk-`/`ghp_`/`AIza`/`AKIA`, PEM private keys, and `password`/`secret`/`token` key-value assignments) before writing trace payloads.
   - Persist per-round remediation diffs (`factory/runs/<run-id>/traces/round-<N>.diff`) in `ship_feature.py`.
   - Add `factory/runs/*/traces/` to `.gitignore` and `scripts/install.ps1`.
2. **Pre-Turn-1 Environment Bootstrapping Snapshot (`snapshot_env.py` + `detect_stack.py` + `ship_feature.py`)**:
   - Add `.agents/plugins/software-factory/skills/factory-stack-detect/scripts/snapshot_env.py` (`--target-path`, `--max-tree-entries`, `--json`) producing a compact, token-bounded `[Environment Snapshot]`: OS/platform, shell/Python versions, resolved toolchains & versions (`python`, `node`, `npm`/`pnpm`, `git`, `go`, `cargo`, `java`, `dotnet`, `flutter`/`dart`), `PATH` verification of detected stack commands, presence flags for key SDK env vars (`JAVA_HOME`, `ANDROID_HOME`, `CI` — boolean presence only, never secret values), truncated depth-2 directory tree (ignoring `.git`, `node_modules`, `build`, `__pycache__`), and git branch/status summary.
   - Add `--include-env` flag to `detect_stack.py` and update `detect_stack.ps1` to delegate to `detect_stack.py` when Python is available.
   - Invoke `snapshot_env.py` once in `ship_feature.py` prior to Phase 1/Wave 1, persist `factory/runs/<run-id>/env-snapshot.json`, and inject a compact formatted `[Environment Snapshot]` into Architect, Builder, Reviewer, and QA prompts.
3. **Deterministic Contract & I/O Enforcement (`ship_feature.py` + `stop_quality_gate.py` + `routing-matrix.md`)**:
   - **Pre-flight AC coverage gate**: After Phase 1 (`task-graph.json`), `ship_feature.py` deterministically extracts `AC-1..N` from `spec_path` / `gate1-approved.json` and verifies 100% are mapped across wave tasks before Wave 1 begins (re-prompting Architect once on gaps, then failing fast if still incomplete).
   - **`verification-passed.json` contract validation**: Both `stop_quality_gate.py` and `ship_feature.py` deterministically validate required fields (`runId`, `specPath`, `verifiedAtUtc`, `commands[]`, `acceptanceCriteria[]`), verify every command has `exitCode == 0`, verify every `acceptanceCriteria` entry has `status == "pass"`, and verify every spec `AC-1..N` is accounted for.
   - **`inherit`-mode `owned_paths` guard**: Snapshot tracked/untracked workspace file paths & content hashes before and after `inherit`-mode builder execution in `ship_feature.py` (supporting root and nested Git repos) to flag out-of-bounds edits outside `owned_paths`.
   - Update `skills/retro-synthesizer/references/routing-matrix.md` to explicitly rank deterministic code/script/hook guards above prompt/skill prose for structural, schema, and I/O failures.
4. **Hybrid Anti-Test-Tampering Audit (`ship_feature.py` + `factory_reviewer.md`)**:
   - Before Phase 3/4 approval in `ship_feature.py`, diff modified/deleted pre-existing test files against base `HEAD` (supporting both root and nested Git repos) and write `factory/runs/<run-id>/traces/test-diff-audit.json`:
     - **Hard-block** deleted pre-existing test files or newly introduced test skip markers (`@Disabled`, `@Ignore`, `pytest.mark.skip`, `unittest.skip`, `.skip(`, `t.Skip`, `xit(`, `xdescribe(`) unless the test file path is explicitly referenced in `spec_path`.
     - **Mandatory reviewer audit** for all other diffs inside pre-existing test files (injecting the structured assertion diff summary directly into `factory_reviewer` prompts and updating `agents/factory_reviewer.md` to require verifying that any modified assertions are justified by the spec).
5. **Per-Run Efficiency Telemetry & Hang/Timeout Policies (`ship_feature.py` + `factory_stats.py` + Skills/Agents)**:
   - Emit `factory/runs/<run-id>/metrics.json` from `ship_feature.py` recording phase wall-clock durations (`phaseDurationsSec`), total duration, tool-call/failure/timeout counts (aggregated from `events.jsonl` / `audit.jsonl`), remediation rounds, first-pass approval boolean, and `models` map.
   - Extend `scripts/factory_stats.py` (with `scripts/factory_stats.ps1` delegating to `.py` when Python is available) to aggregate `metrics.json` across runs (`avgDurationSec`, `avgToolCalls`, `timeoutEvents`, `firstPassApprovalRatePct`) and update `templates/release-packet.template.md` with an Efficiency & Cost Telemetry table.
   - Codify explicit **Hang, Timeout & Non-Interactive Execution Policies** (mandatory non-interactive flags like `CI=true`, `--no-daemon`, `--non-interactive`, explicit timeout discipline, and timeout trace classification) in `skills/factory-qa-gate/SKILL.md` and `agents/factory_builder.md`.
   - Bump `plugin.json` to `0.6.0` and expand `tests/` (`test_cross_platform.py`, `test_workflows.py`, `test_plugin_and_hooks.ps1`).

### Non-Goals (Explicitly Out of Scope)
- Upgrading `kaizen_retro.py`, `eval_skills.py`, `trigger-suite.json`, or `lesson.schema.json` (`model_tier` / regularized Kaizen / multi-tier evals) — deferred cleanly to `SPEC-006`.
- Adding new top-level skills or introducing third-party Python dependencies (`pip install`).
- Running live LLM calls inside deterministic CI tests.

---

## 4. Technical Design & Architecture

### Architecture Overview

```mermaid
flowchart LR
    Env["snapshot_env.py<br/>(Pre-Turn-1 Snapshot)"] --> Orch["ship_feature.py"]
    Spec["SPEC + gate1-approved.json"] --> Preflight["AC Pre-Flight &<br/>inherit owned_paths Guard"]
    Preflight --> Orch
    Orch --> Builders["Parallel Builders<br/>(Non-Interactive Policy)"]
    Builders --> Hook["post_tool_audit.py<br/>(Redacted 16KB Traces)"]
    Hook --> Traces["factory/runs/&lt;id&gt;/traces/<br/>events.jsonl + round diffs"]
    Builders --> Tamper["Hybrid Test-Tampering Audit<br/>(Hard-Block Skips/Deletes +<br/>Reviewer Diff Injection)"]
    Tamper --> QA["Reviewer + QA"]
    QA --> Stop["stop_quality_gate.py &<br/>Receipt Schema/AC Validator"]
    Orch --> Metrics["metrics.json &<br/>factory_stats.py"]
```

### Key Interfaces & Contracts

- **`factory/runs/<run-id>/traces/events.jsonl`** (gitignored, 16 KB cap per event):
  ```json
  {
    "timestampUtc": "2026-12-07T19:00:00Z",
    "conversationId": "...",
    "stepIdx": 12,
    "tool": "run_command",
    "args": { "CommandLine": "..." },
    "exitCode": 1,
    "timedOut": false,
    "hasError": true,
    "errorText": "<redacted, <= 16384 bytes>"
  }
  ```
- **`snapshot_env.py`**:
  - CLI: `python snapshot_env.py --target-path <dir> [--max-tree-entries 60] [--json]`
  - Output JSON: `{ targetPath, capturedAtUtc, os, shell, pythonVersion, runtimes: { <tool>: { path, version } }, commandAvailability: { install, build, lint, typecheck, test }, envFlags: { CI, JAVA_HOME, ANDROID_HOME }, git: { isRepo, branch, headShort, dirtyCount }, directoryTree: [...] }`.
- **`factory/runs/<run-id>/metrics.json`**:
  - Schema: `{ runId, specPath, targetProject, generatedAtUtc, totalDurationSec, phaseDurationsSec: {}, toolCalls, toolFailures, timeoutEvents, remediationRounds, firstPassApproved, readiness, models: {} }`.
- **Hybrid Test-Tampering Audit (`traces/test-diff-audit.json`)**:
  - Schema: `{ baseRef, inspectedTestFiles: [], hardViolations: [{ file, kind: "deleted_test_file"|"added_test_skip", line, snippet }], modifiedTestDiffs: [{ file, removedAssertions, addedAssertions, diffPreview }] }`.
- **Receipt Validator (`validate_verification_receipt`)**:
  - Shared contract enforced in both `stop_quality_gate.py` and `ship_feature.py`: validates JSON parse, required top-level keys, every `commands[].exitCode == 0`, every `acceptanceCriteria[].status == "pass"`, and `expected_ac_ids.issubset(verified_ac_ids)`.

### File Ownership Partitioning (Disjoint Parallel Waves)

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Raw trace archiver, secret redaction & strict stop-gate validator | `.agents/plugins/software-factory/hooks/post_tool_audit.py`, `.agents/plugins/software-factory/hooks/stop_quality_gate.py`, `.gitignore`, `scripts/install.ps1` | — |
| 1 | `T-02` | Pre-Turn-1 environment bootstrapping snapshot (`snapshot_env.py` & `detect_stack`) | `.agents/plugins/software-factory/skills/factory-stack-detect/scripts/snapshot_env.py`, `.agents/plugins/software-factory/skills/factory-stack-detect/scripts/detect_stack.py`, `.agents/plugins/software-factory/skills/factory-stack-detect/scripts/detect_stack.ps1`, `.agents/plugins/software-factory/skills/factory-stack-detect/SKILL.md` | — |
| 1 | `T-03` | Deterministic routing, reviewer test-audit contract, hang/timeout policies & release template | `.agents/plugins/software-factory/skills/factory-qa-gate/SKILL.md`, `.agents/plugins/software-factory/skills/retro-synthesizer/references/routing-matrix.md`, `.agents/plugins/software-factory/agents/factory_builder.md`, `.agents/plugins/software-factory/agents/factory_reviewer.md`, `.agents/plugins/software-factory/templates/release-packet.template.md`, `factory/templates/release-packet.template.md` | — |
| 1 | `T-04` | Cross-run efficiency metrics aggregation (`factory_stats`) | `scripts/factory_stats.py`, `scripts/factory_stats.ps1`, `factory/README.md` | — |
| 2 | `T-05` | Orchestrator hardening (`ship_feature.py`) & `v0.6.0` bump | `.agents/plugins/software-factory/workflows/ship_feature.py`, `.agents/plugins/software-factory/plugin.json`, `.agents/plugins/software-factory/README.md` | `T-01`, `T-02`, `T-03`, `T-04` |
| 3 | `T-06` | Cross-platform & workflow verification suite expansion | `tests/test_cross_platform.py`, `tests/test_workflows.py`, `tests/test_plugin_and_hooks.ps1` | `T-05` |

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (Redacted Raw Trace Archiving)**: Feeding synthetic `PostToolUse` payloads containing tool arguments, secrets (Bearer token, `sk-` API key, `password=...`), timeout errors, and a 32 KB error payload into `post_tool_audit.py` during an active run writes valid JSONL lines to `factory/runs/<run-id>/traces/events.jsonl` with secrets redacted, payload size capped at `<= 16,384` bytes, `timedOut: true` set on timeout signatures, and `factory/runs/*/traces/` listed in `.gitignore`.
- **AC-2 (Pre-Turn-1 Environment Bootstrapping)**: Running `snapshot_env.py --target-path "." --json` and `detect_stack.py --target-path "." --include-env` exits `0` with valid JSON containing OS/shell/Python versions, resolved toolchain versions, `PATH` command availability, git summary, and bounded directory tree (excluding `.git`/`node_modules`/`__pycache__`), and `ship_feature.py` injects the formatted `[Environment Snapshot]` into Phase 1–3 prompts.
- **AC-3 (Strict Verification Receipt & Pre-Flight AC Contracts)**: `stop_quality_gate.py` returns `decision: "continue"` when `verification-passed.json` has a non-zero command `exitCode`, a non-`pass` AC, or misses any `AC-1..N` present in `gate1-approved.json`/`specPath`, and returns `decision: "stop"` only when the receipt is fresh and schema-complete. `ship_feature.py`'s AC pre-flight validator deterministically flags unmapped spec ACs in `task-graph.json`.
- **AC-4 (`inherit`-Mode `owned_paths` Guard)**: `ship_feature.py`'s `inherit`-mode ownership audit detects out-of-bounds file creations/modifications outside a task's `owned_paths` (tested against synthetic workspace snapshots) and flags them deterministically without requiring `workspace="share"`.
- **AC-5 (Hybrid Anti-Test-Tampering Audit)**: `ship_feature.py`'s test-diff auditor deterministically hard-blocks deleted pre-existing test files and newly added skip annotations (`@Disabled`, `pytest.mark.skip`, `.skip(`) unless explicitly referenced in the spec, while capturing modified pre-existing test assertion diffs into `test-diff-audit.json` for mandatory `factory_reviewer` inspection.
- **AC-6 (Per-Run Efficiency Telemetry & Hang Policies)**: `ship_feature.py` emits valid `metrics.json` (phase durations, tool/failure/timeout counts, remediation rounds, first-pass flag, models); `scripts/factory_stats.py --json` aggregates `metrics.json` across real and synthetic runs; and `factory-qa-gate/SKILL.md`, `factory_builder.md`, and `routing-matrix.md` document the hang/timeout policies and deterministic-first routing rules.
- **AC-7 (Multi-OS Suite, Plugin Hygiene & Global Sync)**: `tests/run_all_tests.ps1`, `python -B tests/test_workflows.py`, `python -B tests/test_cross_platform.py`, `validate_skills.py` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.py` (`PASS`), and `audit_skill_package.py` (`0` blocking findings) all exit `0`, with `plugin.json` bumped to `0.6.0`.

---

## 6. Security, Privacy & Operational Requirements

- **Secret Redaction**: `post_tool_audit.py` must redact credentials/tokens before writing to `events.jsonl` and `audit.jsonl`; `snapshot_env.py` must record only boolean presence (`true`/`false`) for sensitive environment variables, never raw values.
- **Fail-Safe Hooks**: All hooks continue failing safely without crashing tool execution on malformed stdin or read-only filesystems.
- **Cross-Platform Parity**: All new Python scripts use Python 3.8+ stdlib only, enforce UTF-8 encoding, avoid POSIX-only shell utilities, and use read-only `ast.parse` for syntax checks.

---

## 7. Open Questions & Decisions

- [x] Spec partitioning across the 8 Meta-Harness improvements (Resolved: 2 cohesive specs — `SPEC-005` `v0.6.0` for Runtime Harness, Traces, Bootstrapping & Verifier Guards; `SPEC-006` `v0.7.0` for Regularized Kaizen & Eval Harness).
- [x] Python vs. PowerShell parity strategy (Resolved: Python-canonical `*.py` source of truth; updated `*.ps1` helpers delegate to `*.py` where appropriate).
- [x] Anti-Test-Tampering Audit strictness (Resolved: Hybrid guard — hard-block newly skipped tests or deleted test files automatically; inject modified pre-existing test assertion diffs into `factory_reviewer` as a mandatory audit check).
- [x] Raw execution trace storage & retention (Resolved: Gitignored local artifacts under `factory/runs/<run-id>/traces/` with secret-pattern redaction and 16 KB per-event payload cap).

---

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-08T03:08:00Z`
- **Run ID**: `RUN-20261208-001`
