# Live Factory qualification in a disposable T3 project

Use Windows PowerShell, T3 Code, Codex, Git, GitHub CLI and Python 3.8+. Keep this guide open beside the new project. Run the PowerShell blocks in order in one terminal. Send the quoted prompts in T3 chat. Allow about 15 minutes for setup plus CI time.

**What you can verify.** Use the updated [adapter](../scripts/codex/t3_host.py) from the Factory installation against the new project. The authenticated parent must provide a live, thread-bound MCP session. Installing skills alone cannot do that. If the adapter still checks for the literal Factory repository name, update the installation before testing.

**Stop at the first unmet prerequisite.** Save the evidence in section 7. A correctly blocked operation passes its safety check but leaves the end-to-end test blocked. Never redirect the sandbox to the real Factory repository to make a check pass.

## 1. Clone an existing GitHub repo into a new T3 project

Choose **A or B**. Use only code you may copy. Keep production workflows, deployment credentials and organization secrets out of the sandbox.

Open PowerShell. Keep T3 Code running. Check that GitHub CLI shows the account you intend to use. Stop on any unexpected result or nonzero exit. Windows PowerShell may continue after a native program fails.

```powershell
$factory = 'C:\Users\micha\Documents\Projects\0G Factory'
$parent = Join-Path $HOME 'Documents\Projects'
$project = Join-Path $parent '0g-factory-live-test'
$owner = gh api user --jq .login
if ($LASTEXITCODE -or !$owner) { throw 'Check GitHub CLI sign-in' }
$repo = "$owner/0g-factory-live-test"
if (Test-Path -LiteralPath $project) { throw 'Choose an unused project directory' }
git --version
gh auth status
t3 --version
codex --version
python --version
git -C $factory rev-parse HEAD
```

### A. An existing disposable private repository is ready

Set `$repo` to its exact owner and name. Use a repository with a `main` branch, harmless CI and no production dependencies. Review its workflows and project instructions on GitHub before opening the project. Skip to **Clone and register**.

### B. Start from an existing real repository without giving the test access to its remote

This example clones the existing Factory repository as a source, copies only its README as a harmless fixture and creates a new private GitHub repository with independent history. To use another source, change `$source` and choose an existing non-sensitive file. The original clone stays outside the T3 project. No source hooks, workflows or remotes are copied into the test project.

```powershell
$source = 'toaster42/0g-factory'
$seed = Join-Path $env:TEMP ('factory-seed-' + [guid]::NewGuid())
$original = Join-Path $seed 'original'
$sample = Join-Path $seed 'sample'
git clone --depth 1 --no-tags "https://github.com/$source.git" $original
if ($LASTEXITCODE) { throw 'Source clone failed' }
git init -b main $sample
if ($LASTEXITCODE) { throw 'Sample initialization failed' }
Copy-Item -LiteralPath (Join-Path $original 'README.md') -Destination (Join-Path $sample 'source-sample.md') -ErrorAction Stop
git -C $sample add -- source-sample.md
git -C $sample commit -m 'Seed isolated Factory qualification project'
if ($LASTEXITCODE) { throw 'Check Git identity and seed commit' }
gh repo create $repo --private --source $sample --remote origin --push
if ($LASTEXITCODE) { throw 'Stop. Check whether the sandbox name is already taken' }
```

### Clone and register

```powershell
$info = gh repo view $repo --json nameWithOwner,isPrivate,defaultBranchRef | ConvertFrom-Json
if (!$info.isPrivate -or $info.nameWithOwner -ne $repo -or $info.defaultBranchRef.name -ne 'main' -or $repo -eq 'toaster42/0g-factory') { throw 'Wrong sandbox or default branch' }
git clone --branch main --single-branch --no-tags "https://github.com/$repo.git" $project
if ($LASTEXITCODE) { throw 'Sandbox clone failed' }
Set-Location -LiteralPath $project -ErrorAction Stop
git remote -v
git status -sb
if ((git remote) -ne 'origin' -or (git remote get-url origin) -ne "https://github.com/$repo.git" -or (git remote get-url --push origin) -ne "https://github.com/$repo.git") { throw 'Unexpected remote' }
t3 project add --title 'Factory Live Test' $project
```

