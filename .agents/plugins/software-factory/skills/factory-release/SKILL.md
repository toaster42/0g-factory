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

Package verified work for human review and execute delivery only after explicit Gate 2 approval.

## Steps

1. **Verify prerequisites**: Confirm `factory/runs/<run-id>/gate1-approved.json` and `factory/runs/<run-id>/verification-passed.json` exist and show `reviewerApproved: true` and `qaApproved: true`.
2. **Inspect VCS state**: Run `git status --short` and `git diff --stat` to confirm no stray scratch files, secrets (`.env`), or unintended edits exist.
3. **Compile Release Packet**: Write `factory/runs/<run-id>/release-packet.md` following `factory/templates/release-packet.template.md` (or `<plugin-root>/templates/release-packet.template.md`). Include a link to `factory/lessons/raw/<run-id>.jsonl` and any triggered Kaizen Promotion Proposal under `factory/proposals/`.
4. **Release active run lock**: Update `factory/runs/.active_run` `status` to `"gate2_pending"` (or remove it).
5. **Request Gate 2 Approval**: Present clickable links to `release-packet.md` and highlight any rollback notes or open Kaizen proposals. **Stop and wait** for explicit user approval.
6. **Execute approved delivery**: Once the user approves:
   - Write `factory/runs/<run-id>/gate2-approved.json` (`runId`, `approvedAtUtc`, `approvedBy`, `deliveryAction`).
   - Update spec status in `factory/specs/SPEC-NNN-<slug>.md` to `shipped`.
   - Push the feature branch (`git push -u origin factory/<run-id>`) and optionally run `gh pr create` (note: `pre_tool_safety.ps1` will prompt `force_ask` as a final safety confirmation; never push directly to `main`/`master` or run `gh pr merge`).

## Validation

Confirm `release-packet.md` links to real verification evidence and `git status` is clean after commit.
