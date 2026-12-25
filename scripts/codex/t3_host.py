"""Authenticated T3 parent binding for SPEC-015. No standalone event input.

The embedding parent supplies its own authenticated MCP session. The run
ledger is a cache of decisions, never the source of those decisions.
"""
import asyncio
import hashlib
from pathlib import Path
import re
from datetime import datetime

from approvals import Policy, STEPS
import run


LAUNCH = re.compile(
    r"Run (SPEC-[0-9]+)(?: in (Standard|Dim|Dark) mode)?"
    r"(?:, (push|pr|merge|tag|release|pr stack) ([a-zA-Z0-9_/-]+(?:,[a-zA-Z0-9_/-]+)*) into ([a-zA-Z0-9_/-]+)"
    r"(?: as (v[0-9]+\.[0-9]+\.[0-9]+)(?: notes ([0-9a-f]{64}))?)?)?[.!]?",
    re.I | re.ASCII)
APPROVE = re.compile(r"Approve (gate[12]) (RUN-[0-9]+-[0-9]+) ([0-9a-f]{64})", re.I | re.ASCII)
PROMPT = re.compile(r"Factory approval: (gate[12]) (RUN-[0-9]+-[0-9]+) ([0-9a-f]{64})$")


def check(condition):
    if not condition:
        raise ValueError("Require current direct T3 operator evidence for this project and run")


def direct(item, thread):
    return (item.get("type") == "user_message" and item.get("createdBy") == "user"
            and item.get("creationSource") in ("web", "mobile")
            and item.get("sourceThreadId") == thread and item.get("visibility") == "local"
            and not item.get("senderThreadId") and not item.get("subagentId")
            and item.get("status") == "completed" and item.get("messageId"))


def identity(thread, message):
    # A single launch maps to one stable run, even across retries and midnight.
    stamp = datetime.fromisoformat(message["updatedAt"].replace("Z", "+00:00"))
    ref = thread + "/" + message["messageId"] + "/" + hashlib.sha256(message["text"].encode()).hexdigest()
    number = int(hashlib.sha256(ref.encode()).hexdigest()[:16], 16)
    return f"RUN-{stamp:%Y%m%d}-{number:03d}", ref


def project_binding(root, project):
    """Pin local work to a T3 project. Only verified GitHub targets can deliver."""
    top = run.git(root, "rev-parse", "--show-toplevel").decode().strip()
    check(Path(top).resolve() == root)
    repo = project.get("repositoryIdentity")
    if repo and repo.get("rootPath"):
        check(Path(repo["rootPath"]).resolve() == root)
    if (not repo or repo.get("provider") != "github"
            or not repo.get("owner") or not repo.get("name")):
        key = repo["canonicalKey"] if repo else ""
        binding = "\0".join((project["id"], str(root), key))
        return "local:" + hashlib.sha256(binding.encode()).hexdigest(), False

    name = repo["owner"] + "/" + repo["name"]
    check(repo["canonicalKey"] == "github.com/" + name)
    remote = repo.get("locator", {}).get("remoteName", "origin")
    return name, remote == "origin"


def check_delivery(root, name):
    """Local work may use a fork with a separate push destination."""
    accepted = {prefix + name + suffix for prefix in
                ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
                for suffix in ("", ".git")}
    for flags in ((), ("--push",)):
        urls = run.git(root, "remote", "get-url", "--all", *flags, "origin").decode().splitlines()
        check(len(urls) == 1 and urls[0] in accepted)