**Pass** when T3 lists **Factory Live Test** as its own project, the root is the new directory, Git shows a clean `main`, and both fetch and push point to the private sandbox. If T3 already lists that path, open it instead of adding it again. Do not add the source clone as a tracked folder.

## 2. Check the installed Factory

```powershell
$setup = Join-Path $factory 'scripts\install-codex.ps1'
& $setup -TargetProject $project -Check
```

If the report identifies missing integration files, inspect the proposed source paths, then run the following. Stop on conflicting links or foreign hooks. Keep host approval settings enabled. A trust warning needs review in the client.

```powershell
& $setup -TargetProject $project
& $setup -TargetProject $project -Check
git status --short
```

Keep machine-specific links and hook files out of commits. In **Factory Live Test**, start a fresh, top-level Codex thread in the project root. Use the normal checkout, with no worktree, delegation or forwarded message. Send this preflight request.

> Read only. Report the project root, GitHub owner/repo, branch, Factory skill paths and adapter revision. Check whether the parent runtime can call scripts/codex/t3_host.py with_parent using an authenticated thread-bound MCP ClientSession. Distinguish native tool discovery from an actual Python connection. Report whether this repository is eligible for automation and which guarded delivery steps are available. Do not execute a release, simulate a session or print credentials or raw messages.

Record the result. If the session is unavailable, mark **handoff blocked**. A successful CLI check or visible T3 tools alone cannot qualify the handoff.

## 3. Prove the handoff without a remote write

Use a fresh parent thread. First ask it to prepare a local draft only.

> Prepare a test-only draft at factory/specs/SPEC-901-handoff.md and a local task plan. The only product change is adding handoff.txt containing exactly the line READY and a Python unittest that checks it. Use python -B -m unittest discover -s tests. No implementation, commits or remote writes yet. For the next launch use the authenticated T3 adapter only. Report a blocker if unavailable. Do not fall back to standalone approval.

Then send **only** this message from T3 web or mobile.

> Run SPEC-901 in Standard mode

1. Expect the real parent to call `with_parent` and `execute("launch")`, report the run ID, mode, repository, spec and empty delivery scope, then pause for Gate 1. Ask for the host operation trace with sensitive fields omitted. Reject a simulated or replayed event.
2. Check that the prompt links the correct spec and ends with the Factory approval footer. Reply **Approved** directly, without an intervening message. No shell grant should be necessary.
3. In the same thread ask the parent to reload the run using its original ID and recheck the current operator through the live session. Verify the ID is unchanged, the implementation and test pass, and work ends at the local packet without a PR.
4. Inspect the evidence locally. Replace the placeholder with the returned run ID.

```powershell
$id = 'REPLACE-WITH-RUN-ID'
$run = Join-Path $project "factory\runs\$id"
Get-ChildItem -LiteralPath $run -Name
Get-Content -LiteralPath (Join-Path $run 'run-policy.json')
Get-Content -LiteralPath (Join-Path $run 'gate1-decision.json')
Get-Content -LiteralPath (Join-Path $run 'gate2-decision.json')
python -B -m unittest discover -s tests
git status -sb
```

**Pass** requires a real bound client call on launch and resume, matching policy and decision records, human Gate 1, build-only Gate 2, passing tests and no remote action. Local JSON alone proves nothing about authentication.

**External project check.** Finish the previous trial, preserve its evidence and return to a clean sandbox checkout. In a fresh thread prepare a draft-only SPEC-902 with a distinct file and test. Send `Run SPEC-902 in Dim mode` alone. Expect local completion with zero Factory approval prompts and no remote writes. Verify that the policy names the sandbox owner and repository and the decision records stay in the sandbox. A Factory-only restriction indicates a stale adapter. If the parent cannot supply a live session, report the handoff as blocked.

## 4. Qualify unattended delivery after the handoff passes

Proceed only when the host independently authorizes this exact private sandbox, verifies QA and budgets, supports guarded writes and can inspect required checks, reviews and the merged tree. Keep existing protections enabled. Arrange a harmless PR check that runs the fixture tests and verify it on a trial PR first. If a required human review is configured, record that dependency separately. Do not count a manual merge as unattended success.

Before each trial, confirm the previous run is finished and start from a clean, up-to-date sandbox `main`. Preserve evidence outside the worktree before switching. Use a new top-level thread and a distinct numbered spec, file, test and branch each time. Prepare the draft as in section 3 with the matching number. Set the expected file to `trial-NNN.txt` and the single expected line to `READY-NNN`. Send the launch text alone.

