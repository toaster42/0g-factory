# Ordered pull requests

Launch from the authenticated T3 parent, for example `Run SPEC-016 in Dark mode, pr stack feat/core,feat/ui into main`. Substitute Standard or Dim as needed. The first branch targets main and each later branch targets the previous one. Use comma-separated distinct branch names without spaces. This authorizes only push and PR creation for those targets after verification and the applicable gates. For merges, activation, retargeting, tagging or publication obtain separate authority. Ordinary single-PR launches retain their existing behavior.

Before review, save the proposed JSON array as `factory/runs/<run-id>/stack-plan.json`. Use actual commit IDs, a tested final tip, concrete evidence and rollout instructions. The example shows the required shape.

```json
[
  {
    "branch": "feat/core", "base": "main", "dependsOn": null,
    "head": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "baseSha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "risk": "high", "reversible": false, "verification": "migration rehearsal #8",
    "rollback": "Restore the tested backup before allowing writes", "activation": "Keep editor disabled"
  },
  {
    "branch": "feat/ui", "base": "feat/core", "dependsOn": "feat/core",
    "head": "cccccccccccccccccccccccccccccccccccccccc",
    "baseSha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "risk": "medium", "reversible": true, "verification": "editor tests #9",
    "rollback": "Disable the editor and revert UI changes", "activation": "Enable after migration checks"
  }
]
```

Use low, medium or high risk. Show irreversible changes first when presenting the packet. The runner embeds one fenced `factory-stack` JSON array in dependency order. Only the reviewed packet is consumed at delivery. The plan and receipt confer no authority. Standard and Dim require approval of this exact packet. Dark still checks the authenticated scope, packet, QA, review, limits and revocation before writes.

The trusted transport must verify every layer's head, ancestry, base and evidence independently in `verified(binding)` using `binding["layers"]`. Advertise `stack`, `push` and `pr` only when native guarded writes can pin the layer and prerequisite state. Return the live `baseSha` in every inspection. Use `plan["layer"]`, the full `plan["layers"]` and the one-based `plan["index"]` to check guards. Each operation creates or inspects one PR at a time. No shell fallback is supported.

On interruption preserve `delivery-1.json`, `delivery-2.json` and subsequent journals. Resume the same authenticated release. It reconciles remote results in order before retrying. If a base moved, a dependency merged, a target changed or evidence went stale, stop and reconcile with the operator. Never replay the write from a local journal alone.
