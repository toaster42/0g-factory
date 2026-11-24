# Gate 2 Release Packet: RUN-20261124-001

- **Spec**: `factory/specs/SPEC-001-md-link-doctor.md`
- **Target Project**: `projects/md-link-doctor`
- **Branch / Commit Range**: `feat/spec-001-md-link-doctor` (`c19c046..d305f45`)
- **Prepared At**: `2026-11-24T01:46:30Z`
- **Overall Readiness**: `READY_FOR_GATE_2`

## 1. Summary of Changes

Delivered `md-link-doctor` under `projects/md-link-doctor`, a read-only, zero-external-dependency PowerShell CLI (compatible with Windows PowerShell 5.1 and PowerShell 7+) that validates local Markdown links, local assets, GFM `#heading` anchors, and orphaned `.md` files with tabular and strict `--json` output and deterministic CI exit codes (`0`, `1`, `2`).

### User-Visible & Architectural Highlights
- **CLI Entrypoint & Dual Flag Parity (`md-link-doctor.ps1`, `src/CliArgs.ps1`)**: Parses raw `$args` to provide identical support for POSIX flags (`--path`, `--json`, `--exclude`, `--entry`, `--fail-on-orphan`, `--help` / `-h`) and idiomatic PowerShell parameters (`-Path`, `-Json`, `-Exclude`, `-EntryPoint`, `-FailOnOrphan`, `-Help` / `-?`), plus positional `<path>` and exit code `2` on usage/path errors.
- **Modular Core (`MdLinkDoctor.psd1`, `src/MdLinkDoctor.psm1`, `src/Contracts.ps1`)**: Exports 18 public functions backed by shared DTO constructors (`New-MdScanOptions`, `New-MdLinkReference`, `New-MdDocument`, `New-MdBrokenLink`, `New-MdDoctorReport`), path normalization, and boundary containment helpers.
- **Directory Scanner & Markdown Parser (`src/Scanner.ps1`, `src/MarkdownParser.ps1`)**: Recursively discovers `.md` files with default (`.git`, `node_modules`, `.venv`, `bin`, `obj`) and custom `--exclude` filters; extracts inline, image, and reference-style links plus ATX headings (GFM slugs with duplicate `-1`/`-2` suffixes) and `<a id>`/`<a name>` anchors while ignoring fenced code blocks, inline code spans, and HTML comments.
- **Validator & Orphan Graph (`src/Validator.ps1`)**: Enforces pre-filesystem canonical boundary containment (`Test-PathWithinRoot` before `Test-Path -LiteralPath`) rejecting parent traversal, sibling prefix collisions, Windows drives, UNC paths, and percent-encoded escapes as `outside_root`; validates local files, assets, and `#heading` anchors; computes orphaned `.md` files excluding self-links, root `README.md`/`index.md`, and `--entry` overrides.
- **Formatters (`src/Formatter.ps1`)**: Produces aligned tabular output (default) and deterministic, strictly valid JSON (`--json`) preserving empty `[]` and single-element arrays on Windows PowerShell 5.1.
- **Verification & Documentation (`scripts/check_syntax.ps1`, `tests/*.Tests.ps1`, `README.md`)**: Adds a PowerShell 5.1 AST syntax validator and 7 Pester 3.4.0 test suites (99 tests) covering unit, CLI E2E, and 200-file performance verification.

### Diff Stat (`git diff --stat c19c046..d305f45`)