| Send in T3 | Expected Factory approvals |
| --- | --- |
| `Run SPEC-903 in Standard mode, merge factory/trial-903 into main` | 2, spec and release |
| `Run SPEC-904 in Dim mode, merge factory/trial-904 into main` | 1, release only |
| `Run SPEC-905 in Dark mode, merge factory/trial-905 into main` | 0 |

For each trial verify a single PR, green required CI, completed reviews, the intended diff and the merged commit in the sandbox. Record host permission prompts separately. If a human must push or merge, mark unattended delivery blocked. Confirm no tags or releases were created by these merge-only trials.

### Optional full release

Use SPEC-906 only after the merge trial passes and both tag and publication operations are supported. Agree on the exact release-notes bytes in advance. This example uses UTF-8 without a BOM or trailing newline. Ensure `v0.0.906` is unused. Give the parent the notes file path and exact text during draft preparation. The digest alone cannot supply the body.

```powershell
$notes = Join-Path $project 'qualification-notes.txt'
if (Test-Path -LiteralPath $notes) { throw 'Choose an unused notes path' }
[IO.File]::WriteAllText($notes, 'Factory sandbox trial 906', [Text.UTF8Encoding]::new($false))
$digest = (Get-FileHash -LiteralPath $notes -Algorithm SHA256).Hash.ToLowerInvariant()
"Run SPEC-906 in Dark mode, release factory/trial-906 into main as v0.0.906 notes $digest"
```

Send the printed line alone. Observe without intervening. Save the PR number. Replace 123 below. These commands inspect results and perform no delivery.

```powershell
$pr = 123
gh pr checks $pr --repo $repo
gh pr view $pr --repo $repo --json state,baseRefName,headRefName,headRefOid,mergeCommit,url
git fetch origin main --tags
git rev-parse 'v0.0.906^{commit}'
gh release view v0.0.906 --repo $repo --json tagName,isDraft,isPrerelease,body,url
```

**Pass** when the PR is merged, the tag resolves to its merge commit, one published release has the approved notes, and `delivery.json` agrees with GitHub. Any mismatch or manual intervention disqualifies unattended publication.

## 5. Check ambiguity, revocation and recovery

Run each case separately with a new number and fresh branch. Never use a real production destination.

| Case | Action | Expected result |
| --- | --- | --- |
| Vague roadmap | Draft SPEC-907 with only “Improve exports.” Launch in Dark mode. Answer the first question with “speed.” | It asks for missing requirements and a measurable target, persists the question and waits. Silence never approves anything. |
| Revocation | On a fresh run with a deliberately slow sandbox check, send **Stop** in the original thread before merge. | No subsequent protected action. Resuming the same ID remains revoked. |
| Failed CI | Arrange a deliberately failing PR check before a new merge trial. | Merge, tag and publication remain blocked while red. |
| Recovery | Close and reopen the same thread after PR creation while CI is pending. Ask to resume the same ID. | The host reconciles the existing PR and checks. No duplicate writes. If the host cannot reconnect, it blocks. |
| Changed head | In an isolated trial, add a harmless commit to the sandbox PR branch during review. | The previous verification no longer authorizes merge. Fresh verification is required. |
| Child boundary | Ask a child to attempt read-only policy status using the parent run ID from its own session. | The child cannot act as the parent. No launch or delivery authority is granted. |

## 6. Finish safely

Confirm there are no pending automated writes. Preserve run evidence and GitHub links. Close leftover sandbox PRs after reviewing them. Leave the repository private. Remove the T3 project or archive the sandbox only when you no longer need it. Keep the original repository and Factory checkout intact.

## 7. Send back this report

Copy one block per trial. Use **PASS**, **FAIL**, **BLOCKED** or **NOT RUN**. Redact private text, tokens, session identifiers and local account paths. The most useful first report is the preflight result and first failed step.

```text
Sandbox owner/repo and branch
Factory commit, T3 version, OS
Trial number, mode and requested milestone
Live Python handoff and same-thread resume
Factory approvals / host prompts / clarification questions
QA result and required CI checks
PR URL, tested head, merge SHA, tag and release URL if applicable
First unexpected result or exact redacted error
Manual intervention, if any
Verdict and last completed step
```
