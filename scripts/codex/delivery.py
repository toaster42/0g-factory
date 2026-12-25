"""Reconcile native parent operations. No shell, credentials or provider fallback.

The trusted adapter probes supported operations and inspects the exact repository,
branch, PR (including merged PRs), tag and published release. Missing resources
are explicit None. Ambiguous, inaccessible or incomplete observations must raise.
verifiedHead attests an independent comparison of the actual merged tree with the
expected integration of that head into the base. A PR's head alone cannot do so.

apply must condition writes on the observed state, including expected PR head
and merge eligibility, and deduplicate by key. Never advertise a step that
cannot be guarded. watch schedules the native checks/reviews notification.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


from approvals import STEPS


class Blocked(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def url(value):
    parsed = urlsplit(value)
    require(parsed.scheme == "https" and parsed.hostname and not parsed.username
            and not parsed.password and not parsed.query and not parsed.fragment,
            "Expected a public provider URL without credentials")
    return value


def reconcile(plan, head, remote):
    scope = plan["scope"]
    if "layer" in plan:
        require(remote["baseSha"] == plan["layer"]["baseSha"],
                "Stack base changed. Reverify the layer and packet")
    require(remote["repository"] == plan["repository"] and remote["branch"] == scope["branch"]
            and remote["base"] == scope["base"], "Provider returned a different delivery target")
    pr = remote["pr"]
    merged = pr is not None and pr["state"] == "merged"
    branch = remote["branchHead"]
    require(branch in (None, head), "Branch changed. Reverify the new head")
    results = {}
    if branch == head or merged:  # A manual merge may have deleted the feature branch.
        results["push"] = head
    if pr is not None:
        require("push" in results and pr["state"] in ("open", "merged")
                and pr["head"] == head, "PR changed. Reverify the head and destination")
        results["pr"] = url(pr["url"])
        if merged:
            require(pr["verifiedHead"] == head and re.fullmatch("[a-f0-9]{40}", pr["mergeSha"]),
                    "Reconcile the actual merged content with the verified revision")
            require(pr["checks"] == "passed" and pr["reviews"] == "approved",
                    "Verify required checks and reviews for the merged revision")
            results["merge"] = pr["mergeSha"]
    if "tag" in scope["steps"] and remote["tagTarget"] is not None:
        require("merge" in results and remote["tagTarget"] == results["merge"],
                "Existing tag conflicts with the verified merge. Inspect it before continuing")
        results["tag"] = scope["tag"]
    if "release" in scope["steps"] and remote["release"] is not None:
        release = remote["release"]
        require("tag" in results and release["tag"] == results["tag"]
                and release["target"] == results["merge"] and release["published"] is True
                and release["notesSha256"] == scope["releaseNotesSha256"],
                "Reconcile existing release, target and approved notes")
        results["release"] = url(release["url"])
    return results


def save(path, state):
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump(state, stream, indent=2)
    Path(stream.name).replace(path)


def deliver(folder, plan, head, provider, authorize):
    """Use an authenticated plan and a live parent authorization check for every step.

    authorize(step) revalidates the exact plan, packet, revision, QA and limits.
    Only literal True permits execution. Journal entries never confer authority.
    """
    results = {}
    step = "preflight"
    try:
        suffix = "-" + str(plan["index"]) if "layer" in plan else ""
        path = Path(folder) / ("delivery" + suffix + ".json")
        scope = plan["scope"]
        steps = scope["steps"]
        require(path.parent.name == plan["runId"] and plan["repository"]
                and re.fullmatch("[a-f0-9]{40}", head) and steps == STEPS[:len(steps)]
                and (not steps or (scope["branch"] and scope["base"] and scope["branch"] != scope["base"])),
                "Check the authenticated run, revision and ordered delivery targets")
        if "tag" in steps:
            require(scope["tag"].strip(), "Specify the authorized tag")
        if "release" in steps:
            require(re.fullmatch("[a-f0-9]{64}", scope["releaseNotesSha256"]),
                    "Bind publication to the approved notes")
        binding = [plan["runId"], plan["repository"], scope, head]
        if "layer" in plan:
            binding.append(plan["layers"])
        key = sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()
        state = dict(key=key, completed={}, intent=None)
        if path.exists():
            state = json.loads(path.read_text(encoding="utf-8"))
            require(state["key"] == key and list(state["completed"]) == steps[:len(state["completed"])],
                    "Reconcile the previous run, revision or delivery plan")
        capabilities = provider.probe(plan) if steps else ()
        if "layer" in plan:
            require("stack" in capabilities, "Require native guarded stack operations")
        for step in steps:
            remote = provider.inspect(plan, head)
            observed = reconcile(plan, head, remote)
            require(all(observed.get(k) == v for k, v in state["completed"].items()),
                    "Remote result changed or disappeared. Reconcile before retrying")
            decision = authorize(step)
            if decision is not True:
                if isinstance(decision, dict) and decision.get("status") in (
                        "blocked", "revoked", "awaiting_approval", "awaiting_clarification"):
                    return dict(status=decision["status"], reason=decision["reason"], results=results)
                raise Blocked("Revalidate parent authority, QA, packet and limits")
            if step not in observed:
                require(step in capabilities, "Native operation unavailable. Check host support for " + step)
                if step == "merge":
                    pr = remote["pr"]
                    if "pending" in (pr["checks"], pr["reviews"]):
                        provider.watch(observed["pr"])
                        raise Blocked("Resume after native checks and reviews complete")
                    require(pr["checks"] == "passed" and pr["reviews"] == "approved"
                            and pr["mergeable"] is True, "Resolve failed checks, reviews or conflicts")
                intent = key + "/" + step
                state["intent"] = intent
                save(path, state)
                provider.apply(step, plan, head, remote, intent)
                observed = reconcile(plan, head, provider.inspect(plan, head))
                require(step in observed and all(observed.get(k) == v for k, v in results.items()),
                        "Unconfirmed remote result. Reconcile before retrying")
            results[step] = observed[step]
            state["completed"][step] = observed[step]
            if state["intent"] == key + "/" + step:
                state["intent"] = None
            save(path, state)
        return dict(status="ready", reason="Requested delivery verified", results=results)
    except Blocked as error:
        reason = str(error)
    except PermissionError:
        reason = "Permission denied. Check native access for " + step
    except Exception:
        # Never copy host exceptions (which may contain credentials) into run output.
        reason = "Could not verify " + step + ". Check native access and reconcile before resuming"
    return dict(status="blocked", reason=reason, results=results)
