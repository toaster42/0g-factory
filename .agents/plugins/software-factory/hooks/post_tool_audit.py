#!/usr/bin/env python3
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

MAX_TRACE_EVENT_BYTES = 16384
_TRUNCATED_SUFFIX = "...[truncated]"

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(?:^|[_-])(?:password|passwd|secret(?:_?(?:access_?)?key)?|api_?key|access_?token|auth_?token|authorization|token)$"
)
_PEM_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)
_AUTH_HEADER_RE = re.compile(
    r"(?i)(Authorization[\"']?\s*[:=]\s*[\"']?(?:(?:Bearer|Basic|Token)\s+)?)(?!\[REDACTED\])([^\s\"',;}{]+)"
)
_BEARER_RE = re.compile(
    r"(?i)\b(Bearer\s+)(?!\[REDACTED\])([^\s\"',;}{]+)"
)
_API_KEY_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16})"
)
_KV_SECRET_RE = re.compile(
    r"(?i)((?<![A-Za-z0-9])(?:--?)?(?:[A-Za-z0-9]+[_-])*(?:password|passwd|secret(?:_?(?:access_?)?key)?|api_?key|access_?token|auth_?token|token)[\"']?\s*[:=]\s*)(?:([\"'])(?!\[REDACTED\])[^\"']+\2|(?!\[REDACTED\])([^\s\"',;}{]+))"
)
_TIMEOUT_RE = re.compile(
    r"(?:timed\s+out|timeout\s+expired|TimeoutExpired|deadline\s+exceeded|command\s+timeout)",
    re.I,
)


def _kv_replace(match):
    prefix = match.group(1)
    quote = match.group(2)
    if quote:
        return f"{prefix}{quote}[REDACTED]{quote}"
    return f"{prefix}[REDACTED]"


def redact_secrets(text):
    if text is None:
        return ""
    s = text if isinstance(text, str) else str(text)
    if not s:
        return ""
    s = _PEM_KEY_RE.sub("[REDACTED]", s)
    s = _AUTH_HEADER_RE.sub(r"\1[REDACTED]", s)
    s = _BEARER_RE.sub(r"\1[REDACTED]", s)
    s = _API_KEY_RE.sub("[REDACTED]", s)
    s = _KV_SECRET_RE.sub(_kv_replace, s)
    return s


def detect_timeout(err_text, payload):
    if isinstance(payload, dict) and payload.get("timedOut") is True:
        return True
    if err_text and _TIMEOUT_RE.search(str(err_text)):
        return True
    return False


def _truncate_utf8(text, max_bytes, suffix=_TRUNCATED_SUFFIX):
    if not isinstance(text, str):
        text = str(text)
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    suffix_bytes = suffix.encode("utf-8")
    if max_bytes <= len(suffix_bytes):
        return suffix_bytes[:max(0, max_bytes)].decode("utf-8", errors="ignore")
    budget = max_bytes - len(suffix_bytes)
    clipped = encoded[:budget].decode("utf-8", errors="ignore")
    return clipped + suffix


def _redact_nested_obj(obj, depth=0):
    if depth > 6:
        return "[TRUNCATED]"
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            key = str(k)
            if _SENSITIVE_KEY_RE.search(key):
                out[key] = "[REDACTED]"
            else:
                out[key] = _redact_nested_obj(v, depth + 1)
        return out
    if isinstance(obj, list):
        return [_redact_nested_obj(item, depth + 1) for item in obj]
    if isinstance(obj, str):
        return redact_secrets(obj)
    return obj


def redact_args_shallow(args_obj, max_str_bytes=2048):
    if not isinstance(args_obj, dict):
        return {}
    clean = {}
    for k, v in args_obj.items():
        key = str(k)
        if _SENSITIVE_KEY_RE.search(key):
            clean[key] = "[REDACTED]"
        elif isinstance(v, str):
            clean[key] = _truncate_utf8(redact_secrets(v), max_str_bytes)
        elif isinstance(v, (int, float, bool)) or v is None:
            clean[key] = v
        else:
            redacted_val = _redact_nested_obj(v)
            dumped = json.dumps(redacted_val, separators=(",", ":"), ensure_ascii=False)
            clean[key] = _truncate_utf8(redact_secrets(dumped), 512)
    return clean


def extract_exit_code(payload, tool_call):
    candidates = []
    if isinstance(payload, dict):
        candidates.append(payload)
        if isinstance(payload.get("result"), dict):
            candidates.append(payload["result"])
    if isinstance(tool_call, dict):
        candidates.append(tool_call)
        if isinstance(tool_call.get("result"), dict):
            candidates.append(tool_call["result"])
    for obj in candidates:
        for key in ("exitCode", "exit_code"):
            if key in obj and obj[key] is not None:
                try:
                    return int(obj[key])
                except (TypeError, ValueError):
                    return None
    return None


def extract_output_preview(payload, tool_call):
    sources = []
    if isinstance(payload, dict):
        sources.extend([payload.get("outputPreview"), payload.get("output")])
        if isinstance(payload.get("result"), dict):
            res = payload["result"]
            sources.extend([res.get("outputPreview"), res.get("output"), res.get("stdout")])
    if isinstance(tool_call, dict):
        sources.extend([tool_call.get("outputPreview"), tool_call.get("output")])
        if isinstance(tool_call.get("result"), dict):
            res = tool_call["result"]
            sources.extend([res.get("outputPreview"), res.get("output"), res.get("stdout")])
    for val in sources:
        if isinstance(val, str) and val.strip():
            return redact_secrets(val)
    return ""


