# SPEC-001: md-link-doctor — PowerShell Markdown Link & Orphan Validator CLI

- **Status**: `gate1_approved`
- **Target Project**: `projects/md-link-doctor`
- **Owner / Requester**: User
- **Created**: `2026-11-23`

---

# Part I — Product Requirements Document (PRD)

## 1. Problem Statement

Documentation repositories and project `docs/` trees accumulate broken local links, stale `#heading` anchors after section renames, missing local asset references, and orphaned `.md` files that are no longer reachable from any entrypoint. On Windows-first developer workstations and CI runners, existing link checkers frequently require Node.js, Python, or Rust toolchains and either make slow network calls or fail to check local heading anchors and orphaned files together.

`md-link-doctor` provides a zero-external-dependency PowerShell CLI utility under `projects/md-link-doctor` that quickly scans a directory of Markdown files, validates local relative links and `#heading` anchors, detects orphaned `.md` files, and outputs either a concise human-readable table or machine-readable `--json` with deterministic exit codes for CI pipelines.

## 2. Target Users & Context

- **Target Users**: Developers, technical writers, and CI/CD pipelines maintaining Markdown documentation sets (wikis, `docs/`, ADRs, repo READMEs).
- **Runtime Environment**:
  - Primary target: **Windows PowerShell 5.1** (Desktop edition, verified on host: `5.1.26100.9818`).
  - Forward compatibility: **PowerShell 7+ (`pwsh`)** on Windows, macOS, and Linux (avoiding Windows-only APIs where cross-platform .NET APIs work identically).
  - Test runner: **Pester 3.4.0** (pre-installed on host), keeping tests clean and runnable via `Invoke-Pester`.
  - Zero runtime dependencies outside built-in PowerShell / .NET Standard-compatible BCL classes (no npm, Python, or PowerShell Gallery installs required at runtime).

## 3. Scope

