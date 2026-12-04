#!/usr/bin/env python3
import json
import re
import sys
from datetime import datetime, timedelta, timezone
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


def emit_stop_decision(decision, reason=""):
    obj = {"decision": decision}
    if reason and reason.strip():
        obj["reason"] = reason
    print(json.dumps(obj, separators=(",", ":")))
    sys.exit(0)


def parse_iso_utc(ts_str):
    s = ts_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def main():
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            emit_stop_decision("stop")
        payload = json.loads(raw)
        ws = resolve_workspace_root(payload)

        if payload.get("continuationActive") is True:
            emit_stop_decision("stop")
        term_reason = payload.get("terminationReason")
        if term_reason and str(term_reason) != "NO_TOOL_CALL":
            emit_stop_decision("stop")

        runs_dir = ws / "factory" / "runs"
        if not runs_dir.is_dir():
            emit_stop_decision("stop")

        active_run_file = runs_dir / ".active_run"
        active = None
        active_run_id = None
        active_status = ""
        owner_conv_id = ""
        if active_run_file.is_file():
            try:
                active = json.loads(active_run_file.read_text(encoding="utf-8"))
                active_run_id = str(active.get("runId") or "") or None
                active_status = str(active.get("status") or "")
                if active.get("ownerConversationId"):
                    owner_conv_id = str(active["ownerConversationId"])
            except Exception:
                pass

        conv_id = str(payload.get("conversationId") or "unknown")

        is_run_owner = False
        if active_run_id:
            if owner_conv_id.strip():
                is_run_owner = conv_id == owner_conv_id
            else:
                audit_file = runs_dir / "audit.jsonl"
                if audit_file.is_file():
                    try:
                        lines = audit_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                        conv_needle = f'"conversationId":"{conv_id}"'
                        is_run_owner = any(
                            conv_needle in ln and re.search(r'"editedProject"\s*:\s*true', ln)
                            for ln in lines
                        )
                    except OSError:
                        is_run_owner = False
                else:
                    is_run_owner = True

        # Check 1: Verification freshness gate
        if active_run_id and active_status == "implementing" and is_run_owner:
            run_folder = runs_dir / active_run_id
            last_edit_file = run_folder / ".last_edit_utc"
            receipt_file = run_folder / "verification-passed.json"

            waiting_on_workflow = False
            audit_file = runs_dir / "audit.jsonl"
            if audit_file.is_file():
                try:
                    conv_needle = f'"conversationId":"{conv_id}"'
                    conv_entries = [
                        ln
                        for ln in audit_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                        if conv_needle in ln
                    ]
                    last_wf_idx = -1
                    last_edit_idx = -1
                    for idx, entry in enumerate(conv_entries):
                        if re.search(r'"tool"\s*:\s*"run_workflow"', entry):
                            last_wf_idx = idx
                        if re.search(r'"editedProject"\s*:\s*true', entry):
                            last_edit_idx = idx
                    if last_wf_idx >= 0 and last_wf_idx > last_edit_idx:
                        waiting_on_workflow = True
                except OSError:
                    pass

            if not waiting_on_workflow and (run_folder / "task-graph.json").is_file() and active and active.get("updatedAtUtc"):
                waiting_on_workflow = True

            if not waiting_on_workflow and last_edit_file.is_file():
                if not receipt_file.is_file():
                    emit_stop_decision(
                        "continue",
                        f"Factory Stop Gate: Product source code was modified during active run '{active_run_id}', but factory/runs/{active_run_id}/verification-passed.json does not exist. Run stack verification commands and record verification-passed.json before concluding.",
                    )
                edit_time = parse_iso_utc(last_edit_file.read_text(encoding="utf-8"))
                receipt_mtime = datetime.fromtimestamp(receipt_file.stat().st_mtime, tz=timezone.utc)
                if receipt_mtime < edit_time:
                    emit_stop_decision(
                        "continue",
                        f"Factory Stop Gate: Product source files were edited after verification-passed.json was written for run '{active_run_id}'. Re-run verification and update factory/runs/{active_run_id}/verification-passed.json before concluding.",
                    )

        # Check 2: One-shot Kaizen capture reminder dedup
        safe_conv = re.sub(r"[^a-zA-Z0-9\-_]", "_", conv_id)
        if active_run_id and is_run_owner:
            fail_path = runs_dir / active_run_id / "tool-failures.jsonl"
        else:
            fail_path = runs_dir / f".session-failures-{safe_conv}.jsonl"

        if fail_path.is_file():
            fail_lines = [
                ln
                for ln in fail_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                if ln.strip()
            ]
            ack_path = runs_dir / f".kaizen-reminded-{safe_conv}.json"
            acknowledged_count = 0
            if ack_path.is_file():
                try:
                    ack_obj = json.loads(ack_path.read_text(encoding="utf-8"))
                    if ack_obj.get("acknowledgedCount") is not None:
                        acknowledged_count = int(ack_obj["acknowledgedCount"])
                except Exception:
                    acknowledged_count = 0

            if len(fail_lines) >= 2 and len(fail_lines) > acknowledged_count:
                fail_mtime = datetime.fromtimestamp(fail_path.stat().st_mtime, tz=timezone.utc)
                raw_lessons_dir = ws / "factory" / "lessons" / "raw"
                has_recent_lesson = False
                if raw_lessons_dir.is_dir():
                    cutoff = fail_mtime - timedelta(minutes=10)
                    for p in raw_lessons_dir.iterdir():
                        if p.is_file() and p.name != ".gitkeep":
                            p_mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
                            if p_mtime >= cutoff:
                                has_recent_lesson = True
                                break

                if not has_recent_lesson:
                    try:
                        ack_payload = {
                            "acknowledgedCount": len(fail_lines),
                            "updatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        }
                        ack_path.write_text(
                            json.dumps(ack_payload, separators=(",", ":")) + "\n",
                            encoding="utf-8",
                        )
                    except OSError:
                        pass
                    emit_stop_decision(
                        "continue",
                        f"Kaizen Capture Reminder: {len(fail_lines)} tool failures were logged during this run/turn. If you hit a non-obvious constraint, OS quirk, or retry loop, record a concise structured lesson via the record-lesson skill (append_lesson.py / append_lesson.ps1) — or briefly note if the errors were purely transient.",
                    )

        emit_stop_decision("stop")
    except Exception:
        emit_stop_decision("stop")


if __name__ == "__main__":
    main()
