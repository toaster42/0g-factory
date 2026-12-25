# Gate 2 review for SPEC-016

## Release assessment

**Local build only.** No external targets were requested. This packet records the integrated working tree. It grants no release authority.

**Patch risk is high.** Approval parsing, dispatch checks, QA evidence and native delivery share this change. Existing single-PR launches and legacy graphs retain their prior paths. Stacks require explicit ordered targets and a trusted transport that can pin each base and head. The new path opens PRs only. Merging, activation and publication require separate authority.

## Walkthrough and trade-offs

1. The intake and prototype skills connect scenario decisions to numbered requirements. The comparison helper checks two or three variants. The operator still resolves ambiguous behavior, including in Dark mode. Executable exploration needs scoped authority.
2. The orchestrator, task graph and both runners pass pinned references to workers. Missing or changed inputs stop dispatch. Existing graphs can omit context for compatibility. Jobs that rely on future artifacts must represent them as dependencies.
3. The QA helper compares stable finding identities so deleting one issue cannot hide a new one. The operator supplies a normalized project lint report and explicitly accepts baseline reductions after review. The reviewer classifies comment changes and preserves useful rationale.
4. The retro workflow reads optional redacted human feedback. A local trace supports each verified item. Preferences stay outside promotion counts. No promotion was requested or applied.
5. The T3 parser and policy bind explicit stack branches. The runner builds the packet from the layer manifest. Native delivery validates that chain and reconciles a journal per layer. This preserves each predecessor as the next base. Reviewers see irreversible changes first.
6. The Codex installer now registers nine skills. The two template sets, README, project page, plugin guide, operator guide and roadmap reflect the new behavior.

## Review and remediation

Independent review and QA passed on the final snapshot. See [checkpoint history](codex-progress.json), [test audit](traces/test-diff-audit.json) and [mode rehearsal](traces/mode-matrix.py). The initial review reproduced an invalidation caused by flushing this run's own lesson after lint capture. The fingerprint now ignores only that generated log in addition to run evidence. Other lessons and source changes still invalidate it. A minimal retro fixture also revealed an unnecessary dependency on the feedback loader. It now loads only for supplied input. The orchestrator guide uses a linked reference to stay inside its size budget.

## Scope and remaining qualification

All nine acceptance criteria are covered. Only disposable fixtures exercised provider writes. Real host support and live model routing remain unqualified. The prototype routing fixture uses mock decisions. The Windows environment skipped the Unix installer lifecycle check. No installed copies were modified. No live feedback service was connected.

## Rollback

Keep new opt-ins disabled for affected runs. Preserve journals and reconcile any pending remote state before reverting the plugin, runner, templates, installer and documentation together. Keep prior evidence and restore the prior installer registry if rolling back. Resume with fresh verification where inputs changed.

Approval mode standard
Delivery scope {"steps": []}
Repository .

Run RUN-20261225-003 from c4a31ce40c28aa433d4ea7c0746a031910557040
Approved spec factory/specs/SPEC-016-discovery-through-delivery.md
Worktree digest 847c3cf99d40ff29ad92f812b9b4fe03701150ac4f5fc60535bc469182f2bb93

## Completed tasks
- discovery Inspected owned paths, targeted tests passed for discovery
- quality Inspected owned paths, targeted tests passed for quality
- stack Inspected owned paths, targeted tests passed for stack
- docs Nine skills, paired templates, docs and CI suite. Integration moved worker context to factory-orchestrator/references/context.md after warning, both linters clean.

## Verification
See [receipt](verification-passed.json).
- powershell -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1 (exit 0)
- python -B tests/test_workflows.py (exit 0)
- python -B tests/test_cross_platform.py (exit 0)
- python -B factory/runs/RUN-20261225-003/traces/mode-matrix.py (exit 0)
- git diff --check (exit 0)
- AC-1 passed. Intake and architect guidance checked against glossary conflicts. Mode rehearsal paused at clarification and verified the glossary digest.
- AC-2 passed. Discovery tests compare the documented mock variants, reject unresolved choices and unknown criteria, and exercise a mocked routing fixture.
- AC-3 passed. Discovery tests cover five feedback types, deduplication, redaction, preference separation and trace validation. Legacy doctor fixture passed.
- AC-4 passed. Ratchet tests block new identities, malformed evidence, source drift and unrelated lesson changes. The current log alone does not invalidate evidence.
- AC-5 passed. Stale contract, invalid references and backward-compatible graphs tested with the checkpoint runner. Plugin workflow tests passed.
- AC-6 passed. Three-mode fixture checked stacked packet generation. Simulated native delivery covered interruption, replay, scope drift, missing support and revocation.
- AC-7 passed. Reviewer checklist inspected for all six categories and preservation of constraints and API contracts. Mode guidance test passed.
- AC-8 passed. Local mode matrix and policy suites cover clarification, gates, fresh QA, blocked writes and scoped PR delivery. No live provider writes.
- AC-9 passed. Nine skills validated without warnings. Installer and telemetry counts updated, both template sets matched and project documentation reviewed.

