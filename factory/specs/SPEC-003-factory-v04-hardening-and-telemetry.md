# SPEC-003: Software Factory v0.4.0 Hardening, CI, Gate 1 Linter & Telemetry

- **Status**: `gate1_approved`
- **Target Project**: `.` (Software Factory repository & bundled `software-factory` plugin)
- **Owner / Requester**: Michael Troester
- **Created**: `2026-12-04`
- **Linked GitHub Issues**: `#4`, `#5`, `#6`, `#7`, `#10` *(explicitly excludes `#11`)*
- **Target Plugin Version**: `0.3.0` → `0.4.0`

---

## 1. Problem Statement

The `software-factory` plugin (`v0.3.0`) now supports empirical SKILL.md routing/evals, global Antigravity portability, resumable `ship_feature.py` runs, and smarter `detect_stack.ps1` detection, but five operational gaps remain:

1. **No automated CI (`#4`)**: PRs to `toaster42/software-factory` have no GitHub Actions checks verifying skills, rules budgets, supply-chain security, hooks, installers, or workflow syntax.
2. **Duplicate Stop-hook Kaizen reminders (`#5`)**: `stop_quality_gate.ps1` can re-fire on subsequent turns when logged tool failures were transient and no new lesson file was written.
3. **Silent global plugin drift & missing visual identity (`#6`)**: Editing `.agents/plugins/software-factory/` leaves the global copy at `~/.gemini/config/plugins/software-factory/` stale without warning, and `plugin.json` has no `logo` asset.
4. **Manual Gate 1 approval JSON (`#7`)**: `gate1-approved.json` is authored by hand even though `ship_feature.py` already enforces `specSha256` drift detection.
5. **No cross-run metrics/telemetry aggregator (`#10`)**: `audit.jsonl`, global `$env:PLUGIN_DATA/skill-telemetry.jsonl`, `verification-passed.json`, and `tool-failures.jsonl` accumulate rich data with no summary report.

---

## 2. Target Users & Context

- **Users**: Developers operating the Software Factory in this monorepo and globally across standalone Windows Antigravity workspaces.
- **Environment**: Windows PowerShell 5.1 / PowerShell 7+, Python 3.8+, GitHub Actions (`windows-latest`), Antigravity plugin system.
- **Constraints**:
  - Keep the plugin lean at **7 skills** (zero catalog inflation; add deterministic scripts under existing skills/root `scripts/`).
  - Keep aggregate `AGENTS.md` rules utilization strictly under 20,000 tokens (no `AGENTS.md` growth required).
  - Preserve backwards compatibility with all existing Gate 1 / Gate 2 / Retro Gate contracts and PowerShell 5.1 (`.ToArray()` on `Generic.List[object]`, no `&&` statement separators, read-only `ast.parse` instead of `py_compile`).

---

## 3. Scope

### In Scope
1. **Tracked Verification Suite & GitHub Actions CI (`#4`)**:
   - Promote verification tests into a tracked `tests/` suite covering `validate_skills.ps1`, `check_rules_budget.ps1`, `audit_skill_package.ps1` (including synthetic Trail of Bits evasion fixtures), hook contracts (`pre_tool_safety.ps1`, `post_tool_audit.ps1`, `stop_quality_gate.ps1`, `session_start.ps1`), `install-plugin.ps1` Copy/Link/Uninstall lifecycle, `detect_stack.ps1`, `approve_gate1.ps1`, `factory_stats.ps1`, and Python `ast.parse` + `ship_feature.py` checkpoint/resume tests.
   - Add `.github/workflows/ci.yml` running on `windows-latest` for pushes to `main` and all PRs.
2. **One-Shot Kaizen Reminder Deduplication (`#5`)**:
   - Update `.agents/plugins/software-factory/hooks/stop_quality_gate.ps1` to write a lightweight ack marker under `factory/runs/.kaizen-reminded-<safeConv>.json` recording the acknowledged failure line count (`acknowledgedCount`).
   - Re-fire only when new failures exceed `acknowledgedCount` (and still reset/bypass cleanly if a recent lesson exists).
   - Add `factory/runs/.kaizen-reminded-*.json` to `.gitignore` and `scripts/install.ps1` ignore template.
