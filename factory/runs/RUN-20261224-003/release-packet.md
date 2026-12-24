# Gate 2 review for RUN-20261224-003

[Gate 2 approved](gate2-approved.json) · [SPEC-013](../../specs/SPEC-013-codex-runtime.md) · [Gate 1](gate1-approved.json) · [Evaluation](codex-evaluation.md) · [QA receipt](verification-passed.json)

Decision requested — approve pushing `factory/spec-013-codex` and opening a PR against `main` for supervised Windows CLI support. No merge, tag or publication is included in that request.

## 1. Summary of Changes

Adds a project installer, Codex event adapter, explicit sequential run checks and a [Windows guide](../../../docs/codex.md). Both external trials caught the seeded bug and passed 76 tests plus four independent checks. Each debug build required an operator retry. **Use the Windows CLI with supervision. T3 Code remains unqualified for the pilot.**

## 2. Acceptance Criteria Traceability

| Criterion | Result and evidence |
|---|---|
| AC-1 | Pass. [Isolated inventory](traces/live-verification.json) went from zero to eight unique repo skills and back to zero. Intake and stack helpers ran in a path with spaces. |
| AC-2 | Pass. [Installer tests](../../../tests/test_codex.py) cover idempotence, shared links, conflicts, failed setup, modified configuration and removal. Clean clone removal left Git clean. |
| AC-3 | Pass. The [live CLI check](traces/live-verification.json) observed start context, a permitted command, a blocked local stub, an audit without command text and a blocked first Stop. T3 hook delivery was unavailable for the disposable project in this session. |
| AC-4 | Pass. [Runtime tests](../../../tests/test_codex_run.py) reject bad approvals and invalid evidence. The actual run refused premature review and required a fresh receipt. |
| AC-5 | Pass. Separate processes resumed at the remaining task, rejected spec and worktree drift and preserved completed work. [Pre-live record](traces/pre-live-progress.json) and [final checkpoints](codex-progress.json). |
| AC-6 | Pass with operator assistance. Both [Codex](traces/codex-operator-verification.json) and [Antigravity](traces/agy-operator-verification.json) recorded failing tests before edits. Both initial builds failed on a missing ignored debug key. One independent retry per clone passed. |
| AC-7 | Pass. [Evaluation](codex-evaluation.md) records the host matrix, user interventions, failures, evidence and limits of the comparison. |
| AC-8 | Pass. Clean clone intake, removal, guide references, CLI help and Windows suite checked. POSIX installation remains untested in this run. |

## 3. Automated Verification Receipts

The [receipt](verification-passed.json) records exact commands and [test audit](traces/test-diff-audit.json) coverage. The Windows runner passed plugin and hook checks, Python workflows, cross-platform Python checks and seven Codex tests. The existing Bash installer lifecycle check skips Windows. No live account is required by the new offline tests.

## 4. Adversarial Review & Remediation Summary

Single-agent sequential self-review and QA passed with no outstanding blocking findings for the supervised scope. No independent reviewer was used. Direct Python fixtures initially missed a Windows launch failure. A PowerShell regression test reproduced the parser error. The installer now invokes the quoted executable with the call operator. A fresh installation then passed the four-event check. Review also caught missing test audit enforcement, which now blocks review. Mutation testing exposed an ambiguous hash test. The corrected fixture retains valid acceptance criteria and now fails when the approval hash check is removed. All seven targeted mutations were caught.

### Patch Risk & Blast Radius

**Medium.** Project skill links and opt-in hooks affect the local agent session. Foreign configurations are preserved and removal checks ownership. A missing or untrusted hook can leave decisions to the host. Only the reviewed CLI paths were exercised. Manually review MCP calls, indirect edits, release operations, T3 sessions and ownership changes. A Stop hook cannot prevent an earlier action. Check all evidence directly. No shared plugin, workflow, root instruction or trust policy changes are included.

## 5. Efficiency & Cost Telemetry

Trusted external runs overlapped for approximately 21 minutes. Each needed one signing retry. Headless attempts and approval delays are reported separately. Full-run cost, phase durations, tool counts and active human time were unavailable. No performance ranking follows from this pair.

## 6. Linear Walkthrough & Key Trade-Offs

1. [PowerShell entry](../../../scripts/install-codex.ps1) forwards options to the [installer](../../../scripts/codex/install.py). Check the detected sources, then opt into project hooks only after reviewing their commands.
2. The [adapter](../../../scripts/codex/hook.py) translates events into the existing policy checks. Confirmation requests become denials for manual review. The host retains normal permissions.
3. The [run helper](../../../scripts/codex/run.py) validates approval, binds the graph to HEAD, saves evidence and compares the working state on resume. Review checks the test audit and receipt before preparing a packet.
4. Review the receipt and external comparison, then decide whether to open a PR. The helper does not publish anything.

**Rejected alternatives.** Automatic workspace trust would remove a human decision. A second workflow engine would duplicate existing policy. Global installation alone hid project discovery failures. A single successful external task could not establish unattended operation.

## 7. Spec Delta & Public Docs Reconciliation

The proposed v0.12.0 remains a target. No version bump or tag was made. CLI support is supervised under the approved decision rules. The T3 smoke check used this session, without a fresh thread or T3 external build. Approval for the two test workspaces was separate from temporary trust for four hook hashes. Only Factory links were isolated. The user profile otherwise remained in place. [README](../../../README.md), [project page](../../../docs/index.html), [guide](../../../docs/codex.md) and installer help describe the supported path. The project page points at the guide on main, which will become available there after merge.

## 8. Kaizen Lessons Captured

