# Gate 2 review for SPEC-015

Awaiting human approval.

Approval mode standard
Delivery scope {"steps": []}
Repository .

Run RUN-20261225-001 from 46f46968a8070930b8d158289a1ac20c9070c98c
Approved spec factory/specs/SPEC-015-run-approvals.md
Worktree digest c1d2ab99feb44eabeb750607c208abd26c855a35ddcc250439bf7281e82ca548

## Completed tasks
- G Explicitly authorized SPEC-015 governance amendment, documentation and parent skill updated
- H Six host tests and full Windows suite passed. Native metadata checked without live privileged actions.

## Verification
See [receipt](verification-passed.json).
- powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1 (exit 0)
- python -B tests/test_t3_host.py (exit 0)
- git diff --check (exit 0)
- AC-1 passed. Existing prompt-count suite and new host tests for direct Standard, Dim and Dark selections.
- AC-2 passed. Existing clarification persistence tests and mandatory question guidance retained.
- AC-3 passed. Host.test_operator_and_revoke, test_reject_indirect and test_approve_reply. Cross-turn approval and indirect-message rejection.
- AC-4 passed. Host.test_mcp and read-only T3 metadata check. MCP client binding exercised with simulated session only. No live privileged action.
- AC-5 passed. Host.test_human_gate verifies digest freshness. Existing native release blockers and budget regressions passed.
- AC-6 passed. Host.test_tag_scope and existing disposable delivery recovery suite. No publication.
- AC-7 passed. Full Windows suite including Python, PowerShell, workflow, Codex, host and delivery tests passed. POSIX lifecycle skipped on Windows.

## Changes
~~~
 M .agents/plugins/0g-factory/README.md
 M .agents/plugins/0g-factory/skills/factory-orchestrator/references/approvals.md
 M AGENTS.md
 M README.md
 M docs/codex.md
 M docs/index.html
?? factory/runs/RUN-20261225-001/
?? scripts/codex/t3_host.py
?? tests/test_t3_host.py

 .agents/plugins/0g-factory/README.md                  |  2 +-
 .../factory-orchestrator/references/approvals.md      | 19 +++++++++++++++++--
 AGENTS.md                                             |  8 +++++---
 README.md                                             |  4 ++--
 docs/codex.md                                         | 12 ++++++++++--
 docs/index.html                                       |  5 ++---
 6 files changed, 37 insertions(+), 13 deletions(-)

~~~

## Patch Risk & Blast Radius

High. The governance amendment and authenticated host adapter affect launch and delivery authorization. This is a local implementation review. It does not authorize remote publication. The active run stayed Standard throughout.

## Walkthrough and trade-offs

1. The parent resolves the thread using orchestrator capabilities and verifies project and Git origin. It accepts only direct, completed web or mobile user messages in the local parent. A launch is tied to a single spec and run.
2. The policy re-reads the operator messages at subsequent checks. Resuming after a human decision binds the reply to a specific run, gate and digest. Review identified revocation wording, prompt truncation and tag scope issues. The final code broadens revocation handling, uses a short footer and supports pinned tag and release scopes.
3. The existing release transport still must attest QA, budget, guarded operations and remote outcomes. Bare shell commands and identity hints were rejected as sources of authority.

## Spec delta and public documentation

The adapter requires an existing authenticated thread-bound MCP ClientSession. Native T3 metadata was inspected and a read-only replay recognized the operator and rejected the current unrelated instruction. Substituting a synthetic Dark launch verified the metadata shape. No live authenticated launch, session handoff or external delivery was performed. The Python adapter was tested with a simulated host. T3 CLI message summaries omit provenance and are unsupported. The workspace and linked skill documentation describe these limits. No budget or cost figures were available.

## Rollback

Stop any active automated runs in the parent, reconcile outstanding intents and restore the previous Standard-only contract and guides. Retain the run records. No Retro Gate change or automatic promotion.
