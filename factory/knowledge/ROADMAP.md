# Software Factory Roadmap (Now / Next / Later)

_Status: DRAFT for review - 2026-12-11. Current plugin version: **v0.6.0** (SPEC-005 shipped). The factory leads; `projects/` is retired and the factory runs as a plugin against the open workspace._

## Shipped (for context)

| Version | Spec | Theme |
|---|---|---|
| v0.3.0 | - | Global plugin portability + installers |
| v0.4.0 | SPEC-003 | Hardening, Gate 1 stamper, telemetry, CI |
| v0.5.0 | SPEC-004 | Cross-platform Python parity, multi-OS CI |
| v0.6.0 | SPEC-005 | Runtime harness: traces, env snapshot, verifier guards |

## Now (next 1-2 weeks)

1. **SPEC-006 / v0.6.1 - Single-workspace targeting (remove `projects/`)**: see `factory/proposals/retro-remove-projects-dir.md`. `target_project` is always `.`; `md-link-doctor` kept in `factory/examples/`; GlidePad lives in its own repo.
2. **SPEC-007 / v0.7.0 - Regularized Kaizen & Eval Harness** (SPEC-005 called it SPEC-006; renumbered)
   - `kaizen_retro.py` upgrade, `model_tier` in `lesson.schema.json`, multi-tier evals, expanded `trigger-suite.json`, `eval_skills.py`.
   - Exit: eval suite runs deterministically in CI; retro output is reproducible.
3. **Clear the Kaizen backlog** - run `retro-synthesizer` on the 3 unclustered raw lessons (PS 5.1 `.ToArray()`, secret-redaction parity, test-tamper/owned_paths guard gaps). Feeds SPEC-007 design.
4. **Close open proposals** - `retro-remove-projects-dir` and `retro-RUN-20261124-001/002`.

## Next (1-2 months)

- **Telemetry -> decisions**: extend `factory_stats` with cost/time per run, retry rates, dead-skill detection thresholds that trigger proposals automatically.
- **Guard coverage**: close evasion gaps found in review (rename-based test tamper, cache-dir false positives); add adversarial regression suite.
- **Resumability**: wave checkpoint resume across sessions/crashes; `progress.md` as source of truth.
- **Validate on an external repo** (e.g. GlidePad, now its own repo) by opening it as the workspace with the plugin installed, to confirm stack-agnostic claims on a non-Python stack.
- **Docs/onboarding**: quick-start walkthrough, troubleshooting (sandbox, PS 5.1 quirks), install verification command.

## Later (quarter+)

- Multi-project portfolio view (cross-project run dashboard).
- Pluggable gate approvers (e.g. PR-based Gate 1/2 instead of chat/JSON).
- Auto-proposed (still human-gated) skill/rule promotion with budget enforcement.
- Plugin marketplace packaging and versioned upgrade/migration tooling.
- Model-tier routing (cheap model for builders, strong for review) driven by eval data.

## Risks / Dependencies

- SPEC-007 depends on stable trace format from SPEC-005 (done).
- Rules budget (24 KB/file) limits how much Kaizen can promote into `AGENTS.md`; prefer skills/hooks.
- Windows PS 5.1 vs POSIX parity remains a recurring source of lessons.

## Open Questions

- Appetite for the "Later" governance items vs. staying lean?
