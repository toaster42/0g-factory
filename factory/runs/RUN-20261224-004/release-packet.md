# Gate 2 review for SPEC-014

Awaiting human approval.

Run RUN-20261224-004 from 26f6d8c64fb32a930a665d59a2bbf0ef97695259
Approved spec factory/specs/SPEC-014-t3-code-waves.md
Worktree digest a7bb9ea91375aded8f98a892734c711409510db7de5af3d11eb9c9161ba56622

## Completed tasks
- T1 16 detector cases and live wrapper
- T2 Rechecked after review. Status preserves receipt freshness and packets freeze dispatch. Five wave tests passed.
- T3 Reconciled docs with live native run and simulated coverage.

## Verification
See [receipt](verification-passed.json).
- powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1 (exit 0)
- python -B -m unittest discover -s tests -p test_t3*.py (exit 0)
- git diff --check (exit 0)
- AC-1 passed. HostHintTests verified both detectors across 16 cases and live wrapper preserved stack commands.
- AC-2 passed. Waves.test_routing and the live host check cover serial, default, missing marker, unavailable and denied capabilities.
- AC-3 passed. Waves.test_ownership_and_order plus traces/live-t3.json show concurrent agents, blocked early checkpoint and ordered integration.
- AC-4 passed. Waves.test_reconciliation and test_checkpoint_freshness cover interrupted dispatch, conflicts, cancellation, retry and frozen release state.
- AC-5 passed. Waves.test_checks and live review and QA on the same digest. Existing gate, budget and workflow regressions passed.
- AC-6 passed. Windows regression suite passed. README, docs/index.html and docs/codex.md distinguish live smoke and offline tests.

## Changes
~~~
 M .agents/plugins/0g-factory/skills/factory-orchestrator/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-stack-detect/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-stack-detect/scripts/detect_stack.ps1
 M .agents/plugins/0g-factory/skills/factory-stack-detect/scripts/detect_stack.py
 M .agents/plugins/0g-factory/templates/task-graph.schema.json
 M README.md
 M docs/codex.md
 M docs/index.html
 M factory/knowledge/ROADMAP.md
 A factory/runs/RUN-20261224-004/traces/live-t3.json
 A factory/runs/RUN-20261224-004/traces/pre-remediation-progress.json
 A factory/runs/RUN-20261224-004/traces/test-diff-audit.json
 M factory/templates/task-graph.schema.json
 M scripts/codex/run.py
 M tests/run_all_tests.ps1
?? .agents/plugins/0g-factory/skills/factory-orchestrator/references/t3-code.md
?? factory/runs/RUN-20261224-004/codex-progress.json
?? factory/runs/RUN-20261224-004/gate1-approved.json
?? factory/runs/RUN-20261224-004/task-graph.json
?? factory/runs/RUN-20261224-004/verification-passed.json
?? factory/specs/SPEC-014-t3-code-waves.md
?? scripts/codex/waves.py
?? tests/test_t3_detection.py
?? tests/test_t3_waves.py

 .../skills/factory-orchestrator/SKILL.md           |  2 +
 .../skills/factory-stack-detect/SKILL.md           |  2 +
 .../factory-stack-detect/scripts/detect_stack.ps1  |  1 +
 .../factory-stack-detect/scripts/detect_stack.py   |  1 +
 .../0g-factory/templates/task-graph.schema.json    |  1 +
 README.md                                          |  2 +-
 docs/codex.md                                      | 12 +++-
 docs/index.html                                    |  2 +-
 factory/knowledge/ROADMAP.md                       | 10 ++-
 factory/runs/RUN-20261224-004/traces/live-t3.json  | 80 ++++++++++++++++++++++
 .../traces/pre-remediation-progress.json           | 10 +++
 .../RUN-20261224-004/traces/test-diff-audit.json   | 42 ++++++++++++
 factory/templates/task-graph.schema.json           |  1 +
 scripts/codex/run.py                               | 17 ++++-
 tests/run_all_tests.ps1                            |  2 +
 15 files changed, 177 insertions(+), 8 deletions(-)

~~~

## Adversarial review and remediation

Independent review found that reading status renewed the checkpoint timestamp and that a recheck could invalidate an existing packet. Both fixes passed independent re-review and the new regression test. The pre-remediation checkpoint is preserved in traces. T2 and T3 were reopened locally and checkpointed again after the fixes.

**Patch risk is medium.** This changes host selection and run recovery. The agent calls host tools and inspects actual diffs. Python checks reported ownership and state transitions. It cannot independently verify a tool grant or prove that a child reported every file. Shared native agents were exercised live. Isolated T3 worktrees, cancellation and denied capabilities have offline coverage only. Full external qualification remains open.

## Walkthrough and trade-offs

1. Inspect the stack hint and confirm live host support. Preserve the normal engine outside T3 and honor serial requests.
2. Reserve independent tasks, attach child references, check actual work and checkpoint in plan order. On interruption reconcile the recorded children before any retry.
3. Run read-only review and QA against the integrated revision. Keep both approval gates.

The [live fixture](traces/live-t3.json) used two simulated builds with about nine seconds of overlap. An early checkpoint was rejected. A third native child combined the verified inputs. Separate review and QA passed. This Factory upgrade used the existing runner for its own checkpoints and exercised the new dispatch path in the fixture.

## Documentation, telemetry and lessons

README, the project page and the Codex guide describe the supported scope. No version bump or publication is included. No token or cost figures were available. No Kaizen proposal accompanies this run.

## Rollback and approval

Set serial mode before dispatch for a new run. For active work first settle existing children, preserve the run ledger and reconcile edits. Revert the detector, schemas, orchestrator guidance, runner, tests and documentation together. Keep the approval and verification records.

Gate 2 remains pending. Confirm scope, residual risk and delivery destination before any publication.