```text
 .agents/plugins/software-factory/hooks.json        |   2 +-
 .../software-factory/hooks/post_tool_audit.ps1     |  16 +-
 .../software-factory/hooks/stop_quality_gate.ps1   |  27 +-
 .../raw/20261124-010602-f2d578-workflow-hooks.json |  19 +
 ...261124-010607-28c2a0-workflow-ship-feature.json |  17 +
 factory/runs/RUN-20261124-001/gate1-approved.json  |   8 +
 factory/runs/RUN-20261124-001/task-graph.json      | 192 +++++
 .../runs/RUN-20261124-001/verification-passed.json | 105 +++
 factory/specs/SPEC-001-md-link-doctor.md           | 264 +++++++
 projects/md-link-doctor/MdLinkDoctor.psd1          |  33 +
 projects/md-link-doctor/README.md                  | 130 ++++
 projects/md-link-doctor/md-link-doctor.ps1         |  61 ++
 projects/md-link-doctor/scripts/check_syntax.ps1   |  58 ++
 projects/md-link-doctor/src/CliArgs.ps1            | 412 ++++++++++
 projects/md-link-doctor/src/Contracts.ps1          | 347 +++++++++
 projects/md-link-doctor/src/Formatter.ps1          | 208 +++++
 projects/md-link-doctor/src/MarkdownParser.ps1     | 491 ++++++++++++
 projects/md-link-doctor/src/MdLinkDoctor.psm1      | 122 +++
 projects/md-link-doctor/src/Scanner.ps1            | 241 ++++++
 projects/md-link-doctor/src/Validator.ps1          | 339 +++++++++
 projects/md-link-doctor/tests/CliArgs.Tests.ps1    | 264 +++++++
 .../md-link-doctor/tests/CliIntegration.Tests.ps1  | 846 +++++++++++++++++++++
 projects/md-link-doctor/tests/Contracts.Tests.ps1  | 321 ++++++++
 projects/md-link-doctor/tests/Formatter.Tests.ps1  | 229 ++++++
 .../md-link-doctor/tests/MarkdownParser.Tests.ps1  | 276 +++++++
 projects/md-link-doctor/tests/Scanner.Tests.ps1    | 227 ++++++
 projects/md-link-doctor/tests/Validator.Tests.ps1  | 444 +++++++++++
 27 files changed, 5693 insertions(+), 6 deletions(-)
```

- **Target Project Subtotal (`projects/md-link-doctor`)**: 18 files changed, 5,049 insertions.
- **Working Tree Note**: `factory/lessons/raw/RUN-20261124-001.jsonl` and this `release-packet.md` are currently untracked on `feat/spec-001-md-link-doctor` and ready to be committed prior to push once Gate 2 is approved. No secrets (`.env`) or scratch files are present.
- **Scope Transparency Note**: Commit `d305f45` also includes 3 small updates under `.agents/plugins/software-factory/` (`hooks.json`, `hooks/post_tool_audit.ps1`, `hooks/stop_quality_gate.ps1`) for run-scoped stop-gate behavior; please confirm during Gate 2 review whether to keep them in this PR or split them out.

## 2. Acceptance Criteria Traceability

