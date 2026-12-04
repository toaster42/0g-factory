# SPEC-004: Cross-Platform Python Parity for Hooks & Skill Helpers (`#11`)

- **Spec ID**: `SPEC-004`
- **Status**: `gate1_approved`
- **Target Project**: `.` (Bundled `software-factory` plugin + root utility scripts)
- **GitHub Issue**: `#11`
- **Version Target**: `0.5.0`

---

## 1. Problem Statement

`scripts/install-plugin.sh` already installs the `software-factory` plugin on macOS and Linux, but `hooks.json` and the bundled helper scripts (`session_start.ps1`, `pre_tool_safety.ps1`, `post_tool_audit.ps1`, `stop_quality_gate.ps1`, `approve_gate1.ps1`, `audit_skill_package.ps1`, `detect_stack.ps1`, `append_lesson.ps1`, `check_rules_budget.ps1`, `validate_skills.ps1`, and `scripts/factory_stats.ps1`) currently require Windows PowerShell (`powershell`). As a result, the plugin cannot run natively on macOS or Linux without PowerShell (`pwsh`).

## 2. Goals & Constraints

- **Goal**: Provide stdlib Python 3 (`>= 3.8`) parity implementations (`*.py`) alongside all existing `*.ps1` hooks and helper scripts so the exact same plugin bundle runs natively on **Windows, macOS, and Linux** with zero third-party dependencies.
- **Constraints**:
  - Keep the plugin lean at **7 skills** (zero catalog inflation).
  - Keep aggregate `AGENTS.md` rules utilization strictly under 20,000 tokens.
  - Preserve full backwards compatibility with all existing `.ps1` entrypoints and Windows PowerShell 5.1 behavior.
  - Keep CI deterministic and credential-free, expanding `.github/workflows/ci.yml` to `windows-latest`, `ubuntu-latest`, and `macos-latest`.

---

## 3. Scope

### In Scope

1. **Cross-Platform Python Hooks & `hooks.json`**:
   - Add stdlib Python 3 ports under `.agents/plugins/software-factory/hooks/`:
     - `session_start.py` (parity with `session_start.ps1`: run state, active `SPEC`, recent lessons, global-vs-repo version sync check)
     - `pre_tool_safety.py` (parity with `pre_tool_safety.ps1`: `deny` dangerous shell patterns, `force_ask` registry/bytecode overrides, Retro Gate `.active_run` guard, `ask` on `BypassSandbox=true` & `git push`/`gh pr create`)
     - `post_tool_audit.py` (parity with `post_tool_audit.ps1`: `audit.jsonl`, `skillLoaded` local + global `$PLUGIN_DATA/skill-telemetry.jsonl`, `tool-failures.jsonl`, `.session-failures-*.jsonl`, `editedProject`)
     - `stop_quality_gate.py` (parity with `stop_quality_gate.ps1`: one-shot Kaizen reminder dedup via `.kaizen-reminded-<safeConv>.json`)
   - Update `.agents/plugins/software-factory/hooks.json` to invoke the Python hooks cross-platform (working on Windows, macOS, and Linux without `powershell` or `nul` side-effect files).
2. **Cross-Platform Python Skill Helpers & Telemetry**:
   - Add stdlib Python 3 ports alongside each `.ps1` helper:
     - `.agents/plugins/software-factory/skills/factory-intake/scripts/approve_gate1.py`
     - `.agents/plugins/software-factory/skills/factory-qa-gate/scripts/audit_skill_package.py`
     - `.agents/plugins/software-factory/skills/factory-stack-detect/scripts/detect_stack.py`
     - `.agents/plugins/software-factory/skills/record-lesson/scripts/append_lesson.py`
     - `.agents/plugins/software-factory/skills/retro-synthesizer/scripts/check_rules_budget.py`
     - `.agents/plugins/software-factory/skills/retro-synthesizer/scripts/validate_skills.py`
     - `scripts/factory_stats.py`
   - Update `SKILL.md` / `README.md` command examples where appropriate to note cross-platform `.py` availability alongside `.ps1`, and bump `plugin.json` to `0.5.0`.
