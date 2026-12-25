"""Per-run decision evidence. Only the parent host can supply live authority.

trusted(run_id) must read the authenticated operator's *current* launch and
decisions outside the checkout, including denials and revocations. Never wire
it to a file, environment variable, child payload or CLI argument. The host
must revoke there first. Local holds can only restrict that authority.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import tempfile


MODES = ("standard", "dim", "dark")
STEPS = ["push", "pr", "merge", "tag", "release"]
MODE_QUESTION = "Which approval mode should this run use (Standard, Dim or Dark)?"


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def select_mode(event):
    """Parse explicit choices from the operator instruction only."""
    choices = [event[k] for k in ("approval_mode", "mode") if k in event]
    instruction = event.get("instruction", "")
    # Free text is a narrow launch grammar. For other phrasing the parent
    # must resolve intent first and supply an explicit structured selection.
    instruction = " ".join(instruction.lower().split())
    launch = re.match(r"^(?:please )?(?:run|launch|start) "
                      r"(?:(?:spec-\d+|[\w -]+ item|(?:a |the )?factory run) |(?=in ))",
                      instruction)
    if re.search(r"\b(?:not|never|don't|without|avoid)\b.*\b(?:mode|approval_mode)\b", instruction):
        return None
    if launch or instruction.startswith("approval_mode"):
        clause = instruction[launch.end():] if launch else instruction
        if re.search(r"\b(?:mode|approval_mode)\b", clause):
            match = re.fullmatch(r"(?:in ([\w-]+) mode|approval_mode\s*[:=]\s*([\w-]+))"
                                 r"(?:[.!]?|, (?:push|open|merge|tag|publish) .+)", clause)
            if (not match or re.search(r"\b(?:instead|actually|cancel|except|ignore|unless)\b", clause)
                    or len(re.findall(r"\b(?:standard|dim|dark)\b", clause)) != 1
                    or len(re.findall(r"\b(?:mode|approval_mode)\b", clause)) != 1):
                return None
            choices.append(match[1] or match[2])
    modes = {m.strip().lower() if _text(m) else None for m in choices}
    if not modes:
        return "standard"
    if len(modes) == 1 and modes.issubset(MODES):
        return modes.pop()
    return None


def _validate_scope(scope):
    steps = scope["steps"]
    if "stack" in scope:
        branches = scope["stack"]
        if (set(scope) != {"steps", "stack", "base"} or steps != ["push", "pr"]
                or not isinstance(branches, list) or len(branches) < 2):
            raise ValueError("Specify a complete ordered PR stack")
        refs = [scope["base"], *branches]
        if (not all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]*(?:/[a-zA-Z0-9_][a-zA-Z0-9_-]*)*", r)
                    for r in refs) or len(set(r.casefold() for r in refs)) != len(refs)):
            raise ValueError("Specify distinct stack branches")
        return
    fields = {"steps", "base", "branch"}
    if not isinstance(steps, list) or steps != STEPS[:len(steps)]:
        raise ValueError("Invalid milestones")
    if steps and (not _text(scope["base"]) or not _text(scope["branch"]) or
                  scope["base"] == scope["branch"]):
        raise ValueError("Check delivery destination")
    if "tag" in steps:
        fields.add("tag")
        if not _text(scope["tag"]):
            raise ValueError("Missing tag")
    if "release" in steps:
        fields.add("releaseNotesSha256")
        if not _digest(scope["releaseNotesSha256"]):
            raise ValueError("Missing release notes")
    if scope.keys() - fields or not all(_text(v) for k, v in scope.items() if k != "steps"):
        raise ValueError("Unexpected delivery targets")


def _save(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
    try:
        os.replace(stream.name, path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class Policy:
    """One writer per reserved run. automation requires separate host governance."""

    def __init__(self, folder, repository, trusted, *, automation=False):
        self.folder = Path(folder).absolute()
        self.run_id = self.folder.name
        self.repository = repository
        self.trusted = trusted
        self.automation = automation
        self.path = self.folder / "run-policy.json"

    def launch(self):
        return self._evaluate("launch")

    def status(self):
        return self._evaluate("status")

    def clarify(self, question):
        """Persist a non-sensitive product question, never credentials or raw transcripts."""
        return self._evaluate("clarify", question=question)

    def answer(self, answer, follow_up=None):
        """The parent supplies a non-sensitive summary after reassessing scope."""
        return self._evaluate("answer", answer=answer, question=follow_up)

    def revoke(self):
        return self._evaluate("revoke")

    def gate(self, name, digest, *, verified=False, spec_digest=None):
        return self._evaluate("gate", name=name, digest=digest,
                              verified=verified, spec_digest=spec_digest)

    def _evaluate(self, action, **params):
        info = dict(runId=self.run_id, repository=self.repository)

        def result(status, reason, **extra):
            return dict(info, status=status, reason=reason, **extra)

        if (not re.fullmatch(r"RUN-\d{8}-\d{3,}", self.run_id) or not _text(self.repository)
                or "@" in self.repository or "?" in self.repository
                or self.folder.resolve() != self.folder or self.path.is_symlink()):
            return result("blocked", "Check run identity and folder")
        try:
            event = deepcopy(self.trusted(self.run_id))
        except Exception:
            return result("blocked", "Reconnect the authenticated parent decision source")
        if (not isinstance(event, dict) or event.get("source") != "operator" or
                event.get("role") != "parent" or not _text(event.get("ref")) or
                any(event.get(k) != v for k, v in info.items())):
            return result("blocked", "Require a live parent operator decision for this run and repository")
        try:
            mode = select_mode(event)
            scope = event.get("scope", {"steps": []})
            _validate_scope(scope)
            limits = event.get("limits", {})
            if not isinstance(limits, dict) or any(
                    not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", k) or
                    type(n) not in (float, int) or not 0 <= n < float("inf")
                    for k, n in limits.items()):
                raise ValueError("Invalid limits")
            info.update(mode=mode, scope=scope, limits=limits, ref=event["ref"])
            binding = dict(info, version=1, source="operator")
            if action == "launch" and not self.folder.exists():
                self.folder.mkdir(parents=True)
            if action == "launch" and not self.path.exists():
                if any(self.folder.glob("gate*-*.json")) or (self.folder / "codex-progress.json").exists():
                    return result("blocked", "Existing runs retain their original approval rules")
                # Exclusive creation reserves this run even under concurrent launch.
                with self.path.open("x", encoding="utf-8") as stream:
                    json.dump(dict(binding, revoked=False, clarifications=[]), stream, indent=2)
            saved = _read(self.path)
            history = saved.pop("clarifications")
            revoked = saved.pop("revoked")
            if not isinstance(history, list) or type(revoked) is not bool:
                raise ValueError("Invalid policy state")
            if saved.get("mode", False) is None and mode and action == "launch":
                saved["mode"] = mode
            if json.dumps(saved, sort_keys=True) != json.dumps(binding, sort_keys=True):
                return result("blocked", "Restore the authorized mode, limits, event and release targets")
            for i, item in enumerate(history):
                if (item.keys() != {"question", "answer"} or not _text(item["question"]) or
                        not (_text(item["answer"]) or (item["answer"] is None and i == len(history)-1))):
                    raise ValueError("Invalid clarification history")
            if action == "revoke" or event.get("revoked") is True or revoked:
                _save(self.path, dict(binding, revoked=True, clarifications=history))
                return result("revoked", "Operator stopped this run")
            if event.get("revoked", False) is not False or event.get("permitted", True) is not True:
                return result("blocked", "Host permission denied. Resolve it on the original host")
            if mode is None:
                return result("awaiting_clarification", MODE_QUESTION)
            if action == "launch":
                _save(self.path, dict(binding, revoked=False, clarifications=history))
            if mode != "standard" and self.automation is not True:
                return result("blocked", "This workspace requires separate governance approval for Dim or Dark")
            pending = history and history[-1]["answer"] is None
            if action == "answer":
                if not pending:
                    return result("blocked", "No question is open")
                if not _text(params["answer"]):
                    return result("awaiting_clarification", history[-1]["question"])
                history[-1]["answer"] = params["answer"]
            if action == "answer" or (action == "clarify" and not pending):
                question = params["question"]
                if question is not None or action == "clarify":
                    if not _text(question):
                        raise ValueError("Missing question")
                    history.append(dict(question=question, answer=None))
                _save(self.path, dict(binding, revoked=False, clarifications=history))
            if history and history[-1]["answer"] is None:
                return result("awaiting_clarification", history[-1]["question"])
            if action == "gate":
                return self._gate(binding, event, result, **params)
            return result("ready", "Scope clear. Check the applicable gate before dispatch")
        except (AttributeError, KeyError, TypeError, ValueError, OSError):
            return result("blocked", "Check the run policy, release scope and parent evidence")

    def _gate(self, binding, event, result, name, digest, verified, spec_digest):
        if name not in ("gate1", "gate2") or not _digest(digest):
            return result("blocked", "Require Gate 1 or 2 and its current SHA-256 digest")
        if name == "gate2":
            if verified is not True or not _digest(spec_digest):
                return result("blocked", "Require fresh QA and the approved spec digest")
            prior = _read(self.folder / "gate1-decision.json")
            if not prior or prior != self._decision(binding, event, "gate1", spec_digest):
                return result("blocked", "Revalidate Gate 1 on the current spec")
        decision = self._decision(binding, event, name, digest)
        if not decision:
            return result("awaiting_approval", "Approve " + name + " for the listed scope and digest",
                          gate=name, digest=digest)
        _save(self.folder / (name + "-decision.json"), decision)
        return result("ready", "Decision recorded", decision=decision)

    @staticmethod
    def _decision(binding, event, name, digest):
        basis = "policy"
        ref = binding["ref"]
        if name == "gate2" and not binding["scope"]["steps"]:
            basis = "build_only"
        elif binding["mode"] == "standard" or (name == "gate2" and binding["mode"] == "dim"):
            approval = event.get("approvals", {}).get(name, {})
            if approval.get("digest") != digest or not _text(approval.get("ref")):
                return None
            basis, ref = "human", approval["ref"]
        return dict(binding, gate=name, digest=digest, decisionBasis=basis, decisionRef=ref)
