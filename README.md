<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-banner-dark.jpg" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-banner.jpg" />
    <img src="docs/assets/hero-banner.jpg" alt="0G FACTORY — Build, Weightlessly" width="100%" />
  </picture>
</p>

# 0G FACTORY

> **Build, Weightlessly.** An automated, stack-agnostic, human-gated **Software Production House** with a built-in **Capture → Synthesize → Promote (Kaizen)** continuous-improvement loop.

**0G FACTORY** pairs structured specifications and multi-stage verification with strict human checkpoints so AI agents can plan, build, review, and test autonomously—without ever shipping unreviewed code, pushing to protected branches, or silently rewriting their own rules.

---

## How It Works (Gated Autonomy)

Every feature or fix follows four explicit checkpoints:

1. **Gate 1 — Spec & Plan Approval (human in Standard)**
   `factory-intake` explores the target codebase, detects its build/test stack, bootstraps `factory/knowledge/ROADMAP.md` from `roadmap.template.md` when missing (e.g. new projects), runs a Roadmap Alignment Check (classifying out-of-roadmap work as `minor_patch` and bumping upcoming planned spec numbers), resolves ambiguities, confirms public doc / project page impact, and drafts `factory/specs/SPEC-NNN-<slug>.md` with numbered acceptance criteria (`AC-1..N`). Implementation waits for the recorded Gate 1 decision.
2. **Autonomous Production Floor**
   - **Architect** decomposes `AC-1..N` into waves with disjoint file ownership (`task-graph.json`).
   - **Builders** implement tasks and write tests (parallel worktree waves or explicit `execution_mode="serial"` with `stateful_builder` in Antigravity for tightly coupled specs, or Single-Agent Sequential Mode for cohesive work and Android Studio Agent Mode).
   - **Adversarial Reviewer & QA** inspect diffs, execute the full stack build/lint/test suite, verify every `AC-N`, and run up to 3 remediation rounds before writing `verification-passed.json` (or `escalation-report.md` if blocked).
   - **Lesson Capture** records non-obvious pitfalls and verified fixes into `factory/lessons/raw/`.
3. **Gate 2 — Release Approval (human in Standard and Dim)**
   `factory-release` audits git status/diffs and compiles `factory/runs/<run-id>/release-packet.md` with **Patch Risk & Blast Radius** grading (`low | medium | high`, where passing CI/tests alone never auto-qualifies `low` risk), a Linear Walkthrough (including rejected alternatives), Spec Delta reconciliation, and public doc-sync checks. Local runs stop at the packet. Delivery requires a current Gate 2 decision and authority for each target.
4. **Kaizen Retro Gate (Human)**
   `retro-synthesizer` mines `factory/lessons/raw/`, checks rules-budget caps, and drafts `factory/proposals/retro-<id>.md` with exact diffs. Rules, skills, and hooks are updated only after you approve a proposal.

---

## Per-run approvals

Standard is the default. The authenticated T3 parent can run Dim and Dark in the active Git project, including projects outside the Factory checkout. Standalone runs keep human approvals. The Retro Gate always requires a human.

| Mode | Full release prompts | Build-only prompts | What you approve |
| --- | ---: | ---: | --- |
| Standard | 2 | 1 | Spec and plan, then any requested delivery |
| Dim | 1 | 0 | Requested delivery |
| Dark | 0 | 0 | Delivery scope is fixed at launch |

These are Factory prompt counts from [local simulations](tests/test_approvals.py). Host permissions, required reviews and clarification questions are separate. Live automated delivery remains unverified.

> Run SPEC-016 in Dim mode.

> Run SPEC-016 in Dark mode, merge factory/spec-016 into main.

