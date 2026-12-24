"""Parent-only T3 coordination. The host agent supplies live capabilities and child events."""
from pathlib import PurePosixPath


def require(ok, message):
    if not ok:
        raise ValueError(message)


def path(value):
    p = PurePosixPath(value.replace("\\", "/").casefold())
    require(p.parts and not p.is_absolute() and ".." not in p.parts and ":" not in str(p)
            and not any(c in str(p) for c in "*?[]"), "Use concrete repository-relative paths")
    return p


def owns(parent, child):
    return parent == child or parent in child.parents


def route(plan, host, mode, slots):
    require(host in ("native", "worktree", "unavailable", "denied", "other"), "Unknown host capability")
    require(mode in ("auto", "serial", "parallel"), "Unknown mode")
    if mode == "serial":
        return "sequential", "explicit serial mode"
    if host == "other":
        return "default", "outside T3"
    if host in ("denied", "unavailable") or slots < 1:
        return "sequential", "T3 capability " + (host if slots else "at capacity")
    if len(plan["waves"]) == 1 and len(plan["waves"][0]["tasks"]) == 1:
        return "sequential", "single task fast path"
    return host, "confirmed T3 session and available tools"


def batch(plan, completed, limit):
    selected, paths = [], []
    for wave in plan["waves"]:
        for task in wave["tasks"]:
            if task["id"] in completed:
                continue
            require(set(task.get("depends_on", [])) <= (set(completed) | set(selected)),
                    "Missing dependency or invalid graph order")
            owned = list(map(path, task["owned_paths"]))
            if (not set(task.get("depends_on", [])) <= set(completed)
                    or any(owns(a, b) or owns(b, a) for a in paths for b in owned)):
                break
            selected.append(task["id"])
            paths.extend(owned)
            if len(selected) == limit:
                break
        if selected:
            return selected
    return []


def passing(state, revision):
    checks = state["checks"]
    return (state.get("revision") == revision and set(checks) == {"review", "qa"}
            and all(c["status"] == "passed" for c in checks.values()))


def event(plan, progress, revision, action, *args):
    """Reserve before dispatch. An uncertain launch stays reserved until reconciled."""
    state = progress.get("t3")
    done = progress["completed"]
    if action == "plan":
        host, mode, slots = args
        slots = int(slots)
        engine, reason = route(plan, host, mode, slots)
        if state and state["engine"] in ("native", "worktree"):
            require(engine == state["engine"], "Reconcile existing T3 run before changing route")
            if state["batch"] or state["checks"]:
                state["limit"] = slots
                return state
        state = progress["t3"] = dict(engine=engine, reason=reason, batch={}, checks={}, limit=slots,
                                      history=state["history"] if state else [])
        if engine in ("native", "worktree"):
            state["batch"] = {k: dict(status="ready") for k in batch(plan, done, slots)}
            if not state["batch"]:
                state.update(revision=revision, checks={k: dict(status="ready") for k in ("review", "qa")})
        return state
    require(state and state["engine"] in ("native", "worktree"), "Plan a supported T3 wave first")
    if action == "status":
        return state
    group = state["batch"] or state["checks"]
    if state["checks"] and action == "recheck":
        evidence, = args
        require(evidence.strip() and all(c["status"] not in ("reserved", "running") for c in group.values()),
                "Settle all checks and explain remediation first")
        state["history"].append(dict(checks=group, revision=state["revision"], remediation=evidence))
        state.update(revision=revision, checks={k: dict(status="ready") for k in ("review", "qa")})
        progress["worktree"] = revision
        return state
    if state["checks"] and action not in ("failed", "cancelled", "attach", "unlaunched"):
        require(state["revision"] == revision, "Integrated revision changed during review")
    task, *details = args
    child = group[task]
    status = child["status"]
    if action == "reserve":
        require(status == "ready" and not any(c["status"] in ("failed", "cancelled") for c in group.values()),
                "Reconcile previous dispatch first")
        require(sum(c["status"] in ("reserved", "running") for c in group.values()) < state["limit"],
                "Concurrency limit reached")
        child.update(status="reserved")
    elif action == "unlaunched":
        evidence, = details
        require(status == "reserved" and evidence.strip(), "Confirm host rejected the launch")
        child.update(status="cancelled", evidence=evidence)
    elif action == "attach":
        ref, = details
        require(status == "reserved" and ref.strip() and all(c.get("ref") != ref for c in group.values()),
                "Expected reserved task and unique child reference")
        child.update(status="running", ref=ref)
    elif action in ("failed", "cancelled", "passed"):
        evidence, *files = details
        require(status == "running" and evidence.strip(), "Expected running task and evidence")
        if action == "passed" and state["batch"]:
            spec = next(t for w in plan["waves"] for t in w["tasks"] if t["id"] == task)
            owned = list(map(path, spec["owned_paths"]))
            require(files and all(any(owns(p, path(f)) for p in owned) for f in files),
                    "Missing or out-of-scope changes")
        else:
            require(not files, "Checks must be read-only")
        child.update(status=action, evidence=evidence, files=files)
    elif action == "retry":
        require(status in ("failed", "cancelled") and details and details[0].strip()
                and all(c["status"] not in ("reserved", "running") for c in group.values()),
                "Confirm terminal outcomes and reconcile outstanding work before retry")
        state["history"].append(dict(task=task, reconciliation=details[0], **child))
        group[task] = dict(status="ready")
    else:
        raise ValueError("Unknown T3 event")
    return state


def integrate(progress, task):
    state = progress.get("t3", {})
    if state.get("engine") in ("native", "worktree"):
        group = state["batch"]
        require(task in group and all(c["status"] == "passed" for c in group.values()),
                "Complete and inspect the entire batch before checkpointing")
        state["history"].append(dict(task=task, **group.pop(task)))
