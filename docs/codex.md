# Codex on Windows

**Experimental.** Use the Windows CLI interactively with supervision. T3 Code can run independent tasks in parallel. A shared-checkout smoke test passed. Isolated worktrees remain unqualified. Keep a human in charge of approval, command review, QA and release. See the [qualification report](../factory/runs/RUN-20261224-003/codex-evaluation.md).

In the GlidePad trial, headless Codex rejected command approval requests even after workspace trust was granted. Interactive resume with one-time command approvals worked. Before testing an Android clone, check that its debug signing prerequisites are available. Use a disposable development key where appropriate. Never copy production credentials.

## Install and inspect

Use Git, Windows PowerShell 5.1+, Python 3.8+ on PATH as `python`, and an authenticated Codex CLI. From a clean Factory checkout run the following commands with your existing project root.

```powershell
$project = 'C:\Projects\MyApp'
$factory = (Get-Location).Path
$setup = Join-Path $factory 'scripts/install-codex.ps1'
$run = Join-Path $factory 'scripts/codex/run.py'
& $setup -TargetProject $project -Check
& $setup -TargetProject $project
& $setup -TargetProject $project -Check
Set-Location $project
codex
```

The first check can report missing skills. Check mode is read-only. Its exit code is nonzero for conflicts, missing prerequisites or unverified hook trust. The installer links eight skills to this checkout and records ownership in `.codex/0g-factory.json`. Keep the checkout in place. Matching shared links are reused. Inspect each reported source before resolving duplicates. Never commit machine-specific links or registration files.

In a **fresh** CLI session check the skill list and source paths. Try this prompt.

> Use $factory-intake and $factory-stack-detect to summarize this project and ask me which change to specify. Stop before writing files.

Repeat in a new T3 Code thread with Codex selected. Host discovery, project trust and permission prompts can differ. A skills-ready result checks paths only. A client may still resolve global skills even with a temporary CODEX_HOME. If a command is denied, review the workspace and client permission prompt interactively. Leave approvals and sandboxing enabled.

## Optional hooks

Run `& $setup -TargetProject $project -EnableHooks` to create a project hook file. Review the file and referenced Python scripts before considering project and hook trust in Codex. Existing foreign registrations are preserved. The installer never accepts a trust prompt. Use the [Codex hook documentation](https://developers.openai.com/codex/hooks/) to inspect active registrations. Static checks always report hook trust as unverified.

SessionStart supplies run context. PreToolUse checks Bash and apply_patch with Factory policy. A decision requiring confirmation becomes a denial. Ask the human to review any blocked action outside the agent. PostToolUse records metadata in an existing Factory ledger. Stop can request another turn when evidence is incomplete. Repeated Stop calls are allowed to finish to avoid loops. MCP calls, indirect shell edits, unrecognized tools and hosts without verified hooks require manual review. Hooks alone cannot certify a release.

All four events were observed with Codex CLI 0.180.0 on Windows PowerShell. Review the four project commands in `/hooks` before enabling them. The installer uses PowerShell's call operator to launch the quoted Python path. Run the phase commands from the owning Codex session so its thread ID is available. When running manually in another shell, use explicit QA and review checks because Stop may not identify the run owner.

## Sequential run

Work from the target Git root. Use the installed intake skill to write the spec and record **explicit human Gate 1 approval**. Prepare a separate plan JSON using the [task graph schema](../factory/templates/task-graph.schema.json) with the detected stack commands, ordered waves, unique task IDs, owned paths and all acceptance criteria. Keep the plan outside the product diff. Use the actual approved run ID and task IDs below.

```powershell
$id = 'RUN-20261224-004'
python -B $run start $id C:\Plans\plan.json
python -B $run checkpoint $id T1 'Focused test passed, see traces/T1.log'
python -B $run resume $id
python -B $run review $id
```

Run each command separately. Stop on any nonzero exit code. Start before implementation. Complete tasks in order, recording actual evidence after each. Resume in a fresh session with the same checkout and scripts. Follow the remaining list. If the base, approved spec or working files differ, inspect the diff and reconcile it with the last checkpoint without deleting work. Keep HEAD fixed through review.

Before review, run the stack commands, inspect the complete diff including new files, perform independent QA and record test changes in `traces/test-diff-audit.json` under the run directory. Use the QA skill to prepare `verification-passed.json` with the exact command strings, exit codes, criterion evidence and test oracles. The helper validates existing evidence. It cannot establish the truth of a claimed test result. Inspect the generated release packet and add the walkthrough, risks and rollback details before presenting it. Wait for human Gate 2 approval. No helper publishes changes.

## T3 Code waves

The Factory orchestrator checks the active session and available tools even when the stack detector has no thread marker. A nonempty thread marker yields `hostHint=t3_code`. An inherited marker alone cannot enable parallel work. Outside T3 the usual engine selection applies. A denied or unavailable capability, explicit serial mode or a single task keeps the sequential path. The parent reports the reason and honors permission denials.

After Gate 1, the agent runs the [T3 playbook](../.agents/plugins/0g-factory/skills/factory-orchestrator/references/t3-code.md) from the same Factory checkout. It uses native agents for independent work, verifies ownership and checkpoints in order. The Python helper records agent decisions and cannot launch host tools from a shell. Inspect `python -B $run wave $id status` after interruption. Reconcile child references before retrying. Stop on an unknown launch outcome or merge conflict. Review and QA must both pass on the integrated snapshot.

On December 24, 2026 the [live fixture](../factory/runs/RUN-20261224-004/traces/live-t3.json) ran two native builders concurrently, blocked early integration, combined both inputs and passed separate review and QA. Offline tests cover denied tools, conflicts, cancellation and resume. Isolated delegation and full external project runs remain unqualified.

## Remove

Run `& $setup -TargetProject $project -Uninstall`, then restart Codex. Review any reported preserved entries manually. Shared links, modified files and pre-existing registrations remain. Review host trust separately. Other platforms remain unqualified.
