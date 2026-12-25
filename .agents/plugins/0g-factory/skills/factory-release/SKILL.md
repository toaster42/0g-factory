---
name: factory-release
description: >-
  Use when a verified run is ready for Gate 2 packaging, assembling
  release-packet.md, auditing git diff/status, or pushing a feature branch and
  opening a PR after explicit human approval. Don't use for unverified code
  (use factory-qa-gate), implementing features (use factory-orchestrator), or
  promoting Kaizen rules (use retro-synthesizer).
---

# Factory Release (Gate 2)

Package verified work for review. Local runs stop at the packet. Standard and Dim require a human Gate 2 decision for delivery. Dark requires verified launch authority for every step. For authenticated runs, use the parent integration in place of the standalone human and shell steps below.

List the exact steps and targets in one Gate 2 decision. Reconcile each remote result before retrying. A merge does not prove publication. Follow the [per-run approval guide](../factory-orchestrator/references/approvals.md) for policy runs.

## Optional ordered PRs

Use [stacked delivery](./references/stack.md) only for an explicit authenticated stack launch. Review irreversible changes first. A single branch approval never covers a stack. In every mode, stop on uncertainty and preserve all journals.

## Steps

1. **Verify prerequisites**: Confirm `factory/runs/<run-id>/gate1-approved.json` and `factory/runs/<run-id>/verification-passed.json` exist and show `reviewerApproved: true` and `qaApproved: true`.
2. **Inspect VCS state**: Run `git status --short` and `git diff --stat` to confirm no stray scratch files, secrets (`.env`), or unintended edits exist.
3. **Compile Release Packet (non-mutating)**: Write `factory/runs/<run-id>/release-packet.md` following `factory/templates/release-packet.template.md` (or `<plugin-root>/templates/release-packet.template.md`):
   - Populate `## 4. Adversarial Review & Remediation Summary` including **Patch Risk & Blast Radius** (`low | medium | high`, `Blast Radius`, `Risk Rationale`, and `Caveats / Residual Risk` per `factory-qa-gate/references/review-rubric.md`: `low` means shippable as-is with no caveats, and passing CI/tests alone never auto-qualifies as `low` risk).
   - Populate `## 6. Linear Walkthrough & Key Trade-Offs` with an ordered file-by-file control-flow walkthrough, non-obvious design trade-offs, and **Rejected Alternatives**.
   - Populate `## 7. Spec Delta & Public Docs Reconciliation` with any Gate-1 → implementation divergences (interfaces, edge cases, file paths) or `None — matched Gate 1`, plus **Public Docs** sync status (`README.md`, `docs/`).
   - **Do NOT edit `factory/specs/SPEC-NNN-<slug>.md`** during Gate 2 packaging (Phase 5) so `gate1-approved.json` `specSha256` remains preserved for `resume: true`.
   - Include a link to `factory/lessons/raw/<run-id>.jsonl` and any triggered Kaizen Promotion Proposal under `factory/proposals/`.
4. **Release active run lock**: Update `factory/runs/.active_run` `status` to `"gate2_pending"` (or remove it).
5. **Request Gate 2 Approval**: Present clickable links to `release-packet.md` and highlight the **Patch Risk** rating (and any caveats/residual risk), walkthrough trade-offs, spec deltas, public docs sync status, rollback notes, or open Kaizen proposals. **Stop and wait** for explicit user approval.
6. **Execute approved delivery**: Once the user approves:
   - Write `factory/runs/<run-id>/gate2-approved.json` (`runId`, `approvedAtUtc`, `approvedBy`, `deliveryAction`).
   - Reconcile any recorded Gate-1 divergences from `## 7. Spec Delta & Public Docs Reconciliation` into `factory/specs/SPEC-NNN-<slug>.md` alongside updating `Status` to `shipped`.
   - Push the feature branch (`git push -u origin factory/<run-id>`) and optionally run `gh pr create` (note: `pre_tool_safety` will prompt `force_ask` as a final safety confirmation). For routine VCS hygiene (`.gitignore`, empty-repo bootstrap, PR retargeting) or explicitly human-approved `push_main` / `pr_merge` / `reset_hard` actions, use the `repo-maintainer` skill and human-minted Option B single-use grants (`grant_repo_elevation.{ps1,py}`).

## Validation

Confirm `release-packet.md` includes **Patch Risk & Blast Radius**, the Linear Walkthrough, Rejected Alternatives, Spec Delta & Public Docs Reconciliation, and links to real verification evidence, while `factory/specs/SPEC-NNN-<slug>.md` remains untouched prior to Gate 2 approval and `git status` is clean after commit.
