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


def _norm_rel(p):
    return re.sub(r"^(?:\./)+", "", str(p or "").replace("\\", "/").strip()).rstrip("/")


def _extract_expected_acs(run_folder, ws, spec_path_str):
    expected = []
    seen = set()
    gate1_spec_path = ""
    gate1_path = Path(run_folder) / "gate1-approved.json"
    if gate1_path.is_file():
        try:
            g1 = json.loads(gate1_path.read_text(encoding="utf-8-sig"))
            if isinstance(g1, dict):
                gate1_spec_path = str(g1.get("specPath") or "").strip()
                if isinstance(g1.get("acceptanceCriteria"), list):
                    for item in g1["acceptanceCriteria"]:
                        ac_id = (
                            str(item.get("id") or "").strip()
                            if isinstance(item, dict)
                            else str(item or "").strip()
                        )
                        if ac_id and ac_id not in seen:
                            seen.add(ac_id)
                            expected.append(ac_id)
        except Exception:
            pass
    effective_spec = gate1_spec_path or spec_path_str
    if not expected and effective_spec:
        spec_p = Path(effective_spec)
        if not spec_p.is_absolute():
            spec_p = Path(ws) / spec_p
        if spec_p.is_file():
            try:
                spec_text = spec_p.read_text(encoding="utf-8", errors="ignore")
                for m in re.finditer(
                    r"(?m)^\s*(?:[-*]\s+|\d+\.\s+|\|\s*)?(?:\*\*)?AC-(\d+)(?:\*\*)?(?:\s*\([^)]*\))?(?:\*\*)?\s*(?::|\|)",
                    spec_text,
                ):
                    ac_id = f"AC-{int(m.group(1))}"
                    if ac_id not in seen:
                        seen.add(ac_id)
                        expected.append(ac_id)
                if not expected:
                    for ac_id in re.findall(r"\bAC-\d+\b", spec_text):
                        if ac_id not in seen:
                            seen.add(ac_id)
                            expected.append(ac_id)
            except OSError:
                pass
    return expected, gate1_spec_path


def _oracle_errors(receipt, audit):
    """Require matching evidence for each detected test and each newly added file."""
    def text(value):
        return isinstance(value, str) and bool(value.strip())

    if not isinstance(audit, dict):
        return ["testOracles: test-diff-audit.json must be an object."]
    files = audit.get("newTestFiles", [])
    functions = audit.get("newTestFunctions", [])
    if not isinstance(files, list) or not all(text(f) for f in files) or not isinstance(functions, list):
        return ["testOracles: invalid newTestFiles/newTestFunctions audit."]
    entries = receipt.get("testOracles", [])
    if not isinstance(entries, list):
        return ["testOracles must be an array."]
    errors = []
    covered = set()
    for idx, entry in enumerate(entries):
        label = f"testOracles[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{label} must be an object.")
            continue
        for field in ("file", "testName", "redStateEvidence", "negativeCase"):
            if not text(entry.get(field)):
                errors.append(f"{label}.{field} must be a non-empty string.")
        for field in ("redStateObserved", "passAfterFix"):
            if entry.get(field) is not True:
                errors.append(f"{label}.{field} must be true.")
        if "mutationSpotCheck" in entry:
            check = entry["mutationSpotCheck"]
            if not isinstance(check, dict) or not isinstance(check.get("performed"), bool):
                errors.append(f"{label}.mutationSpotCheck.performed must be boolean.")
            elif check["performed"] and (not text(check.get("description")) or not isinstance(check.get("killed"), bool)):
                errors.append(f"{label}.mutationSpotCheck requires a description and boolean killed.")
        if text(entry.get("file")) and text(entry.get("testName")):
            covered.add((_norm_rel(entry["file"]), entry["testName"].strip()))

    covered_files = {file for file, _ in covered}
    for file in files:
        if _norm_rel(file) not in covered_files:
            errors.append(f"testOracles missing evidence for new file {file}.")
    for item in functions:
        if not isinstance(item, dict) or not text(item.get("file")) or not text(item.get("testName")):
            errors.append("testOracles: invalid newTestFunctions audit entry.")
        elif (_norm_rel(item["file"]), item["testName"].strip()) not in covered:
            errors.append(f"testOracles missing evidence for {item['file']}::{item['testName']}.")
    return errors


