# Adversarial Review & QA Rubric

## Severity Definitions

- **critical** *(Blocking)*: Security vulnerability (secrets leak, command/SQL/XSS injection, path traversal, auth bypass), data loss/corruption, crash on primary user flow, or unmet core acceptance criterion.
- **high** *(Blocking)*: Incorrect logic on realistic edge cases, failing test/build/typecheck, race condition, broken cross-platform path handling, or contract violation between modules.
- **medium** *(Non-blocking unless repeated)*: Maintainability issue, missing negative-path unit test, suboptimal error message, or minor tech debt.
- **low** *(Advisory)*: Style nit, naming polish, or optional cleanup.

## Security Quick-Check

1. No hardcoded API keys, tokens, passwords, or private keys in source or tests.
2. All untrusted input (CLI args, HTTP bodies, filenames, stdin JSON) validated before use.
3. No unsanitized shell interpolation (`cmd /c`, `sh -c`, `eval`) with external input.
4. File paths normalized and constrained to intended root directories (no `../` traversal).
5. Dependencies minimal and pinned; no unverified arbitrary downloads.

## Approval Threshold

- `approved = true` ONLY when:
  - `0` open `critical` defects
  - `0` open `high` defects
  - All `AC-1..N` mapped and passing
  - All configured stack verification commands exited `0`
