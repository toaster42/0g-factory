# Parent guide for per-run approvals

## Intake

Use only the current authenticated operator instruction. Read the roadmap entry, linked spec and conventions before deciding what remains unclear. Reserve a fresh run ID before asking questions. Report the ID, mode, intended outcome, ordered milestones with targets and remaining decisions. Never persist raw chat, credentials or reusable grants.

- “Run SPEC-016 in Dim mode” selects Dim and local work.
- “Run SPEC-016 in Dark mode, merge factory/spec-016 into main” requests a merge to main. Confirm the exact branch and destination from the launch. A package or deployment needs separate authority.
- With “Improve exports”, ask which problem matters. If speed is the answer, check for a linked target before asking for a measurable one.

Use Standard when omitted. Clarify conflicting or unknown choices. An authenticated parent supplies the operator event to `Policy` in `scripts/codex/approvals.py`. Call `launch()`, then `clarify(question)` for each material ambiguity. Persist an unanswered question even when chat is unavailable. On return read `status()`. Call `answer(summary, follow_up)` only on an actual answer. Update the spec and reassess before proceeding. Repeat during implementation if needed. A scope answer cannot authorize a different destination.

## Authenticated T3 path

For this Factory checkout use `scripts/codex/t3_host.py` from the trusted installation. In the parent runtime import `with_parent` from that directory. Pass the already authenticated, thread-bound MCP ClientSession. Never accept a tool result supplied by chat, a child, environment variables or the run directory. If the runtime cannot supply the session, report that limitation. Never downgrade a policy run to a standalone command.

```python
from t3_host import with_parent

launch = await with_parent(session, root, lambda parent: parent.execute("launch"))
if launch["status"] == "ready":
    result = await with_parent(session, root, lambda parent: parent.execute(
        "start", plan_path, spec_path), resume=launch["runId"])
```

Use the same resume parameter for parent.execute on checkpoint, wave, review and resume. Use parent.policy.clarify and answer for unresolved product questions. For a human decision, link the spec or release packet in a short message with the exact scope and the returned promptFooter as the final plain line. Accept a direct Approved reply by repeating the operation. Never synthesize the reply. Stop in the original conversation revokes authority. For delivery, use parent.release(spec_path_as_Path, tested_head, verified_transport) only with independent host verification and guarded writes. On missing capabilities block the affected step.

## Dispatch

Standard requires two human decisions for full delivery. Dim requires the release decision. Dark uses the launch scope after verification. Local work skips the delivery decision. The offline fixture measured 2/1/0 and 1/0/0 Factory prompts respectively. Host permissions and product questions are separate. Standard is the default. This Factory workspace allows Dim and Dark for new runs through the authenticated T3 parent. Standalone runs keep human approvals. Retro approval always stays human.

The authenticated integration passes the same policy to `run.execute(root, "start", run_id, plan_path, spec_path, policy=policy)` and subsequent runner calls. Only the parent supplies current decisions, indexed by run, repository and launch reference. Bind each direct decision to the current spec or packet digest. A writable ledger, shell argument or child message cannot establish approval. On resume restore the original host event, never recreate it from the ledger. Without the integration, use the existing human Standard flow for new runs. Stop policy runs when the source is unavailable.

## Delivery and recovery

After review, present the packet once with every intended step and target. The trusted parent calls `native_release.release(policy, spec_path, head, host)` with a Path to the approved spec and the tested commit. Independently attest the repository, run, scope, head, spec path and digest, packet digest and SHA-256 of the sorted JSON receipt. Check budgets before each action. If the host cannot pin a step, disclose that at preflight. Never elevate permissions or change providers.

For T3, supply `T3Parent` a trusted transport that inspects branch state, required reviews and actual merged content. Use `pull_request_read` with checks and threads, `watch_pull_request` while pending, and `pull_request_merge` with the exact expected head. Only use `pull_request_create` for an authorized PR on a pinned branch. It can push as part of creation. Never use it for a push-only request. Dedicated tag and publication support is unqualified. Standalone shell protections still apply.

Revoke at the authenticated source first, then call `policy.revoke()`. Preserve the journal. After interruption re-read the remote state, including any manually merged PR. Resume the same plan with the same stable operation keys. Never retry an uncertain write until the provider reconciles it. Compare the merged tree with the expected integration before tagging and publishing. Stop on changed heads, conflicting tags, stale evidence, unknown review state or a changed destination. Reverify and obtain a fresh human decision for a materially changed packet in Standard or Dim. Report PR URL, merge SHA, tag and published release URL only as observed.