class T3Run:
    """Use only with the host's bound tool client and independently trusted workspace."""

    def __init__(self, call, root, *, resume=None):
        self.call = call
        self.root = Path(root).resolve()
        self.thread = call("orchestrator_capabilities", {})["parentThreadId"]
        check(self.thread)
        self.run_id = resume
        self.repository = None
        self.spec = None
        event = self._read(resume)
        self.run_id = event["runId"]
        self.repository = event["repository"]
        folder = run.run_folder(self.root, self.run_id)
        if resume is not None:
            check((folder / "run-policy.json").is_file())
        # Only this authenticated parent path enables per-run mode selection.
        # Policy calls _read again at every gate, including after resume.
        self.policy = Policy(folder, self.repository, self._read, automation=True)

    def _read(self, requested):
        check(self.call("orchestrator_capabilities", {})["parentThreadId"] == self.thread)
        args = dict(threadId=self.thread, limit=100, maxCharsPerItem=20000)
        page = self.call("t3_thread_read", args)
        t = page["thread"]
        check(t["threadId"] == self.thread and t["parentThreadId"] is None
              and t["relationshipToParent"] is None and not t.get("delegatedFrom")
              and t["archived"] is False and t["activeRunId"] and not t["worktreePath"])
        p = self.call("t3_project_read", {"projectId": t["projectId"]})
        check(p["id"] == t["projectId"] and not p.get("archivedAt") and not p.get("deletedAt")
              and Path(p["workspaceRoot"]).resolve() == self.root)
        name, can_deliver = project_binding(self.root, p)
        check(self.repository in (None, name))
        later = []
        reply = None
        active_operator = False
        for _ in range(20):
            check(page["thread"]["threadId"] == self.thread
                  and page["thread"]["activeRunId"] == t["activeRunId"])
            for item in sorted(page["items"], key=lambda x: x["position"], reverse=True):
                # A short answer applies only to the immediately preceding
                # local parent prompt. Never search backwards for a matching digest.
                if reply:
                    if (item["type"] == "assistant_message" and item["createdBy"] == "agent"
                            and item["creationSource"] == "provider" and item["visibility"] == "local"
                            and item["sourceThreadId"] == self.thread and not item.get("senderThreadId")
                            and not item.get("subagentId") and item["status"] == "completed"
                            and item["textTruncated"] is False):
                        prompt = PROMPT.fullmatch(item["text"].strip().split("\n")[-1])
                        if prompt:
                            later.append(("Approve " + " ".join(prompt.groups()), reply))
                    reply = None
                if item.get("runId") == t["activeRunId"] and item.get("type") == "user_message":
                    check(direct(item, self.thread))
                if not direct(item, self.thread):
                    continue
                check(item["textTruncated"] is False)
                active_operator |= item["runId"] == t["activeRunId"]
                text = item["text"].strip()
                if re.fullmatch(r"approved?[.!]?", text, re.I):
                    reply = item["messageId"]
                match = LAUNCH.fullmatch(text)
                if match:
                    rid, ref = identity(self.thread, item)
                    if requested is None:
                        check(item["runId"] == t["activeRunId"] and not later)
                    if requested in (None, rid):
                        check(active_operator)
                        if match[3] and not can_deliver:
                            raise ValueError("Delivery requires a verified GitHub origin")
                        if match[3]:
                            check_delivery(self.root, name)
                        check(self.spec in (None, match[1].upper()))
                        self.spec = match[1].upper()
                        return self._event(rid, ref, name, match, later)
                later.append((text, item["messageId"]))
                if requested is None:
                    raise ValueError("Use a direct Run SPEC-NNN in Dim mode instruction or clarify scope")
            cursor = page.get("earlierPosition")
            check(cursor is not None and cursor < args.get("beforePosition", float("inf")))
            args["beforePosition"] = cursor
            page = self.call("t3_thread_read", args)
        raise ValueError("Launch outside verified T3 history")

    @staticmethod
    def _event(rid, ref, repository, match, later):
        scope = {"steps": []}
        if match[3] and match[3].lower() == "pr stack":
            check(not match[6] and not match[7])
            scope.update(steps=STEPS[:2], stack=match[4].split(","), base=match[5])
        elif match[3]:
            branch, base = match[4], match[5]
            check("," not in branch)
            for target in (branch, base):
                check(all(part and not part.startswith("-") for part in target.split("/")))
            scope.update(steps=STEPS[:STEPS.index(match[3].lower()) + 1], branch=branch, base=base)
            check(bool(match[6]) == ("tag" in scope["steps"]))
            check(bool(match[7]) == ("release" in scope["steps"]))
            if match[6]:
                scope["tag"] = match[6]
            if match[7]:
                scope["releaseNotesSha256"] = match[7].lower()
        event = dict(runId=rid, ref=ref, repository=repository, source="operator", role="parent",
                     mode=(match[2] or "standard").lower(), scope=scope, approvals={})
        for text, message in reversed(later):
            approval = APPROVE.fullmatch(text)
            if approval and approval[2] == rid:
                event["approvals"][approval[1].lower()] = dict(ref=message, digest=approval[3].lower())
            elif re.search(r"\b(?:stop|cancel|revoke|withdraw|deny|pause|hold|reject|decline|"
                           r"(?:do not|don't|don’t) (?:proceed|ship|merge|release|publish|continue))\b",
                           text, re.I):
                event["revoked"] = True
        return event

    def execute(self, action, *args):
        if action == "launch":
            return self.policy.launch()
        if action == "start":
            check(args[1].startswith("factory/specs/" + self.spec + "-"))
        elif action != "status":
            gate = run.read(self.policy.folder / "gate1-approved.json")
            check(gate["specPath"].startswith("factory/specs/" + self.spec + "-"))
        return self._prompt(run.execute(self.root, action, self.run_id, *args, policy=self.policy))

    def _prompt(self, result):
        if result.get("status") == "awaiting_approval":
            result["promptFooter"] = f"Factory approval: {result['gate']} {self.run_id} {result['digest']}"
        return result

    def release(self, spec, head, transport):
        from native_release import T3Parent, release
        check(spec.name.startswith(self.spec + "-"))
        return self._prompt(release(self.policy, spec, head, T3Parent(transport)))


async def with_parent(session, root, operation, *, resume=None):
    """Run a synchronous Factory operation on a host-owned async MCP ClientSession."""
    loop = asyncio.get_running_loop()

    def call(name, args):
        pending = asyncio.run_coroutine_threadsafe(session.call_tool(name, args), loop)
        try:
            result = pending.result(timeout=30)
            check(not result.isError and isinstance(result.structuredContent, dict))
            return result.structuredContent
        finally:
            pending.cancel()

    return await loop.run_in_executor(None, lambda: operation(T3Run(call, root, resume=resume)))