## Changes
~~~
 M .agents/plugins/0g-factory/README.md
 M .agents/plugins/0g-factory/agents/factory_architect.md
 M .agents/plugins/0g-factory/agents/factory_pm.md
 M .agents/plugins/0g-factory/agents/factory_reviewer.md
 M .agents/plugins/0g-factory/skills/factory-intake/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-orchestrator/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-qa-gate/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-release/SKILL.md
 M .agents/plugins/0g-factory/skills/retro-synthesizer/SKILL.md
 M .agents/plugins/0g-factory/templates/prd.template.md
 M .agents/plugins/0g-factory/templates/release-packet.template.md
 M .agents/plugins/0g-factory/templates/run-policy.schema.json
 M .agents/plugins/0g-factory/templates/task-graph.schema.json
 M .agents/plugins/0g-factory/workflows/kaizen_retro.py
 M .agents/plugins/0g-factory/workflows/ship_feature.py
 M README.md
 M docs/codex.md
 M docs/index.html
 M factory/knowledge/ROADMAP.md
 M factory/templates/prd.template.md
 M factory/templates/release-packet.template.md
 M factory/templates/run-policy.schema.json
 M factory/templates/task-graph.schema.json
 M scripts/codex/approvals.py
 M scripts/codex/delivery.py
 M scripts/codex/install.py
 M scripts/codex/native_release.py
 M scripts/codex/run.py
 M scripts/codex/t3_host.py
 M tests/run_all_tests.ps1
 M tests/test_codex.py
 M tests/test_cross_platform.py
 M tests/test_plugin_and_hooks.ps1
?? .agents/plugins/0g-factory/evals/prototype-triggers.json
?? .agents/plugins/0g-factory/skills/factory-orchestrator/references/context.md
?? .agents/plugins/0g-factory/skills/factory-prototype/
?? .agents/plugins/0g-factory/skills/factory-qa-gate/scripts/quality.py
?? .agents/plugins/0g-factory/skills/factory-release/references/
?? .agents/plugins/0g-factory/skills/retro-synthesizer/scripts/feedback.py
?? factory/runs/RUN-20261225-003/
?? factory/specs/SPEC-016-discovery-through-delivery.md
?? tests/test_discovery.py
?? tests/test_quality.py
?? tests/test_stack.py

 .agents/plugins/0g-factory/README.md               |  12 ++-
 .../plugins/0g-factory/agents/factory_architect.md |   1 +
 .agents/plugins/0g-factory/agents/factory_pm.md    |   3 +-
 .../plugins/0g-factory/agents/factory_reviewer.md  |  11 +++
 .../0g-factory/skills/factory-intake/SKILL.md      |   9 +-
 .../skills/factory-orchestrator/SKILL.md           |   4 +-
 .../0g-factory/skills/factory-qa-gate/SKILL.md     |  15 +++
 .../0g-factory/skills/factory-release/SKILL.md     |   6 +-
 .../0g-factory/skills/retro-synthesizer/SKILL.md   |  11 +++
 .../plugins/0g-factory/templates/prd.template.md   |   4 +
 .../templates/release-packet.template.md           |   6 ++
 .../0g-factory/templates/run-policy.schema.json    |  13 ++-
 .../0g-factory/templates/task-graph.schema.json    |  25 +++++
 .../plugins/0g-factory/workflows/kaizen_retro.py   |  13 ++-
 .../plugins/0g-factory/workflows/ship_feature.py   |  33 +++++++
 README.md                                          |  25 +++--
 docs/codex.md                                      |  19 +++-
 docs/index.html                                    |  14 +--
 factory/knowledge/ROADMAP.md                       |  12 ++-
 factory/templates/prd.template.md                  |   4 +
 factory/templates/release-packet.template.md       |   6 ++
 factory/templates/run-policy.schema.json           |  13 ++-
 factory/templates/task-graph.schema.json           |  25 +++++
 scripts/codex/approvals.py                         |  10 ++
 scripts/codex/delivery.py                          |  10 +-
 scripts/codex/install.py                           |   5 +-
 scripts/codex/native_release.py                    | 108 ++++++++++++++++++++-
 scripts/codex/run.py                               |  15 ++-
 scripts/codex/t3_host.py                           |   8 +-
 tests/run_all_tests.ps1                            |   2 +-
 tests/test_codex.py                                |   2 +-
 tests/test_cross_platform.py                       |   2 +-
 tests/test_plugin_and_hooks.ps1                    |   4 +-
 33 files changed, 402 insertions(+), 48 deletions(-)

~~~
