# Gate 2 review for SPEC-015

Gate 2 approved by the user. Push factory/spec-015-run-approvals to toaster42/0g-factory, open a PR against main and merge the verified head once checks pass and required reviews are satisfied.

Approval mode standard
Delivery scope at Gate 2 {"steps": ["push", "pr", "merge"], "base": "main", "branch": "factory/spec-015-run-approvals"}
Repository .

Run RUN-20261224-005 from 2de1ab6f232f6b6a80f8365529320bb58364cf75
Approved spec factory/specs/SPEC-015-run-approvals.md
Worktree digest 5300dd30072b95def8856d8fc54089fefa6596d9c0a330ebf5ca8a7caeab9834

## Completed tasks
- T1 7 tests passed, schema copied to plugin under scoped maintenance approval
- T2 6 delivery tests and 3 parent integration tests passed
- T3 Parent dispatch, PowerShell parity and T3 merge fixture passed
- T4 Documents measured prompts and qualification limits

## Verification
See [receipt](verification-passed.json).
- powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1 (exit 0)
- python -B tests/test_workflows.py (exit 0)
- python -B tests/test_cross_platform.py (exit 0)
- git diff --check (exit 0)
- AC-1 passed. ApprovalTests.test_prompt_counts_and_concurrent_runs counted full delivery 2/1/0 and build only 1/0/0 on six independent fake host runs. Omitted mode stays Standard.
- AC-2 passed. ApprovalTests.test_clarification_restart_silence_and_follow_up and PolicyRunner.test_resume_and_dispatch_require_live_parent exercise follow-up questions, silence, restart, clear scope and mid-run holds.
- AC-3 passed. ApprovalTests checks current operator source, run, mode, limits, digest, altered targets, forged records, revocation and ambiguous launch language. PolicyRunner checks child dispatch denial.
- AC-4 passed. Parent.test_one_native_decision_and_resume and test_t3_pins_merge_and_watches_pending_checks exercised one decision, native watch and pinned merge in a local transport. Denied and missing tools block. No live host authorization qualified.
- AC-5 passed. Parent.test_stale_qa_or_budget and Delivery.test_eligibility_and_native_watch block stale head, missing or failed QA, budget denial, pending checks, reviews and conflicts. Changed packets require fresh human decisions.
- AC-6 passed. Delivery tested interruptions at all five milestones, manual merge with deleted branch, changed remote results, guarded writes, mismatched content, conflicting tag and publication verification in a disposable forge.
- AC-7 passed. PolicyRunner PowerShell parity and standalone tests passed. Legacy human runs and Retro Gate preserved. Public examples, schema copies and rendered approvals section checked. Live release excluded by operator.

## Changes
~~~
 M .agents/plugins/0g-factory/README.md
 M .agents/plugins/0g-factory/skills/factory-intake/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-intake/scripts/approve_gate1.ps1
 M .agents/plugins/0g-factory/skills/factory-intake/scripts/approve_gate1.py
 M .agents/plugins/0g-factory/skills/factory-orchestrator/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-qa-gate/SKILL.md
 M .agents/plugins/0g-factory/skills/factory-release/SKILL.md
 M .agents/plugins/0g-factory/workflows/ship_feature.py
 M README.md
 M docs/codex.md
 M docs/index.html
 M factory/knowledge/ROADMAP.md
 M scripts/codex/run.py
 M tests/run_all_tests.ps1
?? .agents/plugins/0g-factory/skills/factory-orchestrator/references/approvals.md
?? .agents/plugins/0g-factory/templates/run-policy.schema.json
?? factory/lessons/raw/20261224-231706-ebe081-tooling-approvals.json
?? factory/runs/RUN-20261224-005/
?? factory/specs/SPEC-015-run-approvals.md
?? factory/templates/run-policy.schema.json
?? scripts/codex/approval.ps1
?? scripts/codex/approvals.py
?? scripts/codex/delivery.py
?? scripts/codex/native_release.py
?? tests/test_approvals.py
?? tests/test_codex_native.py
?? tests/test_delivery.py
?? tests/test_policy_runner.py

 .agents/plugins/0g-factory/README.md               |  6 ++
 .../0g-factory/skills/factory-intake/SKILL.md      |  2 +
 .../factory-intake/scripts/approve_gate1.ps1       |  7 ++
 .../skills/factory-intake/scripts/approve_gate1.py |  4 +
 .../skills/factory-orchestrator/SKILL.md           |  2 +
 .../0g-factory/skills/factory-qa-gate/SKILL.md     |  2 +
 .../0g-factory/skills/factory-release/SKILL.md     |  2 +
 .../plugins/0g-factory/workflows/ship_feature.py   |  6 ++
 README.md                                          | 18 +++++
 docs/codex.md                                      | 27 +++++++
 docs/index.html                                    | 35 +++++++++
 factory/knowledge/ROADMAP.md                       | 10 ++-
 scripts/codex/run.py                               | 91 ++++++++++++++++++++--
 tests/run_all_tests.ps1                            |  4 +
 14 files changed, 206 insertions(+), 10 deletions(-)

