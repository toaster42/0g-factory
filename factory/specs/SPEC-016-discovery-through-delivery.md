# SPEC-016 — Discovery, review and reversible delivery

- **Status**: `shipped`
- **Target Project**: `.`
- **Run ID**: `RUN-20261225-003`
- **Track**: feature
- **Created**: 2026-12-25

## Outcome

Help operators settle product decisions before workers start, catch quality regressions and review large releases in reversible steps. This is a direct feature upgrade to the Factory itself, including its bundled plugin. Preserve human approval for subsequent process promotions.

### Roadmap Alignment Check

Roadmap File is `factory/knowledge/ROADMAP.md`. No existing item covers the complete request. Assign the next open feature number, SPEC-016, without renumbering existing items. Update the roadmap when implementation starts.

### Public Docs & Project Page Impact

Update README.md, docs/index.html, docs/codex.md, the plugin README, relevant guides, templates and examples. Document opt-ins, defaults, evidence, recovery, limitations and mode-specific prompts.

## Acceptance criteria

- AC-1: Intake reads existing terminology and ADRs, records project terms in factory/knowledge/GLOSSARY.md when needed, tests ambiguous names against concrete scenarios and links resolved decisions to criteria. A conflict prompts clarification in every mode.
- AC-2: Add an optional factory-prototype skill. Compare two or three isolated mock-data variants, record selected and rejected behaviors, and link the result from the spec. Require scoped discovery authority before executable work. Keep prototype code out of product changes. Pause for material choices in every mode.
- AC-3: Retro accepts attributed, redacted review comments, corrections, gate rejections, verified manual fixes and escaped defects. Deduplicate evidence, distinguish preferences from verified defects and preserve promotion thresholds and the human Retro Gate.
- AC-4: QA supports opt-in lint baselines keyed by rule, path and stable finding identity. Block new violations even when totals drop. Fail closed on invalid configured evidence. Prevent automatic baseline expansion and preserve cleanups across accepted runs.
- AC-5: Before dispatch and resume, validate task context against the current spec, assigned criteria, scope exclusions, contracts and applicable terminology, decisions and lessons. Identify missing or stale inputs. Keep legacy tasks compatible.
- AC-6: Support optional ordered PR layers with dependencies, pinned heads and bases, per-layer risk, verification, rollback and activation plans. Show irreversible steps first in review. Validate authorization for each write, stop on drift or unsupported transport and reconcile interruptions. Preserve single-PR defaults.
- AC-7: Independent review classifies redundant comments, unclear code, architectural decisions, constraints, workarounds and API documentation. Record actionable findings while retaining useful explanations. No blanket deletion.
- AC-8: Exercise all seven features in Standard, Dim and Dark. Preserve human Gate 1 for Standard, human delivery approval for Standard and Dim, authenticated scoped policy decisions otherwise, and mandatory clarification, review, QA, revocation and budget enforcement throughout. Local runs stop at the packet. No implicit stack authority.
- AC-9: Publish matching docs and examples for all three modes and check plugin packaging, skill routing, schema parity and backward compatibility.

## Implementation plan

1. Define shared Python data contracts, fixtures and template copies. Extend discovery and prototype routing for AC-1 and AC-2.
2. Integrate context checks into the plugin and Codex runners. Extend QA, independent review and retro evidence handling for AC-3, AC-4, AC-5 and AC-7.
3. Integrate stack planning and guarded delivery with existing approval and recovery paths for AC-6 and AC-8. Update documentation and packaging for AC-9.
4. Run focused positive and denial tests, Windows tests/run_all_tests.ps1 and Python workflow and cross-platform suites. Use disposable fixtures for host and forge actions. Obtain independent review and QA, remediate findings and prepare a local release packet.

## Scope and rollback

Standard local build only. No live PRs, pushes, merges, deployments, installed-copy changes or policy relaxation. Preserve existing records. Disable optional workflows and revert the feature changes if compatibility or authority checks regress. Reconcile pending remote steps before resuming any affected delivery.