def validate_verification_receipt(receipt_path, run_folder, ws, test_audit=None):
    """Validate verification-passed.json schema, command exit codes, and AC-N coverage."""
    errors = []
    rp = Path(receipt_path)
    rf = Path(run_folder)
    ws_path = Path(ws)

    try:
        receipt = json.loads(rp.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return False, [f"Failed to parse verification-passed.json: {exc}"]

    if not isinstance(receipt, dict):
        return False, ["verification-passed.json root must be a JSON object."]

    # The workflow passes its in-memory audit. The standalone stop hook uses its trace.
    if test_audit is None:
        trace = rf / "traces" / "test-diff-audit.json"
        try:
            test_audit = json.loads(trace.read_text(encoding="utf-8-sig")) if trace.exists() else {}
        except (ValueError, OSError) as exc:
            return False, [f"testOracles: cannot read test-diff-audit.json: {exc}"]
    errors.extend(_oracle_errors(receipt, test_audit))

    for req_str_key in ("runId", "specPath", "verifiedAtUtc"):
        val = receipt.get(req_str_key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"Missing or empty required string field '{req_str_key}'.")

    commands = receipt.get("commands")
    if not isinstance(commands, list) or len(commands) == 0:
        errors.append("Field 'commands' must be a non-empty list.")
    else:
        for idx, cmd in enumerate(commands):
            if not isinstance(cmd, dict):
                errors.append(f"commands[{idx}] must be an object.")
                continue
            exit_code = cmd.get("exitCode")
            if not (isinstance(exit_code, int) and not isinstance(exit_code, bool) and exit_code == 0):
                cmd_label = cmd.get("name") or cmd.get("command") or idx
                errors.append(f"Command '{cmd_label}' has non-zero or missing exitCode: {exit_code!r}.")

    ac_entries = receipt.get("acceptanceCriteria")
    passed_acs = set()
    if not isinstance(ac_entries, list) or len(ac_entries) == 0:
        errors.append("Field 'acceptanceCriteria' must be a non-empty list.")
    else:
        for idx, item in enumerate(ac_entries):
            if not isinstance(item, dict):
                errors.append(f"acceptanceCriteria[{idx}] must be an object.")
                continue
            ac_id = str(item.get("id") or "").strip()
            status = str(item.get("status") or "").strip().lower()
            if not ac_id:
                errors.append(f"acceptanceCriteria[{idx}] is missing 'id'.")
            if status != "pass":
                errors.append(
                    f"Acceptance criterion '{ac_id or idx}' has status '{item.get('status')}' (expected 'pass')."
                )
            elif ac_id:
                passed_acs.add(ac_id)

    spec_path_str = str(receipt.get("specPath") or "").strip()
    expected_acs, gate1_spec_path = _extract_expected_acs(rf, ws_path, spec_path_str)
    if gate1_spec_path and spec_path_str and _norm_rel(gate1_spec_path).lower() != _norm_rel(spec_path_str).lower():
        errors.append(
            f"Receipt specPath '{spec_path_str}' does not match Gate 1 approved specPath '{gate1_spec_path}'."
        )
    for expected_ac in expected_acs:
        if expected_ac not in passed_acs:
            errors.append(f"Expected acceptance criterion '{expected_ac}' missing or not 'pass' in receipt.")

    return len(errors) == 0, errors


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
                receipt_ok, receipt_errors = validate_verification_receipt(receipt_file, run_folder, ws)
                if not receipt_ok:
                    emit_stop_decision(
                        "continue",
                        f"Factory Stop Gate: verification-passed.json for run '{active_run_id}' is invalid: {'; '.join(receipt_errors)}",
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
