---
name: factory-intake
description: >-
  Use when starting a new app, product idea, feature request, requirements
  gathering, PRD, technical spec, or Gate 1 approval under factory/specs/.
  Explores the repo first and clarifies design decisions one-by-one. Don't use
  for executing an already-approved spec (use factory-orchestrator), bug-fix
  triage without a spec, or release PRs.
---

# Factory Intake (Gate 1 Preparation)

Turn a user request into an approved, testable specification in `factory/specs/` before autonomous production begins.

Reserve a run ID before asking a material scope question. Only the current operator may select a mode. Follow the [per-run approval guide](../factory-orchestrator/references/approvals.md) for policy runs.

## Steps

1. **Determine the next Spec ID & bootstrap Roadmap**:
   - Inspect `factory/specs/` (creating it if absent) to find the next sequential `SPEC-NNN` identifier and pick a concise kebab-case slug (`factory/specs/SPEC-NNN-<slug>.md`).
   - Whenever spinning up a new project or when `factory/knowledge/ROADMAP.md` does not yet exist, bootstrap `factory/knowledge/ROADMAP.md` from `factory/templates/roadmap.template.md` (falling back to `<plugin-root>/templates/roadmap.template.md`) before running Roadmap Alignment.
2. **Inspect target project & run Roadmap Alignment Check**:
   - `<target_project>` is always `"."` (the current workspace root). Run [detect_stack.ps1](../factory-stack-detect/scripts/detect_stack.ps1) against `"."` to capture its build/lint/test profile (when loaded via a global skill junction under `~/.gemini/config/skills/` or `~/.agents/skills/`, invoke `<plugin-root>/skills/factory-stack-detect/scripts/detect_stack.ps1` instead of `../`).
   - Automatically review every intake spec against `factory/knowledge/ROADMAP.md`:
     - **In roadmap scope**: Classify as `roadmap_feature` (`Track: feature`) and proceed as a planned roadmap spec.
     - **Not in roadmap scope**: Classify as `minor_patch` (patch version target, `Track: minor_patch`), record it under `Minor Patches` in `factory/knowledge/ROADMAP.md`, and increment upcoming planned spec numbers in `ROADMAP.md` (e.g., `SPEC-009` -> `SPEC-010+`) to prevent collisions.
3. **Clarify high-impact ambiguities (`grill-me` steering)**:
   - Read existing project terminology, `factory/knowledge/GLOSSARY.md`, relevant ADRs and domain types before proposing names. For each ambiguous term walk through a normal case and an edge case. For example, if a user retries a failed upload, does the retry count toward the upload quota? If two definitions predict different results, record an unchecked spec question and pause for the operator in Standard, Dim and Dark. Never silently overwrite an existing meaning.
   - When a new term or distinction matters, maintain a table in `factory/knowledge/GLOSSARY.md` with columns Term | Meaning | Scenario | Decision / ADR | Acceptance criterion. Link each decision to its spec and numbered criterion. Record the scenario and expected outcome there too. Include applicable glossary and decision paths in worker context. Leave unrelated terminology untouched.
   - When interaction choices are easier to try than describe, use [factory-prototype](../factory-prototype/SKILL.md) for optional isolated comparisons. Link the decision record from the spec. Capture unresolved choices as `- [ ]` questions until answered.
   - **Explore codebase first**: Never ask a question that reading files or running `detect_stack.ps1` can answer.
   - **Confirm public doc / project page impact**: Check whether user-facing docs (`README.md`, `docs/`, CLI help) are affected during codebase-first intake; record impacted doc files or explicitly state `None — internal change only`.
   - **Walk design branches systematically**: Resolve high-impact product or architecture decisions one branch at a time (or tight independent choices via `ask_question`), rather than dumping a wall of 10+ questions.
   - **Always recommend an answer**: Propose a concrete `(Recommended)` default for every question so the user can ratify or revise rapidly. Skip trivial implementation details.
4. **Draft the PRD & Technical Spec**:
   - Follow `factory/templates/prd.template.md` and `factory/templates/tech-spec.template.md` (falling back to `<plugin-root>/templates/` when not overridden in the workspace).
   - Populate `- **Track**:` (`feature` or `minor_patch`), `### Roadmap Alignment Check` (Roadmap File, Matches Existing Roadmap Item?, Classification, Roadmap Spec Number Adjustment), and `### Public Docs & Project Page Impact`, and include any impacted public doc files in the spec scope and `AC-1..N` so `factory_architect` assigns them to wave `owned_paths`.
   - Write concrete, testable acceptance criteria numbered `AC-1`, `AC-2`, ..., `AC-N`.
   - **Honor explicit user overrides**: Preserve user-specified file paths, directory layouts, frameworks, and constraints verbatim over template defaults.
   - Set **Status** to `draft`.
5. **Present Gate 1 for approval**: Share a clickable link to `factory/specs/SPEC-NNN-<slug>.md` and highlight scope, stack, and key acceptance criteria. In Standard wait for explicit user approval. For authenticated runs use the parent guide above to record the appropriate decision. Dim and Dark may proceed only under verified, in-scope policy after all material choices are resolved.
6. **Record standalone Standard Gate 1 approval**: Once the user explicitly approves, run [scripts/approve_gate1.ps1](./scripts/approve_gate1.ps1) (use `-ValidateOnly` before Gate 1 to lint `AC-1..N` and open questions deterministically):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "<plugin-root>/skills/factory-intake/scripts/approve_gate1.ps1" -SpecPath "factory/specs/SPEC-NNN-<slug>.md"
   ```
   This transitions spec status to `gate1_approved`, computes `specSha256`, and writes `factory/runs/<RUN-YYYYMMDD-NNN>/gate1-approved.json`. Hand off to `factory-orchestrator`.

## Validation

Verify numbered criteria and zero unresolved questions. For standalone Standard confirm `approve_gate1.ps1` exits `0` with `status: "PASS"` and a valid `gate1-approved.json` with `specSha256`. For authenticated runs confirm the parent has recorded the current spec digest and decision before launching any build workflow.
