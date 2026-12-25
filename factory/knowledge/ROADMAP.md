# 0G Factory Roadmap (Now / Next / Later)

_Updated 2026-12-25. SPEC-011 shipped in v0.10.0 ([PR #36](https://github.com/toaster42/0g-factory/pull/36)). SPEC-012 passed Gate 2 for v0.11.0._

**Approved for v0.13.0** [SPEC-016, discovery through delivery](../specs/SPEC-016-discovery-through-delivery.md). Keep external Codex qualification as a prerequisite for the broader comparison.

**Suggested allocation for the next month** is 35% external product work, 30% QA and benchmarking, 20% onboarding and demonstrations, 15% recovery and runtime portability.

## Shipped (for context)

| Version | Spec | Theme |
|---|---|---|
| v0.3.0 | - | Global plugin portability + installers |
| v0.4.0 | SPEC-003 | Hardening, Gate 1 stamper, telemetry, CI |
| v0.5.0 | SPEC-004 | Cross-platform Python parity, multi-OS CI |
| v0.6.0 | SPEC-005 | Runtime harness: traces, env snapshot, verifier guards |
| v0.7.0 | SPEC-006 | Regularized Kaizen & multi-tier eval harness |
| v0.7.1 | SPEC-006 | Single-workspace targeting (retire `projects/`) |
| v0.8.0 | SPEC-007 | Quantitative output-efficiency metrics (`$/AC`), token telemetry & opt-in spend caps |
| v0.9.0 | SPEC-008 | Gate 2 comprehension walkthrough, spec reconciliation & public doc-sync guards |
| v0.9.1 | SPEC-009 | Serial execution, patch-risk grading, intake roadmap alignment and roadmap bootstrap |
| v0.9.2 | SPEC-010 | Repo maintenance and scoped, single-use human elevation grants |
| v0.10.0 | SPEC-011 | Secret-read guards, commit checks, builder safeguards, honest aborts and workspace cleanup |
| v0.11.0 | [SPEC-012](../specs/SPEC-012-test-oracles-doctor-pruning-and-paired-trials.md) | Red-state evidence for new tests, read-only `/doctor` audits and multi-trial paired skill evaluations |

The shipped [efficiency metrics spec](../specs/SPEC-007-efficiency-metrics-and-spend-caps.md) and the draft [GUI installer spec](../specs/SPEC-007-cross-platform-gui-installer.md) share the SPEC-007 identifier. Assign the installer a unique number before Gate 1 and preserve the historical release references.

## In progress — SPEC-016

Test glossary decisions with scenarios, compare isolated prototypes, validate task context and lint findings, review comments, support guarded PR stacks and learn from verified human feedback. Exercise Standard, Dim and Dark with local fixtures before qualifying live delivery.

## Shipped — SPEC-015

Clarify vague roadmap items in every mode. Choose Standard, Dim or Dark for one run. Replace manual release grants with scoped native authorization and verify the released revision.

## Merged — SPEC-014

Detect T3 Code during stack inspection and use its available operations to run independent builders concurrently, track completion and recover interrupted waves.

## Codex evaluation — SPEC-013

Integrate Codex CLI with the existing sequential workflow. Verify clean setup, approval gates, hooks, QA receipts and interrupted-run recovery. Check T3 Code separately and repeat one GlidePad bug fix against an existing Factory runtime. Record which steps require human intervention and decide whether Codex is ready for the pilot.

## After Codex evaluation — pilot weeks 1-2

1. **Validate the installed plugin on an external repository.** Use GlidePad if available, or another existing non-Python project. Select a multi-file feature, a reproducible bug with a regression test and a behavior-preserving refactor. Define acceptance criteria and independent checks before starting. Capture failures, remediation, human interventions and release decisions for each task.
2. **Run a comparative pilot using those three tasks.** Compare a standard agent with the same agent using 0G Factory. Run each task three times per approach for 18 runs total.
   - Reset each trial to the same starting commit and use the same model, task brief, tool access, budget and independent evaluation criteria. Alternate which approach runs first.
   - Record criteria met, independent tests passed, remaining defects, human time, elapsed time, remediation rounds, cost per accepted criterion and release readiness. Check telemetry before the pilot. Mark missing cost data as unavailable and retain failed runs.
   - Report paired outcomes by task. Treat these results as pilot evidence and document the limits of the comparison.
3. **Make the [project page](../../docs/index.html) easy to try and verify.**
   - Separate the PowerShell and Bash copy blocks. Use separate clone and directory-change commands for Windows PowerShell 5.1 and invoke the installer with Bash on macOS/Linux. Test each path from a clean clone through the first intake prompt.
   - Publish a case study of [RUN-20261219-001](../runs/RUN-20261219-001/release-packet.md). Explain what review caught, how the team corrected the integration issue and which safeguard remained. Link the [spec](../specs/SPEC-009-serial-mode-patch-risk-and-roadmap-alignment.md), [verification receipt](../runs/RUN-20261219-001/verification-passed.json) and [metrics](../runs/RUN-20261219-001/metrics.json). The run met 7/7 criteria after one remediation round in about 39 minutes.

## Next (pilot weeks 2-6)

- **Publish the pilot results and a short walkthrough.** Show an external task from intake through review and release decision. Include the comparison method, failures, tradeoffs and telemetry gaps. Use the largest observed source of defects or human effort to propose the next open milestone.
- **Improve install verification and diagnostics.** Add a command that confirms plugin and skill discovery, plus troubleshooting for sandbox and shell issues. Use observed setup failures to decide whether to pursue the GUI installer.
- **Active context hygiene, compaction resilience & resumability**:
  - Add rolling-window **Observation Masking** (deterministic elision/truncation of older large tool outputs before LLM summarization) for long-running builder, QA, and multi-round reviewer sessions.
  - Pair `session_start.py` with a `compact`-event hook to re-inject critical invariants and active-run state after mid-flight compaction.
  - Add a lossless `/handoff` template preserving **rejected alternatives, agreed numerical defaults, and corner-case exceptions**, and harden wave checkpoint resume across sessions/crashes with `progress.md` as source of truth.

## Later (months 2-3 and beyond)

Revisit these investments when external runs or adoption reveal a recurring need.

- **Persistent cross-run repository memory & living knowledge**:
  - Evolve `factory/knowledge/` into a searchable record of module invariants, build quirks, ownership and frequently changed areas.
  - Maintain a glossary and architectural decisions during intake.
- **Online trajectory monitoring & warm restarts**:
  - Monitor `tool-failures.jsonl` / `events.jsonl` mid-wave to detect stuck/doomed trajectories early, terminate them, and launch **warm restarts** carrying forward salvaged partial diffs.
- **Repository-scale structural navigation & conditional LSP routing**:
  - Add a lightweight AST/dependency repo-map or call-graph slicing helper for `factory_architect`, `factory_builder`, and `factory_reviewer`, paired with a conditional LSP policy (use LSP/semantic tools for symbol renames, call-site completeness, or lexically noisy repos; stay on fast lexical `grep_search` for simple localization).
- **`PostToolUse` optional auto-format / fast-lint reaction**:
  - Add an opt-in, stack-aware auto-formatter or ultra-fast syntax/lint check on file edits in `post_tool_audit.py` to catch trivial nits before burning a QA remediation round.
- **Ephemeral runtime tool creation & throwaway `/prototype` escape hatch**:
  - Formalize a scratch-space convention in `factory_builder.md` encouraging disposable task-specific Python analyzers/repro harnesses on the fly (cleaned up before Gate 2).
  - Add a throwaway `/prototype` escape hatch in `factory-intake/SKILL.md` for "ungrillable" UX/feel decisions.
- **Team governance and shared learning**: evaluate shared lessons, role-based approvals and audit history with teams using the Factory.
- **Parallel Best-of-N candidate sampling, generative verifiers & cross-model review**:
  - Implement lean 2-candidate parallel rollouts + fast execution-free generative patch-ranking verifiers in `ship_feature.py` and `bug_triage_and_fix.py` (delivering on the prose in `factory-orchestrator/SKILL.md`).
  - Extend `ship_feature.py` role routing with eval-driven model-tier selection and optional **cross-model-family adversarial review** on high-blast-radius PRs.
- **Post-merge outcome telemetry & auto-proposed promotion**:
  - Extend `factory_stats.py` with post-merge outcomes (revert rate, post-merge defect count, human review time) and threshold-triggered (still human-gated) skill/rule promotion proposals with budget enforcement.
- **Optional trajectory dataset export**: export `traces/events.jsonl` + `round-*.diff` + `verification-passed.json` as an error-masked trajectory dataset if ever fine-tuning or distilling local models.
- **Multi-project portfolio view**: cross-project run dashboard.
- **Pluggable gate approvers**: e.g., PR-based Gate 1/2 instead of chat/JSON.
- **Plugin marketplace packaging** and versioned upgrade/migration tooling.

## Risks / Dependencies

- Rules budget (24 KB/file, 20k tokens aggregate) limits how much Kaizen can promote into `AGENTS.md`; prefer skills and deterministic hooks.
- Adding runtime hooks (`PreToolUse` read guards, `PostToolUse` fast-lint) must stay fast and low-noise to avoid slowing builder waves or bloating transcripts.
- Windows PS 5.1 vs POSIX parity remains a recurring source of lessons.

## Decisions after the pilot

- Which failures recur across tasks, and which would justify a new safeguard?
- Where did the Factory save or add human review time, and what did that cost?
- Which setup or recovery problems prevented a developer from completing a run independently?
