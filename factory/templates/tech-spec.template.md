# Technical Spec: SPEC-NNN — <Title>

- **Linked PRD**: `factory/specs/SPEC-NNN-<slug>.md`
- **Target Project**: `projects/<project-name>`
- **Stack Profile**: `<summary from detect_stack.ps1 or greenfield stack selection>`

## 1. Architecture Overview

```mermaid
flowchart LR
    A[Component A] --> B[Component B]
```

## 2. Interfaces, Data Models & Contracts

Define APIs, CLI flags, file formats, database schemas, or module boundaries upfront so parallel builders can work independently without drift.

### Project `AGENTS.md` Compressed Index (Optional)
If this repo uses post-cutoff or fast-moving framework APIs, note concise pipe-delimited invariants (`API|Signature|Gotcha`) to place in `projects/<project-name>/AGENTS.md` (`<4 KB`).

## 3. File Ownership Partitioning (Disjoint Parallel Waves)

Every task within the same wave **must** own disjoint file paths (`owned_paths`) to avoid Git merge conflicts:

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Core types & contracts | `src/types/**` | — |
| 2 | `T-02` | Service implementation | `src/service/**` | `T-01` |
| 2 | `T-03` | CLI / UI layer | `src/ui/**` | `T-01` |

## 4. Verification & Test Strategy

- **Unit tests**: `<command>`
- **Integration / E2E tests**: `<command>`
- **Lint / Typecheck / Static analysis**: `<command>`
- **AC Traceability**: Map `AC-1..N` to concrete test cases.

## 5. Risks & Rollback Plan

- Key technical risks and mitigations.
- Rollback steps if release fails post-merge.
