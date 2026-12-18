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

## 6. Kaizen Lessons Captured

- **Raw Lessons File**: `factory/lessons/raw/<RUN-ID>.jsonl` (`<N>` lessons captured)
- **Triggered Retro Proposal**: `<factory/proposals/retro-RUN-ID.md or None>`

## 7. Rollback Plan

Exact command or revert strategy if an issue surfaces post-merge.

## 8. Gate 2 Approval Checklist

- [ ] Diff & changelog reviewed
- [ ] Acceptance criteria & verification receipts verified
- [ ] Approved to push branch / open PR (`gh pr create`) / tag release
