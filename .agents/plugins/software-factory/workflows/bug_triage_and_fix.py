"""Software Factory — Bug Triage, Regression Test & Fix Workflow (run_workflow).

Args:
    bug_description (str, required): Description, error output, or issue link.
    target_project (str, required): Target project directory (e.g. "projects/my-app").
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    max_fix_rounds (int, optional): Max verification/fix iterations (default: 2).
"""

import datetime
import json
import uuid
from pathlib import Path

bug_description = args.get("bug_description")
target_project = args.get("target_project")
run_id = args.get("run_id") or f"BUG-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
max_fix_rounds = int(args.get("max_fix_rounds", 2))

if not bug_description or not target_project:
    raise ValueError("Both 'bug_description' and 'target_project' must be provided in Args.")

workspace_root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
run_dir = workspace_root / "factory" / "runs" / run_id
raw_lessons_dir = workspace_root / "factory" / "lessons" / "raw"
run_dir.mkdir(parents=True, exist_ok=True)
raw_lessons_dir.mkdir(parents=True, exist_ok=True)

LESSON_SCHEMA = {
    "type": "object",
    "required": ["id", "agent_role", "scope", "category", "severity", "symptom", "root_cause", "recommendation", "tags"],
    "properties": {
        "id": {"type": "string"},
        "agent_role": {"type": "string"},
        "scope": {"type": "string", "enum": ["project", "process"]},
        "category": {"type": "string", "enum": ["tooling", "architecture", "testing", "security", "workflow"]},
        "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
        "symptom": {"type": "string"},
        "root_cause": {"type": "string"},
        "recommendation": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "project": {"type": "string"},
    },
}