~~~

## 1. Summary of changes

This Standard run used local testing only. Michael authorized scoped plugin maintenance separately and limited forge testing to local fixtures. The workspace contract and human Retro Gate remain unchanged. Dim and Dark stay disabled by default. The subsequent Gate 2 instruction authorizes the PR and merge. No package, deployment, tag or publication is requested.

## 2. Acceptance criteria traceability

The verification section above maps AC-1 through AC-7 to test evidence. Local full-release simulations counted 2, 1 and 0 Factory approvals in Standard, Dim and Dark. Local build-only simulations counted 1, 0 and 0. The fixture made no external permission requests. Live host prompt counts remain unknown.

## 3. Automated verification receipts

[Verification receipt](verification-passed.json) covers the full Windows suite, Python workflow and cross-platform suites on Windows, and whitespace checks. The 24 focused tests include authenticated parent simulations, disposable forge recovery and PowerShell parity. The two run-policy schemas match. Independent visual QA inspected the approvals section rendered with the project stylesheet. No Linux or macOS run was performed.

## 4. Adversarial review and remediation summary

Review and QA passed on the final snapshot after two remediation rounds. Initial tests missed accidental selection from interface requests, negation and conflicting corrections. Regression tests reproduced those cases. Completed local and external policy runs now release only the matching active marker. The skill guide was shortened to restore the zero-warning budget. See [checkpoint history](codex-progress.json).

### Patch Risk & Blast Radius

**High risk.** The affected code controls dispatch, operator decisions and release side effects. Fixture coverage establishes local behavior only. A real integration must provide an authenticated parent event source, trusted QA attestation, budget measurement, guarded writes and authoritative remote inspection including the actual merge tree. T3 PR tools were discoverable. No dedicated native tag or publication operation was identified. Unsupported steps must stop. No live unattended delivery is qualified.

## 5. Efficiency and cost telemetry

Four native builders in two waves. Three independent review and QA rounds. All seven criteria were tested within the approved local scope. No spending cap was supplied. Token and spend telemetry were unavailable.

## 6. Linear walkthrough and key trade-offs

1. The intake guides resolve product questions before dispatch. The Python and PowerShell stampers reserve standalone approval for human Standard runs.
2. `scripts/codex/approvals.py` evaluates the current parent event, approved scope, pending questions and the spec or packet digest. The schema describes persisted evidence.
3. `scripts/codex/run.py` checks the policy at each checkpoint and records the selected mode in the packet. `approval.ps1` delegates read-only status to Python. Standalone `ship_feature.py` refuses policy runs it cannot authenticate.
4. `scripts/codex/native_release.py` checks QA, limits and the exact candidate. The T3 adapter pins PR merges and uses the native watch for pending checks.
5. `scripts/codex/delivery.py` journals each intent before the operation and checks the remote after it. Remote state and merged content must agree on resume.

**Rejected alternatives.** A writable local grant, environment switch or child assertion cannot represent an authenticated operator. Automatically retrying a lost provider response risks duplicate release actions. Conservative launch parsing trades flexible phrasing for fewer accidental mode changes.

## 7. Spec delta and public docs reconciliation

The user selected local fixtures only in place of the live disposable repository exercise. The adapter is an in-process host interface. A standalone command cannot create host authority. The installed skills are junctions to the source tree. The separately authorized plugin maintenance updates those guides, the workflow guard and schema copy. The project README, Codex guide and project page describe launch, clarification, revocation and partial recovery. The existing roadmap edit and SPEC-015 draft were present before implementation. No governance change was made.

## 8. Kaizen lessons captured

[Launch parsing lesson](../../lessons/raw/20261224-231706-ebe081-tooling-approvals.json). No automatic promotion or Retro Gate change.

## 9. Rollback plan

Keep automated mode selection disabled. Revoke active release authority at the host, preserve decision and delivery journals, reconcile any remote action, then revert the implementation change if needed. Keep historical receipts. Never undo a published artifact automatically.

## 10. Gate 2 review

Review the local changes, the high-risk host boundary and the local-only qualification scope. The user subsequently authorized delivery as recorded in [Gate 2](gate2-approved.json).
