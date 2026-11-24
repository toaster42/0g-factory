---
name: factory-intake
description: >-
  Guides Stage 0-1 product, feature, or bug intake for the Software Factory.
  Use when the user proposes a new project, feature, or non-trivial change that
  needs a PRD, Technical Spec, and Gate 1 approval before autonomous execution.
---

# Factory Intake (Gate 1 Preparation)

Turn a user request into an approved, testable specification in `factory/specs/` before autonomous production begins.

## Steps

1. **Determine the next Spec ID**: Inspect `factory/specs/` to find the next sequential `SPEC-NNN` identifier and pick a concise kebab-case slug (`factory/specs/SPEC-NNN-<slug>.md`).
2. **Inspect target project**: If the target exists under `projects/<name>`, run [detect_stack.ps1](../factory-stack-detect/scripts/detect_stack.ps1) to capture its build/lint/test profile.
3. **Clarify high-impact ambiguities**: Use `ask_question` for material product or architecture choices (target users, non-goals, key constraints, stack choice for greenfield repos). Skip trivial questions.
4. **Draft the PRD & Technical Spec**:
   - Follow `factory/templates/prd.template.md` and `factory/templates/tech-spec.template.md`.
   - Write concrete, testable acceptance criteria numbered `AC-1`, `AC-2`, ..., `AC-N`.
   - Set **Status** to `draft`.
5. **Present Gate 1 for approval**: Share a clickable link to `factory/specs/SPEC-NNN-<slug>.md` and highlight scope, stack, and key acceptance criteria. **Stop and wait** for explicit user approval.
6. **Record Gate 1 approval**: Once the user approves:
   - Update spec status to `gate1_approved`.
   - Create `factory/runs/<RUN-YYYYMMDD-NNN>/gate1-approved.json`:
     ```json
     {
       "runId": "RUN-YYYYMMDD-NNN",
       "specPath": "factory/specs/SPEC-NNN-<slug>.md",
       "targetProject": "projects/<name>",
       "approvedAtUtc": "<ISO-8601 UTC>",
       "approvedBy": "user"
     }
     ```
   - Hand off to `factory-orchestrator`.

## Validation

- Confirm `factory/specs/SPEC-NNN-<slug>.md` contains numbered `AC-1..N` criteria and no unresolved blocking questions.
- Confirm `gate1-approved.json` parses cleanly as JSON before launching any build workflow.
