---
name: factory-prototype
description: >-
  Use when exploring an uncertain interaction with two or three throwaway
  mock-data prototypes before product implementation. Don't use for production
  code, routine bug fixes, or release previews.
---

# Compare interaction designs

1. Name one decision, the user's task and a measurable success condition. Read the project glossary and relevant ADRs. Reuse the intake run ID.
2. Start with static storyboards if executable discovery is outside scope. Before writing or running executable variants, have the parent verify a scoped discovery spec, plan and recorded Gate 1 decision covering the scratch location, tools and budget. Standard needs human approval. Dim and Dark require current authenticated scope, including discovery. Follow the [approval guide](../factory-orchestrator/references/approvals.md) on resume and before protected actions. Stop on revocation or unverifiable authority.
3. Use a fresh temporary directory outside the checkout with one folder per variant. Use synthetic data and local assets only. No credentials, production services, persistent migrations, publication or writes to application paths. Build two or three genuinely different flows using identical fixtures. Exercise the same happy path, error and recovery in each.
4. Present the alternatives with observed tradeoffs. If a material choice remains, pause for operator clarification in Standard, Dim and Dark. Mark the question unchecked in the draft spec. Record which behavior to keep and why each alternative was rejected. Keep the decision record and any approved static evidence. Never copy prototype code into the build.
5. Save `factory/runs/<id>/prototype.json` and link it from the draft product spec. Translate the selected behavior into testable criteria and list rejected behavior under exclusions. Example for a spec where AC-2 covers undo:

   ```json
   {
     "question": "How does an editor recover a deleted draft?",
     "variants": [
       {"name":"Undo","behavior":"Restore the draft from a toast","reason":"One click in the common case"},
       {"name":"Confirm","behavior":"Ask before deletion","reason":"Interrupts every deletion"}
     ],
     "selected":"Undo",
     "criteria":["AC-2"]
   }
   ```

6. Run `python -B <plugin-root>/skills/factory-prototype/scripts/compare.py <prototype.json> <spec.md>` to validate the record and print a comparison. Resolve failures before requesting the product Gate 1 decision. The report carries no authority. Rebuild the approved behavior independently and test against the recorded scenarios.