The first example stops at the local release packet. In every mode, “Improve exports” needs a specific outcome before work starts. If delivery is interrupted, resume the same run and check the remote state before retrying. To stop further actions, revoke the run in the original host. See [host support and recovery](docs/codex.md#per-run-approvals).

## From discovery to delivery

- Test new terms against concrete scenarios in `factory/knowledge/GLOSSARY.md`. For uncertain interactions, ask `factory-prototype` to compare alternatives. Executable experiments require their own scoped discovery authority. Every mode pauses for material choices.
- Give workers the applicable contracts, glossary, decisions, lessons and scope limits. The runners check pinned files before dispatch and resume. QA can enforce a lint baseline by finding identity. Independent reviewers classify comment changes and preserve useful explanations.
- Request ordered PRs explicitly, for example `Run SPEC-016 in Dark mode, pr stack feat/core,feat/ui into main`. This authorizes only pushes and PR creation on a capable authenticated host. Review irreversible changes first. Keep activation and merge decisions separate.
- Feed redacted human observations into `factory/lessons/feedback.jsonl`. Verified evidence can support a project proposal. Preferences do not count toward promotion.

See the [Codex operator guide](docs/codex.md#discovery-and-verification) for examples, opt-ins and recovery.

## Quick Start

**Codex on Windows (experimental)** — [Install, check and remove the integration](docs/codex.md).
From this checkout run `./scripts/install-codex.ps1 -TargetProject 'C:\Projects\MyApp'`,
then repeat with `-Check`. Review workspace trust and confirm skill discovery in a fresh session.
Use the CLI with supervision. T3 Code can run independent tasks in parallel. A shared-checkout smoke test passed. Isolated worktrees remain unqualified. Keep human review at both gates.

Choose the environment you want to run in:

### Option A: Android Studio (Built-in Gemini Agent Mode)

Use this mode if you want to use **Android Studio’s built-in Gemini Agent Mode** and its separate token allotment (no `agy` CLI required).

#### 1. Link Factory Skills for Android Studio
Android Studio discovers Agent Skills from `~/.agents/skills/` (or `<project>/.agents/skills/`) rather than `.agents/plugins/*/skills/`. Run the installer from the repository root in PowerShell:

```powershell
# Link all 9 0G FACTORY skills into ~/.agents/skills/ (keeps project git trees clean)
.\scripts\install-android-studio.ps1
```

Optional flags:
- `-Mode Copy` — copy skill folders instead of creating NTFS directory junctions.
- `-Scope Project -TargetProject C:\Projects\MyApp` — install into a specific project’s `.agents/skills/` instead of `~/.agents/skills/`.
- `-WhatIf` — preview changes without modifying files.
- `-Uninstall` — remove the linked/copied skills.

#### 2. Open Your Android Project & Configure Permissions
1. Open your Android project directly in Android Studio, so Gradle sync, Kotlin/Compose indexing, Logcat, Compose Previews, and Emulator tools work natively.
   - Copy the 0G FACTORY section into that repo’s root `AGENTS.md` (and preserve its existing rules).
2. Switch Gemini in Android Studio to **Agent Mode**.
3. Keep `git push`, `gh pr`, and destructive shell commands set to **manual confirmation** in Android Studio’s Agent permissions (Android Studio does not execute Antigravity’s `hooks.json`).

#### 3. Run the Factory in Android Studio Chat
Invoke skills in Android Studio chat using `@`:
- `@factory-intake` — explore the codebase and draft `SPEC-NNN` + Gate 1 approval.
- `@factory-orchestrator` — execute an approved spec using **Single-Agent Sequential Mode** ([single-agent-mode.md](.agents/plugins/0g-factory/skills/factory-orchestrator/references/single-agent-mode.md)), running Gradle checks (`.\gradlew.bat :app:assembleDebug`, `.\gradlew.bat :app:testDebugUnitTest`) and writing `verification-passed.json`.
- `@factory-prototype` — compare isolated interaction designs with mock data.
- `@factory-qa-gate` — verify acceptance criteria and build/test evidence.
- `@factory-release` — prepare `release-packet.md` and stop for Gate 2 approval.
- `@record-lesson` / `@retro-synthesizer` — capture lessons and draft Kaizen promotion proposals.

When opened in a standalone repo with `./factory/`, the single-agent playbook resolves `./factory/` as the factory ledger.

---

### Option B: Antigravity (Full Multi-Agent & Hooks Mode)

Use Antigravity App, Antigravity IDE, or `agy` CLI for parallel multi-agent workflows (`run_workflow`, `/swarm`), isolated custom subagents (`invoke_subagent`), and deterministic lifecycle hooks (`hooks.json`).

#### Use Directly in This Repo
Open the `0G FACTORY` repository folder in Antigravity—the bundled plugin under `.agents/plugins/0g-factory/` and root `AGENTS.md` are discovered automatically.

#### Install Globally Across All Antigravity Workspaces

Both installers register the plugin (copying to `~/.gemini/config/plugins/0g-factory/` or linking in `~/.gemini/config/plugins.json`) **and** create direct 1-hop junctions/symlinks for all 9 skills (including `repo-maintainer`) in **both** `~/.gemini/config/skills/` and `~/.agents/skills/` so T3 Code's Antigravity skill picker and new threads discover them reliably. If a legacy `software-factory` entry exists in `~/.gemini/config/plugins.json`, the installer prints a warning so you can remove it and avoid stale link conflicts.

```powershell
# Windows (PowerShell) — standalone copy into ~/.gemini/config/plugins/0g-factory/ + dual 1-hop skill junctions
.\scripts\install-plugin.ps1

# Or link directly to this repo so git pulls update globally + dual 1-hop skill junctions
.\scripts\install-plugin.ps1 -Mode Link

# Uninstall globally (removes plugin copy/entry and 0g-factory skill junctions)
.\scripts\install-plugin.ps1 -Uninstall
```

```bash
# macOS / Linux
./scripts/install-plugin.sh            # Copy + dual 1-hop skill symlinks
./scripts/install-plugin.sh --mode link
./scripts/install-plugin.sh --uninstall
```

#### Bootstrap a Standalone Repo Workspace
```powershell
.\scripts\install.ps1 -Mode Workspace -TargetWorkspace "C:\Projects\MyApp" -InitGit
```

*(Alternative for Android Studio: if you want Antigravity’s full plugin/hooks runtime inside Android Studio using your Antigravity quota, install the `agy` CLI, sign in via `agy acp --login`, and add Antigravity via Android Studio’s **ACP Registry / Bring Your Own Agent** under **Settings > Tools > AI > Agents**.)*

---

## Feature Comparison: Antigravity vs. Android Studio Agent Mode

| Capability | Antigravity | Android Studio Built-in Agent Mode |
| :--- | :--- | :--- |
| `AGENTS.md` rules | Yes | Yes |
| Agent Skills (`SKILL.md` + scripts) | Yes (`.agents/plugins/*/skills/`) | Yes (via `~/.agents/skills/` linked by `install-android-studio.ps1`) |
| Stack auto-detection (`detect_stack.ps1`) | Yes | Yes |
| Gate 1 / Gate 2 / Retro workflows | Enforced by rules + `hooks.json` | Enforced by `AGENTS.md` + skill checklists + IDE permissions |
| Parallel / Serial workflows (`run_workflow`, `/swarm`) | Yes (`ship_feature.py` parallel worktrees or `execution_mode="serial"`, plus `/swarm` for unbound parallelism) | No — uses Single-Agent Sequential Mode |
| Custom subagents (`invoke_subagent`) | Yes (`agents/*.md`) | No — main agent follows role checklists sequentially |

---

## Repository Structure

```text
0g-factory/
├── AGENTS.md                         # Workspace operating contract & human gates
├── README.md                         # This guide
├── docs/                             # GitHub Pages project page & hero assets
├── .agents/plugins/0g-factory/ # Bundled Antigravity plugin (v0.13.0)
│   ├── plugin.json                   # Plugin manifest
│   ├── hooks.json                    # Lifecycle guards (SessionStart, PreToolUse, PostToolUse, Stop)
│   ├── rules/AGENTS.md               # Always-on plugin invariants
│   ├── agents/                       # 8 specialized role prompts (PM, Architect, Builder, Reviewer, QA, Release, Repo Maintainer, Process Improver)
│   ├── skills/                       # 9 progressive skills + PowerShell/Python helper scripts
│   ├── workflows/                    # 5 Python run_workflow orchestrators
│   ├── templates/                    # PRD, tech-spec, roadmap, release-packet, proposal, model-pricing, and JSON schemas
│   └── evals/trigger-suite.json      # Skill routing evaluation suite
├── factory/                          # Shared backlog, run state, and Kaizen ledger
│   ├── specs/                        # SPEC-NNN-<slug>.md specifications
│   ├── runs/                         # Per-run receipts (gate1-approved, task-graph, verification-passed, release-packet)
│   ├── lessons/                      # raw/ (append-only), promoted/, archive/
│   ├── proposals/                    # Human-gated Kaizen Promotion Proposals (retro-*.md)
│   ├── knowledge/                    # Architecture Decision Records (ADRs), ROADMAP.md, and notes
│   ├── examples/                     # Reference sample products (e.g., md-link-doctor)
│   └── templates/                    # Workspace copies of spec/run/lesson templates
└── scripts/                          # Installers and cross-run telemetry CLI (factory_stats.py / .ps1)
```

---

## Included Skills, Agents & Workflows

### Skills (`.agents/plugins/0g-factory/skills/`)
- **`factory-intake`** — Explore target repo, bootstrap `factory/knowledge/ROADMAP.md` from `roadmap.template.md` when missing, check roadmap alignment (`roadmap_feature` vs. `minor_patch` with upcoming spec-number bump), clarify design branches, confirm public doc / project page impact, draft PRD + tech spec (`AC-1..N`), and capture Gate 1 approval.
- **`factory-stack-detect`** — Detect languages, package managers, CI hints, and build/lint/test commands via `detect_stack.ps1` (supports Node/TS, Python, Go, Rust, Flutter/Dart, .NET, Java/Kotlin/Android Gradle, Maven, Makefile/justfile, PowerShell).
- **`factory-orchestrator`** — Route work to `run_workflow` (parallel worktree waves or explicit `execution_mode="serial"` + `stateful_builder`), `/swarm` (for unbound parallelism), `invoke_subagent`, or Single-Agent Sequential Mode (`single-agent-mode.md`, with optional Antigravity hybrid fresh reviewer/QA) and drive runs to verification.
- **`factory-prototype`** — Compare two or three throwaway variants, record the chosen behavior and link rejected alternatives to the spec.
- **`factory-qa-gate`** — Run verification suites, adversarial review (separating defect severity from `low | medium | high` Patch Risk), `AC-1..N` traceability, optional visual QA, and write `verification-passed.json`.
- **`factory-release`** — Audit VCS status/diffs, build `release-packet.md` (with **Patch Risk & Blast Radius** `low | medium | high`, Linear Walkthrough, Rejected Alternatives, Spec Delta, and public doc-sync checks), reconcile recorded spec deltas at Gate 2 execution, and handle feature-branch push / PR creation after Gate 2 approval.
- **`repo-maintainer`** — Handle routine git/`gh` hygiene (`.gitignore`, branches, rebases, empty-repo bootstrap, PR retargeting, CI checks) and request human-minted single-use Option B elevation grants (`grant_repo_elevation.{ps1,py}`) for pinned `push_main`, `pr_merge`, or `reset_hard` actions.
- **`record-lesson`** — Append structured, conflict-free Kaizen lessons via `append_lesson.ps1`.
- **`retro-synthesizer`** — Mine `factory/lessons/raw/`, verify rules budgets (`check_rules_budget.ps1`) and skill packaging (`validate_skills.ps1`), and author gated Promotion Proposals.

### Workflows (`.agents/plugins/0g-factory/workflows/`)
- `ship_feature.py` — End-to-end feature delivery (`execution_mode="parallel"` or `"serial"` with `stateful_builder`) with checkpointing, wave execution, and up to 3 QA/review remediation rounds.
- `bug_triage_and_fix.py` — Repro → failing regression test → minimal fix → verification.
- `quality_audit.py` — Read-only multi-module codebase audit.
- `kaizen_retro.py` — Automated retrospective mining and proposal drafting.
- `eval_skills.py` — Evaluates skill routing against `evals/trigger-suite.json`.

---

## Example Prompts

- **Start a new feature (Gate 1):**
  > "Use `factory-intake` to draft a PRD and tech spec for `<feature idea>`."
- **Build an approved spec:**
  > "Run `factory-orchestrator` for `factory/specs/SPEC-002-<slug>.md`."
- **Build a tightly coupled spec in serial mode:**
  > "Run `factory-orchestrator` for `factory/specs/SPEC-009-<slug>.md` with `execution_mode="serial"`."
- **Build an approved spec with spend / tool-call limits:**
  > "Run `factory-orchestrator` for `factory/specs/SPEC-008-<slug>.md` with `max_spend_usd=2.50` and `max_tool_calls=150`."
- **Verify and prepare release (Gate 2):**
  > "Use `factory-qa-gate` and `factory-release` to verify and prepare the Gate 2 release packet for `<run-id>`."
- **Record a lesson & run Kaizen retro:**
  > "Use `record-lesson` to capture `<issue>`, then run `retro-synthesizer` over `factory/lessons/raw/`."

---

## Spend Limits & Efficiency Telemetry (`$/AC`)

`ship_feature.py` tracks worker token usage and estimated USD spend in `factory/runs/<run-id>/metrics.json` (plus Gate 2 `release-packet.md`) and supports opt-in per-run budget ceilings:

- **Optional `ship_feature.py` budget args** *(unlimited by default)*:
  - `max_spend_usd` (`float`): Estimated USD ceiling from worker `transcript.jsonl` token counts and model pricing rates.
  - `max_tool_calls` (`int`): Hard ceiling on recorded tool calls (recommended alongside `max_spend_usd` as a guaranteed fallback inside restricted sandboxes).
  - `pricing_config` / `brain_dir` (`str`, optional): Override pricing path (defaults to `factory/config/model-pricing.json`, then `.agents/plugins/0g-factory/templates/model-pricing.json`) or Antigravity `brain/` root.
- **Cap breach recovery**: Caps are checked after Phase 1, each Wave, Phase 3, and each Remediation Round. On breach, `ship_feature.py` preserves `checkpoint.json`, writes `escalation-report.md`, and exits with `readiness: "ESCALATED"`. Resume from the saved checkpoint by passing `"resume": true` with the same `run_id` and raised limits.
- **Cross-run `$/AC` trends (`factory_stats`)**:
  ```powershell
  .\scripts\factory_stats.ps1
  .\scripts\factory_stats.ps1 -Json -Baseline RUN-20261211-001
  ```
  ```bash
  python3 ./scripts/factory_stats.py
  python3 ./scripts/factory_stats.py --json --baseline RUN-20261211-001
  ```

---

## Quality checks in v0.11.0

- **New tests** require red-state evidence. Show the test failing before the fix and passing afterward, and describe a negative or boundary case.
- **Skill evaluations** run three paired trials by default, comparing the same task with and without a skill. Review the individual outcomes and uncertainty before acting on a difference.
- **After a model upgrade**, run the read-only `/doctor` audit to identify potentially obsolete workarounds and unused skills. A human reviews proposed changes.

See the [plugin guide](.agents/plugins/0g-factory/README.md) for workflow arguments and evidence requirements.

## Validation & Maintenance Checks

Run these PowerShell checks anytime you edit skills, rules, or installer scripts:

```powershell
# Validate skill frontmatter, names, descriptions, and sizes
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File .\.agents\plugins\0g-factory\skills\retro-synthesizer\scripts\validate_skills.ps1

# Check AGENTS.md / GEMINI.md rules stay within the 24 KB / 20k-token budget
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File .\.agents\plugins\0g-factory\skills\retro-synthesizer\scripts\check_rules_budget.ps1 -WorkspaceRoot .

# Audit skill packages for banned binaries or unsafe patterns
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File .\.agents\plugins\0g-factory\skills\factory-qa-gate\scripts\audit_skill_package.ps1 -TargetPath .\.agents\plugins\0g-factory\skills
```