### In Scope
- Recursive scanning of a target directory for `.md` files with default exclusions (`.git`, `node_modules`, `.venv`, `bin`, `obj`) and user-configurable `--exclude` / `-Exclude` patterns.
- Markdown parsing that extracts inline links (`[text](target)`), image links (`![alt](target)`), and reference-style links (`[text][id]` + `[id]: target`), while ignoring fenced code blocks (`` ``` ``, `~~~`), inline code spans (`` `...` ``), and HTML comments (`<!-- ... -->`).
- Validation of **all local relative targets**:
  - Local `.md` file existence (including `#heading` anchors across files and within the same file).
  - Local non-Markdown asset existence (e.g., images, scripts, JSON/PDF files).
  - Root-relative links (`/path/to/file`) resolved against the scan root.
  - Rejection of path traversal links escaping outside the scan root.
- GitHub-Flavored Markdown (GFM) `#heading` anchor slugification (including duplicate heading `-1`, `-2` suffixes and explicit `<a id="...">` / `<a name="...">` anchors).
- Orphaned `.md` file detection: `.md` files with zero incoming links from other scanned `.md` files, excluding configurable entrypoints (default: root `README.md` and `index.md`, case-insensitive).
- Dual CLI interface: supports both POSIX-style flags (`--json`, `--path`, `--exclude`, `--entry`, `--fail-on-orphan`, `--help`) and idiomatic PowerShell parameters (`-Json`, `-Path`, `-Exclude`, `-EntryPoint`, `-FailOnOrphan`, `-Help`).
- Concise tabular console output (default) and strict machine-readable JSON output (`--json` / `-Json`).
- Deterministic process exit codes (`0` = healthy / warnings only, `1` = broken links or orphans with `--fail-on-orphan`, `2` = invalid arguments or invalid scan path).

### Non-Goals (Explicitly Out of Scope)
- Checking external HTTP/HTTPS URLs or making any network requests.
- Auto-fixing or mutating Markdown files on disk (strictly read-only diagnostic tool).
- Publishing to PowerShell Gallery or bundling compiled binary wrappers.
- Parsing custom static-site-generator frontmatter/shortcodes (e.g., Hugo/Jekyll Liquid tags, MDX JSX components).

## 4. Functional Requirements & User Stories

1. As a developer, I want to run `md-link-doctor.ps1 <dir>` so that I immediately see a concise summary table of any broken local links, missing `#heading` anchors, and orphaned `.md` files.
2. As a CI pipeline maintainer, I want to pass `--json` (or `-Json`) so that downstream tools can parse structured results without scraping formatted text, and rely on a non-zero exit code when broken links exist.
3. As a documentation owner, I want orphaned `.md` files reported as warnings by default (treating root `README.md` and `index.md` as entrypoints), with an opt-in `--fail-on-orphan` flag and `--entry` overrides so I can enforce zero orphans in strict CI jobs.
4. As a Windows and cross-platform PowerShell user, I want both POSIX flags (`--json`, `--path`, `--exclude`) and PowerShell parameters (`-Json`, `-Path`, `-Exclude`) to work seamlessly without installing third-party dependencies.

## 5. Acceptance Criteria (Testable)

Every criterion maps to at least one automated Pester test in `projects/md-link-doctor/tests/`:

- **AC-1 (Clean Scan & Exit Code 0)**: Running `md-link-doctor.ps1` against a directory of Markdown files where all local links, assets, and `#heading` anchors resolve and no unexpected issues exist exits with code `0` and reports `brokenLinkCount = 0`.
- **AC-2 (Broken Local File & Asset Detection)**: Local relative links (inline `[a](b)`, image `![img](pic.png)`, reference `[a][ref]`, and root-relative `/docs/missing.md`) pointing to missing `.md` files or missing non-Markdown local assets are reported with source relative path, 1-based line number, raw target, and reason (`missing_file`), exiting with code `1`.
- **AC-3 (GFM `#heading` Anchor Validation)**: Same-file (`#section`) and cross-file (`guide.md#section`) anchors are validated against GFM-slugified ATX headings (`#`..`######`), including punctuation stripping, inline formatting stripping, duplicate heading suffixes (`-1`, `-2`), percent-decoded targets, and `<a id="...">` / `<a name="...">` tags; missing anchors are reported with reason `missing_anchor` and exit code `1`.
- **AC-4 (Ignore External URLs & Code Blocks)**: External URIs (`http://`, `https://`, `mailto:`, `tel:`, `data:`, `javascript:`, `ftp:`) and link-like patterns inside fenced code blocks (`` ``` `` and `~~~`), inline code spans (`` `...` ``), and HTML comments (`<!-- ... -->`) are ignored and do not produce false positives.
- **AC-5 (Orphaned `.md` Detection & Entrypoints)**: Scanned `.md` files with zero incoming links from other scanned `.md` files (excluding self-links) are reported as orphans, while root `README.md` and `index.md` (case-insensitive) plus any `--entry` / `-EntryPoint` files are excluded from orphan reporting.
- **AC-6 (Orphan Warning vs `--fail-on-orphan`)**: When only orphaned `.md` files exist and zero broken links exist, the default exit code is `0` (orphans reported as warnings); when `--fail-on-orphan` or `-FailOnOrphan` is passed, the exit code is `1`.
- **AC-7 (Exclusion Filtering)**: Default directories (`.git`, `node_modules`, `.venv`, `bin`, `obj`) and custom `--exclude` / `-Exclude` patterns are skipped during scanning so excluded files are neither scanned nor reported as orphans.
- **AC-8 (Concise Table & Strict `--json` Output)**: Default output prints a concise human-readable summary and aligned tables for broken links and orphans; `--json` / `-Json` prints strictly valid JSON (parseable by `ConvertFrom-Json` with no extraneous stdout text) conforming to the output contract with deterministic sorting.
- **AC-9 (Dual Flag Style & Usage Errors)**: Both POSIX-style flags (`--path`, `--json`, `--exclude`, `--entry`, `--fail-on-orphan`, `--help`) and PowerShell parameters (`-Path`, `-Json`, `-Exclude`, `-EntryPoint`, `-FailOnOrphan`, `-Help`) behave identically. Invalid flags or a non-existent target path write a clear error message to stderr and exit with code `2`.
- **AC-10 (Path Traversal Guard & Path Normalization)**: Relative links that traverse outside the scan root directory (e.g., `../../../etc/passwd` or `../../outside.md`) are rejected with reason `outside_root` (exit code `1`) rather than probing arbitrary host paths; paths with spaces or URL-encoded `%20` and query strings (`?raw=1`) resolve accurately.

## 6. Security, Privacy & Operational Requirements

- **Read-Only Operation**: The utility must never create, modify, or delete files in the target directory.
- **Boundary Containment**: Resolved link targets must be canonicalized (`[System.IO.Path]::GetFullPath`) and verified to remain within the canonical scan root directory; targets escaping the root are reported as `outside_root` without probing files outside the root.
- **No Network Calls**: Zero outbound HTTP/DNS activity.
- **Safe File Operations**: Use `-LiteralPath` on PowerShell file cmdlets (`Test-Path`, `Get-Content`, `Get-ChildItem`) so filenames containing `[` or `]` wildcard metacharacters are handled safely.
- **Performance Target**: Scan and validate 200 Markdown files (< 2 MB total) in under 3 seconds on Windows PowerShell 5.1.
- **PowerShell 5.1 Compatibility**: Code must not use PowerShell 7-only operators (`??`, `?:`, `&&`, `||`) or parameters (`ConvertFrom-Json -AsHashtable`, multi-arg `Join-Path`).

## 7. Open Questions & Decisions

- [x] **Orphan classification & exit code** (Resolved: Report orphans as warnings with exit `0` unless broken links exist; add `--fail-on-orphan` / `-FailOnOrphan` for CI enforcement; default entrypoints are root `README.md` and `index.md`.)
- [x] **Link target scope** (Resolved: Validate all local relative targets — Markdown files, `#heading` anchors, and local assets such as images/scripts — while ignoring external URLs and code blocks.)
- [x] **CLI flag convention & packaging** (Resolved: Support both POSIX flags `--json`/`--path`/`--exclude` and PowerShell parameters `-Json`/`-Path`/`-Exclude` via entrypoint `md-link-doctor.ps1` backed by modular `.psm1` library.)

## 8. Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-11-24T01:03:07Z`
- **Run ID**: `RUN-20261124-001`

---

# Part II — Technical Specification

- **Linked PRD**: `factory/specs/SPEC-001-md-link-doctor.md` (Part I above)
- **Target Project**: `projects/md-link-doctor`
- **Stack Profile**: Greenfield PowerShell (`powershell` 5.1 Desktop / 7+ compatible; test runner `Invoke-Pester` via Pester 3.4.0; built-in PowerShell AST syntax validator `scripts/check_syntax.ps1`)

## 1. Architecture Overview

```mermaid
flowchart LR
    CLI["md-link-doctor.ps1 (Entrypoint)"] --> Args["CliArgs.ps1 (POSIX + PS Param Parser)"]
    CLI --> Mod["MdLinkDoctor.psm1 (Public Facade)"]
    Mod --> Scan["Scanner.ps1 (File Discovery + Exclude)"]
    Mod --> Parse["MarkdownParser.ps1 (Links + Headings + Code Fence Strip)"]
    Mod --> Val["Validator.ps1 (Path/Anchor Validation + Orphan Graph)"]
    Mod --> Fmt["Formatter.ps1 (Table & JSON Serializer)"]
    Contracts["Contracts.ps1 (Shared DTO Factories & Path Helpers)"] --> Scan
    Contracts --> Parse
    Contracts --> Val
    Contracts --> Fmt
```

### Design Principles
- **Pure Data Flow**: `Invoke-MdLinkDoctor` (exported from `src/MdLinkDoctor.psm1`) accepts a normalized options hashtable/PSCustomObject and returns a structured report object without calling `exit` directly, making unit and integration testing fast and deterministic.
- **Thin CLI Shell**: `md-link-doctor.ps1` parses raw `$args` via `ConvertFrom-CliArguments`, handles `--help`/`-Help` and argument errors (exit `2`), calls `Invoke-MdLinkDoctor`, formats via `Format-MdLinkDoctorTable` or `Format-MdLinkDoctorJson`, writes to stdout, and exits with `$report.summary.exitCode`.
- **PowerShell 5.1 Hygiene**: All arrays in report objects are explicitly wrapped with `@(...)` and serialized cleanly so `ConvertTo-Json -Depth 6` always emits JSON arrays `[]` (never `null` or unwrapped singletons).

## 2. Interfaces, Data Models & Contracts

### 2.1 CLI Interface (`md-link-doctor.ps1`)

Supports positional `<path>` (default `.`) plus either POSIX (`--flag`) or PowerShell (`-Flag`) syntax:

| POSIX Flag | PowerShell Param | Type | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `[path]` / `--path <dir>` | `-Path <dir>` | `string` | `.` | Root directory to scan |
| `--json` | `-Json` | `switch` | `$false` | Emit strict JSON to stdout |
| `--exclude <pattern>` | `-Exclude <string[]>` | `string[]` | `@()` | Additional relative directory/glob patterns to skip (repeatable or comma-separated) |
| `--entry <relpath>` | `-EntryPoint <string[]>` | `string[]` | `README.md`, `index.md` | Additional root-relative `.md` entrypoints excluded from orphan warnings (repeatable or comma-separated) |
| `--fail-on-orphan` | `-FailOnOrphan` | `switch` | `$false` | Return exit code `1` when orphaned `.md` files exist |
| `--help` / `-h` | `-Help` | `switch` | `$false` | Print usage help and exit `0` |

> **Implementation note for dual flag parsing**: Because PowerShell's native `param()` block treats `--json` differently from `-Json` (PowerShell strips only one leading dash when binding switches or throws on unknown `--long-flag` names), `md-link-doctor.ps1` MUST NOT use a rigid `[CmdletBinding()] param(...)` that rejects `--flag`; instead, accept raw `$args` in `md-link-doctor.ps1` and delegate parsing to `Resolve-MdLinkDoctorCliArgs` in `src/CliArgs.ps1`, which recognizes both `--foo` / `--foo=bar` and `-Foo` / `-Foo bar` (case-insensitive) as well as positional `<path>`.

### 2.2 Exit Codes

| Code | Meaning |
| :--- | :--- |
| `0` | Scan succeeded with `0` broken links (and either `0` orphans or `--fail-on-orphan` not enabled) |
| `1` | Scan completed with `>= 1` broken links, OR `--fail-on-orphan` is set and `>= 1` orphaned `.md` files were found |
| `2` | Invalid CLI flag/argument, duplicate conflicting path, or target directory does not exist / is not a directory |

### 2.3 JSON Output Schema (`--json`)

```json
{
  "root": "docs",
  "summary": {
    "filesScanned": 12,
    "linksChecked": 34,
    "brokenLinkCount": 2,
    "orphanCount": 1,
    "exitCode": 1
  },
  "brokenLinks": [
    {
      "source": "guides/setup.md",
      "line": 14,
      "rawTarget": "../missing.md",
      "resolvedPath": "missing.md",
      "anchor": null,
      "reason": "missing_file"
    },
    {
      "source": "README.md",
      "line": 22,
      "rawTarget": "guides/setup.md#bad-anchor",
      "resolvedPath": "guides/setup.md",
      "anchor": "bad-anchor",
      "reason": "missing_anchor"
    }
  ],
  "orphanedFiles": [
    "archive/old-notes.md"
  ]
}
```

- All relative paths in `source`, `resolvedPath`, and `orphanedFiles` use forward slashes (`/`) for cross-platform determinism.
- `reason` enum values: `"missing_file"`, `"missing_anchor"`, `"outside_root"`.
- `brokenLinks` sorted by `source` (ordinal ignore-case), then `line` (numeric asc), then `rawTarget` (ordinal).
- `orphanedFiles` sorted by path (ordinal ignore-case).
- When `brokenLinks` or `orphanedFiles` is empty, JSON MUST emit `[]` (not `null`).

### 2.4 Markdown Parsing & GFM Heading Slug Contract

1. **Line-by-Line State Machine (`MarkdownParser.ps1`)**:
   - Track fenced code blocks opened by `^\s{0,3}(`{3,}|~{3,})` until a closing fence with the same character and at least the same length.
   - Track multi-line HTML comments `<!-- ... -->` (strip comment spans before link/heading extraction).
   - Strip inline code spans (`` `[^`]*` `` and multi-backtick spans) before extracting links.
   - Extract ATX headings: `^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$`.
   - Extract explicit HTML anchors: `<a\b[^>]*\b(?:id|name)\s*=\s*["']([^"']+)["']`.
   - Extract inline & image links: `!?\[(?:[^\[\]]|\[[^\]]*\])*\]\((<[^>]+>|[^)\s]+)(?:\s+["'][^"']*["'])?\)` (properly handling angle-bracket destinations `<path with spaces.md>` and optional titles).
   - Extract reference definitions (`^\s{0,3}\[([^\]]+)\]:\s*(<[^>]+>|\S+)`) and reference usages (`!?\[[^\]]*\]\[([^\]]+)\]`, collapsed `[label][]`, shortcut `[label]` when matching a defined label case-insensitively).
2. **GFM Slug Algorithm (`ConvertTo-GfmSlug`)**:
   - Strip inline Markdown formatting from heading text: image alt text, `[text](url)` -> `text`, inline code backticks, bold/italic `*`/`_`/`~` wrappers, and HTML tags `<...>`.
   - Trim whitespace and convert to lowercase using `ToLowerInvariant()`.
   - Remove characters matching `[^\p{L}\p{N}\s_-]` (retaining letters, digits, whitespace, hyphens, underscores).
   - Replace each whitespace character with `-`.
   - Track per-file slug counts: first occurrence is `<slug>`, second is `<slug>-1`, third is `<slug>-2`, etc.
3. **Link Target Classification (`Validator.ps1`)**:
   - Ignore empty targets or external URI schemes matching `^[a-zA-Z][a-zA-Z0-9+.-]*:`.
   - Split on first `#` into `pathPart` and `anchorPart` (if `#` present).
   - Strip query string (`?...`) from `pathPart`; URL-decode `pathPart` and `anchorPart` via `[System.Uri]::UnescapeDataString(...)`.
   - If `pathPart` is empty and `anchorPart` is non-empty: target file is the current `.md` file.
   - If `pathPart` starts with `/`: resolve relative to canonical scan root.
   - Otherwise: resolve relative to the source `.md` file's parent directory.
   - Canonicalize with `[System.IO.Path]::GetFullPath(...)` and verify it is equal to or inside canonical scan root (matching directory boundary to prevent prefix collisions like `root` vs `root2`). If outside, record `outside_root`.
   - If target path does not exist (file or directory? Note: linking to an existing directory without a file should be checked — allow existing files; if target is a directory, check if it exists as a directory or treat directory links as valid when directory exists, and do not mark non-`.md` directories as broken). Let's specify: `Test-Path -LiteralPath $resolvedFullPath` validates both local files and local directories; anchor validation runs only when `anchorPart` is non-empty (and if the target is a `.md` file, look up `$anchorPart.ToLowerInvariant()` in the target file's parsed anchor set; if target is non-`.md` and has an anchor, treat anchor as unsupported or skip? Only `.md` targets have parsed heading anchors, so for `.md` files require anchor to exist in the target's anchor set).

### 2.5 Internal Module Contracts (`Contracts.ps1`)

Shared factory functions created in Wave 1 so Wave 2 modules stay 100% decoupled:
- `New-MdScanOptions` (`RootPath`, `ExcludePatterns`, `EntryPoints`, `FailOnOrphan`, `Json`)
- `New-MdLinkReference` (`SourceRelPath`, `Line`, `RawTarget`, `Kind`)
- `New-MdDocument` (`FullPath`, `RelPath`, `Links`, `Anchors`)
- `New-MdBrokenLink` (`Source`, `Line`, `RawTarget`, `ResolvedPath`, `Anchor`, `Reason`)
- `New-MdDoctorReport` (`Root`, `FilesScanned`, `LinksChecked`, `BrokenLinks`, `OrphanedFiles`, `FailOnOrphan`)
- `ConvertTo-NormalizedRelPath` (`FullPath`, `RootFullPath`) -> POSIX forward-slash relative path
- `Test-PathWithinRoot` (`CandidateFullPath`, `RootFullPath`) -> `[bool]`

## 3. File Ownership Partitioning (Disjoint Parallel Waves)

Every task within the same wave owns strictly disjoint file paths (`owned_paths`):

| Wave | Task ID | Title | Owned Paths | Depends On | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Module scaffold, contracts & syntax check | `projects/md-link-doctor/src/Contracts.ps1`, `projects/md-link-doctor/src/MdLinkDoctor.psm1`, `projects/md-link-doctor/MdLinkDoctor.psd1`, `projects/md-link-doctor/scripts/check_syntax.ps1` | — | AC-1, AC-8, AC-10 |
| 2 | `T-02` | Directory scanner & Markdown parser | `projects/md-link-doctor/src/Scanner.ps1`, `projects/md-link-doctor/src/MarkdownParser.ps1` | `T-01` | AC-3, AC-4, AC-7 |
| 2 | `T-03` | Link/anchor validator & orphan detector | `projects/md-link-doctor/src/Validator.ps1` | `T-01` | AC-1, AC-2, AC-3, AC-5, AC-6, AC-10 |
| 2 | `T-04` | CLI argument parser & table/JSON formatters | `projects/md-link-doctor/src/CliArgs.ps1`, `projects/md-link-doctor/src/Formatter.ps1` | `T-01` | AC-8, AC-9 |
| 3 | `T-05` | CLI entrypoint script & project README | `projects/md-link-doctor/md-link-doctor.ps1`, `projects/md-link-doctor/README.md` | `T-02`, `T-03`, `T-04` | AC-1, AC-6, AC-8, AC-9 |
| 3 | `T-06` | Pester 3.4.0 unit & CLI integration test suite | `projects/md-link-doctor/tests/**` | `T-02`, `T-03`, `T-04` | AC-1..AC-10 |

*(Note: `T-05` and `T-06` can run in parallel if `T-06` tests the module directly and CLI integration tests invoke `md-link-doctor.ps1` after Wave 3 completes, OR `factory_architect` may place `T-06` in Wave 4 after `T-05` so CLI E2E tests execute cleanly inside `T-06`.)*

## 4. Verification & Test Strategy

- **Syntax / Static Analysis (`lint`)**:
  `powershell -NoProfile -ExecutionPolicy Bypass -File projects/md-link-doctor/scripts/check_syntax.ps1`
  (Parses all `.ps1`, `.psm1`, `.psd1` files with `[System.Management.Automation.Language.Parser]::ParseFile` and fails on any parse error; also guards against PS7-only syntax regressions.)
- **Unit & Integration Tests (`test`)**:
  `powershell -NoProfile -ExecutionPolicy Bypass -Command "Push-Location 'projects/md-link-doctor'; $res = Invoke-Pester -Path tests -PassThru; Pop-Location; if ($res.FailedCount -gt 0 -or $res.TotalCount -eq 0) { exit 1 }"`
  *(Compatible with `detect_stack.ps1` which detects `*.Tests.ps1` and maps `test` to `Invoke-Pester`.)*
- **AC Traceability**:
  - `tests/MarkdownParser.Tests.ps1` -> AC-3 (GFM heading slugs, duplicate suffixes, `<a id>`), AC-4 (code fences, inline code, HTML comments, external URIs)
  - `tests/Scanner.Tests.ps1` -> AC-7 (default & custom `--exclude` patterns)
  - `tests/Validator.Tests.ps1` -> AC-1 (clean scan), AC-2 (broken `.md` & non-`.md` assets, reference links), AC-3 (same-file & cross-file anchor checks), AC-5 (orphan graph & entrypoints, self-link exclusion), AC-6 (`--fail-on-orphan`), AC-10 (path traversal `outside_root`, `%20`, `?query`)
  - `tests/CliAndFormatter.Tests.ps1` -> AC-8 (table & strict JSON schema/sorting/empty arrays), AC-9 (POSIX `--flag` & PowerShell `-Flag` parity, `--help`, exit code `2` on invalid usage/path)

## 5. Risks & Rollback Plan

- **Risk 1 (PowerShell 5.1 JSON Array Unwrapping)**: `ConvertTo-Json` in PS 5.1 unwraps single-item arrays or serializes empty arrays unexpectedly unless wrapped properly.
  - *Mitigation*: Enforce explicit JSON array construction (or custom JSON wrapper / `@()` on `[ordered]` properties with verified Pester tests for 0, 1, and 2+ items).
- **Risk 2 (PowerShell 5.1 Native Parameter Binding vs `--flag`)**: Standard `param()` blocks reject `--fail-on-orphan` or misbind `--json`.
  - *Mitigation*: Parse `$args` explicitly via `CliArgs.ps1` and test every flag in both POSIX and PowerShell forms in subprocess CLI tests (`powershell -File md-link-doctor.ps1 ...`).
- **Risk 3 (Pester 3.4.0 vs Pester 5 Syntax)**: Builders accustomed to Pester 5 might write `Should -Be` or `New-PesterConfiguration`, which fail on installed Pester 3.4.0.
  - *Mitigation*: Explicitly require Pester 3.4.0 syntax (`Should Be`, `Should Contain`, `Should Throw`, `Invoke-Pester -Path ... -PassThru`) in all test tasks and verify via `Invoke-Pester`.
- **Risk 4 (Windows Path Separator & Case Sensitivity)**: Paths on Windows use `\`, and case differences (`README.md` vs `readme.md`) can break orphan graph joins.
  - *Mitigation*: Normalize all graph keys to lowercase forward-slash relative paths internally while preserving display relative paths with `/`.
- **Rollback Plan**: Because `projects/md-link-doctor` is a standalone greenfield directory with no changes to other projects or factory infrastructure, rollback consists of reverting the feature branch / removing `projects/md-link-doctor`.
