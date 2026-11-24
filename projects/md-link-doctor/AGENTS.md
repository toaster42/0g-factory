# md-link-doctor — Project Invariants

These invariants apply only to `projects/md-link-doctor` (Windows PowerShell 5.1 + .NET Framework 4.x and PowerShell 7+ compatibility).

## 1. Windows Path & Security Containment (`P-03`)

- **External URI scheme regex**: Require at least two characters before the colon (`^[a-zA-Z][a-zA-Z0-9+.-]+:`). Never use `*`, which misclassifies Windows drive paths (`C:\...`) as external URIs instead of `outside_root`.
- **Root-relative link validation**: After stripping a leading `/` from root-relative Markdown targets, reject any remainder starting with `\`, a drive prefix (`^[a-zA-Z]:`), or returning `$true` from `[System.IO.Path]::IsPathRooted(...)` before calling `[System.IO.Path]::Combine` (which discards `baseDir` when the second argument is rooted).

## 2. Windows PowerShell 5.1 / .NET Framework 4.x Compatibility (`P-04`)

- **Safe array initialization**: Never assign a typed array from an `if (...) { [string[]]@() }` expression; PS 5.1 pipeline enumeration unwraps empty arrays to `$null` and 1-element arrays to scalars. Pre-initialize `[string[]]$arr = @()` or wrap the cast outside the conditional.
- **Untrusted path calls**: Wrap the entire `Path.IsPathRooted`, `Path.Combine`, and `Path.GetFullPath` sequence in `try/catch` and run regex prefix checks first; .NET Framework 4.x throws `ArgumentException` on illegal characters (e.g. `|`) before `GetFullPath`.
- **Raw `$args` CLI parsing**: Handle both inline `-Flag:value` single tokens (`powershell -File`) and split `-Flag:` + next-token forms (direct PowerShell invocation).
- **Canonical empty JSON arrays**: Normalize PS 5.1 multi-line empty brackets (`[\r\n  ]`) to `[]` after `ConvertTo-Json` so PS 5.1 and PS 7+ emit identical JSON.
- **Module loading**: Never pass `-LiteralPath` to `Import-Module` (unsupported in PS 5.1); verify existence with `Test-Path -LiteralPath` and load with `Import-Module -Name $modulePath -Force -DisableNameChecking`.
