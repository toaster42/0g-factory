#!/usr/bin/env python3
import json
import os
import re
import sys
from datetime import datetime, timezone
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


def append_utf8_line(file_path, line):
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")


def get_target_file_path(args_obj):
    if not isinstance(args_obj, dict):
        return ""
    for prop in ("Path", "TargetFile", "AbsolutePath", "file_path"):
        val = args_obj.get(prop)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def main():
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            print("{}")
            return
        payload = json.loads(raw)
        ws = resolve_workspace_root(payload)

        runs_dir = ws / "factory" / "runs"
        has_factory_runs = runs_dir.is_dir()

        utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        tool_call = payload.get("toolCall") if isinstance(payload, dict) else None
        tool_name = str(tool_call.get("name", "unknown")) if isinstance(tool_call, dict) else "unknown"
        conv_id = str(payload.get("conversationId") or "unknown")
        step_idx = int(payload["stepIdx"]) if payload.get("stepIdx") is not None else -1
        err_text = str(payload.get("error") or "")

        file_edit_tools = {
            "write_file",
            "edit_file",
            "write_to_file",
            "replace_file_content",
            "multi_replace_file_content",
        }
        file_read_tools = {"read_file", "view_file"}
        args_obj = tool_call.get("args") if isinstance(tool_call, dict) else None
        target_path = get_target_file_path(args_obj)

        # Fast path for file reads: only log SKILL.md activation telemetry
        skill_loaded = ""
        if tool_name in file_read_tools:
            if target_path:
                norm_read = target_path.replace("\\", "/")
                m = re.search(r"/skills/([^/]+)/SKILL\.md$", norm_read, re.I)
                if m:
                    skill_loaded = m.group(1)
            if not skill_loaded and not err_text.strip():
                print("{}")
                return

        # Global skill telemetry mirror when running in non-factory workspaces
        plugin_data = os.environ.get("PLUGIN_DATA", "").strip()
        if not has_factory_runs and skill_loaded and plugin_data:
            global_rec = {
                "timestampUtc": utc_now,
                "conversationId": conv_id,
                "workspace": str(ws),
                "tool": tool_name,
                "skillLoaded": skill_loaded,
            }
            append_utf8_line(
                Path(plugin_data) / "skill-telemetry.jsonl",
                json.dumps(global_rec, separators=(",", ":")),
            )

        if not has_factory_runs:
            print("{}")
            return

        active_run_id = None
        active_target_project = ""
        active_run_file = runs_dir / ".active_run"
        if active_run_file.is_file():
            try:
                active = json.loads(active_run_file.read_text(encoding="utf-8"))
                if active.get("runId"):
                    active_run_id = str(active["runId"])
                if active.get("targetProject"):
                    active_target_project = str(active["targetProject"]).replace("\\", "/").strip()
            except Exception:
                pass

        edited_project = False
        if tool_name in file_edit_tools and target_path:
            norm_target = target_path.replace("\\", "/").strip()
            edited_lower = norm_target.lower()
            ws_lower = str(ws).replace("\\", "/").rstrip("/").lower()

            rel_path = ""
            if Path(norm_target).is_absolute() or re.match(r"^[A-Za-z]:/", norm_target):
                if edited_lower.startswith(ws_lower + "/"):
                    rel_path = edited_lower[len(ws_lower) + 1 :]
            else:
                rel_path = edited_lower.lstrip("./")

            if rel_path:
                is_factory_meta = (
                    rel_path.startswith("factory/")
                    or rel_path == "factory"
                    or rel_path.startswith(".agents/")
                    or rel_path == ".agents"
                    or rel_path.startswith(".git/")
                    or rel_path == ".git"
                )
                if not is_factory_meta:
                    norm_active_target = active_target_project.lstrip("./").rstrip("/").lower()
                    if active_run_id and not norm_active_target:
                        edited_project = True
                    elif norm_active_target:
                        if rel_path.startswith(norm_active_target + "/") or rel_path == norm_active_target:
                            edited_project = True
                    elif rel_path.startswith("projects/") or rel_path == "projects":
                        edited_project = True

        # 1. Append compact audit record
        audit_record = {
            "timestampUtc": utc_now,
            "conversationId": conv_id,
            "stepIdx": step_idx,
            "tool": tool_name,
            "editedProject": edited_project,
            "hasError": bool(err_text.strip()),
        }
        if skill_loaded:
            audit_record["skillLoaded"] = skill_loaded
        if err_text.strip():
            audit_record["errorPreview"] = err_text[:240]
        append_utf8_line(runs_dir / "audit.jsonl", json.dumps(audit_record, separators=(",", ":")))

        # 2. Mark dirty timestamp when product source is edited during an active run
        if active_run_id and edited_project:
            run_folder = runs_dir / active_run_id
            run_folder.mkdir(parents=True, exist_ok=True)
            (run_folder / ".last_edit_utc").write_text(utc_now, encoding="utf-8")

        # 3. Hook-assisted Kaizen failure tracker
        if err_text.strip() and not re.search(r"denied by pre-tool hook", err_text, re.I):
            failure_record = {
                "timestampUtc": utc_now,
                "conversationId": conv_id,
                "stepIdx": step_idx,
                "tool": tool_name,
                "error": err_text[:400],
            }
            if active_run_id:
                fail_path = runs_dir / active_run_id / "tool-failures.jsonl"
            else:
                safe_conv = re.sub(r"[^a-zA-Z0-9\-_]", "_", conv_id)
                fail_path = runs_dir / f".session-failures-{safe_conv}.jsonl"
            append_utf8_line(fail_path, json.dumps(failure_record, separators=(",", ":")))

        print("{}")
    except Exception:
        print("{}")


if __name__ == "__main__":
    main()
