# Software Factory Roadmap (Now / Next / Later)

_Status: Updated 2026-12-16 (folded in deduplicated findings from the 2025–2026 Practitioner Field Catalog and 2022–2026 Academic Literature Survey). Current plugin version: **v0.7.1**. The factory leads; `projects/` is retired and the factory runs as a plugin against the open workspace._

## Shipped (for context)

| Version | Spec | Theme |
|---|---|---|
| v0.3.0 | - | Global plugin portability + installers |
| v0.4.0 | SPEC-003 | Hardening, Gate 1 stamper, telemetry, CI |
| v0.5.0 | SPEC-004 | Cross-platform Python parity, multi-OS CI |
| v0.6.0 | SPEC-005 | Runtime harness: traces, env snapshot, verifier guards |
| v0.7.0 | SPEC-006 | Regularized Kaizen & multi-tier eval harness |
| v0.7.1 | SPEC-006 | Single-workspace targeting (retire `projects/`) |

## Now (next 1-2 weeks)

1. **Quantitative output-efficiency metrics (`$/AC`, spend & retry telemetry)**
   - Extend `metrics.json`, `ship_feature.py`, and `factory_stats.py` to track token/dollar spend, **`$/AC`** (cost per accepted criterion), run duration, remediation retry rates, and dead-skill detection thresholds—plus configurable hard spend/turn caps per run—so efficiency gains are measured quantitatively as we refine the factory.
2. **Clear the Kaizen backlog & close open proposals**
   - Run `retro-synthesizer` on unclustered raw lessons (`RUN-20261208-002.jsonl`, `RUN-20261211-001.jsonl`) and resolve open proposals (`retro-RUN-20261124-001/002`, `retro-20261211-190003`, `retro-remove-projects-dir`).
3. **Harden `PreToolUse` safety, secret guards, edit-scope & honest-abort rules**
   - Intercept `read_file`/`view_file`/`grep_search` (and shell `cat`/`Get-Content`) in `hooks.json` + `pre_tool_safety.py` to block `.env`, `*.pem`, and credential files *before* secrets enter context/transcripts.
   - Block `git commit --no-verify`, enforce read-only protection on `.github/workflows/*` and pre-existing acceptance tests during builder waves, and extend `ship_feature.py` anti-tampering checks to golden-snapshot regeneration (`jest -u`, `--update-snapshots`), `sys.exit(0)`/`__eq__`/self-mocking signatures, and rename-based test tampering / cache-dir false positives; add an adversarial regression test suite.
   - Add an edit-scope / rewrite-ratio warning when a targeted fix needlessly rewrites an entire file.
   - Add an explicit **"honest abort"** clause to `factory_builder.md` authorizing immediate abort on broken, impossible, or contradictory specs/tests (complementing the 3-attempt halt rule).
4. **Upgrade Gate 2 against comprehension debt & spec drift**
   - Add a required **Linear Walkthrough & Key Trade-Offs** section (key files, control flow, non-obvious trade-offs, *rejected alternatives*) and a mandatory **Spec Delta / Reconciliation** check (updating the spec to match what was actually built and listing divergences from Gate 1) to `release-packet.template.md` and `factory-release/SKILL.md`.
5. **Test-oracle sufficiency & red-state checks for newly written tests**
   - Add lightweight QA verification in `factory-qa-gate/SKILL.md` (and `ship_feature.py`) to catch weak/tautological newly written tests via negative-case/boundary assertions, optional mutation spot-checks on critical logic, or confirming new tests fail before implementation and pass after.
6. **Model-upgrade `/doctor` pruning & multi-trial paired evals**
   - Extend `retro-synthesizer/SKILL.md` and `kaizen_retro.py` with a periodic model-upgrade subtraction audit of `AGENTS.md`, agent prompts, and `SKILL.md` to strip obsolete model workarounds alongside zero-load skill pruning.
   - Upgrade `eval_skills.py` `paired` mode from single-trial to multi-trial execution with variance/confidence reporting.

## Next (1-2 months)

- **Active context hygiene, compaction resilience & resumability**:
  - Add rolling-window **Observation Masking** (deterministic elision/truncation of older large tool outputs before LLM summarization) for long-running builder, QA, and multi-round reviewer sessions.
  - Pair `session_start.py` with a `compact`-event hook to re-inject critical invariants and active-run state after mid-flight compaction.
  - Add a lossless `/handoff` template preserving **rejected alternatives, agreed numerical defaults, and corner-case exceptions**, and harden wave checkpoint resume across sessions/crashes with `progress.md` as source of truth.
- **Persistent cross-run repository memory & living knowledge**:
  - Evolve `factory/knowledge/` into a structured, searchable cross-run architectural memory (module invariants, build quirks, ownership maps, hot-spot notes) queryable and updatable by architects and builders.
  - Update `factory-intake/SKILL.md` to maintain `GLOSSARY.md` and ADRs inline during Socratic grilling.
- **Online trajectory monitoring & warm restarts**:
  - Monitor `tool-failures.jsonl` / `events.jsonl` mid-wave to detect stuck/doomed trajectories early, terminate them, and launch **warm restarts** carrying forward salvaged partial diffs.
- **Repository-scale structural navigation & conditional LSP routing**:
  - Add a lightweight AST/dependency repo-map or call-graph slicing helper for `factory_architect`, `factory_builder`, and `factory_reviewer`, paired with a conditional LSP policy (use LSP/semantic tools for symbol renames, call-site completeness, or lexically noisy repos; stay on fast lexical `grep_search` for simple localization).
- **`PostToolUse` optional auto-format / fast-lint reaction**:
  - Add an opt-in, stack-aware auto-formatter or ultra-fast syntax/lint check on file edits in `post_tool_audit.py` to catch trivial nits before burning a QA remediation round.
- **Ephemeral runtime tool creation & throwaway `/prototype` escape hatch**:
  - Formalize a scratch-space convention in `factory_builder.md` encouraging disposable task-specific Python analyzers/repro harnesses on the fly (cleaned up before Gate 2).
  - Add a throwaway `/prototype` escape hatch in `factory-intake/SKILL.md` for "ungrillable" UX/feel decisions.
- **Validate on an external repo**: open a non-Python repo (e.g., GlidePad, now its own repo) as the workspace with the plugin installed to confirm stack-agnostic claims.
- **Docs & onboarding**: quick-start walkthrough, troubleshooting (sandbox, PS 5.1 quirks), and an install verification command.

## Later (quarter+)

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

## Open Questions

- Which **Now** items should be bundled into the next spec (`SPEC-007`) vs. kept as separate surgical changes?
- Appetite for the **Later** governance and scaling items vs. staying lean?
