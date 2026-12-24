"""Translate Codex lifecycle events without granting host permissions."""
import json
from pathlib import Path
import re
import subprocess
import sys

HOOKS = Path(__file__).resolve().parents[2] / ".agents/plugins/0g-factory/hooks"


def invoke(name, payload):
    p = subprocess.run([sys.executable, "-B", HOOKS / (name + ".py")],
                       input=json.dumps(payload), capture_output=True, text=True,
                       check=True, timeout=8)
    return json.loads(p.stdout)


def deny():
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "Factory check requires manual review."}}


def handle(root, event):
    kind = event["hook_event_name"]
    Path(event["cwd"]).resolve().relative_to(root)
    payload = dict(cwd=str(root), conversationId=event["session_id"])
    if kind == "SessionStart":
        steps = invoke("session_start", payload).get("injectSteps", [])
        context = "\n".join(item["systemMessage"]["systemMessage"] for item in steps)
        return {"hookSpecificOutput": dict(hookEventName=kind, additionalContext=context)}
    if kind == "Stop":
        if event.get("stop_hook_active"):
            return {}
        active = root / "factory/runs/.active_run"
        if active.is_file():
            info = json.loads(active.read_text(encoding="utf-8-sig"))
            if info.get("status") == "implementing" and info.get("ownerConversationId") == event["session_id"]:
                from run import validate_qa, load_run
                folder, gate = load_run(root, info["runId"])
                validate_qa(folder, gate, root)
        result = invoke("stop_quality_gate", payload)
        if result.get("decision") == "continue":
            return {"decision": "block", "reason": "Factory Stop check needs review. Check run evidence."}
        return {}
    if kind not in ("PreToolUse", "PostToolUse"):
        raise ValueError("Unknown event")
    tool = event["tool_name"]
    pre = kind == "PreToolUse"
    if tool == "Bash":
        command = event["tool_input"]["command"]
        if not isinstance(command, str) or not command.strip():
            raise ValueError("Missing command")
        calls = [("run_command", {"CommandLine": command} if pre else {})]
    elif tool == "apply_patch":
        paths = re.findall(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$",
                           event["tool_input"]["command"], re.M)
        if not paths:
            raise ValueError("Unknown patch format")
        calls = [("write_file", {"Path": str((Path(event["cwd"]) / path.strip()).resolve())})
                 for path in paths]
    else:
        return {"hookSpecificOutput": dict(hookEventName=kind,
                additionalContext="Factory has no policy adapter for this tool. Review manually.")}
    for name, args in calls:
        payload["toolCall"] = dict(name=name, args=args)
        if pre:
            if invoke("pre_tool_safety", payload).get("decision") != "allow":
                return deny()
        else:
            invoke("post_tool_audit", payload)
    return {}


if __name__ == "__main__":
    data = {}
    try:
        data = json.load(sys.stdin)
        response = handle(Path(sys.argv[1]).resolve(), data)
    except Exception:
        # Do not echo a tool payload, command output or exception details into the host.
        if isinstance(data, dict) and data.get("hook_event_name") == "PreToolUse":
            response = deny()
        else:
            response = {"decision": "block", "reason": "Factory check incomplete. Inspect run state."}
    print(json.dumps(response))
