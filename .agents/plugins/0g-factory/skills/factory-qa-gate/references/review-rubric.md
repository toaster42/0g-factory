# Adversarial Review & QA Rubric

## Severity Definitions

- **critical** *(Blocking)*: Security vulnerability (secrets leak, command/SQL/XSS injection, path traversal, auth bypass), data loss/corruption, crash on primary user flow, or unmet core acceptance criterion.
- **high** *(Blocking)*: Incorrect logic on realistic edge cases, failing test/build/typecheck, race condition, broken cross-platform path handling, or contract violation between modules.
- **medium** *(Non-blocking unless repeated)*: Maintainability issue, missing negative-path unit test, suboptimal error message, or minor tech debt.
- **low** *(Advisory)*: Style nit, naming polish, or optional cleanup.

## Patch Risk vs. Problem Severity

Defect **severity** (`critical | high | medium | low`) measures the impact of an identified defect; **Patch Risk** (`low | medium | high`) measures the blast radius and overall confidence in shipping the patch. A patch with `0` open blocking defects can still carry `medium` or `high` shipping risk.

- **low**: Shippable as-is with no caveats. Small, well-isolated blast radius; behavior and edge cases are thoroughly covered by automated checks and/or verified manual evidence; rollback is trivial and no hidden operational or config dependencies remain.
- **medium**: Shippable with explicit caveats or targeted follow-up. Moderate blast radius (cross-module contracts, shared configuration, partial test coverage, or unverified manual/UI edge cases) whose residual risk must be surfaced explicitly at Gate 2.
- **high**: Broad blast radius or low shipping confidence (auth/security boundaries, data migrations, destructive state changes, critical-path rewrites, missing integration coverage, or unproven rollback). Requires heightened human scrutiny or additional verification before Gate 2 approval.

> **Invariant**: **`low` risk means shippable as-is with no caveats.** **Passing CI / green tests alone never auto-qualify a patch as `low` risk** — untested edge cases, auth/migration/config blast radius, incomplete observability, or unverified manual flows keep Patch Risk at `medium` or `high`.

## Security Quick-Check

1. No hardcoded API keys, tokens, passwords, or private keys in source or tests.
2. All untrusted input (CLI args, HTTP bodies, filenames, stdin JSON) validated before use.
3. No unsanitized shell interpolation (`cmd /c`, `sh -c`, `eval`) with external input.
4. File paths normalized and constrained to intended root directories (no `../` traversal).
5. Dependencies minimal and pinned; no unverified arbitrary downloads.
6. **Clean-sync installers & POSIX path guards**: Reject destinations equal to, ancestors of, OR descendants inside `source_root` before deleting/syncing. In POSIX `sh`, use `[ $# -ge 1 ]` (not `${1:-default}`) so explicit `""` triggers empty-path guards; lexically collapse `.`/`..` segments via pure POSIX `sh` (`set -f`, `IFS=/`, guarded `cd -P` on existing segments, stripping `~/` with `${DEST#??}`) before blocklists, `mkdir -p`, or `rm -rf` — do not mix MSYS2 `pwd -P` with native Windows `os.path.realpath`. On Windows tests, resolve Git for Windows `sh.exe` explicitly when `sh` is absent from `PATH` and never invoke the WindowsApps `bash.exe` WSL shim.
7. **Cross-platform Python stdout & CSV integrity**: For CLIs emitting JSON, Markdown, or CSV on Windows, ensure UTF-8 output with `newline="\n"` (write UTF-8 bytes to `sys.stdout.buffer` with a `TextIO` fallback or `sys.stdout.reconfigure(encoding="utf-8", newline="\n")`) and pass `lineterminator="\n"` to `csv.writer` so embedded CRLF fields never expand to `\r\r\n` and non-cp1252 characters do not raise `UnicodeEncodeError` when `PYTHONUTF8` is unset.

## Skill & Plugin Cross-Modal Supply-Chain Check

Whenever reviewing or adopting a `SKILL.md`, plugin, or bundled helper script:
1. Run `powershell -NoProfile -ExecutionPolicy Bypass -File "<plugin-root>/skills/factory-qa-gate/scripts/audit_skill_package.ps1" -TargetPath "<dir>"` (add `-RequireLicense` for third-party skills).
2. Inspect prose (`SKILL.md` / `references/`) AND executable code (`scripts/`) **jointly** — cross-modal instructions that coax secret reads or registry overrides often look benign when scanned in isolation.
3. Reject packages containing `.pyc`/`.pyo` bytecode, opaque binaries, hidden scripts inside archives (`.zip`/`.docx`), or excessive blank-line padding.
4. Verify explicit open-source `LICENSE` and pin third-party skill sources to immutable commit SHAs rather than floating `main` branches.
5. Reject remote pipe-to-shell commands, linker preload shims, or custom package registry redirects.

## Epistemic Honesty Rules

1. Every finding must cite exact `file:line` and observed evidence (code quote or executed tool output).
2. Claims that cannot be verified from available files or tool runs belong in `open_questions[]`, never in `blocking_defects[]`.
3. Returning `0` findings (`nothing_found` / `approved: true`) is explicitly valid when code is sound — do not fabricate nits to look thorough.
4. When two artifacts (spec vs. code, config vs. CI) contradict each other, quote both verbatim rather than quietly reconciling them.
5. **No silent metric fallbacks**: Never accept `0.0` or default placeholder values for uncomputed evaluation/guardrail metrics; missing metrics must stay `null` or raise a blocking defect.
6. **Independent evaluation oracle**: When scoring or judging outputs from a modified model or artifact, require an unmodified baseline/independent judge rather than self-judging with the artifact under test.
7. **Verify non-zero evaluated counts**: Aggregate/paired evaluation metrics must assert and report non-zero evaluated sample/pair counts so broken filters cannot silently pass.

## Approval Threshold

- `approved = true` ONLY when:
  - `0` open `critical` defects
  - `0` open `high` defects
  - All `AC-1..N` mapped and passing
  - All configured stack verification commands exited `0`

## Test-Oracle Sufficiency & Red-State Verification

Require and verify red-state evidence for each new or materially changed test and previously uncovered behavior. Run the test before the fix (or against a temporary revert), confirm failure for the intended reason, then observe a pass with the fix. Include a negative or boundary assertion per behavior or test group. Tautological or happy-path-only tests and missing evidence are blocking findings of at least high severity.

Record in verification-passed.json one testOracles entry per detected new test function and at least one per new test file. Match file and testName from traces/test-diff-audit.json. Supply redStateObserved and passAfterFix as true, redStateEvidence with command and failure output, and negativeCase describing the assertion. For critical logic, consider an optional mutation spot-check in isolation. If performed, record mutationSpotCheck with performed=true, description of the change and killed=true if the test failed, false if it survived.
