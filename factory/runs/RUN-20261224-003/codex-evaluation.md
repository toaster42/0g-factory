# Codex evaluation for SPEC-013

Windows PowerShell 5.1, Python 3.12.10, Codex CLI 0.180.0 and Antigravity CLI 1.6.4. Parent [approval](gate1-approved.json) and [task graph](task-graph.json). The Factory branch started at 9731b55.

## Installation and host evidence

| Capability | Observed effect | Coverage and fallback |
|---|---|---|
| Windows CLI discovery | The prompt inventory from a new process in a trusted GlidePad clone contained each of the eight Factory skills once. The reported root was the existing user skill directory. | With the eight user junctions temporarily moved, a fresh process saw zero before setup, eight repository skills after setup and zero after removal. Restored and verified all eight user targets. Confirm source paths manually. |
| Clean project setup | Installed eight project junctions into a fresh local clone with spaces in its path. Ran intake validation against SPEC-012 and detected PowerShell and Python via the linked helper scripts. Hook setup reported unverified trust. Uninstall preserved the initial Git status. | The process-local empty CODEX_HOME, HOME and USERPROFILE did not remove the eight global entries from the CLI baseline. This first attempt motivated the separate isolation check. See [lesson](../../lessons/raw/20261224-205029-3fb7b2-codex-windows-shared-skills.json). |
| T3 Code | Eight skills visible in the current Codex thread. Used the intake validator and checked the real approved run. Incomplete review returned blocked. | Explicit helper calls only. Fresh thread discovery and host event enforcement remain unverified. |
| SessionStart | Fixture and live client returned active run context. | Verified on the Windows CLI. Read the active run and graph manually. |
| PreToolUse | Fixture passed Git status through and returned deny for a synthetic push. No publication command was executed. | The live client blocked the local stub. No marker was created. Manually review every release operation and uncovered tool, including MCP. |
| PostToolUse | Fixture wrote an audit event without the synthetic command sentinel. | One live audit row omitted the sentinel. Review the full Git diff and record tool failures manually. |
| Stop | Fixture returned block for an incomplete run. Explicit review rejects missing evidence. | The live client blocked the first stop and allowed the follow-up. Explicitly check QA and wait for the human decision. |
| Recovery | Separate processes checkpointed a task, skipped it on resume, rejected spec drift and conflicting edits, and produced a fixture packet only after validation. | No live crash or quota recovery tested. Reconcile changes before resuming. |

## Offline verification

- `powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File tests/run_all_tests.ps1` exited 0 on Windows. The POSIX installer lifecycle was skipped by the existing suite.
- `python -B tests/test_workflows.py` and `python -B tests/test_cross_platform.py` both exited 0. Python 3 is installed as python here.
- `python -B -m unittest discover -s tests -p "test_codex*.py"` covers seven tests. Before implementation, the installer module was absent and all three runtime tests failed. The missing audit case subsequently produced an incorrect gate2_pending decision before the explicit audit check was added.
- [Installer fixtures](../../../tests/test_codex.py) cover missing CLI, shared links, duplicate paths, existing hooks, rollback, changed config and removal. [Runtime fixtures](../../../tests/test_codex_run.py) cover mismatched and missing approvals, drift, resume, malformed commands, receipts and safe event translation.

## External trial protocol

[Approved brief](glidepad-trial.md) with [Codex receipt](codex-gate1.json) and [Antigravity receipt](agy-gate1.json). Two standalone local clones with origin removed, based on GlidePad 95a7b775df6fb5b274922eeaa952ab66c981c16d. The [seed](seed.patch) is an intentional rounding fault. Both production diffs before the fix matched SHA-256 380ff630687c5637975246b7437812b37b08051c5a0340eec91779fb45ab68c8. Neither arm could publish through a configured remote.

