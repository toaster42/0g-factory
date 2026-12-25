# Gate 2 review for SPEC-015

Awaiting human approval.

Approval mode standard
Delivery scope {"steps": []}
Repository .

Run RUN-20261225-002 from c688daf1705227f88ee959a88142d047081bbbd7
Approved spec factory/specs/SPEC-015-run-approvals.md
Worktree digest 5fac5124f260eb8b15ec6dc78f81c2493b970f888f69591f6211aeb33f319b95

## Completed tasks
- T1 39 tests passed. Local-only, external GitHub and split-remote cases verified.
- T2 Sandbox protocol and public guides reflect verified project routing.

## Verification
See [receipt](verification-passed.json).
- python -B -m unittest discover -s tests -p test_t3*.py (exit 0)
- python -B tests/test_codex_native.py (exit 0)
- python -B tests/test_policy_runner.py (exit 0)
- python -B tests/test_approvals.py (exit 0)
- python -B tests/test_delivery.py (exit 0)
- git diff --check (exit 0)
- AC-1 passed. External GitHub fixtures exercise Standard, Dim and Dark without patching the adapter path.
- AC-2 passed. Existing clarification suite passed.
- AC-3 passed. Host tests recheck identity and revocation.
- AC-4 passed. Simulated MCP handoff and real disposable Git checkout passed. No live remote writes.
- AC-5 passed. Changed push target blocks delivery on status and resume.
- AC-6 passed. Delivery journal regression suite passed.
- AC-7 passed. Independent local repository and GitHub tests, sandbox protocol and public guidance updated.

## Changes
~~~
 M README.md
 M docs/codex.md
 M docs/index.html
 M scripts/codex/t3_host.py
 M tests/test_t3_host.py
?? docs/live-t3-qualification.md
?? factory/runs/RUN-20261225-002/

 README.md                |  2 +-
 docs/codex.md            |  4 ++--
 docs/index.html          |  2 +-
 scripts/codex/t3_host.py | 53 ++++++++++++++++++++++++++++++++++++------------
 tests/test_t3_host.py    | 33 +++++++++++++++++++++++++-----
 5 files changed, 72 insertions(+), 22 deletions(-)

~~~

## Scope and risk

High risk because this change expands eligibility for automated gates. The authenticated T3 parent now binds to the active Git project. Local builds support projects without a remote and forks with split destinations. External delivery requires the verified GitHub origin and a matching single push and fetch destination. Existing host checks and standalone human approvals remain in place.

Independent review identified split-remote and optional metadata handling. Both corrections passed re-review. All 39 focused tests passed using local repositories and simulated host events. Live session handoff and unattended remote delivery remain unqualified. See the [sandbox protocol](../../../docs/live-t3-qualification.md).

The local follow-up leaves PR #41 unchanged. Roll back by restoring the prior adapter and guidance after suspending automated runs.
