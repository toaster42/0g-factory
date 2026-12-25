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

The first check can report missing skills. Check mode is read-only. Its exit code is nonzero for conflicts, missing prerequisites or unverified hook trust. The installer links nine skills to this checkout and records ownership in `.codex/0g-factory.json`. Keep the checkout in place. Matching shared links are reused. Inspect each reported source before resolving duplicates. Never commit machine-specific links or registration files.

In a **fresh** CLI session check the skill list and source paths. Try this prompt.

> Use $factory-intake and $factory-stack-detect to summarize this project and ask me which change to specify. Stop before writing files.

Repeat in a new T3 Code thread with Codex selected. Host discovery, project trust and permission prompts can differ. A skills-ready result checks paths only. A client may still resolve global skills even with a temporary CODEX_HOME. If a command is denied, review the workspace and client permission prompt interactively. Leave approvals and sandboxing enabled.

## Optional hooks

Run `& $setup -TargetProject $project -EnableHooks` to create a project hook file. Review the file and referenced Python scripts before considering project and hook trust in Codex. Existing foreign registrations are preserved. The installer never accepts a trust prompt. Use the [Codex hook documentation](https://developers.openai.com/codex/hooks/) to inspect active registrations. Static checks always report hook trust as unverified.

SessionStart supplies run context. PreToolUse checks Bash and apply_patch with Factory policy. A decision requiring confirmation becomes a denial. Ask the human to review any blocked action outside the agent. PostToolUse records metadata in an existing Factory ledger. Stop can request another turn when evidence is incomplete. Repeated Stop calls are allowed to finish to avoid loops. MCP calls, indirect shell edits, unrecognized tools and hosts without verified hooks require manual review. Hooks alone cannot certify a release.

All four events were observed with Codex CLI 0.180.0 on Windows PowerShell. Review the four project commands in `/hooks` before enabling them. The installer uses PowerShell's call operator to launch the quoted Python path. Run the phase commands from the owning Codex session so its thread ID is available. When running manually in another shell, use explicit QA and review checks because Stop may not identify the run owner.

## Per-run approvals

Standard is the default. The authenticated T3 parent can run Dim and Dark in the active Git project, including projects outside the Factory checkout. Standalone runs keep human approvals. An unavailable or denied operation blocks that step. Resolve access on the original host. Keep existing protections and the human Retro Gate in place.

| Launch instruction | Full release | Build only |
| --- | ---: | ---: |
| Run SPEC-016 in Standard mode. | 2 | 1 |
| Run SPEC-016 in Dim mode. | 1 | 0 |
| Run SPEC-016 in Dark mode, merge factory/spec-016 into main. | 0 | 0 |

The columns count Factory approval prompts for each mode under two delivery plans. The [local policy fixture](../tests/test_approvals.py) used simulated operator events. The [disposable forge](../tests/test_delivery.py) exercised interrupted releases. No live publication was tested. Host permission prompts, required reviews and questions about the product are separate.

Only the authenticated operator can select a mode for the current run, in chat or through `approval_mode` (`standard`, `dim` or `dark`). Conflicting or unknown choices require clarification. A roadmap, child agent or previous run cannot grant authority. Existing runs keep their original policy. Confirm the run ID, mode, outcome, delivery targets and remaining decisions in the launch summary.

Without requested delivery, work ends at the local packet. For delivery, specify where to stop after pushing the feature branch, opening a PR, merging, tagging or publishing release notes. Standard and Dim use one Gate 2 decision for the exact steps and targets in the packet. A material packet change requires a fresh decision. Dark stays within the scope selected at launch. Package publication and production deployment require separate authorization.

**Clarification in every mode.** For “Improve exports”, the parent checks the roadmap and linked spec first. If the goal is still unclear, it asks which problem to solve. An answer of “speed” may still need a measurable target. The run keeps the question in `awaiting_clarification` until you answer, even across restarts. The same rule applies to new ambiguity during implementation. A scope answer leaves delivery authority unchanged.

### Authenticated T3 parent

Use a direct message in the original T3 web or mobile conversation. The parent checks the current thread, active user turn, GitHub origin and workspace before trusting a launch. Use `Run SPEC-016 in Dim mode` for local work. To request delivery, append `, push factory/spec-016 into main`, `, pr factory/spec-016 into main` or `, merge factory/spec-016 into main`. The verb sets the final milestone. The native parser accepts numbered specs only. Clarify roadmap requests first. Unrecognized instructions cannot authorize delivery.

For a human gate, review the displayed artifact and targets and reply **Approved** directly to its prompt. The parent binds the reply to the displayed digest. A changed artifact needs a new decision. Send **Stop** in the same thread to revoke. Start a new run to change the authorized scope.

The [Python adapter](../scripts/codex/t3_host.py) is for a trusted parent with a bound MCP client session. It does not log in or configure T3. A skill link alone cannot connect the Python process to a live session. Use the adapter from the trusted Factory installation and pass the target project root. Local builds work without a GitHub remote. Remote delivery requires the current GitHub project identity and a matching origin with exactly one fetch and one push destination. The adapter checks both on each decision. It rejects child threads, forwarded decisions, unrelated worktrees and incomplete history. A host must also supply the existing verified delivery transport before any remote write. With a capable transport the explicit suffixes are `, tag factory/spec-016 into main as v1.2.3` or `, release factory/spec-016 into main as v1.2.3 notes <sha256>` with the full approved notes digest. An unavailable operation stays blocked.

### Host support and recovery

The standalone Python and PowerShell path retains human gates. Policy runs require the authenticated parent. T3 Code exposes PR creation, inspection, watch and merge operations in the evaluated session. No dedicated native tag or release operation was available. Check capabilities again at launch and resume. A tool listing alone cannot establish unattended delivery support.

1. **Stop** by revoking the run ID in the original host. This stops subsequent protected actions. Previously completed steps remain in place.
2. **Resume** an interrupted run with the same ID, repository, branch and targets in its parent host. The parent rechecks authority, budget, the packet and fresh QA for the exact revision. Editing `run-policy.json` or a gate record cannot grant permission.
3. **Reconcile** each intent in `delivery.json` against the remote before retrying. Reuse the matching PR. Wait for required checks and reviews. A changed head needs fresh verification. For a manual merge, confirm the resulting commit and content before tagging. Stop on a mismatched merge or tag.
4. **Verify publication** separately. Check the release URL, tag, target commit and approved notes before reporting success.

## Discovery and verification

These checks apply in Standard, Dim and Dark. A mode changes who can authorize a gate. Every mode still requires clear product choices, independent review, fresh QA and compliance with host permissions and budgets.

1. Check the glossary and architectural decisions before introducing new terms. For example, does restoring a deleted draft also restore its published copy? Record the answer, scenario, decision and acceptance criterion in `factory/knowledge/GLOSSARY.md`. Ask the operator whenever existing definitions conflict.
2. For an uncertain interaction, use [factory-prototype](../.agents/plugins/0g-factory/skills/factory-prototype/SKILL.md). Compare two or three isolated mock-data variants. Start with storyboards unless a scoped discovery plan has a recorded Gate 1 decision covering executable work. Link `prototype.json` to the spec, including the choice, reasons for rejecting alternatives and affected criteria. Rebuild selected behavior independently.
3. Give each new task a `context` object with the approved `specSha256`, scope `exclusions` and arrays for `contracts`, `terminology`, `decisions` and `lessons`. Each reference has a repository-relative `path` and raw-byte `sha256`. Use empty arrays where appropriate. The runner checks inputs before dispatch and resume. Restore stale inputs or replan under fresh authority. Legacy graphs can omit context.
4. To block new lint findings, commit a reviewed `factory/config/lint-baseline.json` before launch. An example baseline is `[{"rule":"no-cast","path":"src/app.ts","identity":"parseOrder/userId"}]`. Generate a report in the same format from the project linter. Run the [capture and check commands](../.agents/plugins/0g-factory/skills/factory-qa-gate/SKILL.md) after each change. Even one new identity fails when totals fall. After accepting the cleanup, explicitly run `quality.py accept <run-id>` on that checkout to tighten the baseline in a separate change.
5. Independent reviewers classify redundant narration, unclear code, architectural decisions, external constraints, workarounds and API documentation. Identify the affected line, reason and proposed change. Keep useful explanations and directives.
6. Optionally append redacted observations to `factory/lessons/feedback.jsonl`. Use a stable source ID and actor alias. [Feedback examples](../.agents/plugins/0g-factory/skills/retro-synthesizer/SKILL.md#human-feedback-optional) cover preferences and verified findings. Cite a local trace for defects and manual fixes. Preferences stay outside promotion counts. A human approves all promotions.

### Ordered pull requests

Use `Run SPEC-016 in Dark mode, pr stack feat/core,feat/ui into main`, substituting Standard or Dim as needed. This requests pushes and PR creation from core into main and UI into core. It does not authorize merges, activation or publication. A normal PR request retains its single target.

Before review, prepare [stack-plan.json](../.agents/plugins/0g-factory/skills/factory-release/references/stack.md) in the run directory with exact commits, dependencies, risk, evidence, rollback and activation for every layer. Review irreversible steps first. Standard and Dim require a human decision on the exact packet. Dark rechecks the authenticated launch and current evidence before every write. If the transport cannot guard the entire stack, stop. Preserve per-layer journals after interruption and reconcile remote state in order. Stop on drift or revocation. Only local fixtures have qualified this flow.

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
