#!/usr/bin/env python3
import json
import os
import re
import sys
from pathlib import Path


def resolve_workspace_root(payload):
    if isinstance(payload, dict):
        cwd = payload.get("cwd")
        if cwd and Path(cwd).exists():
            return Path(cwd)
        ws_paths = payload.get("workspacePaths")
        if isinstance(ws_paths, list) and ws_paths and Path(ws_paths[0]).exists():
            return Path(ws_paths[0])
    return Path(__file__).resolve().parents[4]


def emit_decision(decision, reason=""):
    obj = {"decision": decision}
    if reason and reason.strip():
        obj["reason"] = reason
    print(json.dumps(obj, separators=(",", ":")))
    sys.exit(0)


def get_target_file_path(args_obj):
    if not isinstance(args_obj, dict):
        return ""
    for prop in ("Path", "TargetFile", "AbsolutePath", "file_path"):
        val = args_obj.get(prop)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def norm_path(p):
    return os.path.normcase(str(p)).replace("\\", "/").rstrip("/")


def is_absolute_any(p):
    return Path(p).is_absolute() or bool(re.match(r"^[A-Za-z]:[/\\]", p))


def main():
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            emit_decision(
                "ask",
                "Factory Safety Gate: Empty PreToolUse payload; deferring to standard confirmation.",
            )
        payload = json.loads(raw)
        ws = resolve_workspace_root(payload)

        tool_call = payload.get("toolCall") if isinstance(payload, dict) else None
        tool_name = str(tool_call.get("name", "")) if isinstance(tool_call, dict) else ""
        args_obj = tool_call.get("args") if isinstance(tool_call, dict) else None

        # 1. Command safety & Gate 2 release protection
        if tool_name == "run_command" and isinstance(args_obj, dict) and args_obj.get("CommandLine"):
            cmd = str(args_obj["CommandLine"])
            git_prefix = r'\bgit(?:\s+(?:-[Cc]\s+(?:"[^"]+"|\'[^\']+\'|\S+)|--git-dir(?:=|\s+)(?:"[^"]+"|\'[^\']+\'|\S+)|--work-tree(?:=|\s+)(?:"[^"]+"|\'[^\']+\'|\S+)))*\s+'

            if re.search(git_prefix + r"push\b[^\r\n]*(\s--force\b|\s-f\b)", cmd, re.I) and not re.search(
                r"--force-with-lease", cmd, re.I
            ):
                emit_decision(
                    "deny",
                    "Factory Safety Gate: Force-pushing without --force-with-lease is blocked. Use a feature branch and Gate 2 approval.",
                )
            if re.search(git_prefix + r"push\b[^\r\n]*\b(main|master)\b", cmd, re.I):
                emit_decision(
                    "deny",
                    "Factory Safety Gate: Direct pushes to main/master are blocked. Push a feature branch and open a PR after Gate 2 approval.",
                )
            if re.search(git_prefix + r"reset\s+--hard\b", cmd, re.I):
                emit_decision(
                    "deny",
                    "Factory Safety Gate: 'git reset --hard' is blocked to prevent silent work loss.",
                )
            if re.search(git_prefix + r"clean\s+-[^\s]*f[^\s]*d[^\s]*x\b", cmd, re.I) or re.search(
                git_prefix + r"clean\s+-fdx\b", cmd, re.I
            ):
                emit_decision(
                    "deny",
                    "Factory Safety Gate: 'git clean -fdx' is blocked to protect untracked artifacts and local state.",
                )
            if re.search(r"\bgh\s+pr\s+merge\b", cmd, re.I):
                emit_decision(
                    "deny",
                    "Factory Gate 2: Merging PRs autonomously is blocked. Human approval and merge are required at Gate 2.",
                )
            if re.search(r"\brm\s+-rf\s+(/|\*|\.\.)\b", cmd, re.I) or re.search(
                r"""Remove-Item[^\r\n]*-Recurse[^\r\n]*-Force[^\r\n]*([A-Za-z]:\\["']?(\s|$)|/\s*$)""",
                cmd,
                re.I,
            ):
                emit_decision(
                    "deny",
                    "Factory Safety Gate: Destructive root/wildcard recursive deletion is blocked.",
                )
            if (
                re.search(r"\b(curl|wget)\s+[^\r\n|]+?\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", cmd, re.I)
                or re.search(
                    r"\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\s+[^\r\n|]+?\|\s*(?:iex|Invoke-Expression)\b",
                    cmd,
                    re.I,
                )
                or re.search(
                    r"\b(iex|Invoke-Expression)\s*\(\s*(?:New-Object\s+Net\.WebClient|\(?.*?(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm))",
                    cmd,
                    re.I,
                )
            ):
                emit_decision(
                    "deny",
                    "Factory Supply-Chain Gate: Piped remote script execution (curl/wget | sh or iwr/irm | iex) is blocked.",
                )

            if re.search(
                r"\b(gh\s+pr\s+create|gh\s+release\s+create|npm\s+publish|pnpm\s+publish|twine\s+upload|cargo\s+publish|docker\s+push)\b",
                cmd,
                re.I,
            ) or re.search(git_prefix + r"push\b", cmd, re.I):
                emit_decision(
                    "force_ask",
                    "Factory Gate 2: External publish, push, or PR creation requires explicit human confirmation.",
                )
            if re.search(r"\bnpm\s+config\s+set\s+registry\b", cmd, re.I) or re.search(
                r"\bpip\s+install[^\r\n]*--(extra-)?index-url\b", cmd, re.I
            ):
                emit_decision(
                    "force_ask",
                    "Factory Supply-Chain Gate: Overriding a package registry URL requires explicit human confirmation.",
                )

            if args_obj.get("BypassSandbox") is True:
                emit_decision(
                    "ask",
                    "Command requests sandbox bypass; deferring to user permission policy.",
                )

            emit_decision("allow")

        # 2. Kaizen No-Silent-Self-Modification Guard on file write/edit tools
        file_edit_tools = {
            "write_file",
            "edit_file",
            "write_to_file",
            "replace_file_content",
            "multi_replace_file_content",
        }
        if tool_name in file_edit_tools:
            target_path = get_target_file_path(args_obj)
            if target_path:
                norm_target = norm_path(target_path)
                norm_ws = norm_path(ws)

                env_plugin_root = os.environ.get("PLUGIN_ROOT", "").strip()
                if env_plugin_root and Path(env_plugin_root).exists():
                    resolved_plugin_root = Path(env_plugin_root).resolve()
                else:
                    resolved_plugin_root = Path(__file__).resolve().parents[1]

                global_plugin_root = norm_path(resolved_plugin_root)
                ws_plugin_root = norm_path(ws / ".agents" / "plugins" / "software-factory")
                active_run_file = ws / "factory" / "runs" / ".active_run"

                if active_run_file.is_file():
                    active_status = ""
                    try:
                        active = json.loads(active_run_file.read_text(encoding="utf-8"))
                        active_status = str(active.get("status", ""))
                    except Exception:
                        active_status = "implementing"

                    if active_status in ("implementing", "verifying"):
                        root_agents = norm_path(ws / "AGENTS.md")
                        is_plugin_edit = (
                            norm_target.startswith(ws_plugin_root + "/")
                            or norm_target == ws_plugin_root
                            or norm_target.startswith(global_plugin_root + "/")
                            or norm_target == global_plugin_root
                            or bool(re.search(r"/\.agents/plugins/software-factory(/|$)", norm_target))
                            or bool(re.search(r"/\.gemini/config/plugins/software-factory(/|$)", norm_target))
                        )
                        is_root_rule_edit = norm_target == root_agents or norm_target == "agents.md"
                        if is_plugin_edit or is_root_rule_edit:
                            emit_decision(
                                "force_ask",
                                "Kaizen Gate (No Silent Self-Modification): Direct edits to software-factory plugin files or root AGENTS.md during an active product run require explicit approval. Record a lesson in factory/lessons/raw/ or author a Promotion Proposal in factory/proposals/ instead.",
                            )

                targets_plugin_or_agents = bool(
                    re.search(r"(^|/)\.agents/", norm_target)
                ) or norm_target.startswith(global_plugin_root + "/")
                if targets_plugin_or_agents and re.search(
                    r"\.(pyc|pyo|exe|dll|so|dylib|wasm)$", norm_target
                ):
                    emit_decision(
                        "force_ask",
                        "Factory Supply-Chain Gate: Writing binary or compiled bytecode artifacts into .agents/ or plugin directories requires explicit human confirmation.",
                    )

                in_workspace = norm_target.startswith(norm_ws + "/") or norm_target == norm_ws
                in_brain = "/.gemini/antigravity/brain/" in norm_target
                if is_absolute_any(target_path) and not in_workspace and not in_brain:
                    emit_decision(
                        "ask",
                        "Write targets a path outside the active workspace; deferring to user permission policy.",
                    )

            emit_decision("allow")

        emit_decision("allow")
    except Exception:
        emit_decision(
            "ask",
            "Factory Safety Gate encountered an internal error; deferring to standard confirmation.",
        )


if __name__ == "__main__":
    main()