Both arms received the same sequential task brief, two-file product scope, 30-minute budget and one remediation round. Use the [independent Java check](CheckLayout.java) against compiled classes for all four boundary cases. Differences in model, client controls, Gradle cache state and manual steps preclude a performance comparison. Cost and active human time were unavailable. Keep these runs outside the 18-run pilot.

The initial untrusted headless attempts failed before task execution. Antigravity could not prompt for command access (59 s). Codex rejected every command (30 s). After explicit user trust for only the two disposable folders, Codex exec still reported read-only with on-request approval and failed again (36 s). Resuming interactively enabled per-command approvals. Antigravity ran interactively with one-time Gradle confirmation. No blanket approvals were selected.

## Paired results

| Observation | Codex CLI | Antigravity CLI |
|---|---|---|
| Model reported by the client | GPT-6.3 Astra | Gemini Hydrogen medium |
| Active trial window, including operator retry | About 21 minutes | About 21 minutes |
| New regression failed before fix | [JUnit failure](traces/codex-red.json) | [JUnit failure](traces/agy-red.json) |
| Remaining product diff against unseeded HEAD | [8 test lines added](traces/codex-test.patch) | [23 test lines added](traces/agy-test.patch) |
| Full unit suite and independent boundary checks | [76/76 and 4/4](traces/codex-green.json) | [76/76 and 4/4](traces/agy-green.json) |
| Initial debug build | Exit 1, signing input absent | Exit 1, signing input absent |
| Operator verification after one retry | [3/3 criteria, build exit 0](traces/codex-operator-verification.json) | [3/3 criteria, build exit 0](traces/agy-operator-verification.json) |

The trusted sessions started around 20:54 UTC. Operator builds completed by 21:15 UTC. Exclude the earlier blocked launches and wait for trust approval from these approximate windows. The overlapping builds shared a machine and Gradle cache. Codex required interactive resume and repeated single-command confirmations for reads, edits, tests and handoff. Antigravity needed a continuation prompt and two Gradle confirmations. The operator supplied one signing intervention per clone.

Both initially reported a hold. The clones lacked the ignored debug keystore. Without changing product files or copying credentials, the operator generated a fresh short-lived Android debug key per clone, retried the offline debug build once and confirmed both APKs existed. Both keys were then removed. The original handoffs remain unchanged. The subsequent operator receipts passed the Factory validator. No release was requested or performed.

Both production files matched the unseeded commit after repair. Git diff checks passed. No failures remained in the observed tests. The independent check saw two failures before each fix and none afterward. Time and outcome data from one seeded repair do not establish a general advantage.

## Qualification decision

**Codex CLI — supervised only.** A fresh read-only intake prompt in the trusted clone returned a question about the intended layout change and exited 0. Shared discovery and the external repair worked. The operator must verify paths, review commands, inspect the diff, run QA and enforce both human gates. All four hooks ran in a separate live check after the PowerShell launch fix. Headless approvals and tools outside the tested paths still require supervision.

**T3 Code — blocked for pilot use.** This session ran the real checkpoint helper, resumed with only T3 outstanding and rejected premature review. A fresh T3 thread and a complete T3 external task were outside the observed evidence. Use only the documented smoke results.

## Final verification

The [live evidence](traces/live-verification.json) records the isolated inventory and four Windows host events. A clean GlidePad clone reached its first intake question with shared skills and returned to a clean Git status after removal. A separate trusted trial clone exercised project-only discovery, the intake prompt and both helpers. Only the eight shared Factory junctions were isolated. Other user settings remained intact.

The original generated hook command failed before Python started. A PowerShell invocation regression test reproduced the parser error. The corrected installer added the Windows call operator and the live retest used the regenerated configuration. The reviewed hook hashes were trusted for that process only. All project registrations were removed. No approval settings were relaxed.

T3 smoke coverage is limited to explicit checks because the current session did not load the disposable CLI project's hook configuration. Treat each T3 hook as unverified. Review commands and run the validators manually. The broader T3 trial is outside SPEC-013.
