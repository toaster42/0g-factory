# Gate 2 Release Packet: <RUN-ID>

- **Spec**: `factory/specs/SPEC-NNN-<slug>.md`
- **Target Project**: `.`
- **Branch / Commit Range**: `<branch>` (`<base>..<head>`)
- **Prepared At**: `<YYYY-MM-DDTHH:MM:SSZ>`
- **Overall Readiness**: `READY_FOR_GATE_2` | `ESCALATED`

## 1. Summary of Changes

Concise changelog of user-visible and architectural changes.

## 2. Acceptance Criteria Traceability

| AC ID | Requirement | Verification Evidence (Test / Command) | Status |
| :--- | :--- | :--- | :--- |
| `AC-1` | `<description>` | `<test name & result>` | `PASS` |

## 3. Automated Verification Receipts

- **Build**: `<command>` — `PASS`
- **Lint / Typecheck**: `<command>` — `PASS`
- **Test Suite**: `<command>` — `PASS (<X> passed, 0 failed)`
- **Receipt File**: `factory/runs/<RUN-ID>/verification-passed.json`

## 4. Adversarial Review & Remediation Summary

- **Reviewer Verdict**: `APPROVED` (Rounds: `<N>`, Blocking Defects Remaining: `0`)
- **QA Verdict**: `APPROVED` (Rounds: `<N>`, Blocking Defects Remaining: `0`)

Record comment review findings with category, location, evidence and action. Preserve useful explanations.

### Patch Risk & Blast Radius

- **Patch Risk**: `low` | `medium` | `high` *(see `factory-qa-gate/references/review-rubric.md` — `low` means shippable as-is with no caveats; passing CI/tests alone never auto-qualifies as `low` risk)*
- **Blast Radius**: `<affected subsystems, contracts, configs, or user flows>`
- **Risk Rationale**: `<evidence-backed justification covering blast radius, test/edge-case coverage, and operational exposure — never "CI passed" alone>`
- **Caveats / Residual Risk**: `<None — shippable as-is | explicit caveats, unverified flows, or follow-up monitoring>`

## 5. Efficiency & Cost Telemetry

- **Metrics File**: `factory/runs/<RUN-ID>/metrics.json`

| Metric | Value |
| :--- | :--- |
| **Total Duration** | `<totalDurationSec>s` |
| **Phase Durations** | `<phaseDurationsSec breakdown>` |
| **Tool Calls / Failures** | `<toolCalls>` total / `<toolFailures>` failed |
| **Timeout Events** | `<timeoutEvents>` |
| **Remediation Rounds** | `<remediationRounds>` |
| **First-Pass Approval** | `<firstPassApproved>` |
| **Model Routing** | `<models summary>` |
| **ACs Passed** | `<acPassed> / <acTotal>` |
| **Tokens & Cache Hit Rate** | `<tokens.total>` total (`<tokens.input>` in / `<tokens.cacheRead>` cached / `<tokens.output>` out; Cache Hit Rate: `<tokens.cacheHitRatePct>%`; source: `<tokenSource>`) |
| **Estimated Spend (USD)** | `$<estimatedCostUsd>` |
| **Cost per AC ($/AC)** | `$<efficiencyRatios.costPerAcUsd>` |
| **Tokens per AC** | `<efficiencyRatios.tokensPerAc>` |
| **Budget Cap Status** | `<within caps / EXCEEDED / unlimited>` (max spend: `<maxSpendUsd>`, max tool calls: `<maxToolCalls>`) |

## 6. Linear Walkthrough & Key Trade-Offs

Ordered file-by-file control-flow walkthrough so a reviewer can trace execution top-to-bottom:

1. `<path/to/file-1>` — `<entry point / control flow / responsibility>`
2. `<path/to/file-2>` — `<downstream logic / state transitions / boundary guards>`

- **Key Design Trade-Offs**: `<non-obvious constraint, invariant, or clarity/performance trade-off>`
- **Rejected Alternatives**: `<alternative considered and why it was rejected>`

## 7. Spec Delta & Public Docs Reconciliation

Record any Gate-1 → implementation divergences (interfaces, edge cases, file paths) here without editing `factory/specs/SPEC-NNN-<slug>.md` prior to Gate 2 approval. Reconcile recorded deltas into the spec at Gate 2 execution alongside updating `Status` to `shipped`.

| Area (Interface / Edge Case / Path) | Gate-1 Spec Expectation | Implemented Reality | Reconcile at Gate 2? |
| :--- | :--- | :--- | :--- |
| `<None — matched Gate 1 | area>` | `<spec text / N/A>` | `<actual behavior / N/A>` | `<No | Yes — update spec section>` |

- **Public Docs / Project Page Sync**: `<Updated README.md / docs/ | None — internal change only>` (`<files updated or verification note>`)

## 8. Kaizen Lessons Captured

- **Raw Lessons File**: `factory/lessons/raw/<RUN-ID>.jsonl` (`<N>` lessons captured)
- **Triggered Retro Proposal**: `<factory/proposals/retro-RUN-ID.md or None>`

## 9. Rollback Plan

Exact command or revert strategy if an issue surfaces post-merge.

### Ordered PRs (only for an authorized stack)

Lead review with irreversible changes. Include the validated `stack-plan.json` as one `factory-stack` fenced JSON array in dependency order. Record each branch, base, dependency, head and base commit IDs, risk, reversibility, verification, rollback and activation. Stop if the host cannot verify the pins. Stack scope only permits push and PR creation.

## 10. Gate 2 Approval Checklist

- [ ] Diff & changelog reviewed
- [ ] Linear walkthrough, key trade-offs, and rejected alternatives reviewed
- [ ] Acceptance criteria & verification receipts verified
- [ ] Spec delta & public docs sync status reconciled / verified
- [ ] Approved to push branch / open PR (`gh pr create`) / tag release