| AC ID | Requirement | Verification Evidence (Test / Command) | Status |
| :--- | :--- | :--- | :--- |
| `AC-1` | Clean scan of valid Markdown links, assets, and anchors exits `0` with `brokenLinkCount = 0` | `tests/CliIntegration.Tests.ps1` (AC-1: Clean Scan & Exit Code 0), `tests/Validator.Tests.ps1` (AC-1), `tests/Contracts.Tests.ps1`, and live CLI smoke runs exiting `0` with `brokenLinkCount=0`. | `PASS` |
| `AC-2` | Broken local `.md`, image/asset, reference, and root-relative links reported with `source`, 1-based `line`, `rawTarget`, `resolvedPath`, `reason=missing_file`, exit `1` | `tests/CliIntegration.Tests.ps1` (AC-2), `tests/Validator.Tests.ps1` (AC-2), and `tests/MarkdownParser.Tests.ps1` covering missing inline `.md`, image/non-MD assets, reference links, and root-relative targets. | `PASS` |
| `AC-3` | GFM `#heading` anchor validation (same-file & cross-file, duplicate `-1`/`-2`, percent-decoding, `<a id>`/`<a name>`) reporting `missing_anchor`, exit `1` | `tests/CliIntegration.Tests.ps1` (AC-3), `tests/Validator.Tests.ps1` (AC-3), and `tests/MarkdownParser.Tests.ps1` covering ATX headings `#..######`, GFM slugification, inline formatting stripping, duplicates, percent-decoded anchors, and HTML anchors. | `PASS` |
| `AC-4` | Ignore external URIs (`http`, `https`, `mailto`, `tel`, `data`, `javascript`, `ftp`, `//`), fenced code blocks, inline code spans, and HTML comments | `tests/CliIntegration.Tests.ps1` (AC-4), `tests/Validator.Tests.ps1` (AC-4), and `tests/MarkdownParser.Tests.ps1` confirming zero false positives across all ignored constructs. | `PASS` |
| `AC-5` | Orphaned `.md` detection excluding self-links, root `README.md`/`index.md` (case-insensitive), and `--entry`/`-EntryPoint` overrides | `tests/CliIntegration.Tests.ps1` (AC-5) and `tests/Validator.Tests.ps1` (AC-5) verifying zero-incoming-link detection, self-link exclusion, root entrypoint exclusion, nested `sub/README.md` orphan reporting, and `--entry` overrides. | `PASS` |
| `AC-6` | Orphan-only runs exit `0` (Warning) by default and exit `1` (Error) with `--fail-on-orphan` / `-FailOnOrphan` | `tests/CliIntegration.Tests.ps1` (AC-6), `tests/Validator.Tests.ps1` (AC-6), and `tests/Formatter.Tests.ps1`. | `PASS` |
| `AC-7` | Default exclusions (`.git`, `node_modules`, `.venv`, `bin`, `obj`) and custom `--exclude`/`-Exclude` patterns skipped from scan and orphan checks | `tests/CliIntegration.Tests.ps1` (AC-7) and `tests/Scanner.Tests.ps1` covering default exclusions at any depth plus segment, prefix, glob, and comma-separated custom patterns. | `PASS` |
| `AC-8` | Concise aligned table output and strict `ConvertFrom-Json`-parseable `--json` with deterministic sorting and `[]` empty/single-item arrays | `tests/CliIntegration.Tests.ps1` (AC-8), `tests/Formatter.Tests.ps1`, and `tests/Contracts.Tests.ps1` confirming schema compliance, forward-slash paths, JSON `null` for empty fields, and `[]`/array preservation for 0, 1, and 2+ items. | `PASS` |
| `AC-9` | POSIX (`--flag`) and PowerShell (`-Flag`) parity, `--help`/`-Help`, and stderr error + exit `2` on invalid flags or bad paths | `tests/CliIntegration.Tests.ps1` (AC-9), `tests/CliArgs.Tests.ps1`, and live `-File` / `&` CLI smoke tests confirming flag parity, help output, and exit code `2` error handling. | `PASS` |
| `AC-10` | Path traversal guard (`outside_root`, `resolvedPath: null`, exit `1`), spaces/`%20`/`?query`/`[brackets]` (`-LiteralPath`), read-only invariant, and 200-file `< 3s` perf | `tests/CliIntegration.Tests.ps1` (AC-10), `tests/Validator.Tests.ps1` (AC-10), and `tests/Contracts.Tests.ps1` verifying containment against traversal/sibling-prefix/drive/UNC/encoded escapes, `-LiteralPath` safety, read-only behavior, and 200-file `< 3s` performance target. | `PASS` |

## 3. Automated Verification Receipts

- **Gate 1 Approval**: `factory/runs/RUN-20261124-001/gate1-approved.json` (`approvedBy: user`, `approvedAtUtc: 2026-11-24T01:03:07Z`)
- **Build**: `powershell -NoProfile -ExecutionPolicy Bypass -Command "Test-ModuleManifest -Path 'projects/md-link-doctor/MdLinkDoctor.psd1' | Out-Null"` — `PASS` (exit `0`; manifest validated, 18 public functions exported cleanly)
- **Lint / Syntax Check**: `powershell -NoProfile -ExecutionPolicy Bypass -File projects/md-link-doctor/scripts/check_syntax.ps1` — `PASS` (exit `0`; 17 PowerShell files parsed with 0 errors under Windows PowerShell 5.1 AST parser)
- **Test Suite**: `powershell -NoProfile -ExecutionPolicy Bypass -Command 'Push-Location "projects/md-link-doctor"; try { $res = Invoke-Pester -Path tests -PassThru; if (-not $res -or $res.FailedCount -gt 0 -or $res.TotalCount -eq 0) { exit 1 } } finally { Pop-Location }'` — `PASS` (`99 passed, 0 failed, 0 skipped, 0 pending, 0 inconclusive` in 36.4s under Pester 3.4.0)
- **CLI Smoke Checks**:
  - Table output (`-File projects/md-link-doctor/md-link-doctor.ps1 projects/md-link-doctor`) — `PASS` (exit `0`)
  - Strict JSON output (`-File projects/md-link-doctor/md-link-doctor.ps1 --path projects/md-link-doctor --json`) — `PASS` (exit `0`)
  - Direct PowerShell call parity (`& .\projects\md-link-doctor\md-link-doctor.ps1 -Path projects\md-link-doctor -Exclude drafts,archive -EntryPoint README.md -Json`) — `PASS` (exit `0`)
