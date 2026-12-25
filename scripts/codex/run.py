"""Factory checkpoints for one integration checkout, including T3 child waves."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import waves

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".agents/plugins/0g-factory/hooks"))
from stop_quality_gate import validate_verification_receipt, _extract_expected_acs
sys.path.insert(0, str(Path(__file__).resolve().parents[2] /
                       ".agents/plugins/0g-factory/skills/factory-qa-gate/scripts"))
import quality


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
    temporary.replace(path)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE)


def run_folder(root, run_id):
    require(re.fullmatch(r"RUN-\d{8}-\d{3,}", run_id), "Invalid run ID")
    folder = root / "factory/runs" / run_id
    require(folder.resolve() == folder, "Redirected run folder")
    return folder


def load_run(root, run_id):
    folder = run_folder(root, run_id)
    gate = read(folder / "gate1-approved.json")
    require(gate["runId"] == run_id and gate["targetProject"] == "." and
            gate["approvedBy"].strip() and gate["approvedAtUtc"].strip(), "Check Gate 1 identity")
    spec = root / gate["specPath"]
    require(spec.resolve().parent == root / "factory/specs" and
            re.fullmatch(r"SPEC-\d+-.+\.md", spec.name) and sha(spec) == gate["specSha256"],
            "Restore the approved spec or obtain fresh Gate 1 approval")
    return folder, gate


def snapshot(root):
    paths = git(root, "ls-files", "--modified", "--others", "--exclude-standard", "-z")
    digest = hashlib.sha256(git(root, "diff", "--cached", "--binary", "HEAD", "--",
                                ".", ":(exclude)factory/runs"))
    for raw in sorted(set(paths.split(b"\0"))):
        if not raw or raw.startswith(b"factory/runs/"):
            continue
        path = root / os.fsdecode(raw)
        require(not path.is_symlink(), "Review changed symlink before continuing")
        digest.update(raw + b"\0")
        digest.update(sha(path).encode() if path.is_file() else b"deleted")
    return digest.hexdigest()


def validate_qa(folder, gate, root):
    progress = folder / "codex-progress.json"
    quality.check(root, folder, read(progress).get("lintBaseline") if progress.exists() else None)
    receipt = folder / "verification-passed.json"
    audit = read(folder / "traces/test-diff-audit.json")
    require(isinstance(audit.get("newTestFiles"), list) and
            isinstance(audit.get("newTestFunctions"), list), "Complete the test diff audit")
    data = read(receipt)
    require(data["runId"] == gate["runId"] and data["specPath"] == gate["specPath"],
            "Receipt belongs to another run")
    valid, errors = validate_verification_receipt(receipt, folder, root, audit)
    require(valid, "Invalid QA receipt: " + ", ".join(errors))
    return data


def parent_gate(root, folder, policy, spec_path):
    """Only an in-process authenticated parent can start or continue a policy run."""
    require(policy.folder == folder, "Reconnect the parent for this run")
    spec = root / spec_path
    require(spec.resolve() == spec and spec.parent == root / "factory/specs" and
            re.fullmatch(r"SPEC-\d+-.+\.md", spec.name), "Invalid spec path")
    digest = sha(spec)
    decision_path = folder / "gate1-decision.json"
    approved = folder / "gate1-approved.json"
    prior = read(decision_path) if approved.exists() else None
    if approved.exists():
        require(prior["digest"] == digest, "Restore the approved spec or request a new run")
    result = policy.gate("gate1", digest)
    if result["status"] != "ready":
        return result
    decision = result["decision"]
    fields = dict(runId=folder.name, specPath=spec.relative_to(root).as_posix(),
                  targetProject=".", specSha256=digest, approvalMode=decision["mode"],
                  approvedBy="user" if decision["decisionBasis"] == "human" else "policy",
                  decisionBasis=decision["decisionBasis"], decisionRef=decision["decisionRef"],
                  repository=decision["repository"], scope=decision["scope"], policyVersion=1)
    if approved.exists():
        gate = read(approved)
        require(prior == decision and all(gate.get(k) == v for k, v in fields.items()),
                "Reconcile the original Gate 1 decision with the authenticated parent")
    else:
        write(approved, dict(fields, approvedAtUtc=datetime.now(timezone.utc).isoformat()))
    return result


def execute(root, action, run_id, *args, policy=None):
    folder = run_folder(root, run_id)
    if policy is None:
        require(not any((folder / name).exists() for name in ("run-policy.json", "gate1-decision.json")),
                "Reconnect this policy run to its authenticated parent host")
    else:
        require(policy.folder == folder, "Policy belongs to another run")
        current = policy.status()
        if action == "status" or current["status"] != "ready":
            return current
        spec_path = args[1] if action == "start" else read(folder / "gate1-approved.json")["specPath"]
        result = parent_gate(root, folder, policy, spec_path)
        if result["status"] != "ready":
            return result
    folder, gate = load_run(root, run_id)
    if policy is None:
        require("policyVersion" not in gate and gate.get("approvalMode", "standard") == "standard"
                and gate.get("decisionBasis", "human") == "human" and gate["approvedBy"] != "policy",
                "Standalone runs require a human Standard decision")
    mode = gate.get("approvalMode", "standard")
    scope = gate["scope"] if policy is not None else {"steps": []}
    context = dict(runId=run_id, mode=mode, scope=scope)
    if action == "status":
        return dict(context, status="ready", reason="Standard Gate 1 recorded. Check QA before delivery")
    require(not git(root, "rev-parse", "--show-prefix").strip(), "Start at the repository root")
    base = git(root, "rev-parse", "HEAD").decode().strip()
    graph = folder / "task-graph.json"
    progress = folder / "codex-progress.json"
    active = folder.parent / ".active_run"
    receipt = folder / "verification-passed.json"
    if active.exists():
        other = read(active)
        require(other.get("runId") == run_id or other.get("status") in ("gate2_approved", "shipped", "build_complete"),
                "Resolve the other active run first")
    starting = action == "start"
    if starting:
        require(not progress.exists() and not receipt.exists() and not (folder / "release-packet.md").exists(),
                "Existing evidence found. Resume or use a fresh run")
        plan = read(root / args[0])
        plan.update(runId=run_id, spec_id="-".join(Path(gate["specPath"]).stem.split("-", 2)[:2]),
                    specSha256=gate["specSha256"], target_project=".", base_head_ref=base)
    else:
        plan = read(graph)
        state = read(progress)
        require(state["approval"] == sha(folder / "gate1-approved.json") and
                state["graph"] == sha(graph) and plan["runId"] == run_id and
                plan["base_head_ref"] == base and plan["specSha256"] == gate["specSha256"],
                "Restore the checkpoint base and task graph before resuming")
    tasks = [t for wave in plan["waves"] for t in wave["tasks"]]
    ids = [t["id"] for t in tasks]
    expected, _ = _extract_expected_acs(folder, root, gate["specPath"])
    require(expected and ids and len(ids) == len(set(ids)) and
            all(t["owned_paths"] and t["title"] and t["instructions"] for t in tasks) and
            set(expected) == {ac for t in tasks for ac in t["acceptance_criteria"]} and
            isinstance(plan["stack_profile"], dict), "Check task identities, paths and AC coverage")
    lint_pin = quality.baseline(root)
    if not starting:
        require(state.get("lintBaseline") == lint_pin, "Restore the original lint baseline")
    if action != "wave" or args[0] in ("plan", "reserve"):
        quality.context(root, tasks, gate["specSha256"], expected)
    current = snapshot(root)
    if starting:
        if graph.exists():
            require(read(graph) == plan, "Existing task graph conflicts with approved run")
        else:
            write(graph, plan)
        state = dict(graph=sha(graph), approval=sha(folder / "gate1-approved.json"),
                     completed={}, worktree=current, lintBaseline=lint_pin)
        write(progress, state)
    done = state["completed"]
    require(list(done) == ids[:len(done)] and all(v.strip() for v in done.values()),
            "Missing checkpoint evidence")
    remaining = ids[len(done):]
    if action == "wave":
        require(args[0] == "status" or not (folder / "release-packet.md").exists(),
                "Release packet exists. Wave state is frozen")
        if args[0] == "plan" and not state.get("t3", {}).get("batch"):
            require(current == state["worktree"], "Reconcile changes before planning")
        previous = json.dumps(state, sort_keys=True)
        result = waves.event(plan, state, current, *args)
        if json.dumps(state, sort_keys=True) != previous:
            write(progress, state)
        return dict(result, **context)
    status = "implementing"
    if action == "checkpoint":
        require(remaining and len(args) == 2 and args[0] == remaining[0] and args[1].strip(),
                "Provide the next task ID and evidence")
        waves.integrate(state, args[0])
        done[remaining.pop(0)] = args[1]
        state.update(worktree=current)
        write(progress, state)
    else:
        require(current == state["worktree"], "Worktree conflict. Reconcile changes against the checkpoint")
        if action == "review":
            require(not remaining, "Finish outstanding tasks before review")
            routing = state.get("t3", {})
            if routing.get("engine") in ("native", "worktree"):
                require(waves.passing(routing, current), "T3 review and QA must pass on this revision")
            require(receipt.is_file() and receipt.stat().st_mtime_ns >= progress.stat().st_mtime_ns,
                    "Run QA again after the last checkpoint")
            data = validate_qa(folder, gate, root)
            if policy is not None:
                require(data.get("qaApproved") is True and data.get("reviewerApproved") is True and
                        data.get("specSha256") == gate["specSha256"], "Require current QA and independent review")
            commands = [c.get("command") or c.get("name") for c in data["commands"]]
            for key, cmd in plan["stack_profile"].items():
                if key.endswith("_cmd") and cmd:
                    require(cmd in commands, "Missing stack command in receipt: " + key)
            prompt = "Awaiting human approval."
            if policy is not None and not scope["steps"]:
                prompt = "Build only. No external delivery requested."
            elif mode == "dark":
                prompt = "Revalidate operator policy and QA before delivery."
            lines = ["# Gate 2 review for " + plan["spec_id"], "", prompt, "",
                     "Approval mode " + mode, "Delivery scope " + json.dumps(scope, sort_keys=True),
                     "Repository " + gate.get("repository", "."),
                     "", "Run " + run_id + " from " + base, "Approved spec " + gate["specPath"],
                     "Worktree digest " + current, "", "## Completed tasks"]
            lines.extend("- " + k + " " + v for k, v in done.items())
            lines.extend(["", "## Verification", "See [receipt](verification-passed.json)."])
            lines.extend("- " + str(c) + " (exit 0)" for c in commands)
            lines.extend("- " + a["id"] + " passed. " + str(a.get("evidence", "See receipt"))
                         for a in data["acceptanceCriteria"])
            lines.extend(["", "## Changes", "~~~", git(root, "status", "--short").decode(),
                          git(root, "diff", "--stat", "HEAD").decode(), "~~~"])
            if policy and "stack" in scope:
                from native_release import stack_section
                lines.append(stack_section(folder, scope))
            packet = folder / "release-packet.md"
            with packet.open("x", encoding="utf-8") as stream:
                stream.write("\n".join(lines) + "\n")
            status = "gate2_pending"
        else:
            require(action in ("start", "resume"), "Unknown action")
            if (folder / "release-packet.md").exists():
                require(not remaining, "Incomplete run with existing packet")
                validate_qa(folder, gate, root)
                status = "gate2_pending"
    if policy is not None and status == "gate2_pending" and not scope["steps"]:
        evidence = read(receipt)
        require(evidence.get("qaApproved") is True and evidence.get("reviewerApproved") is True
                and evidence.get("specSha256") == gate["specSha256"], "Recheck QA before closing this build")
        decision = policy.gate("gate2", sha(folder / "release-packet.md"),
                               verified=True, spec_digest=gate["specSha256"])
        if decision["status"] != "ready":
            return decision
        status = "build_complete"
    write(active, dict(runId=run_id, specPath=gate["specPath"], targetProject=".", status=status,
                       ownerConversationId=os.getenv("CODEX_THREAD_ID", "")))
    return dict(context, status=status, remaining=remaining)


if __name__ == "__main__":
    try:
        print(json.dumps(execute(Path.cwd().resolve(), *sys.argv[1:])))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError,
            subprocess.SubprocessError) as error:
        print(json.dumps(dict(status="blocked", reason=str(error))))
        sys.exit(1)
