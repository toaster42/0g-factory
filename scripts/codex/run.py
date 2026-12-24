"""Factory checkpoints for one integration checkout, including T3 child waves."""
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


def load_run(root, run_id):
    require(re.fullmatch(r"RUN-\d{8}-\d{3,}", run_id), "Invalid run ID")
    folder = root / "factory/runs" / run_id
    require(folder.resolve() == folder, "Redirected run folder")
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


def execute(root, action, run_id, *args):
    folder, gate = load_run(root, run_id)
    require(not git(root, "rev-parse", "--show-prefix").strip(), "Start at the repository root")
    base = git(root, "rev-parse", "HEAD").decode().strip()
    graph = folder / "task-graph.json"
    progress = folder / "codex-progress.json"
    active = folder.parent / ".active_run"
    receipt = folder / "verification-passed.json"
    if active.exists():
        other = read(active)
        require(other.get("runId") == run_id or other.get("status") in ("gate2_approved", "shipped"),
                "Resolve the other active run first")
    starting = action == "start"
    if starting:
        require(not progress.exists() and not receipt.exists() and not (folder / "release-packet.md").exists(),
                "Existing evidence found. Resume or use a fresh run")
        plan = read(Path(args[0]))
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
    current = snapshot(root)
    if starting:
        if graph.exists():
            require(read(graph) == plan, "Existing task graph conflicts with approved run")
        else:
            write(graph, plan)
        state = dict(graph=sha(graph), approval=sha(folder / "gate1-approved.json"),
                     completed={}, worktree=current)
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
        return result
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
            commands = [c.get("command") or c.get("name") for c in data["commands"]]
            for key, cmd in plan["stack_profile"].items():
                if key.endswith("_cmd") and cmd:
                    require(cmd in commands, "Missing stack command in receipt: " + key)
            lines = ["# Gate 2 review for " + plan["spec_id"], "", "Awaiting human approval.",
                     "", "Run " + run_id + " from " + base, "Approved spec " + gate["specPath"],
                     "Worktree digest " + current, "", "## Completed tasks"]
            lines.extend("- " + k + " " + v for k, v in done.items())
            lines.extend(["", "## Verification", "See [receipt](verification-passed.json)."])
            lines.extend("- " + str(c) + " (exit 0)" for c in commands)
            lines.extend("- " + a["id"] + " passed. " + str(a.get("evidence", "See receipt"))
                         for a in data["acceptanceCriteria"])
            lines.extend(["", "## Changes", "~~~", git(root, "status", "--short").decode(),
                          git(root, "diff", "--stat", "HEAD").decode(), "~~~"])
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
    write(active, dict(runId=run_id, specPath=gate["specPath"], targetProject=".", status=status,
                       ownerConversationId=os.getenv("CODEX_THREAD_ID", "")))
    return dict(status=status, remaining=remaining)


if __name__ == "__main__":
    try:
        print(json.dumps(execute(Path.cwd().resolve(), *sys.argv[1:])))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError,
            subprocess.SubprocessError) as error:
        print(json.dumps(dict(status="blocked", reason=str(error))))
        sys.exit(1)
