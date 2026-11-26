"""Software Factory — Bug Triage, Regression Test & Fix Workflow (run_workflow).

Args:
    bug_description (str, required): Description, error output, or issue link.
    target_project (str, optional): Target project directory ("." for single-repo workspaces, or "projects/my-app"; default: ".").
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    plugin_root (str, optional): Explicit software-factory plugin directory (auto-resolved if omitted).
    max_fix_rounds (int, optional): Max verification/fix iterations (default: 2).
    architect_model (str, optional): Model tier for root-cause diagnosis (default: "pro").
    builder_model (str, optional): Model tier for initial bug fix (default: "flash").
    escalation_model (str, optional): Model tier for remediation fix rounds (default: "pro").
    reviewer_model (str, optional): Model tier for factory_reviewer (default: "pro").
    qa_model (str, optional): Model tier for factory_qa (default: "flash").
    release_model (str, optional): Model tier for factory_release_manager (default: "flash_lite").
"""

import datetime
import json
import uuid
from pathlib import Path

VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}


def resolve_model(arg_name, default_tier):
    val = str(args.get(arg_name, default_tier))
    if val not in VALID_MODELS:
        raise ValueError(f"Invalid {arg_name}='{val}'. Must be one of: {sorted(VALID_MODELS)}")
    return val


bug_description = args.get("bug_description")
target_project = str(args.get("target_project") or ".").strip() or "."
run_id = args.get("run_id") or f"BUG-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
max_fix_rounds = int(args.get("max_fix_rounds", 2))

architect_model = resolve_model("architect_model", "pro")
builder_model = resolve_model("builder_model", "flash")
escalation_model = resolve_model("escalation_model", "pro")
reviewer_model = resolve_model("reviewer_model", "pro")
qa_model = resolve_model("qa_model", "flash")
release_model = resolve_model("release_model", "flash_lite")

models_config = {
    "architect": architect_model,
    "builder": builder_model,
    "fix_escalation": escalation_model,
    "reviewer": reviewer_model,
    "qa": qa_model,
    "release": release_model,
}

if not bug_description:
    raise ValueError("'bug_description' must be provided in Args.")

workspace_root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()


def resolve_plugin_root(ws_root):
    explicit = args.get("plugin_root")
    if explicit:
        p = Path(str(explicit)).expanduser().resolve()
        if (p / "plugin.json").is_file():
            return p
    ws_plugin = ws_root / ".agents" / "plugins" / "software-factory"
    if (ws_plugin / "plugin.json").is_file():
        return ws_plugin
    global_copy = Path.home() / ".gemini" / "config" / "plugins" / "software-factory"
    if (global_copy / "plugin.json").is_file():
        return global_copy
    plugins_json = Path.home() / ".gemini" / "config" / "plugins.json"
    if plugins_json.is_file():
        try:
            cfg = json.loads(plugins_json.read_text(encoding="utf-8"))
            for entry in cfg.get("entries") or []:
                raw_p = str(entry.get("path") or "")
                if not raw_p:
                    continue
                cand = Path(raw_p).expanduser() / "software-factory"
                if (cand / "plugin.json").is_file():
                    return cand.resolve()
        except Exception:
            pass
    return ws_plugin


plugin_root = resolve_plugin_root(workspace_root)
detect_stack_script = (plugin_root / "skills" / "factory-stack-detect" / "scripts" / "detect_stack.ps1").as_posix()
target_project_path = (workspace_root / target_project).resolve()
is_nested_git_repo = (
    target_project_path != workspace_root.resolve()
    and (target_project_path / ".git").exists()
)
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
        "outcome": {"type": "string", "enum": ["failure", "verified_fix", "verified_procedure"]},
        "symptom": {"type": "string"},
        "root_cause": {"type": "string"},
        "recommendation": {"type": "string"},
        "verified_pattern": {"type": "string"},
        "evidence_ref": {"type": "string"},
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
        "observed_failure_output": {"type": "string"},
        "root_cause": {"type": "string"},
        "affected_files": {"type": "array", "items": {"type": "string"}},
        "stack_profile": {"type": "object"},
        "fix_plan": {"type": "string"},
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

