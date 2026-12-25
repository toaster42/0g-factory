"""Parent-only entry point for one approved release or its reconciliation.

The host supplies current authenticated operator events to Policy and an
independent verification attestation via host.verified(). Never load either
from the working tree. A denied capability cannot fall back to a CLI grant.
"""
from copy import deepcopy
from hashlib import sha256
import json
import re

from delivery import Blocked, deliver, reconcile, require
from run import read, validate_qa, write


def blocked(reason):
    return dict(status="blocked", reason=reason, results={})


def packet_layers(packet, scope, head):
    """Validate the reviewed stack against the ordered authenticated targets."""
    text = packet.decode("utf-8-sig")
    markers = re.findall(r"(?m)^\x60{3}factory-stack\s*$", text)
    if "stack" not in scope:
        require(not markers, "Stack delivery needs an explicit launch")
        return None
    match = re.search(r"(?ms)^\x60{3}factory-stack\r?\n(.*?)^\x60{3}\r?$", text)
    require(len(markers) == 1 and match, "Include exactly one factory-stack block")

    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "Duplicate stack fields")
        return dict(pairs)

    layers = json.loads(match[1], object_pairs_hook=unique)
    require(isinstance(layers, list) and len(layers) == len(scope["stack"]),
            "Check the layer count")
    previous = None
    seen = set()
    for layer, branch in zip(layers, scope["stack"]):
        require(set(layer) == {"branch", "base", "dependsOn", "head", "baseSha", "risk",
                               "reversible", "rollback", "activation", "verification"}
                and layer["branch"] == branch
                and layer["dependsOn"] == (previous["branch"] if previous else None)
                and layer["base"] == (previous["branch"] if previous else scope["base"])
                and (not previous or layer["baseSha"] == previous["head"])
                and all(re.fullmatch("[0-9a-f]{40}", layer[k]) for k in ("head", "baseSha"))
                and layer["head"] not in seen and layer["head"] != layer["baseSha"]
                and layer["risk"] in ("low", "medium", "high")
                and type(layer["reversible"]) is bool
                and all(isinstance(layer[k], str) and layer[k].strip()
                        for k in ("rollback", "activation", "verification")),
                "Check layer order, targets, pins, risk, evidence, rollback and activation")
        seen.update((layer["head"], layer["baseSha"]))
        previous = layer
    require(head is None or previous["head"] == head, "Stack tip must match tested candidate")
    return layers


def stack_section(folder, scope):
    """Render proposed metadata as data only. It confers no authority."""
    path = folder / "stack-plan.json"
    if path.is_symlink() or path.resolve().parent != folder.resolve():
        raise ValueError("Require a run-local stack plan")
    fence = "`" * 3
    block = fence + "factory-stack\n" + path.read_text(encoding="utf-8-sig") + "\n" + fence
    try:
        layers = packet_layers(block.encode(), scope, None)
    except Blocked as error:
        raise ValueError(str(error)) from error
    summary = ["", "## Stack review (irreversible first)", ""]
    for layer in sorted(layers, key=lambda item: item["reversible"]):
        reversal = "reversible" if layer["reversible"] else "irreversible"
        summary.append(f"- {layer['branch']} into {layer['base']} ({layer['risk']} risk, {reversal})")
    return "\n".join([*summary, "", fence + "factory-stack", json.dumps(layers, indent=2), fence])


def deliver_stack(folder, plan, host, authorize):
    """Reuse ordinary guarded delivery with a separate journal per layer."""
    results = {}
    try:
        targets = []
        for index, layer in enumerate(plan["layers"], 1):
            scope = dict(branch=layer["branch"], base=layer["base"], steps=["push", "pr"])
            target = dict(plan, scope=scope, index=index, layer=layer)
            require({"stack", "push", "pr"} <= set(host.probe(target)),
                    "Require native support for guarding the complete stack")
            targets.append(target)

        def guard(step):
            for completed in targets[:len(results)]:
                pin = completed["layer"]
                remote = host.inspect(completed, pin["head"])
                observed = reconcile(completed, pin["head"], remote)
                require(observed == results[pin["branch"]], "A prerequisite PR changed")
            return authorize(step)

        for target in targets:
            layer = target["layer"]
            outcome = deliver(folder, target, layer["head"], host, guard)
            results[layer["branch"]] = outcome["results"]
            if outcome["status"] != "ready":
                return dict(outcome, results=results)
        return dict(status="ready", reason="Verified all stacked PRs", results=results)
    except Exception:
        return dict(status="blocked", reason="Check native stack support and targets", results=results)