3. **Cross-Platform Test Suite & Multi-OS CI Matrix**:
   - Add `tests/test_cross_platform.py` exercising all 4 Python hooks, all 6 Python skill helpers, `scripts/factory_stats.py`, and (on POSIX) `scripts/install-plugin.sh` Copy/Link/Uninstall lifecycle.
   - Update `tests/run_all_tests.ps1` to run `tests/test_cross_platform.py` as part of the Windows suite.
   - Expand `.github/workflows/ci.yml` to run on `windows-latest`, `ubuntu-latest`, and `macos-latest`.

### Non-Goals

- Removing existing `.ps1` scripts (`.ps1` scripts remain supported on Windows).
- Installing third-party Python packages (`pip install`); all Python scripts use the Python 3 standard library only.

---

## 4. Technical Design & Ownership

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Python hooks parity & `hooks.json` | `.agents/plugins/software-factory/hooks/*.py`, `.agents/plugins/software-factory/hooks.json` | — |
| 1 | `T-02` | Python skill helpers & `factory_stats.py` | `.agents/plugins/software-factory/skills/*/scripts/*.py`, `scripts/factory_stats.py` | — |
| 1 | `T-03` | Docs & `plugin.json` v0.5.0 bump | `.agents/plugins/software-factory/plugin.json`, `.agents/plugins/software-factory/README.md`, `.agents/plugins/software-factory/skills/*/SKILL.md`, `factory/README.md` | — |
| 2 | `T-04` | Cross-platform test suite & multi-OS CI | `tests/test_cross_platform.py`, `tests/run_all_tests.ps1`, `.github/workflows/ci.yml` | `T-01`, `T-02`, `T-03` |

---

## 5. Acceptance Criteria (Testable)

- **AC-1 (Python Hooks Parity)**: `session_start.py`, `pre_tool_safety.py`, `post_tool_audit.py`, and `stop_quality_gate.py` produce identical JSON decision/audit/telemetry behavior to their `.ps1` counterparts across Windows, Linux, and macOS.
- **AC-2 (Cross-Platform `hooks.json`)**: `hooks.json` invokes the Python hooks without `powershell` and executes cleanly on Windows, macOS, and Linux without creating stray `nul` files.
- **AC-3 (Python Skill Helpers & Stats)**: `approve_gate1.py`, `audit_skill_package.py`, `detect_stack.py`, `append_lesson.py`, `check_rules_budget.py`, `validate_skills.py`, and `scripts/factory_stats.py` pass parity assertions against real and synthetic fixtures using stdlib Python 3 only.
- **AC-4 (Multi-OS CI & Tests)**: `tests/test_cross_platform.py` exits `0` on Windows, Ubuntu, and macOS; `tests/run_all_tests.ps1` exits `0` on Windows; `.github/workflows/ci.yml` runs on `windows-latest`, `ubuntu-latest`, and `macos-latest`.
- **AC-5 (Plugin Hygiene & Budget)**: `validate_skills.ps1` / `.py` (`7` skills, `0` warnings, `0` violations), `check_rules_budget.ps1` / `.py` (`PASS`), and `audit_skill_package.ps1` / `.py` (`0` blocking findings) all exit `0`.
- **AC-6 (Global Sync)**: `scripts/install-plugin.ps1` installs `v0.5.0` cleanly into `~/.gemini/config/plugins/software-factory/`, and `scripts/install-plugin.sh` passes Copy/Link/Uninstall lifecycle checks on POSIX.

---

## 6. Open Questions & Decisions

- [x] Hook & helper implementation strategy (Resolved: stdlib Python 3 `*.py` parity alongside existing `*.ps1` scripts, `hooks.json` using Python cross-platform).
- [x] CI runner matrix (Resolved: `windows-latest` + `ubuntu-latest` + `macos-latest`).
- [x] Issue cleanup for PR #14 (Resolved: closed `#4`, `#5`, `#6`, `#7`, `#10`).
