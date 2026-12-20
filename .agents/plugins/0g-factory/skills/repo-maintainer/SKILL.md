---
name: repo-maintainer
description: >-
  Use when handling routine git and GitHub (gh) maintenance such as .gitignore
  hygiene, branch creation/cleanup, rebases, empty-repo bootstrap, PR creation
  or retargeting, CI status checks, or requesting a human-minted single-use
  elevation grant for push_main, pr_merge, or reset_hard. Don't use for
  implementing product features (use factory-orchestrator), running QA
  verification (use factory-qa-gate), or authoring Gate 2 release packets (use
  factory-release).
---

# Repo Maintainer

Handle routine git and GitHub (`gh`) repository hygiene safely while honoring `pre_tool_safety` and Gate 2 human controls.

## Routine Operations (No Elevation Needed)

1. **Inspect state first**: Run `git status --short`, `git branch -vv`, `git remote -v`, and `git log -n 5 --oneline` before mutating refs or remotes.
2. **Hygiene & branching**: Maintain `.gitignore` rules (exclude secrets, build outputs, caches, and large model/data artifacts), create/rename feature branches, commit cleanly staged paths, rebase feature branches, prune merged local branches, and inspect PR/CI state via `gh pr view`, `gh pr checks`, and `gh pr edit`.
3. **Feature-branch delivery**: Push feature branches (`git push -u origin <branch>`) and open PRs (`gh pr create`) only when requested or Gate 2 approved (`pre_tool_safety` prompts `force_ask`).
4. **Empty-repo bootstrap**: When a remote has no default branch yet, push the initial feature branch first and offer to request a human-minted `push_main` grant pinned to the exact commit SHA.

## Elevated Actions (Option B — Human-Minted Grants Only)

Three recoverable actions are hard-denied by `pre_tool_safety` unless backed by a short-lived, single-use, human-minted grant stored **outside the workspace**:

| Action | Example Command | Pinned Scope |
| :--- | :--- | :--- |
| `push_main` | `git push -u origin <40-char-sha>:main` | `repoPath`, `targetBranch` (`main`/`master`), exact 40-char `targetSha` |
| `pr_merge` | `gh pr merge 12 --squash` | `repoPath`, exact positive integer `targetPr` (no `--admin`/`--auto`) |
| `reset_hard` | `git reset --hard <sha>` | `repoPath`, exact 40-char `targetSha` |

**Hard rules**:
- **Never** invoke `grant_repo_elevation.ps1` / `grant_repo_elevation.py` yourself, and **never** read or write files inside the grants directory (`0g-factory/grants`). `pre_tool_safety` unconditionally hard-denies self-minting, grants-dir writes, PowerShell encoded commands, and non-inspection shell access to the grants directory.
- **Prefer literal 40-char SHAs** (`git push -u origin <sha>:main`, `git reset --hard <sha>`) over mutable refs like `HEAD` or `main` to avoid ref-movement races between verification and execution.
- **Never** chain, pipe, or inject extra shell syntax (`;`, `&&`, `||`, `|`, backticks, `$(...)`, redirections) in an elevated command — run the single exact git/`gh` command only.
- **Never** request elevation for permanently non-grantable commands (`git push --force` without lease, `git clean -fdx`, destructive root deletes, piped remote scripts).

### Requesting an Elevation Grant from the Human

Provide the exact single-line command for the human to run in their own terminal:

```powershell
# Windows (PowerShell)
powershell -NoProfile -ExecutionPolicy Bypass -File "<plugin-root>/skills/repo-maintainer/scripts/grant_repo_elevation.ps1" -Action push_main -RepoPath "<abs-repo-path>" -TargetBranch main -TargetRef "<sha-or-ref>" -Reason "<short reason>"
```

```bash
# macOS / Linux
python3 "<plugin-root>/skills/repo-maintainer/scripts/grant_repo_elevation.py" --action push_main --repo-path "<abs-repo-path>" --target-branch main --target-ref "<sha-or-ref>" --reason "<short reason>"
```

Default options: `TTL = 15 min` (hard max `60 min`), `ConfirmMode = force_ask` (human confirms the matched command in UI; pass `allow` only if the human explicitly wants unattended execution for that exact pinned command). List or revoke active grants with `-List` / `--list` and `-Revoke <grantId>` / `--revoke <grantId>`.

Wait for the human to confirm the grant is minted before running the single pinned command.

## Validation

Confirm `git status --short` is clean of stray artifacts, branch ancestry matches intent (`git log -n 3 --oneline --decorate`), and no elevated action was chained or retried outside its single-use grant.