def release(policy, spec, head, host):
    """Revalidate the exact tested candidate before every native operation.

    verified(binding) compares against the trusted QA result for that commit.
    within_limits(run_id, limits) must account for the proposed operation.
    The same host implements the provider interface described in delivery.py.
    """
    folder = policy.folder
    root = folder.parents[2]

    def check():
        try:
            current = policy.status()
            if current["status"] != "ready":
                return current
            if (not re.fullmatch("[0-9a-f]{40}", head) or spec.resolve().parent != root / "factory/specs"
                    or spec.is_symlink() or not re.fullmatch(r"SPEC-\d+-.+\.md", spec.name)):
                return blocked("Check candidate commit and approved spec path")
            path = spec.relative_to(root).as_posix()
            gate = dict(runId=policy.run_id, specPath=path)
            receipt = validate_qa(folder, gate, root)
            spec_hash = sha256(spec.read_bytes()).hexdigest()
            if (receipt.get("specSha256") != spec_hash or receipt.get("qaApproved") is not True
                    or receipt.get("reviewerApproved") is not True):
                return blocked("Require current QA and independent review on the approved spec")
            packet = (folder / "release-packet.md").read_bytes()
            if not packet.strip():
                return blocked("Prepare the release packet before delivery")
            packet_hash = sha256(packet).hexdigest()
            binding = dict(gate, repository=policy.repository, head=head, specSha256=spec_hash,
                           scope=current["scope"], packetSha256=packet_hash,
                           receiptSha256=sha256(json.dumps(receipt, sort_keys=True,
                                                       allow_nan=False).encode()).hexdigest())
            layers = packet_layers(packet, current["scope"], head)
            if layers:
                binding["layers"] = layers
            if host.verified(deepcopy(binding)) is not True:
                return blocked("Reverify the current candidate, receipt and packet with the parent host")
            if host.within_limits(policy.run_id, deepcopy(current["limits"])) is not True:
                return blocked("Resolve exceeded or unmeasurable run limits")
            result = policy.gate("gate2", packet_hash, verified=True, spec_digest=spec_hash)
            if layers:
                result["layers"] = layers
                result["reviewOrder"] = [item["branch"] for item in
                                         sorted(layers, key=lambda item: item["reversible"])]
            return result
        except Blocked as error:
            return blocked(str(error))
        except Exception:
            return blocked("Check the packet, QA receipt and trusted parent connection")

    initial = check()
    if initial["status"] != "ready" or not initial["scope"]["steps"]:
        return initial
    plan = deepcopy({k: initial[k] for k in ("runId", "repository", "scope")})

    def authorize(step):
        live = check()
        if live["status"] != "ready":
            return live
        return step in plan["scope"]["steps"] and live["decision"] == initial["decision"]

    if "layers" in initial:
        plan["layers"] = initial["layers"]
        result = deliver_stack(folder, plan, host, authorize)
    else:
        result = deliver(folder, plan, head, host, authorize)
    active = folder.parent / ".active_run"
    if result["status"] == "ready" and active.exists():
        try:
            marker = read(active)
            if marker.get("runId") == policy.run_id and marker.get("status") == "gate2_pending":
                write(active, dict(marker, status="shipped"))
        except (OSError, ValueError, AttributeError):
            result.update(status="blocked", reason="Delivery verified. Reconcile the active run marker")
    return result

class T3Parent:
    """Map a trusted parent transport to T3 PR tools.

    The transport owns QA, budgets, branch/merge-tree inspection, required
    reviews, and any separately probed push/tag/publication operations. Its
    guarded_call must pin the working branch and reject stale observations.
    Only advertise steps whose preconditions the host can actually enforce.
    """

    def __init__(self, transport):
        self.transport = transport
        self.verified = transport.verified
        self.within_limits = transport.within_limits

    def probe(self, plan):
        tools = self.transport.tools()
        steps = set(self.transport.probe(plan))
        if "pull_request_read" not in tools:
            return steps & {"push"}
        if "pull_request_create" not in tools:
            steps.discard("pr")
        if "pull_request_merge" not in tools:
            steps.discard("merge")
        return steps

    def inspect(self, plan, head):
        remote = deepcopy(self.transport.inspect(plan, head))
        pr = remote["pr"]
        if pr is None:
            return remote
        details = self.transport.call("pull_request_read", dict(
            repository=plan["repository"], number=pr["number"], include=["checks", "threads"]))
        if (details["repository"] != plan["repository"] or details["number"] != pr["number"]
                or details["headSha"] != head or details["headBranch"] != plan["scope"]["branch"]
                or details["baseBranch"] != plan["scope"]["base"] or details["url"] != pr["url"]
                or details["state"] != pr["state"]):
            raise ValueError("Reconcile the native PR identity")
        checks = details["checks"]
        if checks["failed"]:
            pr["checks"] = "failed"
        elif checks["pending"] or checks.get("incomplete"):
            pr["checks"] = "pending"
        if details["unresolvedThreads"] or details.get("unresolvedThreadsTruncated"):
            pr["reviews"] = "pending"
        pr["mergeable"] = (pr.get("mergeable") is True and details["mergeability"] == "mergeable"
                           and details["isDraft"] is False)
        return remote

    def watch(self, url):
        self.transport.call("watch_pull_request", dict(url=url, until="merged"))

    def apply(self, step, plan, head, remote, key):
        if step == "pr":
            scope = plan["scope"]
            tool = "pull_request_create"
            args = dict(head=scope["branch"], base=scope["base"], stack=False,
                        title="Factory run " + plan["runId"], body="Verified revision " + head)
        elif step == "merge":
            tool = "pull_request_merge"
            args = dict(repository=plan["repository"], number=remote["pr"]["number"],
                        expectedHeadSha=head, auto=False, stack=False)
        else:
            return self.transport.apply(step, plan, head, remote, key)
        self.transport.guarded_call(tool, args, plan, head, remote, key)