3. **Global-vs-Repo Version Sync Warning & Plugin SVG Logo (`#6`)**:
   - Update `.agents/plugins/software-factory/hooks/session_start.ps1` to compare workspace `.agents/plugins/software-factory/plugin.json` version (and key file hash/mtime) against `~/.gemini/config/plugins/software-factory/plugin.json` when both exist, emitting a 1-line sync reminder if versions differ.
   - Author a crisp, high-contrast, transparent-background vector logo at `.agents/plugins/software-factory/assets/logo.svg` (`viewBox="0 0 128 128"`, ~10% margin, readable on light and dark themes) and reference `"logo": "assets/logo.svg"` in `plugin.json` (bumping version to `0.4.0`).
4. **Deterministic Gate 1 Spec Linter & Approval Stamper (`#7`)**:
   - Add `.agents/plugins/software-factory/skills/factory-intake/scripts/approve_gate1.ps1`:
     - Validates `SPEC-NNN-<slug>.md` has numbered `AC-1..N` criteria (no duplicates/gaps), zero open `- [ ]` blockers in Open Questions, and a valid `Target Project`.
     - Supports `-ValidateOnly` (dry-run lint mode returning JSON report without mutating files).
     - On approval (default), transitions spec `Status` to `gate1_approved`, computes `specSha256`, and writes `factory/runs/<run-id>/gate1-approved.json`.
   - Document `approve_gate1.ps1` in `skills/factory-intake/SKILL.md`.
5. **Cross-Run Telemetry Metrics & Dead-Skill Summary (`#10`)**:
   - Add `scripts/factory_stats.ps1` (also callable with `-WorkspaceRoot`, `-PluginDataDir`, `-Json` switch):
     - Aggregates `factory/runs/*/verification-passed.json` and `checkpoint.json` (run count, pass rate, average remediation rounds).
     - Aggregates `factory/runs/*/tool-failures.jsonl` & `.session-failures-*.jsonl` (top recurring tool failure categories/tools).
     - Aggregates local `factory/runs/audit.jsonl` + global `$env:PLUGIN_DATA/skill-telemetry.jsonl` (default `~/.gemini/config/plugin-data/software-factory/skill-telemetry.jsonl`) to report per-skill `skillLoaded` counts and surface zero-load dead-skill candidates.

### Non-Goals (Explicitly Out of Scope)
- **Issue `#11`** (cross-platform macOS/Linux Python/shell port of hooks and helper scripts) — deferred to a future spec.
- Running live LLM-backed trigger evals (`eval_skills.py mode="triggers"`) inside GitHub Actions CI (CI stays 100% deterministic and credential-free).
- Adding new top-level skills (plugin remains at 7 skills).

---

## 4. Technical Design & Architecture

### Architecture & File Ownership Partitioning

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Stop-hook reminder dedup (`#5`) & gitignore | `.agents/plugins/software-factory/hooks/stop_quality_gate.ps1`, `.gitignore`, `scripts/install.ps1` | — |
| 1 | `T-02` | SessionStart sync check, SVG logo & v0.4.0 (`#6`) | `.agents/plugins/software-factory/hooks/session_start.ps1`, `.agents/plugins/software-factory/assets/logo.svg`, `.agents/plugins/software-factory/plugin.json`, `.agents/plugins/software-factory/README.md` | — |
| 1 | `T-03` | Deterministic Gate 1 linter & stamper (`#7`) | `.agents/plugins/software-factory/skills/factory-intake/scripts/approve_gate1.ps1`, `.agents/plugins/software-factory/skills/factory-intake/SKILL.md` | — |
| 1 | `T-04` | Cross-run telemetry & dead-skill stats (`#10`) | `scripts/factory_stats.ps1`, `factory/README.md` | — |
| 2 | `T-05` | Tracked test suite & GitHub Actions CI (`#4`) | `tests/**`, `.github/workflows/ci.yml` | `T-01`, `T-02`, `T-03`, `T-04` |

### Key Interfaces

- **`approve_gate1.ps1`**:
  - Params: `-SpecPath <path> [-RunId <id>] [-TargetProject <path>] [-ApprovedBy "user"] [-ValidateOnly] [-WorkspaceRoot <path>]`
  - Output: JSON `{ status, specPath, runId, targetProject, specSha256, acIds[], openQuestionsCount, gate1File, violations[] }`; exits `0` on PASS, `1` on validation failure.
