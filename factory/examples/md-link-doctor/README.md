# md-link-doctor

A fast, read-only, zero-dependency PowerShell CLI utility that scans Markdown directories to validate local relative links, local asset references, and GitHub-Flavored Markdown (GFM) `#heading` anchors while detecting orphaned `.md` files.

## Features

- Validates local `.md` links, non-Markdown local assets (images, scripts, PDFs, etc.), root-relative links (`/path/to/file`), and reference-style links.
- Validates same-file (`#section`) and cross-file (`guide.md#section`) anchors using GFM slugification (including duplicate `-1`/`-2` suffixes and `<a id="...">` / `<a name="...">` tags).
- Ignores external URLs (`http://`, `https://`, `mailto:`, etc.), fenced code blocks (`` ``` ``, `~~~`), inline code spans, and HTML comments.
- Enforces scan-root boundary containment (`outside_root` rejection for path traversal links such as `../../outside.md`).
- Detects orphaned `.md` files with zero incoming links (excluding root `README.md`, `index.md`, and custom entrypoints).
- Supports both POSIX (`--flag`) and PowerShell (`-Flag`) CLI options with tabular console output or strict `--json`.

## Requirements

- **Runtime**: Windows PowerShell 5.1 (Desktop) or PowerShell 7+ (`pwsh`) with **zero external dependencies**.
- **Tests**: Pester 3.4.0+ (pre-installed on Windows PowerShell 5.1).

## Usage

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 [path] [options]
```

### Options

| POSIX Flag | PowerShell Parameter | Default | Description |
| :--- | :--- | :--- | :--- |
| `[path]` / `--path <dir>` | `-Path <dir>` | `.` | Target root directory to scan |
| `--json` | `-Json` | `$false` | Emit strict machine-readable JSON to stdout |
| `--exclude <pattern>` | `-Exclude <string[]>` | `@()` | Additional relative directory/glob patterns to skip (repeatable or comma-separated); `.git`, `node_modules`, `.venv`, `bin`, and `obj` are excluded by default |
| `--entry <relpath>` | `-EntryPoint <string[]>` | `README.md`, `index.md` | Additional root-relative `.md` entrypoints excluded from orphan reporting (repeatable or comma-separated) |
| `--fail-on-orphan` | `-FailOnOrphan` | `$false` | Exit with code `1` if orphaned `.md` files are detected |
| `--help` / `-h` | `-Help` / `-?` | `$false` | Print usage help and exit `0` |

### Examples (POSIX Syntax)

```powershell
# Scan a docs directory with tabular output
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 docs

# Scan with explicit --path and strict JSON output
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 --path docs --json

# Enforce zero orphans in CI, exclude draft folders, and add custom entrypoints
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 --path docs --exclude drafts,archive --entry CHANGELOG.md --fail-on-orphan

# Display usage help
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 --help
```

### Examples (PowerShell Syntax)

```powershell
# Scan with -Path and -Json
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 -Path docs -Json

# Enforce zero orphans with -Exclude and -EntryPoint
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 -Path docs -Exclude drafts,archive -EntryPoint CHANGELOG.md -FailOnOrphan

# Display usage help
powershell -NoProfile -ExecutionPolicy Bypass -File .\md-link-doctor.ps1 -Help
```

## Exit Codes

| Exit Code | Meaning |
| :--- | :--- |
| `0` | Scan succeeded with `0` broken links (orphans are reported as warnings unless `--fail-on-orphan` / `-FailOnOrphan` is enabled). |
| `1` | Validation failed (`>= 1` broken links, or `>= 1` orphaned `.md` files when `--fail-on-orphan` / `-FailOnOrphan` is enabled). |
| `2` | Usage or runtime error (invalid/unknown flag, missing flag value, conflicting paths, or nonexistent/non-directory target path). |

## JSON Output Schema (`--json` / `-Json`)

When `--json` or `-Json` is specified, stdout contains strictly valid JSON with no extraneous text:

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

- All relative paths in `source`, `resolvedPath`, and `orphanedFiles` use forward slashes (`/`).
- `reason` values: `"missing_file"`, `"missing_anchor"`, `"outside_root"`.
- `brokenLinks` is sorted deterministically by `source` (ordinal ignore-case), `line` (ascending), then `rawTarget` (ordinal).
- `orphanedFiles` is sorted deterministically by path (ordinal ignore-case).
- Empty collections always serialize as `[]` (never `null`).

## Verification

Run the syntax check, module manifest validation, and Pester test suite from the repository root:

```powershell
# 1. PowerShell AST syntax check (PS 5.1 compatible)
powershell -NoProfile -ExecutionPolicy Bypass -File projects/md-link-doctor/scripts/check_syntax.ps1

# 2. Module manifest validation
powershell -NoProfile -ExecutionPolicy Bypass -Command "Test-ModuleManifest -Path 'projects/md-link-doctor/MdLinkDoctor.psd1' | Out-Null"

# 3. Unit & integration tests (Pester)
powershell -NoProfile -ExecutionPolicy Bypass -Command "Push-Location 'projects/md-link-doctor'; try { `$res = Invoke-Pester -Path tests -PassThru; if (-not `$res -or `$res.FailedCount -gt 0 -or `$res.TotalCount -eq 0) { exit 1 } } finally { Pop-Location }"
```