- **Receipt File**: `factory/runs/RUN-20261124-001/verification-passed.json` (`verifiedAtUtc: 2026-11-24T01:43:00Z`, newer than `.last_edit_utc: 2026-11-24T01:37:16Z`)

## 4. Adversarial Review & Remediation Summary

- **Reviewer Verdict**: `APPROVED` (Remediation Rounds Used: `0/3`, Blocking Defects Remaining: `0`)
- **QA Verdict**: `APPROVED` (Remediation Rounds Used: `0/3`, Blocking Defects Remaining: `0`)

### Non-Blocking Advisory Notes (For Follow-Up Backlog)
- **Reviewer (`medium`) — `src/MarkdownParser.ps1:236`**: `$refDefRegex` is not anchored to end-of-line with an optional title, so prose lines like `[Note]: see [link](missing.md)` could match as reference definitions.
- **Reviewer (`medium`) — `src/Validator.ps1:163-171`**: For root-relative links (`/`), `.NET` `Path.Combine` discards `$canonicalRoot` if the stripped remainder is itself rooted (e.g., `/C:/path/inside/root/README.md`). Boundary containment still blocks outside paths, so no escape occurs, but a malformed rooted link inside root should be rejected as `outside_root`.
- **Reviewer (`medium`) — `src/Scanner.ps1:189-205`**: Iterative directory traversal does not skip `FileAttributes.ReparsePoint` subdirectories (junctions/symlinks).
- **Reviewer (`low`) — `src/CliArgs.ps1:401-402`, `src/MdLinkDoctor.psm1:6-19`, `src/Validator.ps1:288-302`**: Minor PowerShell 5.1 defensive hardening (pre-initializing `$excludes`, unconditional dot-sourcing of required module files, comma-splitting `EntryPoints` for direct module callers).
- **QA (advisory)**: When invoking `stack_profile.test_cmd` inside a PowerShell terminal, single-quote `-Command '...'` to prevent outer-shell `$res` interpolation; use `-ExecutionPolicy Bypass` on Windows hosts with `Restricted` execution policy.

## 5. Kaizen Lessons Captured

- **Raw Lessons File**: `factory/lessons/raw/RUN-20261124-001.jsonl` (`12` lessons captured during `RUN-20261124-001`; `14` total unclustered lessons in `factory/lessons/raw/` including 2 earlier workflow lessons)
- **Triggered Retro Proposal**: `None` *(4 `process`-scoped lessons captured covering Pester 3.4.0 exit codes, headless `Write-Progress` failures, and PowerShell `-Command` quoting — recommend running `retro-synthesizer` after Gate 2 approval to author a human-gated proposal)*

## 6. Rollback Plan

Because `projects/md-link-doctor` is a self-contained greenfield utility:
- **Pre-merge (feature branch)**: Discard or reset the branch (`git checkout main && git branch -D feat/spec-001-md-link-doctor`).
- **Post-merge**: Revert commit `d305f45` (and any Gate 2 packaging commit on the PR) cleanly via:
  ```powershell
  git revert --no-commit d305f45
  git commit -m "Revert SPEC-001 md-link-doctor"
  ```
- **Targeted product-only rollback**: Remove `projects/md-link-doctor/` cleanly via `git rm -r projects/md-link-doctor` (zero dependencies from any other project or factory component).

## 7. Gate 2 Approval Checklist

- [ ] Diff & changelog reviewed (including confirmation on `.agents/plugins/software-factory/` hook updates in `d305f45`)
- [ ] Acceptance criteria (`AC-1..AC-10`) & verification receipts verified
- [ ] Approved to commit release packet/lessons, push branch (`git push -u origin feat/spec-001-md-link-doctor`), and open PR (`gh pr create`)