- **`factory_stats.ps1`**:
  - Params: `[-WorkspaceRoot <path>] [-PluginDataDir <path>] [-SkillsRoot <path>] [-Json]`
  - Output: Concise human-readable table by default, or structured JSON with `-Json` (`runs`, `remediation`, `toolFailures`, `skillTelemetry`, `zeroLoadSkills`).
- **`stop_quality_gate.ps1` dedup marker**:
  - Path: `factory/runs/.kaizen-reminded-<safeConv>.json` (`{ "acknowledgedCount": <int>, "updatedAtUtc": "<ISO-8601>" }`).
  - Fires `"continue"` reminder only when `$failLines.Count -ge 2` AND `$failLines.Count -gt $acknowledgedCount` AND no recent lesson was written.

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (`#4` CI & Test Suite)**: Running `tests/run_all_tests.ps1` locally on Windows exits `0` and executes all verification suites (skill linter, rules budget, supply-chain auditor + 4 evasion fixtures, all 4 lifecycle hooks, `install-plugin.ps1`, `detect_stack.ps1`, `approve_gate1.ps1`, `factory_stats.ps1`, and Python `ast.parse` + `ship_feature.py` checkpoint/resume tests). `.github/workflows/ci.yml` is valid YAML targeting `windows-latest` and invokes `tests/run_all_tests.ps1`.
- **AC-2 (`#5` Stop-Hook Dedup)**: Piping a `Stop` payload to `stop_quality_gate.ps1` with `>= 2` logged failures and no recent lesson returns `decision: "continue"` on the **first** invocation and writes `.kaizen-reminded-<conv>.json`; a **second** invocation with the same failure count returns `decision: "stop"`; adding a **new** failure re-arms and returns `decision: "continue"` once more.
- **AC-3 (`#6` Version Sync & Logo)**: `session_start.ps1` emits a 1-line version-sync reminder when workspace `plugin.json` version differs from global `plugin.json` version (and stays silent when versions match). `.agents/plugins/software-factory/assets/logo.svg` is valid SVG (`viewBox="0 0 128 128"`), referenced by `"logo": "assets/logo.svg"` in `plugin.json` (`version: "0.4.0"`).
- **AC-4 (`#7` Gate 1 Linter & Stamper)**: `approve_gate1.ps1 -ValidateOnly` fails (`exit 1`) on specs missing `AC-1..N`, containing duplicate AC IDs, or having unchecked `- [ ]` open questions, and passes (`exit 0`) on valid specs. Without `-ValidateOnly`, it updates spec status to `gate1_approved` and writes `gate1-approved.json` with exact SHA-256 matching `ship_feature.py`'s `specSha256` drift check.
- **AC-5 (`#10` Cross-Run Telemetry)**: `scripts/factory_stats.ps1 -Json` parses cleanly and accurately summarizes runs (`verification-passed.json`), remediation rounds, top tool failure counts, and combined local + global `skillLoaded` telemetry (including `zeroLoadSkills`) on both the live workspace and synthetic fixtures.
- **AC-6 (Plugin Hygiene & Budget)**: `validate_skills.ps1` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.ps1` (`PASS`, `< 15%` budget), and `audit_skill_package.ps1` (`0` blocking findings, confirming `assets/logo.svg` passes cleanly) all exit `0`.
- **AC-7 (Global Sync)**: Running `.\scripts\install-plugin.ps1` installs `v0.4.0` (including `assets/logo.svg` and `approve_gate1.ps1`) cleanly into `~/.gemini/config/plugins/software-factory/`.

---

## 6. Security, Privacy & Operational Requirements

- All new PowerShell scripts avoid `@($genericList)` PowerShell 5.1 coercion bugs (use `.ToArray()`), avoid `&&` separators, and perform read-only Python syntax validation via `ast.parse`.
- `audit_skill_package.ps1` continues scanning `.svg` / plugin assets safely without false positives or weakened binary guards.
- Transient ack markers (`factory/runs/.kaizen-reminded-*.json`) are gitignored.

---

## 7. Open Questions & Decisions

- [x] CI runner OS for `#4` (Resolved: `windows-latest` only while `#11` is out of scope).
- [x] Logo format for `#6` (Resolved: crisp vector `assets/logo.svg`).

---

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-04T16:42:30Z`
- **Run ID**: `RUN-20261204-001`
