#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def parse_args():
    p = argparse.ArgumentParser(description="Lint a SPEC-NNN markdown file and stamp gate1-approved.json.")
    p.add_argument("--spec-path", "-SpecPath", required=True, help="Path to SPEC-NNN-<slug>.md")
    p.add_argument("--run-id", "-RunId", default="", help="Run ID (defaults to RUN-YYYYMMDD-001)")
    p.add_argument("--target-project", "-TargetProject", default="", help="Override Target Project")
    p.add_argument("--approved-by", "-ApprovedBy", default="user", help="Approver identifier")
    p.add_argument("--validate-only", "-ValidateOnly", action="store_true", help="Lint only without mutating files")
    p.add_argument("--workspace-root", "-WorkspaceRoot", default="", help="Workspace root override")
    return p.parse_args()


def main():
    args = parse_args()
    ws = Path(args.workspace_root).resolve() if args.workspace_root and Path(args.workspace_root).exists() else Path.cwd().resolve()

    spec_input = Path(args.spec_path)
    resolved_spec = spec_input if spec_input.is_absolute() else (ws / spec_input)

    violations = []
    ac_ids = []
    open_questions_count = 0
    detected_target = args.target_project.strip()
    spec_sha = ""
    gate1_file = ""

    if not resolved_spec.is_file():
        violations.append(f"Spec file not found: '{resolved_spec}'.")
    else:
        resolved_spec = resolved_spec.resolve()
        raw = resolved_spec.read_text(encoding="utf-8")

        # 1. Extract and validate numbered AC-1..N acceptance criteria
        ac_matches = re.finditer(
            r"(?m)^\s*(?:[-*]\s+|\d+\.\s+|\|\s*)?(?:\*\*)?AC-(\d+)(?:\*\*)?(?:\s*\([^)]*\))?(?:\*\*)?\s*(?::|\|)",
            raw,
        )
        seen_nums = set()
        nums = []
        for m in ac_matches:
            n = int(m.group(1))
            ac_id = f"AC-{n}"
            if n in seen_nums:
                violations.append(f"Duplicate acceptance criterion identifier '{ac_id}'.")
            else:
                seen_nums.add(n)
                nums.append(n)
                ac_ids.append(ac_id)

        if not nums:
            violations.append("No numbered acceptance criteria (AC-1..N) found in spec.")
        else:
            sorted_nums = sorted(nums)
            for expected, actual in enumerate(sorted_nums, start=1):
                if actual != expected:
                    violations.append(
                        f"Acceptance criteria numbering is non-sequential: expected 'AC-{expected}', found 'AC-{actual}'."
                    )
                    break

        # 2. Check for unresolved open questions (- [ ] checkboxes)
        open_matches = re.findall(r"(?m)^\s*-\s*\[\s\]\s+.+$", raw)
        open_questions_count = len(open_matches)
        if open_questions_count > 0:
            violations.append(
                f"Spec contains {open_questions_count} unresolved open question(s) ('- [ ]'). Resolve before Gate 1 approval."
            )

        # 3. Validate Target Project
        if not detected_target:
            tp_match = re.search(r"(?m)^\s*-\s*\*\*Target Project\*\*\s*:\s*`?([^`\r\n(]+)`?", raw)
            if tp_match:
                detected_target = tp_match.group(1).strip()
        if not detected_target or re.search(r"<[^>]+>", detected_target):
            violations.append(f"Target Project is missing or still a placeholder ('{detected_target}').")

    passed = len(violations) == 0

    if passed and not args.validate_only:
        norm_ws = str(ws).replace("\\", "/").rstrip("/")
        norm_abs_spec = str(resolved_spec).replace("\\", "/")
        if norm_abs_spec.lower().startswith(norm_ws.lower() + "/"):
            rel_spec = norm_abs_spec[len(norm_ws) + 1 :]
        else:
            rel_spec = args.spec_path.replace("\\", "/")

        runs_dir = ws / "factory" / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)

        run_id = args.run_id.strip()
        if not run_id:
            date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
            prefix = f"RUN-{date_tag}-"
            max_seq = 0
            for d in runs_dir.iterdir():
                if d.is_dir() and d.name.startswith(prefix):
                    m = re.match(r"^RUN-\d{8}-(\d+)$", d.name)
                    if m:
                        max_seq = max(max_seq, int(m.group(1)))
            run_id = f"{prefix}{max_seq + 1:03d}"

        if any((runs_dir / run_id / name).exists() for name in ("run-policy.json", "gate1-decision.json")):
            sys.exit("Resume this policy run in its authenticated parent host.")
        raw_text = resolved_spec.read_text(encoding="utf-8")
        if re.search(r"(?m)^\s*-\s*\*\*Status\*\*\s*:", raw_text):
            updated_text = re.sub(
                r"(?m)^(\s*-\s*\*\*Status\*\*\s*:\s*)`?[^\r\n`]+`?",
                r"\1`gate1_approved`",
                raw_text,
                count=1,
            )
        else:
            updated_text = raw_text + "\n- **Status**: `gate1_approved`\n"
        resolved_spec.write_text(updated_text, encoding="utf-8")

        spec_sha = hashlib.sha256(resolved_spec.read_bytes()).hexdigest().lower()

        run_folder = runs_dir / run_id
        run_folder.mkdir(parents=True, exist_ok=True)
        gate1_path = run_folder / "gate1-approved.json"
        gate1_payload = {
            "runId": run_id,
            "specPath": rel_spec,
            "specSha256": spec_sha,
            "targetProject": detected_target,
            "approvalMode": "standard",
            "decisionBasis": "human",
            "approvedBy": args.approved_by,
            "approvedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "acceptanceCriteria": ac_ids,
        }
        gate1_path.write_text(json.dumps(gate1_payload, indent=2) + "\n", encoding="utf-8")
        gate1_file = str(gate1_path)
    elif resolved_spec.is_file():
        spec_sha = hashlib.sha256(resolved_spec.read_bytes()).hexdigest().lower()
        run_id = args.run_id.strip()
    else:
        run_id = args.run_id.strip()

    report = {
        "status": "PASS" if passed else "FAIL",
        "validateOnly": bool(args.validate_only),
        "specPath": args.spec_path.replace("\\", "/"),
        "runId": run_id,
        "targetProject": detected_target,
        "specSha256": spec_sha,
        "acIds": ac_ids,
        "openQuestionsCount": open_questions_count,
        "gate1File": gate1_file,
        "violations": violations,
    }
    print(json.dumps(report, indent=2))
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