[Windows skill discovery](../../lessons/raw/20261224-205029-3fb7b2-codex-windows-shared-skills.json) and [PowerShell launch semantics](../../lessons/raw/20261224-212503-eb4ebc-codex-powershell-invocation.json). No promotion proposal or self-modification.

## 9. Rollback Plan

Run `./scripts/install-codex.ps1 -TargetProject $project -Uninstall` while the checkout is available. Review preserved entries, restart the host and confirm prior skill discovery. If merged, revert the integration commit through normal review. Keep run evidence. The disposable debug keys and project hook registrations were removed.

## 10. Gate 2 Approval Checklist

- [x] Review scope, staged changes and residual risk.
- [x] Review the walkthrough, rejected alternatives, acceptance evidence and documentation.
- [x] Explicitly approve branch push and PR creation.

## Appendix — pre-packet Git snapshot
~~~
M  README.md
A  docs/codex.md
M  docs/index.html
M  factory/knowledge/ROADMAP.md
A  factory/lessons/raw/20261224-205029-3fb7b2-codex-windows-shared-skills.json
A  factory/lessons/raw/20261224-212503-eb4ebc-codex-powershell-invocation.json
A  factory/runs/RUN-20261224-003/CheckLayout.java
A  factory/runs/RUN-20261224-003/agy-gate1.json
A  factory/runs/RUN-20261224-003/codex-evaluation.md
A  factory/runs/RUN-20261224-003/codex-gate1.json
A  factory/runs/RUN-20261224-003/codex-progress.json
A  factory/runs/RUN-20261224-003/gate1-approved.json
A  factory/runs/RUN-20261224-003/glidepad-trial.md
A  factory/runs/RUN-20261224-003/seed.patch
A  factory/runs/RUN-20261224-003/task-graph.json
A  factory/runs/RUN-20261224-003/traces/agy-green.json
A  factory/runs/RUN-20261224-003/traces/agy-operator-verification.json
A  factory/runs/RUN-20261224-003/traces/agy-red.json
A  factory/runs/RUN-20261224-003/traces/agy-test.patch
A  factory/runs/RUN-20261224-003/traces/codex-green.json
A  factory/runs/RUN-20261224-003/traces/codex-operator-verification.json
A  factory/runs/RUN-20261224-003/traces/codex-red.json
A  factory/runs/RUN-20261224-003/traces/codex-test.patch
A  factory/runs/RUN-20261224-003/traces/live-verification.json
A  factory/runs/RUN-20261224-003/traces/pre-live-progress.json
A  factory/runs/RUN-20261224-003/traces/pre-oracle-progress.json
A  factory/runs/RUN-20261224-003/traces/test-diff-audit.json
A  factory/specs/SPEC-013-codex-runtime.md
A  scripts/codex/hook.py
A  scripts/codex/install.py
A  scripts/codex/run.py
A  scripts/install-codex.ps1
M  tests/run_all_tests.ps1
A  tests/test_codex.py
A  tests/test_codex_run.py
?? factory/runs/RUN-20261224-003/verification-passed.json

 README.md                                          |   5 +
 docs/codex.md                                      |  57 +++++++
 docs/index.html                                    |   6 +
 factory/knowledge/ROADMAP.md                       |  13 +-
 ...-205029-3fb7b2-codex-windows-shared-skills.json |  18 ++
 ...-212503-eb4ebc-codex-powershell-invocation.json |  20 +++
 factory/runs/RUN-20261224-003/CheckLayout.java     |  18 ++
 factory/runs/RUN-20261224-003/agy-gate1.json       |   8 +
 factory/runs/RUN-20261224-003/codex-evaluation.md  |  63 +++++++
 factory/runs/RUN-20261224-003/codex-gate1.json     |   8 +
 factory/runs/RUN-20261224-003/codex-progress.json  |  10 ++
 factory/runs/RUN-20261224-003/gate1-approved.json  |   8 +
 factory/runs/RUN-20261224-003/glidepad-trial.md    |  22 +++
 factory/runs/RUN-20261224-003/seed.patch           |  18 ++
 factory/runs/RUN-20261224-003/task-graph.json      |  78 +++++++++
 .../runs/RUN-20261224-003/traces/agy-green.json    | 117 +++++++++++++
 .../traces/agy-operator-verification.json          |  48 ++++++
 factory/runs/RUN-20261224-003/traces/agy-red.json  |  15 ++
 .../runs/RUN-20261224-003/traces/agy-test.patch    |  34 ++++
 .../runs/RUN-20261224-003/traces/codex-green.json  | 117 +++++++++++++
 .../traces/codex-operator-verification.json        |  48 ++++++
 .../runs/RUN-20261224-003/traces/codex-red.json    |  15 ++
 .../runs/RUN-20261224-003/traces/codex-test.patch  |  19 +++
 .../RUN-20261224-003/traces/live-verification.json |  71 ++++++++
 .../RUN-20261224-003/traces/pre-live-progress.json |  10 ++
 .../traces/pre-oracle-progress.json                |  10 ++
 .../RUN-20261224-003/traces/test-diff-audit.json   |  44 +++++
 factory/specs/SPEC-013-codex-runtime.md            | 115 +++++++++++++
 scripts/codex/hook.py                              |  85 ++++++++++
 scripts/codex/install.py                           | 185 +++++++++++++++++++++
 scripts/codex/run.py                               | 174 +++++++++++++++++++
 scripts/install-codex.ps1                          |  21 +++
 tests/run_all_tests.ps1                            |   5 +
 tests/test_codex.py                                |  93 +++++++++++
 tests/test_codex_run.py                            | 106 ++++++++++++
 35 files changed, 1679 insertions(+), 5 deletions(-)

~~~