def serialize_trace_event(event, max_bytes=MAX_TRACE_EVENT_BYTES):
    line = json.dumps(event, separators=(",", ":"), ensure_ascii=False)
    if len(line.encode("utf-8")) <= max_bytes:
        return line

    trimmed = dict(event)
    if isinstance(trimmed.get("args"), dict):
        trimmed["args"] = dict(trimmed["args"])

    # Shrink outputPreview first, then errorText, preserving as much error context as possible
    for field in ("outputPreview", "errorText"):
        if field in trimmed and isinstance(trimmed[field], str):
            for _ in range(8):
                line = json.dumps(trimmed, separators=(",", ":"), ensure_ascii=False)
                excess = len(line.encode("utf-8")) - max_bytes
                if excess <= 0:
                    return line
                cur_bytes = len(trimmed[field].encode("utf-8"))
                new_budget = max(0, cur_bytes - excess - 32)
                if new_budget == 0 and field == "outputPreview":
                    trimmed.pop("outputPreview", None)
                    break
                trimmed[field] = _truncate_utf8(trimmed[field], new_budget)

    line = json.dumps(trimmed, separators=(",", ":"), ensure_ascii=False)
    if len(line.encode("utf-8")) <= max_bytes:
        return line

    # Shrink large string values inside args if still over budget
    args_dict = trimmed.get("args")
    if isinstance(args_dict, dict):
        for k in sorted(args_dict.keys(), key=lambda key: len(str(args_dict[key])), reverse=True):
            if isinstance(args_dict[k], str):
                for _ in range(4):
                    line = json.dumps(trimmed, separators=(",", ":"), ensure_ascii=False)
                    excess = len(line.encode("utf-8")) - max_bytes
                    if excess <= 0:
                        return line
                    cur_bytes = len(args_dict[k].encode("utf-8"))
                    args_dict[k] = _truncate_utf8(args_dict[k], max(0, cur_bytes - excess - 32))
        line = json.dumps(trimmed, separators=(",", ":"), ensure_ascii=False)
        if len(line.encode("utf-8")) <= max_bytes:
            return line
        trimmed["args"] = {"_truncated": True}

    # Bound top-level string metadata so malformed payloads never exceed max_bytes
    for meta_field, cap in (("conversationId", 256), ("tool", 128), ("modelTier", 64)):
        if isinstance(trimmed.get(meta_field), str):
            line = json.dumps(trimmed, separators=(",", ":"), ensure_ascii=False)
            if len(line.encode("utf-8")) > max_bytes:
                trimmed[meta_field] = _truncate_utf8(trimmed[meta_field], cap)

    return json.dumps(trimmed, separators=(",", ":"), ensure_ascii=False)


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


def _first_non_empty_str(*values):
    for val in values:
        if isinstance(val, str):
            s = val.strip()
            if s:
                return s
        elif val is not None and not isinstance(val, (dict, list, bool)):
            s = str(val).strip()
            if s:
                return s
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
        active_model_tier = ""
        active_run_file = runs_dir / ".active_run"
        if active_run_file.is_file():
            try:
                active = json.loads(active_run_file.read_text(encoding="utf-8"))
                if active.get("runId"):
                    active_run_id = str(active["runId"])
                if active.get("targetProject"):
                    active_target_project = str(active["targetProject"]).replace("\\", "/").strip()
                active_model_tier = _first_non_empty_str(
                    active.get("modelTier"),
                    active.get("model_tier"),
                )
            except Exception:
                pass

        model_tier = _first_non_empty_str(
            payload.get("modelTier") if isinstance(payload, dict) else None,
            payload.get("model_tier") if isinstance(payload, dict) else None,
            payload.get("model") if isinstance(payload, dict) else None,
            active_model_tier,
        )
        if model_tier:
            model_tier = _truncate_utf8(redact_secrets(model_tier), 128)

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
                rel_path = re.sub(r"^(?:\./)+", "", edited_lower).lstrip("/")
                if rel_path == ".":
                    rel_path = ""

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
                    norm_active_target = re.sub(r"^(?:\./)+", "", active_target_project).strip("/").lower()
                    if norm_active_target == ".":
                        norm_active_target = ""
                    if active_run_id and not norm_active_target:
                        edited_project = True
                    elif norm_active_target:
                        if rel_path.startswith(norm_active_target + "/") or rel_path == norm_active_target:
                            edited_project = True

        redacted_err = redact_secrets(err_text) if err_text.strip() else ""
        exit_code = extract_exit_code(payload, tool_call)
        timed_out = detect_timeout(err_text, payload)
        has_error = bool(err_text.strip()) or (exit_code is not None and exit_code != 0)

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
        if model_tier:
            audit_record["modelTier"] = model_tier
        if err_text.strip():
            audit_record["errorPreview"] = redacted_err[:240]
        append_utf8_line(runs_dir / "audit.jsonl", json.dumps(audit_record, separators=(",", ":")))

        # 1b. Append redacted raw trace event during active run (16 KB cap)
        if active_run_id:
            trace_event = {
                "timestampUtc": utc_now,
                "conversationId": conv_id,
                "stepIdx": step_idx,
                "tool": tool_name,
                "args": redact_args_shallow(args_obj),
                "exitCode": exit_code,
                "timedOut": timed_out,
                "hasError": has_error,
            }
            if model_tier:
                trace_event["modelTier"] = model_tier
            if err_text.strip():
                trace_event["errorText"] = redacted_err
            out_preview = extract_output_preview(payload, tool_call)
            if out_preview:
                trace_event["outputPreview"] = out_preview
            append_utf8_line(
                runs_dir / active_run_id / "traces" / "events.jsonl",
                serialize_trace_event(trace_event),
            )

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
                "error": redacted_err[:400],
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