FIX_SCHEMA = {
    "type": "object",
    "required": [
        "changed_files",
        "regression_test_added",
        "pre_fix_test_failed",
        "post_fix_test_passed",
        "verification_summary",
    ],
    "properties": {
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "regression_test_added": {"type": "string"},
        "pre_fix_test_failed": {"type": "boolean"},
        "post_fix_test_passed": {"type": "boolean"},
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
        "open_questions": {"type": "array", "items": {"type": "string"}},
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
        lesson.setdefault("outcome", "failure")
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
    log(f"Model routing: {json.dumps(models_config)}")
    diagnosis = await agent(
        f"""Investigate and reproduce the reported bug in '{target_project}'.
IRON LAW: NO FIXES WITHOUT ROOT CAUSE INVESTIGATION FIRST. Do not edit production code in Phase 1.
Bug report:
{bug_description}

Steps:
1. Run stack detection via 'powershell -NoProfile -ExecutionPolicy Bypass -File "{detect_stack_script}" -TargetPath "{target_project}"'.
2. Reproduce the bug deterministically, quote the exact observed_failure_output, isolate the root cause, and identify the exact affected files.
3. Propose a minimal, safe fix plan and regression test strategy.
4. Emit lessons[] if the bug stems from a systemic or non-obvious pitfall.""",
        schema=DIAGNOSIS_SCHEMA,
        role="Architect: Bug Diagnosis",
        type_name="factory_architect",
        workspace="inherit",
        model=architect_model,
    )
    harvest_lessons(diagnosis, "factory_architect")
    log(f"Reproduced={diagnosis['reproduced']} | Root cause: {diagnosis['root_cause']}")

    # Phase 2: Regression Test + Minimal Fix
    phase("2. Regression Test & Minimal Fix")
    fix_result = await agent(
        f"""Fix the diagnosed bug in '{target_project}' for run '{run_id}'.
IRON LAW: NO PRODUCTION CODE FIX WITHOUT AN OBSERVED FAILING REGRESSION TEST FIRST.
Diagnosis:
{json.dumps(diagnosis, indent=2)}

Requirements:
1. Add the regression test FIRST, execute it, and observe it FAIL before editing production code (set pre_fix_test_failed=true only if observed).
2. Apply the minimal clean fix within affected files.
3. Re-run the regression test (set post_fix_test_passed=true only if observed) and run the stack build/lint/test commands.
4. Emit structured lessons[] describing the root cause and verified fix pattern.""",
        schema=FIX_SCHEMA,
        role="Builder: Bug Fix",
        type_name="factory_builder",
        workspace="inherit",
        model=builder_model,
    )
    harvest_lessons(fix_result, "factory_builder")
    if not fix_result.get("pre_fix_test_failed"):
        log("[WARN] Builder reported pre_fix_test_failed=false; QA should verify the regression test genuinely catches the bug.")

    # Phase 3: Parallel Review & Full Suite QA (+ Bounded Fix Loop)
    phase("3. Review & Full Suite QA")
    update_active_run("verifying")
    reviewer_nested_note = (
        f" Inspect diffs via `git -C \"{target_project}\" status` and `git -C \"{target_project}\" diff` (standalone nested Git repo)."
        if is_nested_git_repo
        else ""
    )
    reviewer = agent(
        f"You are the adversarial read-only Reviewer for bug fix run {run_id} in '{target_project}'.{reviewer_nested_note}",
        role="Reviewer (Stateful)",
        type_name="factory_reviewer",
        workspace="inherit",
        model=reviewer_model,
    )
    qa = agent(
        f"You are the QA Engineer for bug fix run {run_id} in '{target_project}'. Write 'factory/runs/{run_id}/verification-passed.json' when all tests pass.",
        role="QA Engineer (Stateful)",
        type_name="factory_qa",
        workspace="inherit",
        model=qa_model,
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
        round_builder_model = escalation_model
        defects = list(review_verdict.get("blocking_defects", [])) + list(qa_verdict.get("blocking_defects", []))
        log(f"Bug Fix Remediation Round {round_num}/{max_fix_rounds} (model={round_builder_model}): {len(defects)} blocking defect(s)")
        fix_result = await agent(
            f"Resolve remaining blocking defects in '{target_project}':\n{json.dumps(defects, indent=2)}",
            schema=FIX_SCHEMA,
            role=f"Builder: Fix Round {round_num}",
            type_name="factory_builder",
            workspace="inherit",
            model=round_builder_model,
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
    release_vcs_note = (
        f"\nNote: '{target_project}' is a standalone nested Git repo — gather VCS status/diff/branch via `git -C \"{target_project}\" ...` and target its own remote at Gate 2."
        if is_nested_git_repo
        else ""
    )
    release = await agent(
        f"""Compile Gate 2 release packet for bug fix run '{run_id}'.
Target Project: {target_project}
Bug Report: {bug_description}
All Approved: {all_approved}
Diagnosis: {json.dumps(diagnosis, indent=2)}
Review Verdict: {json.dumps(review_verdict, indent=2)}
QA Verdict: {json.dumps(qa_verdict, indent=2)}
Write 'factory/runs/{run_id}/release-packet.md' if approved (or 'escalation-report.md' if not). Do NOT push or merge.{release_vcs_note}""",
        schema=RELEASE_SCHEMA,
        role="Release Manager: Gate 2 Packet",
        type_name="factory_release_manager",
        workspace="inherit",
        model=release_model,
    )
    harvest_lessons(release, "factory_release_manager")
    final_status = "gate2_pending" if release["readiness"] == "READY_FOR_GATE_2" else "escalated"

    print(json.dumps({
        "run_id": run_id,
        "readiness": release["readiness"],
        "packet_path": release["packet_path"],
        "lessons_captured": len(collected_lessons),
        "models": models_config,
    }, indent=2))
finally:
    flushed = flush_lessons()
    if flushed:
        log(f"Flushed {len(collected_lessons)} lesson(s) to {flushed}")
    update_active_run(final_status)