DIAGNOSIS_SCHEMA = {
    "type": "object",
    "required": ["reproduced", "root_cause", "affected_files", "stack_profile", "fix_plan"],
    "properties": {
        "reproduced": {"type": "boolean"},
        "repro_command": {"type": "string"},
        "root_cause": {"type": "string"},
        "affected_files": {"type": "array", "items": {"type": "string"}},
        "stack_profile": {"type": "object"},
        "fix_plan": {"type": "string"},
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

FIX_SCHEMA = {
    "type": "object",
    "required": ["changed_files", "regression_test_added", "verification_summary"],
    "properties": {
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "regression_test_added": {"type": "string"},
        "verification_summary": {"type": "string"},
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

VERDICT_SCHEMA = {
    "type": "object",
    "required": ["approved", "summary", "blocking_defects"],
    "properties": {
        "approved": {"type": "boolean"},
        "summary": {"type": "string"},
        "blocking_defects": {"type": "array", "items": {"type": "object"}},
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

RELEASE_SCHEMA = {
    "type": "object",
    "required": ["readiness", "packet_path", "summary"],
    "properties": {
        "readiness": {"type": "string", "enum": ["READY_FOR_GATE_2", "ESCALATED"]},
        "packet_path": {"type": "string"},
        "summary": {"type": "string"},
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

collected_lessons = []
active_run_file = workspace_root / "factory" / "runs" / ".active_run"
final_status = "failed"


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def harvest_lessons(payload, default_role):
    if not isinstance(payload, dict):
        return
    now_utc = _utc_now()
    for item in payload.get("lessons") or []:
        if not isinstance(item, dict):
            continue
        lesson = dict(item)
        lesson.setdefault("id", f"L-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}")
        lesson.setdefault("agent_role", default_role)
        lesson["run_id"] = run_id
        lesson["created_at"] = now_utc
        if lesson.get("scope") == "project" and not lesson.get("project"):
            lesson["project"] = target_project
        collected_lessons.append(lesson)


def flush_lessons():
    if not collected_lessons:
        return None
    lessons_file = raw_lessons_dir / f"{run_id}.jsonl"
    seen = set()
    unique = []
    for item in collected_lessons:
        lid = item.get("id")
        if lid and lid in seen:
            continue
        if lid:
            seen.add(lid)
        unique.append(item)
    with lessons_file.open("w", encoding="utf-8") as fh:
        for item in unique:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return lessons_file


def update_active_run(status):
    existing = {}
    if active_run_file.is_file():
        try:
            existing = json.loads(active_run_file.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    if existing and existing.get("runId") not in (None, run_id):
        return
    existing.update({
        "runId": run_id,
        "targetProject": target_project,
        "status": status,
        "updatedAtUtc": _utc_now(),
    })
    if "ownerConversationId" not in existing and CONVERSATION_ID:
        existing["ownerConversationId"] = CONVERSATION_ID
    active_run_file.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")


update_active_run("implementing")

try:
    # Phase 1: Reproduce & Root-Cause Diagnosis
    phase("1. Reproduce & Root-Cause Analysis")
    diagnosis = await agent(
        f"""Investigate and reproduce the reported bug in '{target_project}'.
Bug report:
{bug_description}

Steps:
1. Run stack detection via '.agents/plugins/software-factory/skills/factory-stack-detect/scripts/detect_stack.ps1 -TargetPath "{target_project}"'.
2. Reproduce the bug deterministically, isolate the root cause, and identify the exact affected files.
3. Propose a minimal, safe fix plan and regression test strategy.
4. Emit lessons[] if the bug stems from a systemic or non-obvious pitfall.""",
        schema=DIAGNOSIS_SCHEMA,
        role="Architect: Bug Diagnosis",
        type_name="factory_architect",
        workspace="inherit",
    )
    harvest_lessons(diagnosis, "factory_architect")
    log(f"Reproduced={diagnosis['reproduced']} | Root cause: {diagnosis['root_cause']}")

    # Phase 2: Regression Test + Minimal Fix
    phase("2. Regression Test & Minimal Fix")
    fix_result = await agent(
        f"""Fix the diagnosed bug in '{target_project}' for run '{run_id}'.
Diagnosis:
{json.dumps(diagnosis, indent=2)}

Requirements:
1. Add a regression test that fails before the fix and passes after.
2. Apply the minimal clean fix within affected files.
3. Run the stack build/lint/test commands and report verification results.
4. Emit structured lessons[] describing the root cause and how to prevent recurrence.""",
        schema=FIX_SCHEMA,
        role="Builder: Bug Fix",
        type_name="factory_builder",
        workspace="inherit",
    )
    harvest_lessons(fix_result, "factory_builder")

    # Phase 3: Parallel Review & Full Suite QA (+ Bounded Fix Loop)
    phase("3. Review & Full Suite QA")
    update_active_run("verifying")
    reviewer = agent(
        f"You are the adversarial read-only Reviewer for bug fix run {run_id} in '{target_project}'.",
        role="Reviewer (Stateful)",
        type_name="factory_reviewer",
        workspace="inherit",
    )
    qa = agent(
        f"You are the QA Engineer for bug fix run {run_id} in '{target_project}'. Write 'factory/runs/{run_id}/verification-passed.json' when all tests pass.",
        role="QA Engineer (Stateful)",
        type_name="factory_qa",
        workspace="inherit",
    )

    verdicts = await parallel(
        [
            reviewer(f"Review the bug fix against root cause & regressions:\n{json.dumps(fix_result, indent=2)}", VERDICT_SCHEMA),
            qa(f"Verify regression test and run full test suite for '{target_project}' using stack profile:\n{json.dumps(diagnosis['stack_profile'], indent=2)}", VERDICT_SCHEMA),
        ],
        lambda p: p,
    )
    review_verdict, qa_verdict = verdicts[0], verdicts[1]
    harvest_lessons(review_verdict, "factory_reviewer")
    harvest_lessons(qa_verdict, "factory_qa")

    round_num = 0
    while (not review_verdict["approved"] or not qa_verdict["approved"]) and round_num < max_fix_rounds:
        round_num += 1
        defects = list(review_verdict.get("blocking_defects", [])) + list(qa_verdict.get("blocking_defects", []))
        log(f"Bug Fix Remediation Round {round_num}/{max_fix_rounds}: {len(defects)} blocking defect(s)")
        fix_result = await agent(
            f"Resolve remaining blocking defects in '{target_project}':\n{json.dumps(defects, indent=2)}",
            schema=FIX_SCHEMA,
            role=f"Builder: Fix Round {round_num}",
            type_name="factory_builder",
            workspace="inherit",
        )
        harvest_lessons(fix_result, "factory_builder")
        verdicts = await parallel(
            [
                reviewer(f"Re-verify after Round {round_num}:\n{json.dumps(fix_result, indent=2)}", VERDICT_SCHEMA),
                qa(f"Re-run full verification suite after Round {round_num} and update 'factory/runs/{run_id}/verification-passed.json' if passing.", VERDICT_SCHEMA),
            ],
            lambda p: p,
        )
        review_verdict, qa_verdict = verdicts[0], verdicts[1]
        harvest_lessons(review_verdict, "factory_reviewer")
        harvest_lessons(qa_verdict, "factory_qa")

    del reviewer
    del qa

    # Phase 4: Gate 2 Packet & Lesson Flush
    phase("4. Gate 2 Release Packet & Lesson Flush")
    flush_lessons()

    all_approved = bool(review_verdict["approved"] and qa_verdict["approved"])
    release = await agent(
        f"""Compile Gate 2 release packet for bug fix run '{run_id}'.
Target Project: {target_project}
Bug Report: {bug_description}
All Approved: {all_approved}
Diagnosis: {json.dumps(diagnosis, indent=2)}
Review Verdict: {json.dumps(review_verdict, indent=2)}
QA Verdict: {json.dumps(qa_verdict, indent=2)}
Write 'factory/runs/{run_id}/release-packet.md' if approved (or 'escalation-report.md' if not). Do NOT push or merge.""",
        schema=RELEASE_SCHEMA,
        role="Release Manager: Gate 2 Packet",
        type_name="factory_release_manager",
        workspace="inherit",
    )
    harvest_lessons(release, "factory_release_manager")
    final_status = "gate2_pending" if release["readiness"] == "READY_FOR_GATE_2" else "escalated"

    print(json.dumps({
        "run_id": run_id,
        "readiness": release["readiness"],
        "packet_path": release["packet_path"],
        "lessons_captured": len(collected_lessons),
    }, indent=2))
finally:
    flushed = flush_lessons()
    if flushed:
        log(f"Flushed {len(collected_lessons)} lesson(s) to {flushed}")
    update_active_run(final_status)
