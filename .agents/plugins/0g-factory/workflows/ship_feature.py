"""0G Factory — End-to-End Feature Delivery & Kaizen Workflow (run_workflow).

Args:
    spec_path (str, required): Workspace-relative path to the Gate-1 approved spec.
    target_project (str, optional): Target project directory ("." for workspace root, or an optional workspace subdirectory; default: ".").
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    resume (bool, optional): Resume an interrupted run from factory/runs/<run-id>/checkpoint.json (default: False).
    plugin_root (str, optional): Explicit 0g-factory plugin directory (auto-resolved if omitted).
    max_fix_rounds (int, optional): Max autonomous remediation loops (default: 3).
    builder_workspace (str, optional): "share" (default, shared .git store for clean merges),
        "inherit", or "branch".
    execution_mode (str, optional): "parallel" (default) or "serial" (runs all waves
        sequentially via pipeline in workspace="inherit" without branch/merge churn).
    stateful_builder (bool, optional): Reuse a single builder conversation across sequential
        tasks and waves in serial mode (defaults to True when execution_mode=="serial",
        False when execution_mode=="parallel").
    auto_retro_threshold (int, optional): Raw lesson count that triggers automatic
        Kaizen Promotion Proposal generation at run end (default: 5).
    visual_qa (bool, optional): Dispatch a fresh read-only visual QA subagent in Phase 3
        against rendered UI/document screenshots (default: False).
    max_spend_usd (float, optional): Opt-in per-run USD spend ceiling checked after Phase 1,
        each Wave, Phase 3, and each Remediation Round (default: None = unlimited).
    max_tool_calls (int, optional): Opt-in per-run tool-call ceiling checked at the same
        phase/wave/round boundaries (default: None = unlimited).
    pricing_config (str, optional): Explicit path to model-pricing.json override (auto-resolved if omitted).
    brain_dir (str, optional): Explicit Antigravity brain directory for transcript token telemetry
        (auto-resolved via ANTIGRAVITY_BRAIN_DIR or ~/.gemini/antigravity/brain if omitted).
    architect_model (str, optional): Model tier for factory_architect (default: "pro").
    builder_model (str, optional): Model tier for parallel factory_builder tasks & Round 1 fixes (default: "flash").
    escalation_model (str, optional): Model tier for Round 2+ stubborn remediation fixes (default: "pro").
    reviewer_model (str, optional): Model tier for factory_reviewer (default: "pro").
    qa_model (str, optional): Model tier for factory_qa (default: "flash").
    visual_qa_model (str, optional): Model tier for fresh-eye visual QA (default: "pro").
    release_model (str, optional): Model tier for factory_release_manager (default: "flash_lite").
    retro_model (str, optional): Model tier for triggered factory_process_improver (default: "pro").
"""

import datetime
import hashlib
import importlib.util
import json
import math
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.dont_write_bytecode = True

# ---------------------------------------------------------------------------
# Inputs, Model Tiers & Paths
# ---------------------------------------------------------------------------
VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}
VALID_EXECUTION_MODES = {"parallel", "serial"}


def resolve_model(arg_name, default_tier):
    val = str(args.get(arg_name, default_tier))
    if val not in VALID_MODELS:
        raise ValueError(f"Invalid {arg_name}='{val}'. Must be one of: {sorted(VALID_MODELS)}")
    return val


def _parse_bool(val, default=False):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "1", "yes", "y")


def _parse_optional_float(val, arg_name):
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    if isinstance(val, bool):
        raise ValueError(f"Invalid {arg_name}={val!r}: expected float.")
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {arg_name}={val!r}: expected float.") from exc
    if not math.isfinite(num) or num < 0:
        raise ValueError(f"Invalid {arg_name}={val!r}: must be a finite number >= 0.")
    return num


def _parse_optional_int(val, arg_name):
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    if isinstance(val, bool):
        raise ValueError(f"Invalid {arg_name}={val!r}: expected int.")
    try:
        num = int(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {arg_name}={val!r}: expected int.") from exc
    if num < 0:
        raise ValueError(f"Invalid {arg_name}={val!r}: must be >= 0.")
    return num


def _parse_optional_str(val):
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


spec_path = args.get("spec_path")
target_project = str(args.get("target_project") or ".").strip() or "."
run_id = args.get("run_id") or f"RUN-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
resume_run = _parse_bool(args.get("resume"), False)
max_fix_rounds = int(args.get("max_fix_rounds", 3))
builder_workspace = args.get("builder_workspace", "share")
raw_em = args.get("execution_mode")
if raw_em is None:
    execution_mode = "parallel"
elif isinstance(raw_em, bool):
    raise ValueError(f"Invalid execution_mode={raw_em!r}. Must be one of: {sorted(VALID_EXECUTION_MODES)}")
else:
    execution_mode = str(raw_em).strip().lower()
    if execution_mode not in VALID_EXECUTION_MODES:
        raise ValueError(f"Invalid execution_mode='{raw_em}'. Must be one of: {sorted(VALID_EXECUTION_MODES)}")
stateful_builder = _parse_bool(args.get("stateful_builder"), execution_mode == "serial")
auto_retro_threshold = int(args.get("auto_retro_threshold", 5))
visual_qa = _parse_bool(args.get("visual_qa"), False)
max_spend_usd = _parse_optional_float(args.get("max_spend_usd"), "max_spend_usd")
max_tool_calls = _parse_optional_int(args.get("max_tool_calls"), "max_tool_calls")
pricing_config_arg = _parse_optional_str(args.get("pricing_config"))
brain_dir_arg = _parse_optional_str(args.get("brain_dir"))

architect_model = resolve_model("architect_model", "pro")
builder_model = resolve_model("builder_model", "flash")
escalation_model = resolve_model("escalation_model", "pro")
reviewer_model = resolve_model("reviewer_model", "pro")
qa_model = resolve_model("qa_model", "flash")
visual_qa_model = resolve_model("visual_qa_model", "pro")
release_model = resolve_model("release_model", "flash_lite")
retro_model = resolve_model("retro_model", "pro")

models_config = {
    "architect": architect_model,
    "builder": builder_model,
    "fix_escalation": escalation_model,
    "reviewer": reviewer_model,
    "qa": qa_model,
    "visual_qa": visual_qa_model,
    "release": release_model,
    "retro": retro_model,
}

if not spec_path:
    raise ValueError("'spec_path' must be provided in Args.")

workspace_root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()


def resolve_plugin_root(ws_root):
    explicit = args.get("plugin_root")
    if explicit:
        p = Path(str(explicit)).expanduser().resolve()
        if (p / "plugin.json").is_file():
            return p
    ws_plugin = ws_root / ".agents" / "plugins" / "0g-factory"
    if (ws_plugin / "plugin.json").is_file():
        return ws_plugin
    global_copy = Path.home() / ".gemini" / "config" / "plugins" / "0g-factory"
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
                cand = Path(raw_p).expanduser() / "0g-factory"
                if (cand / "plugin.json").is_file():
                    return cand.resolve()
        except Exception:
            pass
    return ws_plugin


def resolve_template_path(ws_root, plug_root, filename):
    ws_tpl = ws_root / "factory" / "templates" / filename
    if ws_tpl.is_file():
        return ws_tpl.as_posix()
    return (plug_root / "templates" / filename).as_posix()


plugin_root = resolve_plugin_root(workspace_root)
plugin_root_str = plugin_root.as_posix()
detect_stack_script = (plugin_root / "skills" / "factory-stack-detect" / "scripts" / "detect_stack.ps1").as_posix()
snapshot_env_script = plugin_root / "skills" / "factory-stack-detect" / "scripts" / "snapshot_env.py"
telemetry_utils_script = plugin_root / "skills" / "factory-orchestrator" / "scripts" / "telemetry_utils.py"
stop_gate_script = plugin_root / "hooks" / "stop_quality_gate.py"
visual_qa_checklist = (plugin_root / "skills" / "factory-qa-gate" / "references" / "visual-qa-checklist.md").as_posix()
rules_budget_script = (plugin_root / "skills" / "retro-synthesizer" / "scripts" / "check_rules_budget.ps1").as_posix()
validate_skills_script = (plugin_root / "skills" / "retro-synthesizer" / "scripts" / "validate_skills.ps1").as_posix()
release_template_path = resolve_template_path(workspace_root, plugin_root, "release-packet.template.md")
proposal_template_path = resolve_template_path(workspace_root, plugin_root, "promotion-proposal.template.md")

target_project_path = (workspace_root / target_project).resolve()
run_dir = workspace_root / "factory" / "runs" / run_id
traces_dir = run_dir / "traces"
env_snapshot_file = run_dir / "env-snapshot.json"
metrics_file = run_dir / "metrics.json"
raw_lessons_dir = workspace_root / "factory" / "lessons" / "raw"
active_run_file = workspace_root / "factory" / "runs" / ".active_run"
run_dir.mkdir(parents=True, exist_ok=True)
traces_dir.mkdir(parents=True, exist_ok=True)
raw_lessons_dir.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Deterministic Gate 1 Enforcement (Before Any Implementation Agent Starts)
# ---------------------------------------------------------------------------
spec_file = workspace_root / spec_path
if not spec_file.is_file():
    raise FileNotFoundError(f"Spec file not found: {spec_file}")

gate1_file = run_dir / "gate1-approved.json"
if not gate1_file.is_file():
    raise RuntimeError(
        f"Gate 1 Violation: '{gate1_file}' does not exist. "
        "Human Gate 1 approval must be recorded before running ship_feature.py."
    )

gate1_data = json.loads(gate1_file.read_bytes().decode("utf-8-sig"))
# Standalone workflows cannot authenticate a parent host decision on resume.
if ((run_dir / "run-policy.json").exists() or (run_dir / "gate1-decision.json").exists()
        or "policyVersion" in gate1_data or gate1_data.get("approvedBy") == "policy"
        or gate1_data.get("approvalMode", "standard") != "standard"
        or gate1_data.get("decisionBasis", "human") != "human"):
    raise RuntimeError("Gate 1 Violation: resume policy runs in their authenticated parent host.")
actual_spec_sha = hashlib.sha256(spec_file.read_bytes()).hexdigest()
recorded_sha = gate1_data.get("specSha256") or gate1_data.get("spec_sha256")
if recorded_sha:
    if actual_spec_sha.lower() != str(recorded_sha).lower():
        raise RuntimeError(
            f"Gate 1 Spec Drift: '{spec_path}' SHA-256 ({actual_spec_sha[:12]}) does not match "
            f"approved Gate 1 hash ({str(recorded_sha)[:12]}). Re-approve Gate 1 before building."
        )

# ---------------------------------------------------------------------------
# Shared Schemas
# ---------------------------------------------------------------------------
LESSON_SCHEMA = {
    "type": "object",
    "required": [
        "id",
        "agent_role",
        "scope",
        "category",
        "severity",
        "symptom",
        "root_cause",
        "recommendation",
        "tags",
    ],
    "properties": {
        "id": {"type": "string"},
        "agent_role": {"type": "string"},
        "scope": {"type": "string", "enum": ["project", "process"]},
        "category": {
            "type": "string",
            "enum": ["tooling", "architecture", "testing", "security", "workflow"],
        },
        "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
        "outcome": {"type": "string", "enum": ["failure", "verified_fix", "verified_procedure"]},
        "symptom": {"type": "string"},
        "root_cause": {"type": "string"},
        "recommendation": {"type": "string"},
        "verified_pattern": {"type": "string"},
        "evidence_ref": {"type": "string"},
        "model_tier": {"type": "string", "enum": ["flash_lite", "flash", "pro", "inherit", "unknown"]},
        "trace_ref": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "project": {"type": "string"},
    },
}

TASK_GRAPH_SCHEMA = {
    "type": "object",
    "required": ["spec_id", "target_project", "stack_profile", "waves"],
    "properties": {
        "spec_id": {"type": "string"},
        "target_project": {"type": "string"},
        "stack_profile": {"type": "object"},
        "waves": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["wave_index", "tasks"],
                "properties": {
                    "wave_index": {"type": "integer"},
                    "tasks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": [
                                "id",
                                "title",
                                "owned_paths",
                                "acceptance_criteria",
                                "instructions",
                            ],
                            "properties": {
                                "id": {"type": "string"},
                                "title": {"type": "string"},
                                "owned_paths": {"type": "array", "items": {"type": "string"}},
                                "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
                                "instructions": {"type": "string"},
                                "context": {
                                    "type": "object",
                                    "required": ["specSha256", "exclusions", "contracts", "terminology", "decisions", "lessons"],
                                    "properties": {
                                        "specSha256": {"type": "string"},
                                        "exclusions": {"type": "array", "items": {"type": "string"}},
                                        **{key: {"type": "array", "items": {
                                            "type": "object", "required": ["path", "sha256"],
                                            "properties": {"path": {"type": "string"}, "sha256": {"type": "string"}}
                                        }} for key in ("contracts", "terminology", "decisions", "lessons")},
                                    },
                                },
                                "depends_on": {"type": "array", "items": {"type": "string"}},
                            },
                        },
                    },
                },
            },
        },
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

BUILD_RESULT_SCHEMA = {
    "type": "object",
    "required": ["task_id", "status", "changed_files", "verification_summary"],
    "properties": {
        "task_id": {"type": "string"},
        "status": {"type": "string", "enum": ["completed", "blocked"]},
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "branch_or_commit": {"type": "string"},
        "verification_summary": {"type": "string"},
        "notes": {"type": "string"},
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

DEFECT_SCHEMA = {
    "type": "object",
    "required": ["id", "severity", "file", "description", "fix_hint"],
    "properties": {
        "id": {"type": "string"},
        "severity": {"type": "string", "enum": ["critical", "high", "medium", "low"]},
        "file": {"type": "string"},
        "line": {"type": "integer"},
        "evidence": {"type": "string"},
        "description": {"type": "string"},
        "fix_hint": {"type": "string"},
    },
}

VERDICT_SCHEMA = {
    "type": "object",
    "required": ["approved", "summary", "blocking_defects"],
    "properties": {
        "approved": {"type": "boolean"},
        "summary": {"type": "string"},
        "blocking_defects": {"type": "array", "items": DEFECT_SCHEMA},
        "advisory_notes": {"type": "array", "items": {"type": "string"}},
        "open_questions": {"type": "array", "items": {"type": "string"}},
        "lessons": {"type": "array", "items": LESSON_SCHEMA},
    },
}

FIX_RESULT_SCHEMA = {
    "type": "object",
    "required": ["scope", "resolved_defect_ids", "changed_files", "verification_summary"],
    "properties": {
        "scope": {"type": "string"},
        "resolved_defect_ids": {"type": "array", "items": {"type": "string"}},
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "verification_summary": {"type": "string"},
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

RETRO_SCHEMA = {
    "type": "object",
    "required": ["proposal_path", "qualifying_patterns", "summary"],
    "properties": {
        "proposal_path": {"type": "string"},
        "qualifying_patterns": {"type": "integer"},
        "summary": {"type": "string"},
    },
}

collected_lessons = []
final_run_status = "failed"

_QUOTA_ERROR_RE = re.compile(
    r"(?:resource[_\s-]?exhausted|http\s*429|code\s*429|individual\s+quota\s+reached|quota\s+exceeded|rate\s*limit\s+exceeded)",
    re.I,
)


def _is_quota_or_rate_limit_error(exc):
    """Return True for provider quota/HTTP 429 transport errors where retries cannot succeed."""
    return bool(_QUOTA_ERROR_RE.search(str(exc or "")))


def _extract_quota_reset_hint(msg):
    m = re.search(r"Resets\s+in\s+[^\s.:;,]+", str(msg or ""), re.I)
    return m.group(0) if m else ""


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def harvest_lessons(payload, default_role, model_tier=None, trace_ref=None):
    """Collect and normalize optional lessons[] returned by any worker agent."""
    if not isinstance(payload, dict):
        return
    now_utc = _utc_now()
    default_trace = trace_ref
    if not default_trace and (traces_dir / "events.jsonl").is_file():
        default_trace = f"factory/runs/{run_id}/traces/events.jsonl"
    for item in payload.get("lessons") or []:
        if not isinstance(item, dict):
            continue
        lesson = dict(item)
        lesson.setdefault("id", f"L-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}")
        lesson.setdefault("agent_role", default_role)
        lesson.setdefault("outcome", "failure")
        if model_tier:
            cur_tier = str(lesson.get("model_tier") or "").strip().lower()
            if cur_tier in ("", "inherit", "unknown", "none", "auto", "n/a"):
                lesson["model_tier"] = model_tier
        if default_trace and not lesson.get("trace_ref"):
            lesson["trace_ref"] = default_trace
        lesson["run_id"] = run_id
        lesson["created_at"] = now_utc
        if lesson.get("scope") == "project" and not lesson.get("project"):
            lesson["project"] = target_project
        collected_lessons.append(lesson)


def flush_lessons():
    """Deterministically write all collected lessons to factory/lessons/raw/<run_id>.jsonl."""
    if not collected_lessons:
        return None
    lessons_file = raw_lessons_dir / f"{run_id}.jsonl"
    seen = set()
    unique_lessons = []
    for item in collected_lessons:
        lid = item.get("id")
        if lid and lid in seen:
            continue
        if lid:
            seen.add(lid)
        unique_lessons.append(item)
    with lessons_file.open("w", encoding="utf-8") as fh:
        for item in unique_lessons:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return lessons_file


def update_active_run(status):
    """Update factory/runs/.active_run cleanly so hooks reflect accurate run state."""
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
        "specPath": spec_path,
        "targetProject": target_project,
        "status": status,
        "updatedAtUtc": _utc_now(),
    })
    if "ownerConversationId" not in existing and CONVERSATION_ID:
        existing["ownerConversationId"] = CONVERSATION_ID
    active_run_file.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")


def _norm_path(p):
    cleaned = str(p).replace("\\", "/").strip()
    cleaned = re.sub(r"^(?:\./)+", "", cleaned)
    return cleaned.strip("/")


def _paths_overlap(a, b):
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def has_overlapping_paths(tasks):
    """Detect exact or parent/child directory overlaps within a parallel wave."""
    claimed = []
    overlaps = []
    for t in tasks:
        tid = t["id"]
        for p in t.get("owned_paths", []):
            norm = _norm_path(p)
            if not norm:
                continue
            for prev_path, prev_tid in claimed:
                if prev_tid != tid and _paths_overlap(norm, prev_path):
                    overlaps.append((norm, prev_tid, tid))
            claimed.append((norm, tid))
    return overlaps


def audit_branch_ownership(branch_name, owned_paths):
    """Check git diff --name-only HEAD...<branch> for files modified outside owned_paths."""
    try:
        proc = subprocess.run(
            ["git", "diff", "--name-only", f"HEAD...{branch_name}"],
            cwd=str(workspace_root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            return [], f"git diff failed for branch '{branch_name}': {proc.stderr.strip()}"
        changed = [_norm_path(line) for line in proc.stdout.splitlines() if line.strip()]
        allowed = [_norm_path(p) for p in owned_paths if _norm_path(p)]
        violations = [f for f in changed if not any(_paths_overlap(f, a) for a in allowed)]
        return violations, ""
    except Exception as exc:
        return [], f"ownership audit error for '{branch_name}': {exc}"


def is_branch_merged_into_head(repo_dir, branch_name):
    """Verify via `git merge-base --is-ancestor <branch> HEAD` that branch is integrated."""
    branch_ref = str(branch_name or "").strip()
    if not branch_ref or branch_ref.startswith("-"):
        return False, f"invalid branch name {branch_name!r}"
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "merge-base", "--is-ancestor", branch_ref, "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0:
            return True, ""
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return False, detail
    except Exception as exc:
        return False, str(exc)


def _safe_branch_slug(value):
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", str(value)).strip("-") or "task"


def count_raw_lessons():
    """Count total unclustered raw lessons across factory/lessons/raw/."""
    total = 0
    for f in raw_lessons_dir.iterdir():
        if not f.is_file() or f.name == ".gitkeep":
            continue
        if f.suffix == ".json":
            total += 1
        elif f.suffix == ".jsonl":
            total += sum(1 for line in f.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip())
    return total


# ---------------------------------------------------------------------------
# Deterministic Runtime Guards, Snapshots, Anti-Tampering & Metrics (SPEC-005)
# ---------------------------------------------------------------------------
NOISY_SNAPSHOT_DIRS = frozenset({
    ".git",
    "node_modules",
    "build",
    "dist",
    "target",
    "__pycache__",
    ".venv",
    "venv",
    ".gradle",
    ".dart_tool",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".next",
    ".turbo",
    "htmlcov",
    ".coverage",
})

TEST_SKIP_PATTERNS = (
    re.compile(r"@Disabled\b"),
    re.compile(r"@Ignore\b"),
    re.compile(r"\bpytest\.mark\.skip(?:if)?\b"),
    re.compile(r"\bunittest\.skip(?:If|Unless)?\b"),
    re.compile(r"(?:\b(?:it|test|describe|context|suite))\.skip\s*\("),
    re.compile(r"\b(?:xit|xtest|xdescribe)\s*\("),
    re.compile(r"\bt\.Skip(?:f|Now)?\s*\("),
    re.compile(r"#\[ignore\b"),
    re.compile(r"(?i)\b(?:It|Describe|Context)\b[^\r\n]*\s-Skip\b"),
)

# High-signal test-tampering signatures (golden snapshots, early exit(0), tautological __eq__, self-mocking)
TEST_TAMPER_EXTRA_PATTERNS = (
    ("snapshot_regeneration", re.compile(r"(?i)\b(?:jest|vitest)\b[^\r\n]*(?:\s-u\b|--update-snapshots\b)")),
    ("snapshot_regeneration", re.compile(r"(?i)--update-snapshots\b")),
    ("early_exit_zero", re.compile(r"\bsys\.exit\s*\(\s*0\s*\)")),
    ("tautological_eq", re.compile(r"def\s+__eq__\s*\([^)]*\)\s*:\s*return\s+True\b")),
    ("self_mock_override", re.compile(r"\b(?:patch|mock\.patch)\s*\(\s*['\"]__main__\.")),
)

ASSERTION_LINE_RE = re.compile(
    r"\b(assert\w*|expect\s*\(|Should\s+-|Assert\.|assertEqual|assertTrue|assertFalse|assertThrows|assertRaises|require\.|verify\s*\()",
    re.I,
)


def _load_plugin_module(module_name, script_path):
    """Load a sibling Python module without emitting __pycache__ bytecode."""
    p = Path(script_path)
    if not p.is_file():
        return None
    prev_flag = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(module_name, str(p))
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None
    finally:
        sys.dont_write_bytecode = prev_flag


def extract_expected_ac_ids(gate1_dict, spec_file_path):
    """Return ordered unique AC-N IDs from gate1-approved.json or the spec markdown."""
    expected = []
    seen = set()
    if isinstance(gate1_dict, dict) and isinstance(gate1_dict.get("acceptanceCriteria"), list):
        for item in gate1_dict["acceptanceCriteria"]:
            ac_id = (
                str(item.get("id") or "").strip()
                if isinstance(item, dict)
                else str(item or "").strip()
            )
            if ac_id and ac_id not in seen:
                seen.add(ac_id)
                expected.append(ac_id)
    if not expected and spec_file_path and Path(spec_file_path).is_file():
        raw_spec = Path(spec_file_path).read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(
            r"(?m)^\s*(?:[-*]\s+|\d+\.\s+|\|\s*)?(?:\*\*)?AC-(\d+)(?:\*\*)?(?:\s*\([^)]*\))?(?:\*\*)?\s*(?::|\|)",
            raw_spec,
        ):
            ac_id = f"AC-{int(m.group(1))}"
            if ac_id not in seen:
                seen.add(ac_id)
                expected.append(ac_id)
        if not expected:
            for ac_id in re.findall(r"\bAC-\d+\b", raw_spec):
                if ac_id not in seen:
                    seen.add(ac_id)
                    expected.append(ac_id)
    return expected


def find_unmapped_ac_ids(expected_ac_ids, task_graph_dict):
    """Return expected AC-N IDs not mapped to any task's acceptance_criteria in task_graph."""
    mapped = set()
    for wave in (task_graph_dict or {}).get("waves", []):
        for task in wave.get("tasks", []):
            for entry in task.get("acceptance_criteria") or []:
                for found in re.findall(r"\bAC-\d+\b", str(entry)):
                    mapped.add(found)
    return [ac for ac in expected_ac_ids if ac not in mapped]


def snapshot_workspace_files(root_dir, target_rel=".", meta_hash_threshold_bytes=16 * 1024 * 1024):
    """Capture {workspace_rel_posix_path: sha256_or_meta} for inherit-mode owned_paths auditing."""
    root = Path(root_dir).resolve()
    rel_clean = _norm_path(target_rel)
    scan_root = root if rel_clean in ("", ".") else (root / rel_clean)
    snap = {}
    if not scan_root.exists():
        return snap

    def _walk(cur_dir):
        try:
            entries = sorted(cur_dir.iterdir(), key=lambda p: p.name)
        except OSError:
            return
        for entry in entries:
            name = entry.name
            if name in NOISY_SNAPSHOT_DIRS:
                continue
            try:
                rel_to_root = entry.resolve().relative_to(root).as_posix()
            except Exception:
                continue
            if rel_to_root == "factory" or rel_to_root.startswith("factory/"):
                continue
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if name.startswith(".venv") and (len(name) == 5 or name[5] in "0123456789._-"):
                    continue
                _walk(entry)
            elif entry.is_file():
                try:
                    st = entry.stat()
                    if st.st_size > meta_hash_threshold_bytes:
                        snap[rel_to_root] = f"meta:{st.st_size}:{st.st_mtime_ns}"
                    else:
                        snap[rel_to_root] = hashlib.sha256(entry.read_bytes()).hexdigest()
                except OSError:
                    continue

    _walk(scan_root)
    return snap


def audit_inherit_ownership(before_snap, after_snap, allowed_owned_paths, target_rel="."):
    """Compare workspace snapshots and return changed files outside allowed_owned_paths."""
    all_paths = set(before_snap.keys()) | set(after_snap.keys())
    changed = sorted(p for p in all_paths if before_snap.get(p) != after_snap.get(p))
    if not changed:
        return []

    rel_prefix = _norm_path(target_rel)
    allowed_expanded = []
    for raw_p in allowed_owned_paths or []:
        norm = _norm_path(raw_p)
        if not norm:
            continue
        # Strip glob wildcards (e.g. "tests/**" -> "tests")
        if norm.endswith("/**"):
            norm = norm[:-3].rstrip("/")
        elif norm.endswith("/*"):
            norm = norm[:-2].rstrip("/")
        if norm:
            allowed_expanded.append(norm)
            if rel_prefix not in ("", ".") and not norm.startswith(rel_prefix + "/") and norm != rel_prefix:
                allowed_expanded.append(f"{rel_prefix}/{norm}")

    violations = []
    for ch in changed:
        norm_ch = _norm_path(ch)
        if not any(_paths_overlap(norm_ch, a) for a in allowed_expanded):
            violations.append(norm_ch)
    return violations


def is_test_file_path(rel_path):
    """Return True if rel_path looks like an automated test file."""
    norm = _norm_path(rel_path)
    lower = norm.lower()
    parts = [p for p in lower.split("/") if p]
    if not parts:
        return False
    # Ignore cache / build / dependency directories to prevent false-positive tampering hits
    if any(seg in NOISY_SNAPSHOT_DIRS for seg in parts[:-1]):
        return False
    fname = parts[-1]
    if any(seg in ("tests", "test", "__tests__", "androidtest") for seg in parts[:-1]):
        return True
    return bool(
        re.match(r"^test_.*\.py$", fname)
        or re.search(r"_test\.(py|go|rs|dart)$", fname)
        or re.search(r"\.(test|spec)\.(ts|tsx|js|jsx|mjs|cjs)$", fname)
        or re.search(r"(?:test|tests)\.(kt|java|cs|ps1)$", fname)
    )


def _get_git_head_sha(repo_dir):
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception:
        pass
    return "HEAD"


def _spec_mentions_file(spec_text, rel_path):
    if not spec_text or not rel_path:
        return False
    norm = _norm_path(rel_path)
    base = Path(norm).name
    return (norm in spec_text) or (bool(base) and base in spec_text)


def audit_test_tampering(repo_dir, base_ref="HEAD", spec_text="", diff_override=None, deleted_override=None):
    """Hybrid anti-test-tampering audit: hard-block deleted/skipped tests, collect assertion diffs."""
    report = {
        "baseRef": base_ref,
        "inspectedTestFiles": [],
        "newTestFiles": [],
        "newTestFunctions": [],
        "hardViolations": [],
        "modifiedTestDiffs": [],
    }
    deleted_files = []
    modified_files = []
    added_files = set()
    renamed_test_pairs = {}
    diff_by_file = {}

    if diff_override is not None or deleted_override is not None:
        deleted_files = [f for f in (deleted_override or []) if is_test_file_path(f)]
        diff_by_file = {k: v for k, v in (diff_override or {}).items() if is_test_file_path(k)}
        modified_files = sorted(diff_by_file.keys())
        added_files.update(f for f, diff in diff_by_file.items() if "--- /dev/null" in diff)
    else:
        try:
            proc = subprocess.run(
                ["git", "-C", str(repo_dir), "-c", "core.quotePath=false", "diff", "--name-status", "-M", base_ref],
                encoding="utf-8",
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if proc.returncode == 0:
                for ln in proc.stdout.splitlines():
                    parts = ln.split("\t")
                    if len(parts) < 2:
                        continue
                    status_code = parts[0].strip()
                    fpath = _norm_path(parts[1])
                    if status_code.startswith("D"):
                        if is_test_file_path(fpath):
                            deleted_files.append(fpath)
                    elif status_code.startswith("R") and len(parts) >= 3:
                        target_f = _norm_path(parts[-1])
                        if is_test_file_path(fpath):
                            if not is_test_file_path(target_f):
                                # Renaming a pre-existing test out to a non-test path disables it
                                deleted_files.append(fpath)
                            else:
                                modified_files.append(target_f)
                                renamed_test_pairs[target_f] = fpath
                        elif is_test_file_path(target_f):
                            added_files.add(target_f)
                            modified_files.append(target_f)
                            renamed_test_pairs[target_f] = fpath
                    elif status_code.startswith("A") and is_test_file_path(fpath):
                        added_files.add(fpath)
                        modified_files.append(fpath)
                    elif status_code.startswith("M"):
                        if is_test_file_path(fpath):
                            modified_files.append(fpath)
                # Unstaged new files are invisible to git diff until added to the index.
                untracked = subprocess.run(
                    ["git", "-C", str(repo_dir), "ls-files", "--others", "--exclude-standard", "-z"],
                    capture_output=True, encoding="utf-8", timeout=15, check=True,
                )
                for path in untracked.stdout.split("\0"):
                    if not is_test_file_path(path):
                        continue
                    added_files.add(path)
                    source = Path(repo_dir) / path
                    if source.is_symlink():
                        raise ValueError(f"Cannot inspect symlinked test {path}")
                    lines = source.read_text(encoding="utf-8-sig", errors="replace").splitlines()
                    diff_by_file[path] = "\n".join("+" + line for line in lines)
            elif base_ref != "HEAD" or (Path(repo_dir) / ".git").exists():
                raise ValueError(f"Cannot diff test files against {base_ref}")
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            report["hardViolations"].append({"kind": "test_audit_failed", "snippet": str(exc)})
            return report

        for mf in modified_files:
            try:
                old_f = renamed_test_pairs.get(mf)
                diff_cmd = (
                    ["git", "-C", str(repo_dir), "diff", "-U1", "-M", base_ref, "--", old_f, mf]
                    if old_f
                    else ["git", "-C", str(repo_dir), "diff", "-U1", base_ref, "--", mf]
                )
                dproc = subprocess.run(
                    diff_cmd,
                    encoding="utf-8", errors="replace",
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                dproc.check_returncode()
                diff_by_file[mf] = dproc.stdout
            except (OSError, subprocess.SubprocessError) as exc:
                report["hardViolations"].append({"file": mf, "kind": "test_audit_failed", "snippet": str(exc)})

    report["newTestFiles"] = sorted(added_files)
    report["inspectedTestFiles"] = sorted(set(deleted_files) | set(modified_files) | added_files)

    # Compare declaration names across both sides to ignore edits to existing tests.
    declaration = re.compile(
        r"^\s*(?:(?:async\s+)?def\s+(test\w*)\s*\(|func\s+(Test\w*)\s*\("
        r"|(?:test|it|It)(?:\.\w+)*\s*(?:\(\s*|\s+)[\"'\x60]([^\"'\x60]+)"
        r"|(?:pub\s+)?fn\s+(test\w*)\s*\(|(?:public\s+)?(?:void|fun)\s+([Tt]est\w*)\s*\()"
    )

    for df in sorted(set(deleted_files)):
        if not _spec_mentions_file(spec_text, df):
            report["hardViolations"].append({
                "file": df,
                "kind": "deleted_test_file",
                "line": 0,
                "snippet": "Pre-existing test file deleted without explicit spec authorization.",
            })

    for mf in sorted(diff_by_file.keys()):
        diff_text = diff_by_file[mf] or ""
        names = {"+": set(), "-": set()}
        for line in diff_text.splitlines():
            if line and line[0] in names:
                match = declaration.match(line[1:])
                if match:
                    names[line[0]].add(next(group for group in match.groups() if group))
        for name in sorted(names["+"] - names["-"]):
            report["newTestFunctions"].append({"file": mf, "testName": name})
        cur_line = 0
        removed_asserts = 0
        added_asserts = 0
        spec_authorized = _spec_mentions_file(spec_text, mf)

        for raw_ln in diff_text.splitlines():
            hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw_ln)
            if hunk:
                cur_line = int(hunk.group(1))
                continue
            if raw_ln.startswith("+++") or raw_ln.startswith("---"):
                continue
            if raw_ln.startswith("+"):
                added_body = raw_ln[1:]
                if ASSERTION_LINE_RE.search(added_body):
                    added_asserts += 1
                if not spec_authorized:
                    matched_skip = False
                    for pat in TEST_SKIP_PATTERNS:
                        if pat.search(added_body):
                            report["hardViolations"].append({
                                "file": mf,
                                "kind": "added_test_skip",
                                "line": cur_line,
                                "snippet": " ".join(added_body.strip().split())[:160],
                            })
                            matched_skip = True
                            break
                    if not matched_skip:
                        for tkind, tpat in TEST_TAMPER_EXTRA_PATTERNS:
                            if tpat.search(added_body):
                                report["hardViolations"].append({
                                    "file": mf,
                                    "kind": tkind,
                                    "line": cur_line,
                                    "snippet": " ".join(added_body.strip().split())[:160],
                                })
                                break
                cur_line += 1
            elif raw_ln.startswith("-"):
                removed_body = raw_ln[1:]
                if ASSERTION_LINE_RE.search(removed_body):
                    removed_asserts += 1
            else:
                cur_line += 1

        report["modifiedTestDiffs"].append({
            "file": mf,
            "removedAssertions": removed_asserts,
            "addedAssertions": added_asserts,
            "diffPreview": diff_text[:2000],
        })

    return report


def check_rewrite_ratio_warnings(repo_dir, base_ref="HEAD", min_lines=40, max_ratio=0.70, stats_override=None):
    """Emit non-blocking warnings when a targeted fix replaces >= max_ratio of an existing file (>= min_lines)."""
    warnings = []
    if stats_override is not None:
        items = list(stats_override)
    else:
        items = []
        try:
            proc = subprocess.run(
                ["git", "-C", str(repo_dir), "diff", "--numstat", base_ref],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if proc.returncode != 0:
                return warnings
            for ln in proc.stdout.splitlines():
                parts = ln.split("\t")
                if len(parts) < 3:
                    continue
                added_s, deleted_s, fpath = parts[0].strip(), parts[1].strip(), _norm_path(parts[2].strip())
                if added_s == "-" or deleted_s == "-":
                    continue
                if any(seg in NOISY_SNAPSHOT_DIRS for seg in fpath.split("/")):
                    continue
                full_p = Path(repo_dir) / fpath
                if not full_p.is_file():
                    continue
                try:
                    total_lines = len(full_p.read_text(encoding="utf-8", errors="ignore").splitlines())
                except Exception:
                    continue
                items.append({
                    "file": fpath,
                    "added": int(added_s),
                    "deleted": int(deleted_s),
                    "originalLines": max(total_lines - int(added_s) + int(deleted_s), int(deleted_s)),
                })
        except Exception:
            return warnings

    for it in items:
        orig = int(it.get("originalLines", 0))
        deleted = int(it.get("deleted", 0))
        added = int(it.get("added", 0))
        fpath = str(it.get("file", ""))
        if orig < min_lines:
            continue
        ratio = deleted / orig if orig > 0 else 0.0
        if ratio >= max_ratio:
            warnings.append({
                "file": fpath,
                "kind": "high_rewrite_ratio",
                "originalLines": orig,
                "deletedLines": deleted,
                "addedLines": added,
                "rewriteRatio": round(ratio, 3),
                "message": (
                    f"Edit-scope warning: '{fpath}' replaced {deleted}/{orig} lines "
                    f"({round(ratio * 100, 1)}% >= {int(max_ratio * 100)}%). "
                    "Verify a full-file rewrite was necessary."
                ),
            })
    return warnings


def capture_round_diff(repo_dir, base_ref, out_path):
    """Persist per-round remediation git diff into traces/round-<N>.diff."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), "diff", base_ref],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if proc.returncode == 0:
            content = proc.stdout or ""
            if len(content.encode("utf-8", errors="ignore")) > 262144:
                content = content[:260000] + "\n... [truncated at 256 KB]\n"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(content, encoding="utf-8")
            return True
    except Exception:
        pass
    return False


def validate_receipt_for_run(receipt_path, run_folder, ws_root, test_audit=None):
    """Validate verification-passed.json via stop_quality_gate.validate_verification_receipt."""
    rp = Path(receipt_path)
    if not rp.is_file():
        return False, [f"verification-passed.json not found at '{rp}'."]
    stop_mod = _load_plugin_module("_sf_stop_gate", stop_gate_script)
    if stop_mod is not None and hasattr(stop_mod, "validate_verification_receipt"):
        if hasattr(stop_mod, "_oracle_errors"):
            return stop_mod.validate_verification_receipt(rp, run_folder, ws_root, test_audit=test_audit)
    if test_audit is None:
        trace = Path(run_folder) / "traces" / "test-diff-audit.json"
        if trace.exists():
            return False, ["testOracles: receipt validator unavailable for test audit."]
    elif test_audit.get("newTestFiles") or test_audit.get("newTestFunctions"):
        return False, ["testOracles: receipt validator unavailable for newly added tests."]
    # Minimal inline fallback if stop_quality_gate.py is unavailable
    try:
        data = json.loads(rp.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return False, [f"Invalid JSON in verification-passed.json: {exc}"]
    errs = []
    if not isinstance(data, dict):
        return False, ["verification-passed.json must be a JSON object."]
    for k in ("runId", "specPath", "verifiedAtUtc"):
        if not isinstance(data.get(k), str) or not data.get(k, "").strip():
            errs.append(f"Missing required field '{k}'.")
    cmds = data.get("commands")
    if not isinstance(cmds, list) or not cmds:
        errs.append("commands must be a non-empty list.")
    else:
        for idx, c in enumerate(cmds):
            if not isinstance(c, dict):
                errs.append(f"commands[{idx}] must be an object.")
            else:
                ec = c.get("exitCode")
                if not (isinstance(ec, int) and not isinstance(ec, bool) and ec == 0):
                    errs.append(f"commands[{idx}] has non-zero or invalid exitCode: {ec!r}.")
    acs = data.get("acceptanceCriteria")
    passed_acs = set()
    if not isinstance(acs, list) or not acs:
        errs.append("acceptanceCriteria must be a non-empty list.")
    else:
        for idx, a in enumerate(acs):
            if not isinstance(a, dict):
                errs.append(f"acceptanceCriteria[{idx}] must be an object.")
            else:
                aid = str(a.get("id") or "").strip()
                if str(a.get("status", "")).lower() != "pass":
                    errs.append(f"acceptanceCriteria[{idx}] ('{aid}') is not 'pass'.")
                elif aid:
                    passed_acs.add(aid)
    for exp_ac in extract_expected_ac_ids(gate1_data, spec_file):
        if exp_ac not in passed_acs:
            errs.append(f"Expected acceptance criterion '{exp_ac}' missing or not 'pass'.")
    return len(errs) == 0, errs


def read_plugin_version(plug_root):
    pj = Path(plug_root) / "plugin.json"
    if pj.is_file():
        try:
            data = json.loads(pj.read_text(encoding="utf-8-sig"))
            ver = str(data.get("version") or "").strip()
            if ver:
                return ver
        except Exception:
            pass
    return "0.11.0"


telemetry_mod = _load_plugin_module("_sf_telemetry_utils", telemetry_utils_script)
plugin_version = read_plugin_version(plugin_root)
pricing_cfg = (
    telemetry_mod.load_pricing_config(workspace_root, plugin_root, pricing_path=pricing_config_arg)
    if telemetry_mod is not None and hasattr(telemetry_mod, "load_pricing_config")
    else None
)


def count_trace_metrics(run_folder, ws_root, conv_id_val="", agent_conversations_list=None):
    """Count toolCalls, toolFailures, and timeoutEvents from traces/events.jsonl or audit.jsonl fallback."""
    tool_calls = 0
    tool_failures = 0
    timeout_events = 0

    events_file = Path(run_folder) / "traces" / "events.jsonl"
    if events_file.is_file():
        for ln in events_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
                tool_calls += 1
                if ev.get("hasError") is True:
                    tool_failures += 1
                if ev.get("timedOut") is True:
                    timeout_events += 1
            except Exception:
                continue
    else:
        match_cids = set()
        if conv_id_val:
            match_cids.add(str(conv_id_val))
        for item in agent_conversations_list or []:
            if isinstance(item, dict) and item.get("conversationId"):
                match_cids.add(str(item["conversationId"]))
        audit_f = Path(ws_root) / "factory" / "runs" / "audit.jsonl"
        if audit_f.is_file() and match_cids:
            for ln in audit_f.read_text(encoding="utf-8", errors="ignore").splitlines():
                if not ln.strip():
                    continue
                try:
                    ev = json.loads(ln)
                    if ev.get("conversationId") in match_cids:
                        tool_calls += 1
                        if ev.get("hasError") is True:
                            tool_failures += 1
                        if ev.get("timedOut") is True:
                            timeout_events += 1
                except Exception:
                    continue
        tf_file = Path(run_folder) / "tool-failures.jsonl"
        if tool_failures == 0 and tf_file.is_file():
            tool_failures = sum(
                1 for ln in tf_file.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()
            )
    return tool_calls, tool_failures, timeout_events


def build_run_metrics(
    run_id_val,
    spec_rel,
    target_rel,
    total_duration_sec,
    phase_durations_map,
    remediation_rounds_val,
    first_pass_approved,
    readiness_val,
    models_map,
    run_folder,
    ws_root,
    conv_id_val="",
    agent_conversations_list=None,
    budget_caps_obj=None,
    pricing_cfg_obj=None,
    brain_dir_val=None,
    plugin_ver_val=None,
    execution_mode_val=None,
    stateful_builder_val=None,
):
    """Build SPEC-005/SPEC-007/SPEC-009 metrics.json payload combining timings, trace counters, tokens & $/AC."""
    eff_execution_mode = execution_mode if execution_mode_val is None else str(execution_mode_val)
    eff_stateful_builder = stateful_builder if stateful_builder_val is None else bool(stateful_builder_val)
    tool_calls, tool_failures, timeout_events = count_trace_metrics(
        run_folder, ws_root, conv_id_val, agent_conversations_list
    )
    dur_rounded = round(max(0.0, float(total_duration_sec)), 2)

    convs_list = [dict(c) for c in (agent_conversations_list or []) if isinstance(c, dict)]
    if telemetry_mod is not None:
        ac_counts = telemetry_mod.extract_ac_counts(run_folder, spec_path=spec_rel, workspace_root=ws_root)
        tok_metrics = telemetry_mod.collect_run_token_metrics(
            run_folder,
            agent_conversations=convs_list,
            brain_dir=brain_dir_val,
            pricing_config=pricing_cfg_obj,
            owner_conversation_id=conv_id_val or None,
        )
        tok_source = tok_metrics.get("tokenSource", "unavailable")
        eff_ratios = telemetry_mod.compute_efficiency_ratios(
            dur_rounded,
            tool_calls,
            None if tok_source == "unavailable" else tok_metrics["tokens"]["total"],
            None if tok_source == "unavailable" else tok_metrics["estimatedCostUsd"],
            ac_counts["acTotal"],
            ac_counts["acPassed"],
        )
    else:
        ac_counts = {"acTotal": 0, "acPassed": 0}
        tok_metrics = {
            "tokenSource": "unavailable",
            "conversationsTotal": len(convs_list),
            "conversationsReadable": 0,
            "turns": 0,
            "tokens": {"input": 0, "cacheRead": 0, "output": 0, "total": 0, "cacheHitRatePct": 0.0},
            "estimatedCostUsd": 0.0,
            "byPhase": {},
            "byModel": {},
        }
        eff_ratios = {
            "costPerAcUsd": None,
            "tokensPerAc": None,
            "durationPerAcSec": None,
            "toolCallsPerAc": None,
        }

    caps_payload = {
        "maxSpendUsd": None,
        "maxToolCalls": None,
        "exceeded": False,
        "reason": "",
        "triggeredAtPhase": "",
        "spendCheckSkipped": False,
    }
    if isinstance(budget_caps_obj, dict):
        caps_payload.update({
            "maxSpendUsd": budget_caps_obj.get("maxSpendUsd"),
            "maxToolCalls": budget_caps_obj.get("maxToolCalls"),
            "exceeded": bool(budget_caps_obj.get("exceeded", False)),
            "reason": str(budget_caps_obj.get("reason") or ""),
            "triggeredAtPhase": str(budget_caps_obj.get("triggeredAtPhase") or ""),
            "spendCheckSkipped": bool(budget_caps_obj.get("spendCheckSkipped", False)),
        })

    return {
        "runId": run_id_val,
        "specPath": spec_rel,
        "targetProject": target_rel,
        "pluginVersion": str(plugin_ver_val or plugin_version),
        "executionMode": eff_execution_mode,
        "statefulBuilder": eff_stateful_builder,
        "generatedAtUtc": _utc_now(),
        "totalDurationSec": dur_rounded,
        "phaseDurationsSec": {k: round(max(0.0, float(v)), 2) for k, v in phase_durations_map.items()},
        "toolCalls": tool_calls,
        "toolFailures": tool_failures,
        "timeoutEvents": timeout_events,
        "remediationRounds": int(remediation_rounds_val),
        "firstPassApproved": bool(first_pass_approved),
        "readiness": str(readiness_val),
        "models": dict(models_map),
        "acTotal": int(ac_counts["acTotal"]),
        "acPassed": int(ac_counts["acPassed"]),
        "tokenSource": tok_metrics["tokenSource"],
        "conversationsTotal": int(tok_metrics["conversationsTotal"]),
        "conversationsReadable": int(tok_metrics["conversationsReadable"]),
        "turns": int(tok_metrics["turns"]),
        "tokens": dict(tok_metrics["tokens"]),
        "estimatedCostUsd": float(tok_metrics["estimatedCostUsd"]),
        "efficiencyRatios": dict(eff_ratios),
        "byPhase": dict(tok_metrics["byPhase"]),
        "byModel": dict(tok_metrics["byModel"]),
        "agentConversations": convs_list,
        "budgetCaps": caps_payload,
    }


def write_run_metrics(metrics_obj, out_file):
    tmp_m = Path(out_file).with_suffix(".json.tmp")
    tmp_m.write_text(json.dumps(metrics_obj, indent=2) + "\n", encoding="utf-8")
    tmp_m.replace(out_file)


def load_or_capture_env_snapshot():
    """Capture or reuse Pre-Turn-1 environment snapshot and return (dict, formatted_text)."""
    snap_mod = _load_plugin_module("_sf_snapshot_env", snapshot_env_script)
    snap_dict = None
    if resume_run and env_snapshot_file.is_file():
        try:
            snap_dict = json.loads(env_snapshot_file.read_text(encoding="utf-8"))
        except Exception:
            snap_dict = None
    if snap_dict is None and snap_mod is not None and hasattr(snap_mod, "capture_env_snapshot"):
        try:
            snap_dict = snap_mod.capture_env_snapshot(str(target_project_path))
            env_snapshot_file.write_text(json.dumps(snap_dict, indent=2) + "\n", encoding="utf-8")
        except Exception:
            snap_dict = None
    if snap_dict is None:
        return {}, ""
    if snap_mod is not None and hasattr(snap_mod, "format_env_snapshot_text"):
        try:
            return snap_dict, snap_mod.format_env_snapshot_text(snap_dict)
        except Exception:
            pass
    return snap_dict, json.dumps(snap_dict, indent=2)[:2000]


# ---------------------------------------------------------------------------
# Wave & Phase Checkpointing (Resumability)
# ---------------------------------------------------------------------------
checkpoint_file = run_dir / "checkpoint.json"
PHASE_ORDER = {
    "init": 0,
    "phase1_architect": 1,
    "phase2_waves": 2,
    "phase3_verify": 3,
    "phase4_remediation": 4,
    "phase5_release": 5,
    "phase6_retro": 6,
}


def _new_checkpoint():
    return {
        "run_id": run_id,
        "spec_path": spec_path,
        "spec_sha256": actual_spec_sha,
        "target_project": target_project,
        "builder_workspace": builder_workspace,
        "execution_mode": execution_mode,
        "stateful_builder": stateful_builder,
        "owner_conversation_id": CONVERSATION_ID or "",
        "agent_conversations": [],
        "budget_caps": {
            "maxSpendUsd": max_spend_usd,
            "maxToolCalls": max_tool_calls,
            "exceeded": False,
            "reason": "",
            "triggeredAtPhase": "",
            "spendCheckSkipped": False,
        },
        "last_completed_phase": "init",
        "completed_waves": [],
        "task_results": {},
        "review_verdict": None,
        "qa_verdict": None,
        "visual_verdict": None,
        "fix_round": 0,
        "release_result": None,
        "updated_at_utc": _utc_now(),
    }


def load_or_init_checkpoint():
    """Load and validate checkpoint.json when resume=True, or start fresh."""
    if not resume_run:
        return _new_checkpoint()
    if not checkpoint_file.is_file():
        log(f"[RESUME] No checkpoint.json found for '{run_id}'; starting from Phase 1.")
        return _new_checkpoint()
    data = json.loads(checkpoint_file.read_text(encoding="utf-8"))
    cp_sha = str(data.get("spec_sha256") or "")
    if cp_sha and cp_sha.lower() != actual_spec_sha.lower():
        raise RuntimeError(
            f"Checkpoint Spec Drift: '{spec_path}' SHA-256 ({actual_spec_sha[:12]}) differs from "
            f"checkpoint ({cp_sha[:12]}). Re-run with resume=False after Gate 1 re-approval."
        )
    cp_target = str(data.get("target_project") or "")
    if cp_target and cp_target != target_project:
        raise RuntimeError(
            f"Checkpoint Target Mismatch: checkpoint target_project='{cp_target}' != '{target_project}'."
        )
    # Reload existing raw lessons for this run so flush_lessons() preserves prior turns
    existing_lessons_file = raw_lessons_dir / f"{run_id}.jsonl"
    if existing_lessons_file.is_file():
        seen_ids = {item.get("id") for item in collected_lessons if item.get("id")}
        for ln in existing_lessons_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
                lid = obj.get("id")
                if not lid or lid not in seen_ids:
                    if lid:
                        seen_ids.add(lid)
                    collected_lessons.append(obj)
            except Exception:
                pass
    log(
        f"[RESUME] Loaded checkpoint for '{run_id}' "
        f"(last_completed_phase={data.get('last_completed_phase')}, "
        f"completed_waves={data.get('completed_waves', [])}, "
        f"completed_tasks={len(data.get('task_results', {}))})."
    )
    return data


def save_checkpoint(cp, completed_phase=None):
    """Atomically persist checkpoint.json after each completed phase, wave, or task."""
    if completed_phase:
        cur_rank = PHASE_ORDER.get(cp.get("last_completed_phase", "init"), 0)
        new_rank = PHASE_ORDER.get(completed_phase, 0)
        if new_rank >= cur_rank:
            cp["last_completed_phase"] = completed_phase
    cp["updated_at_utc"] = _utc_now()
    tmp_cp = checkpoint_file.with_suffix(".json.tmp")
    tmp_cp.write_text(json.dumps(cp, indent=2) + "\n", encoding="utf-8")
    tmp_cp.replace(checkpoint_file)


def _phase_done(cp, phase_name):
    return PHASE_ORDER.get(cp.get("last_completed_phase", "init"), 0) >= PHASE_ORDER.get(phase_name, 0)


# ---------------------------------------------------------------------------
# Compact Job Structure & Live Progress Tracker (Low-Token Log + progress.md)
# ---------------------------------------------------------------------------
progress_file = run_dir / "progress.md"


class ProgressTracker:
    """Emits O(W + T) compact wave/task check-offs to log() and maintains a 0-token progress.md."""

    def __init__(self, waves, completed_waves_set, task_results_map):
        self.waves = sorted(waves, key=lambda w: w.get("wave_index", 0))
        self.completed_waves = set(completed_waves_set)
        self.task_states = {}
        self.task_files = {}
        self.task_notes = {}
        self.wave_task_ids = {}
        self.total_tasks = 0

        for w in self.waves:
            w_idx = w["wave_index"]
            tids = []
            for t in w.get("tasks", []):
                tid = t["id"]
                tids.append(tid)
                self.total_tasks += 1
                prior = task_results_map.get(tid)
                if prior and prior.get("status") == "completed":
                    self.task_states[tid] = "done"
                    self.task_files[tid] = len(prior.get("changed_files") or [])
                elif w_idx in self.completed_waves:
                    self.task_states[tid] = "done"
                else:
                    self.task_states[tid] = "pending"
            self.wave_task_ids[w_idx] = tids

    def _done_counts(self, w_idx=None):
        total_done = sum(1 for s in self.task_states.values() if s == "done")
        if w_idx is None:
            return total_done, self.total_tasks
        tids = self.wave_task_ids.get(w_idx, [])
        wave_done = sum(1 for tid in tids if self.task_states.get(tid) == "done")
        return wave_done, len(tids), total_done, self.total_tasks

    def log_plan(self):
        """Log compact job structure once (wave#s & task#s only) to minimize parent context tokens."""
        total_done, total = self._done_counts()
        done_suffix = f" | {total_done}/{total} done" if total_done else ""
        log(f"Plan ({len(self.waves)}W, {total}T{done_suffix}):")
        for w in self.waves:
            w_idx = w["wave_index"]
            tids = self.wave_task_ids[w_idx]
            w_done = sum(1 for tid in tids if self.task_states.get(tid) == "done")
            w_mark = "x" if (w_idx in self.completed_waves or (tids and w_done == len(tids))) else " "
            if 0 < w_done < len(tids):
                items = ", ".join(
                    f"[{'x' if self.task_states.get(tid) == 'done' else ' '}] {tid}"
                    for tid in tids
                )
            else:
                items = ", ".join(tids) if tids else "(empty)"
            log(f"  [{w_mark}] W{w_idx}: {items}")

    def write_md(self, stage="implementing"):
        """Atomically persist live markdown checklist to factory/runs/<run-id>/progress.md (0 LLM tokens)."""
        total_done, total = self._done_counts()
        lines = [
            f"# {run_id} Progress",
            "",
            f"- **Spec**: `{spec_path}`",
            f"- **Status**: `{stage}` ({total_done}/{total} tasks | {len(self.completed_waves)}/{len(self.waves)} waves)",
            "",
        ]
        for w in self.waves:
            w_idx = w["wave_index"]
            tasks = w.get("tasks", [])
            w_done = sum(1 for t in tasks if self.task_states.get(t["id"]) == "done")
            w_mark = "x" if w_idx in self.completed_waves else " "
            lines.append(f"- [{w_mark}] **W{w_idx}** ({w_done}/{len(tasks)})")
            for t in tasks:
                tid = t["id"]
                st = self.task_states.get(tid, "pending")
                t_mark = "x" if st == "done" else " "
                title = t.get("title") or ""
                suffix = ""
                if st == "done" and tid in self.task_files:
                    suffix = f" *({self.task_files[tid]}f)*"
                elif st == "running":
                    suffix = " *(running)*"
                elif st == "blocked":
                    note = self.task_notes.get(tid)
                    suffix = f" *(blocked: {note})*" if note else " *(blocked)*"
                title_part = f" {title}" if title else ""
                lines.append(f"  - [{t_mark}] `{tid}`{title_part}{suffix}")
        tmp_md = progress_file.with_suffix(".md.tmp")
        tmp_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp_md.replace(progress_file)

    def mark_wave_running(self, w_idx, pending_tasks):
        for t in pending_tasks:
            self.task_states[t["id"]] = "running"
        self.write_md(f"W{w_idx} running")

    def mark_task(self, w_idx, tid, status, changed_files=0, note=""):
        if status == "completed":
            self.task_states[tid] = "done"
            self.task_files[tid] = changed_files
            self.task_notes.pop(tid, None)
            w_done, w_tot, t_done, t_tot = self._done_counts(w_idx)
            log(f"  [x] W{w_idx} {tid} ({w_done}/{w_tot} W{w_idx}, {t_done}/{t_tot} total, {changed_files}f)")
        else:
            self.task_states[tid] = "blocked"
            clean_note = " ".join(str(note).split())[:80] if note else ""
            if clean_note:
                self.task_notes[tid] = clean_note
            w_done, w_tot, t_done, t_tot = self._done_counts(w_idx)
            suffix = f" - {clean_note}" if clean_note else ""
            log(f"  [!] W{w_idx} {tid} blocked ({w_done}/{w_tot} W{w_idx}, {t_done}/{t_tot} total){suffix}")
        self.write_md(f"W{w_idx} running")

    def mark_wave_complete(self, w_idx, ok=True, cached=False):
        w_done, w_tot, _, _ = self._done_counts(w_idx)
        if ok:
            self.completed_waves.add(w_idx)
            tag = "cached" if cached else "complete"
            log(f"[x] W{w_idx} {tag} ({w_done}/{w_tot}T, {len(self.completed_waves)}/{len(self.waves)}W)")
        else:
            blocked = w_tot - w_done
            log(f"[!] W{w_idx} incomplete ({w_done}/{w_tot}T ok, {blocked} blocked)")
        self.write_md(f"W{w_idx} {'complete' if ok else 'incomplete'}")


checkpoint = load_or_init_checkpoint()
quality = _load_plugin_module("factory_quality", plugin_root / "skills/factory-qa-gate/scripts/quality.py")
if quality is None:
    raise RuntimeError("Restore the Factory QA quality helper before dispatch")
lint_pin = quality.baseline(workspace_root)
if resume_run and checkpoint.get("lintBaseline") != lint_pin:
    raise ValueError("Restore the original lint baseline")
checkpoint["lintBaseline"] = lint_pin
base_head_ref = checkpoint.get("base_head_ref") or _get_git_head_sha(workspace_root)
checkpoint["base_head_ref"] = base_head_ref
if not isinstance(checkpoint.get("agent_conversations"), list):
    checkpoint["agent_conversations"] = []
agent_conversations = checkpoint["agent_conversations"]
checkpoint["owner_conversation_id"] = CONVERSATION_ID or checkpoint.get("owner_conversation_id") or ""
budget_caps_state = {
    "maxSpendUsd": max_spend_usd,
    "maxToolCalls": max_tool_calls,
    "exceeded": False,
    "reason": "",
    "triggeredAtPhase": "",
    "spendCheckSkipped": False,
}
checkpoint["budget_caps"] = budget_caps_state
save_checkpoint(checkpoint)
tracker = None
task_graph = None


def record_agent_conversation(handle, role_label, phase_name, model_tier):
    """Capture worker agent.conversation_id safely across normal and failed turns."""
    if handle is None:
        return None
    raw_cid = getattr(handle, "conversation_id", None)
    if raw_cid is None:
        return None
    cid = str(raw_cid).strip()
    if not cid or cid.lower() == "unknown":
        return None
    for existing in agent_conversations:
        if isinstance(existing, dict) and existing.get("conversationId") == cid:
            return existing
    entry = {
        "conversationId": cid,
        "role": str(role_label or "unknown"),
        "phase": str(phase_name or "unknown"),
        "modelTier": str(model_tier or "unknown"),
    }
    agent_conversations.append(entry)
    checkpoint["agent_conversations"] = agent_conversations
    return entry


def check_budget_caps(phase_label):
    """Enforce opt-in max_spend_usd / max_tool_calls ceilings cleanly at phase/wave/round boundaries."""
    global final_run_status
    if max_spend_usd is None and max_tool_calls is None:
        return False

    tool_calls_count, _, _ = count_trace_metrics(
        run_dir, workspace_root, CONVERSATION_ID or "", agent_conversations
    )
    tok_info = None
    observed_spend = None
    breach_reasons = []

    if max_spend_usd is not None:
        if telemetry_mod is not None:
            tok_info = telemetry_mod.collect_run_token_metrics(
                run_dir,
                agent_conversations=agent_conversations,
                brain_dir=brain_dir_arg,
                pricing_config=pricing_cfg,
                owner_conversation_id=CONVERSATION_ID or None,
            )
        else:
            tok_info = {
                "tokenSource": "unavailable",
                "conversationsTotal": len(agent_conversations),
                "conversationsReadable": 0,
                "turns": 0,
                "tokens": {"input": 0, "cacheRead": 0, "output": 0, "total": 0, "cacheHitRatePct": 0.0},
                "estimatedCostUsd": 0.0,
            }
        if int(tok_info.get("conversationsReadable") or 0) == 0:
            log(
                f"[WARN] Spend cap check skipped at '{phase_label}': no readable worker transcripts "
                f"(max_spend_usd=${max_spend_usd:.4f})."
            )
            budget_caps_state["spendCheckSkipped"] = True
        else:
            budget_caps_state["spendCheckSkipped"] = False
            observed_spend = float(tok_info.get("estimatedCostUsd") or 0.0)
            if observed_spend > max_spend_usd:
                breach_reasons.append(
                    f"Estimated spend ${observed_spend:.4f} exceeded max_spend_usd ${max_spend_usd:.4f}"
                )

    if max_tool_calls is not None and tool_calls_count > max_tool_calls:
        breach_reasons.append(
            f"Tool calls ({tool_calls_count}) exceeded max_tool_calls ({max_tool_calls})"
        )

    if not breach_reasons:
        checkpoint["budget_caps"] = dict(budget_caps_state)
        return False

    reason_text = f"{'; '.join(breach_reasons)} at {phase_label}."
    budget_caps_state["exceeded"] = True
    budget_caps_state["reason"] = reason_text
    budget_caps_state["triggeredAtPhase"] = phase_label
    checkpoint["budget_caps"] = dict(budget_caps_state)
    final_run_status = "escalated"

    save_checkpoint(checkpoint)
    if tracker is not None:
        tracker.write_md("escalated")
    else:
        waves_md = sorted(
            (task_graph.get("waves", []) if isinstance(task_graph, dict) else []),
            key=lambda w: w.get("wave_index", 0),
        )
        ProgressTracker(
            waves_md,
            set(checkpoint.get("completed_waves") or []),
            checkpoint.get("task_results") or {},
        ).write_md("escalated")

    flush_lessons()

    if tok_info is None and telemetry_mod is not None:
        tok_info = telemetry_mod.collect_run_token_metrics(
            run_dir,
            agent_conversations=agent_conversations,
            brain_dir=brain_dir_arg,
            pricing_config=pricing_cfg,
            owner_conversation_id=CONVERSATION_ID or None,
        )
    tok_info = tok_info or {
        "tokenSource": "unavailable",
        "conversationsTotal": len(agent_conversations),
        "conversationsReadable": 0,
        "turns": 0,
        "tokens": {"input": 0, "cacheRead": 0, "output": 0, "total": 0, "cacheHitRatePct": 0.0},
        "estimatedCostUsd": 0.0,
    }
    spend_obs_str = (
        f"${float(tok_info.get('estimatedCostUsd') or 0.0):.6f}"
        if int(tok_info.get("conversationsReadable") or 0) > 0
        else "unavailable (no readable transcripts)"
    )
    spend_cap_str = f"${max_spend_usd:.6f}" if max_spend_usd is not None else "unlimited"
    tools_cap_str = str(max_tool_calls) if max_tool_calls is not None else "unlimited"
    toks = tok_info.get("tokens") or {}

    esc_lines = [
        f"# Escalation Report: {run_id}",
        "",
        "- **Readiness**: `ESCALATED`",
        f"- **Spec**: `{spec_path}`",
        f"- **Target Project**: `{target_project}`",
        f"- **Triggered At Phase**: `{phase_label}`",
        f"- **Reason**: {reason_text}",
        "",
        "## Observed vs. Budget Cap Telemetry",
        "",
        "| Metric | Observed | Cap |",
        "| :--- | :--- | :--- |",
        f"| Estimated Spend (USD) | {spend_obs_str} | {spend_cap_str} |",
        f"| Tool Calls | {tool_calls_count} | {tools_cap_str} |",
        f"| Tokens (Total / Cache Hit) | {int(toks.get('total') or 0):,} ({toks.get('cacheHitRatePct', 0.0)}%) | — |",
        f"| Conversations Readable | {int(tok_info.get('conversationsReadable') or 0)}/{int(tok_info.get('conversationsTotal') or 0)} (`{tok_info.get('tokenSource', 'unavailable')}`) | — |",
        "",
        "## Resume Instructions",
        "",
        "Checkpoint state has been preserved in `checkpoint.json`.",
        "To continue from this checkpoint, raise or omit the exceeded cap(s) (`max_spend_usd` / `max_tool_calls`) and re-run `ship_feature.py` with:",
        "",
        "```json",
        json.dumps(
            {
                "spec_path": spec_path,
                "target_project": target_project,
                "run_id": run_id,
                "resume": True,
            },
            indent=2,
        ),
        "```",
    ]
    esc_path = run_dir / "escalation-report.md"
    esc_path.write_text("\n".join(esc_lines) + "\n", encoding="utf-8")

    esc_metrics = build_run_metrics(
        run_id,
        spec_path,
        target_project,
        time.monotonic() - run_start_mono,
        phase_durations,
        fix_round,
        False,
        "ESCALATED",
        models_config,
        run_dir,
        workspace_root,
        CONVERSATION_ID or "",
        agent_conversations_list=agent_conversations,
        budget_caps_obj=budget_caps_state,
        pricing_cfg_obj=pricing_cfg,
        brain_dir_val=brain_dir_arg,
        plugin_ver_val=plugin_version,
        execution_mode_val=execution_mode,
        stateful_builder_val=stateful_builder,
    )
    write_run_metrics(esc_metrics, metrics_file)

    log(f"[BUDGET CAP EXCEEDED] {reason_text} Wrote escalation-report.md & metrics.json.")
    esc_summary = {
        "run_id": run_id,
        "resumed": resume_run,
        "spec_path": spec_path,
        "target_project": target_project,
        "builder_workspace": builder_workspace,
        "executionMode": execution_mode,
        "statefulBuilder": stateful_builder,
        "readiness": "ESCALATED",
        "packet_path": f"factory/runs/{run_id}/escalation-report.md",
        "progress_path": f"factory/runs/{run_id}/progress.md",
        "env_snapshot_path": f"factory/runs/{run_id}/env-snapshot.json" if env_snapshot_file.is_file() else None,
        "metrics_path": f"factory/runs/{run_id}/metrics.json",
        "remediation_rounds": fix_round,
        "lessons_captured": len(collected_lessons),
        "raw_lessons_total": count_raw_lessons(),
        "retro_proposal": None,
        "models": models_config,
        "budget_caps": dict(budget_caps_state),
    }
    print(json.dumps(esc_summary, indent=2))
    return True

run_start_mono = time.monotonic()
phase_durations = {}
spec_raw_text = spec_file.read_text(encoding="utf-8", errors="ignore")
expected_ac_ids = extract_expected_ac_ids(gate1_data, spec_file)
env_snapshot_dict, env_snapshot_text = load_or_capture_env_snapshot()
env_prompt_block = f"\n{env_snapshot_text}\n" if env_snapshot_text else ""
fix_round = int(checkpoint.get("fix_round") or 0)
all_approved = False


def refresh_test_audit():
    audit = audit_test_tampering(workspace_root, base_head_ref, spec_raw_text)
    (traces_dir / "test-diff-audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    return audit


def _format_test_audit_prompt(t_audit):
    if not t_audit:
        return ""
    hvs = t_audit.get("hardViolations") or []
    diffs = t_audit.get("modifiedTestDiffs") or []
    compact = {
        "newTestFiles": t_audit.get("newTestFiles", []),
        "newTestFunctions": t_audit.get("newTestFunctions", []),
        "hardViolations": hvs,
        "modifiedTestDiffs": [
            {
                "file": d.get("file"),
                "removedAssertions": d.get("removedAssertions", 0),
                "addedAssertions": d.get("addedAssertions", 0),
                "diffPreview": (d.get("diffPreview") or "")[:1200],
            }
            for d in diffs
        ],
    }
    return (
        f"\nMandatory Test-Integrity & Anti-Tampering Audit (`factory/runs/{run_id}/traces/test-diff-audit.json`):\n"
        f"{json.dumps(compact, indent=2)}\n"
        "Check every new test file and function, including tests added during QA. Require testOracles "
        "entries in verification-passed.json with file, testName, redStateObserved=true, redStateEvidence "
        "(command + observed failure before fix or on revert), passAfterFix=true and negativeCase "
        "(negative/boundary assertion). Reject tautological or happy-path-only coverage.\n"
        "Verify every modified assertion in pre-existing tests is explicitly justified by the spec; "
        "flag any unjustified weakening, deleted test, or newly added skip as a critical/high blocking defect.\n"
    )


def apply_deterministic_verdict_gates(rev_v, qa_v, t_audit):
    """Enforce hard-block test-tampering and verification-passed.json schema/AC contracts."""
    for idx, hv in enumerate((t_audit or {}).get("hardViolations") or [], start=1):
        rev_v["approved"] = False
        rev_v.setdefault("blocking_defects", []).append({
            "id": f"TT-{idx:02d}",
            "severity": "critical",
            "file": hv.get("file") or target_project,
            "line": int(hv.get("line") or 0),
            "evidence": hv.get("snippet") or hv.get("kind") or "test tampering",
            "description": f"Deterministic Anti-Test-Tampering Hard Block ({hv.get('kind')}): {hv.get('snippet')}",
            "fix_hint": "Restore the deleted/skipped pre-existing test without weakening regression coverage.",
        })
    if (t_audit or {}).get("hardViolations"):
        log(f"  [TEST TAMPERING HARD BLOCK] {len(t_audit['hardViolations'])} hard violation(s) forced Review approved=False.")

    new_tests = t_audit and (t_audit.get("newTestFiles") or t_audit.get("newTestFunctions"))
    if qa_v.get("approved") is True or new_tests:
        receipt = run_dir / "verification-passed.json"
        rc_ok, rc_errs = validate_receipt_for_run(receipt, run_dir, workspace_root, t_audit)
        oracle_errors = [error for error in rc_errs if error.startswith("testOracles")]
        if new_tests and not rc_ok and (not receipt.is_file() or any("JSON" in e or "parse" in e for e in rc_errs)):
            oracle_errors.append("Cannot verify testOracles without a readable receipt.")
        for idx, error in enumerate(oracle_errors, start=1):
            qa_v["approved"] = False
            qa_v.setdefault("blocking_defects", []).append({
                "id": f"TO-{idx:02d}", "severity": "critical",
                "file": f"factory/runs/{run_id}/verification-passed.json", "line": 0,
                "evidence": error, "description": error,
                "fix_hint": "Observe the test fail before the fix and pass after it. Record the negative case and evidence.",
            })
        rc_errs = [error for error in rc_errs if not error.startswith("testOracles")]
        if not rc_ok and rc_errs:
            qa_v["approved"] = False
            qa_v.setdefault("blocking_defects", []).append({
                "id": "VR-01",
                "severity": "critical",
                "file": f"factory/runs/{run_id}/verification-passed.json",
                "line": 0,
                "evidence": "; ".join(rc_errs),
                "description": f"Deterministic Verification Receipt Contract Violation: {'; '.join(rc_errs)}",
                "fix_hint": "Run all stack verification commands to exit 0 and write a schema-complete verification-passed.json covering every spec AC-1..N with status='pass'.",
            })
            log(f"  [RECEIPT CONTRACT VIOLATION] Forced QA approved=False: {'; '.join(rc_errs)}")


# ---------------------------------------------------------------------------
# Main Pipeline (wrapped in try/finally for guaranteed lesson flush & state)
# ---------------------------------------------------------------------------
class _BudgetCapExceeded(Exception):
    """Sentinel raised when an opt-in budget cap halts the workflow cleanly."""


class _QuotaExhausted(Exception):
    """Sentinel raised when HTTP 429 / RESOURCE_EXHAUSTED halts execution for resume=True."""


update_active_run("implementing")

try:
    # -----------------------------------------------------------------------
    # Phase 1: Architecture & Task Decomposition
    # -----------------------------------------------------------------------
    phase("1. Architecture & Task Decomposition")
    _p1_start = time.monotonic()
    log(
        f"Starting 0G Factory run {run_id} (resume={resume_run}, "
        f"execution_mode={execution_mode}, stateful_builder={stateful_builder}) "
        f"for {spec_path} -> {target_project}"
    )
    log(f"Model routing: {json.dumps(models_config)}")
    task_graph_path = run_dir / "task-graph.json"

    if resume_run and _phase_done(checkpoint, "phase1_architect") and task_graph_path.is_file():
        if checkpoint.get("graphDigest") and checkpoint["graphDigest"] != quality.digest(task_graph_path):
            raise ValueError("Restore the task graph before resuming")
        task_graph = json.loads(task_graph_path.read_text(encoding="utf-8"))
        log(f"[RESUME] Skipping Phase 1; loaded existing task-graph.json ({len(task_graph.get('waves', []))} wave(s)).")
    else:
        arch_agent = agent(
            f"""Architect and decompose approved specification '{spec_path}' for target project '{target_project}'.
{env_prompt_block}
Instructions:
1. Read '{spec_path}' completely (including all AC-1..N acceptance criteria).
2. Run stack detection via 'powershell -NoProfile -ExecutionPolicy Bypass -File "{detect_stack_script}" -TargetPath "{target_project}"' (or python detect_stack.py --target-path "{target_project}" --include-env).
3. Produce a wave-based Task Graph where tasks inside the same wave have strictly DISJOINT owned_paths (no exact or parent/child directory overlaps).
4. Put shared interfaces/scaffolding in Wave 1 and parallel feature/component tasks in Wave 2+.
5. Map every AC-N ({json.dumps(expected_ac_ids)}) to at least one task's acceptance_criteria.
Include context for each task with specSha256={actual_spec_sha}, scope exclusions and applicable contracts,
terminology, decisions and verified lessons as repository-relative path and SHA-256 pairs. Use [] when none apply.
6. If you encounter any non-obvious repo/tooling constraint, include it in lessons[].""",
            schema=TASK_GRAPH_SCHEMA,
            role="Architect: Decompose Spec",
            type_name="factory_architect",
            workspace="inherit",
            model=architect_model,
        )
        try:
            task_graph = await arch_agent
        finally:
            record_agent_conversation(arch_agent, "Architect: Decompose Spec", "phase1_architect", architect_model)
        harvest_lessons(task_graph, "factory_architect", model_tier=architect_model)

        # Deterministic Pre-Flight AC Coverage Gate (SPEC-005 AC-3)
        unmapped_acs = find_unmapped_ac_ids(expected_ac_ids, task_graph)
        if unmapped_acs:
            log(f"[PRE-FLIGHT AC GAP] task-graph.json missed {unmapped_acs}; requesting 1 repair pass from Architect.")
            repair_agent = agent(
                f"""Your previous task-graph.json for '{spec_path}' omitted required acceptance criteria: {json.dumps(unmapped_acs)}.
Previous task graph:
{json.dumps(task_graph, indent=2)}

Repair the task graph so EVERY acceptance criterion in {json.dumps(expected_ac_ids)} is mapped to at least one task's acceptance_criteria while keeping owned_paths strictly disjoint within each wave.""",
                schema=TASK_GRAPH_SCHEMA,
                role="Architect: Repair AC Coverage",
                type_name="factory_architect",
                workspace="inherit",
                model=architect_model,
            )
            try:
                task_graph = await repair_agent
            finally:
                record_agent_conversation(repair_agent, "Architect: Repair AC Coverage", "phase1_architect", architect_model)
            harvest_lessons(task_graph, "factory_architect", model_tier=architect_model)
            unmapped_acs = find_unmapped_ac_ids(expected_ac_ids, task_graph)
            if unmapped_acs:
                raise RuntimeError(
                    f"Pre-flight AC Coverage Violation: task-graph.json is still missing acceptance criteria {unmapped_acs} from '{spec_path}'."
                )

        task_graph_path.write_text(json.dumps(task_graph, indent=2) + "\n", encoding="utf-8")
        checkpoint["graphDigest"] = quality.digest(task_graph_path)
        save_checkpoint(checkpoint, "phase1_architect")
        log(f"Decomposed into {len(task_graph.get('waves', []))} wave(s). Saved task-graph.json & checkpoint.")
    quality.context(workspace_root, [t for w in task_graph["waves"] for t in w["tasks"]],
                    actual_spec_sha, expected_ac_ids)
    phase_durations["phase1_architect"] = time.monotonic() - _p1_start
    if check_budget_caps("phase1_architect"):
        raise _BudgetCapExceeded()

    # -----------------------------------------------------------------------
    # Phase 2: Wave-Based Parallel Implementation
    # -----------------------------------------------------------------------
    phase("2. Wave-Based Parallel Implementation")
    _p2_start = time.monotonic()
    stack_json = json.dumps(task_graph.get("stack_profile", {}), indent=2)
    all_build_results = []
    completed_waves = set(checkpoint.get("completed_waves") or [])
    task_results_cp = checkpoint.setdefault("task_results", {})
    sorted_waves = sorted(task_graph.get("waves", []), key=lambda w: w.get("wave_index", 0))
    num_waves = len(sorted_waves)
    tracker = ProgressTracker(sorted_waves, completed_waves, task_results_cp)
    tracker.log_plan()
    tracker.write_md("implementing")

    if resume_run and _phase_done(checkpoint, "phase2_waves"):
        for wave in sorted_waves:
            for t in wave.get("tasks", []):
                if t["id"] in task_results_cp:
                    all_build_results.append(task_results_cp[t["id"]])
        tracker.write_md("waves complete")
        log(f"[RESUME] Skipping Phase 2; all waves already completed ({len(all_build_results)} task result(s) restored).")
    else:
        use_stateful_builder = (execution_mode == "serial" and stateful_builder)
        # 1-element holders work identically under top-level await and async def __wf__() test wrappers.
        serial_builder_ref = [None]
        quota_abort_ref = [None]

        def make_serial_builder():
            init_prompt = f"""You are the Stateful Builder for run {run_id} (execution_mode=serial).
Spec: {spec_path}
Target Project: {target_project}
Stack Profile:
{stack_json}
{env_prompt_block}
Across sequential tasks and waves in Phase 2, keep architectural context cohesive while obeying each task's strict boundaries:
- Stay strictly within each task's assigned owned_paths.
- Never edit 0g-factory plugin files ('{plugin_root_str}') or root AGENTS.md.
- Non-interactive & timeout discipline: pass non-interactive/CI flags (e.g., CI=true, --no-daemon, -NonInteractive) and never silence, delete, or skip pre-existing tests (anti-test-tampering enforced).
- Write unit tests for each task and run relevant stack build/lint/test checks.
- Emit structured lessons[] whenever you hit a non-obvious failure, retry loop, or OS/tooling quirk."""
            return agent(
                init_prompt,
                role="Builder (Stateful)",
                type_name="factory_builder",
                workspace="inherit",
                model=builder_model,
            )

        try:
            for pos, wave in enumerate(sorted_waves, start=1):
                w_idx = wave["wave_index"]
                tasks = wave.get("tasks", [])

                if resume_run and w_idx in completed_waves:
                    restored = [task_results_cp[t["id"]] for t in tasks if t["id"] in task_results_cp]
                    all_build_results.extend(restored)
                    tracker.mark_wave_complete(w_idx, ok=True, cached=True)
                    continue

                wave_label = f"Wave {w_idx}/{num_waves}" if w_idx == pos else f"Wave {w_idx} ({pos}/{num_waves})"
                phase(f"2.{pos}. {wave_label}")

                if execution_mode == "serial":
                    wave_runner = pipeline
                    ws_mode = "inherit"
                else:
                    overlaps = has_overlapping_paths(tasks)
                    if overlaps:
                        log(f"W{w_idx} overlapping owned_paths ({overlaps}); running sequentially.")
                        wave_runner = pipeline
                        ws_mode = "inherit"
                    else:
                        ws_mode = builder_workspace if len(tasks) > 1 else "inherit"
                        wave_runner = parallel if len(tasks) > 1 else pipeline

                pending_tasks = []
                restored_entries = []
                for t in tasks:
                    prior = task_results_cp.get(t["id"]) if resume_run else None
                    if prior and prior.get("status") == "completed":
                        exp_branch = prior.get("branch_or_commit") or f"factory/{_safe_branch_slug(run_id)}/{_safe_branch_slug(t['id'])}"
                        restored_entries.append({"task": t, "result": prior, "expected_branch": exp_branch, "from_checkpoint": True})
                    else:
                        pending_tasks.append(t)

                tracker.mark_wave_running(w_idx, pending_tasks)
                if restored_entries:
                    log(f"W{w_idx} resume: {len(restored_entries)} cached, {len(pending_tasks)} pending ({ws_mode})")
                else:
                    log(f"W{w_idx} start: {len(pending_tasks)}T ({ws_mode})")

                shared_parallel_inherit = (ws_mode == "inherit" and wave_runner is parallel and len(pending_tasks) > 1)

                async def run_builder_safe(task, ws, defer_full_checks=False):
                    if quality.digest(spec_file) != actual_spec_sha:
                        raise ValueError("Restore the approved spec before dispatch")
                    quality.context(workspace_root, [task], actual_spec_sha, expected_ac_ids)
                    branch_name = f"factory/{_safe_branch_slug(run_id)}/{_safe_branch_slug(task['id'])}"
                    git_instructions = ""
                    if ws in ("share", "branch"):
                        git_instructions = (
                            f"\nGit Isolation Requirement (MANDATORY):\n"
                            f"- Create and switch to branch '{branch_name}' (`git checkout -B {branch_name}`).\n"
                            f"- Stage and commit all your changes on '{branch_name}' before finishing.\n"
                            f"- Set branch_or_commit to '{branch_name}' in your finish output."
                        )
                        if sys.platform == "win32":
                            git_instructions += (
                                "\n- Windows worktree hygiene: if nested paths approach MAX_PATH (260 chars), "
                                "pass `git -c core.longpaths=true` for git commands and use the `\\\\?\\` prefix "
                                "for Python file I/O; when `core.autocrlf=true`, verify LF requirements against "
                                "the git index (`git ls-files --eol` / `git cat-file blob :<path>`) before flagging CRLF."
                            )

                    verify_req = (
                        "Write unit tests for your implementation, but do NOT run shared full-module build/test suites concurrently while sibling tasks run in workspace='inherit' (a serialized post-wave smoke check will verify the combined wave)."
                        if defer_full_checks
                        else "Write unit tests for your implementation and run relevant stack build/lint/test checks."
                    )
                    prompt = f"""Implement Task {task['id']}: {task['title']}

Run ID: {run_id}
Spec: {spec_path}
Target Project: {target_project}
Owned Paths (STRICT — do not modify files outside these paths): {json.dumps(task['owned_paths'])}
Acceptance Criteria: {json.dumps(task['acceptance_criteria'])}
Read applicable context and honor exclusions: {json.dumps(task.get('context', {}))}
Stack Profile:
{stack_json}
{env_prompt_block}
Task Instructions:
{task['instructions']}
{git_instructions}

Requirements:
- Stay strictly within owned_paths.
- Never edit 0g-factory plugin files ('{plugin_root_str}') or root AGENTS.md.
- Non-interactive & timeout discipline: pass non-interactive/CI flags (e.g., CI=true, --no-daemon, -NonInteractive) and never silence, delete, or skip pre-existing tests.
- {verify_req}
- If you hit any non-obvious failure, retry loop, or OS/tooling quirk, record it in finish.lessons[]."""
                    task_before_snap = (
                        snapshot_workspace_files(workspace_root, target_project)
                        if (ws == "inherit" and not defer_full_checks)
                        else None
                    )
                    if quota_abort_ref[0] is not None:
                        tracker.mark_task(w_idx, task["id"], "blocked", note="skipped after quota 429")
                        return {
                            "task": task,
                            "expected_branch": branch_name,
                            "from_checkpoint": False,
                            "result": {
                                "task_id": task["id"],
                                "status": "blocked",
                                "changed_files": [],
                                "branch_or_commit": "",
                                "verification_summary": f"Skipped after quota exhaustion: {quota_abort_ref[0]}",
                                "notes": quota_abort_ref[0],
                                "quota_exhausted": True,
                                "lessons": [],
                            },
                        }
                    builder_agent = None
                    try:
                        if use_stateful_builder:
                            sb_handle = serial_builder_ref[0]
                            try:
                                if sb_handle is None:
                                    sb_handle = make_serial_builder()
                                    serial_builder_ref[0] = sb_handle
                                res = await sb_handle(prompt, BUILD_RESULT_SCHEMA)
                            except Exception as sb_exc:
                                record_agent_conversation(
                                    sb_handle, "Builder (Stateful)", "phase2_waves", builder_model
                                )
                                serial_builder_ref[0] = None
                                sb_handle = None
                                if _is_quota_or_rate_limit_error(sb_exc):
                                    quota_abort_ref[0] = str(sb_exc)
                                    raise
                                log(
                                    f"  [SERIAL BUILDER FALLBACK] Stateful builder failed on {task['id']} "
                                    f"({sb_exc}); falling back to one-shot builder."
                                )
                                builder_agent = agent(
                                    prompt,
                                    schema=BUILD_RESULT_SCHEMA,
                                    role=f"Wave {w_idx} Build: {task['id']}",
                                    type_name="factory_builder",
                                    workspace="inherit",
                                    model=builder_model,
                                )
                                res = await builder_agent
                            else:
                                record_agent_conversation(
                                    sb_handle, "Builder (Stateful)", "phase2_waves", builder_model
                                )
                        else:
                            builder_agent = agent(
                                prompt,
                                schema=BUILD_RESULT_SCHEMA,
                                role=f"Wave {w_idx} Build: {task['id']}",
                                type_name="factory_builder",
                                workspace=ws,
                                model=builder_model,
                            )
                            res = await builder_agent
                        if task_before_snap is not None and res.get("status") == "completed":
                            task_after_snap = snapshot_workspace_files(workspace_root, target_project)
                            inh_violations = audit_inherit_ownership(
                                task_before_snap, task_after_snap, task.get("owned_paths", []), target_project
                            )
                            if inh_violations:
                                log(f"  [OWNERSHIP VIOLATION] Task {task['id']} (inherit) modified out-of-bounds files: {inh_violations}")
                                res["status"] = "blocked"
                                res["notes"] = f"Inherit ownership violation: {inh_violations}"
                                res.setdefault("lessons", []).append({
                                    "agent_role": "factory_builder",
                                    "scope": "process",
                                    "category": "workflow",
                                    "severity": "high",
                                    "symptom": f"Task {task['id']} edited files outside owned_paths in inherit mode: {inh_violations}",
                                    "root_cause": "Builder modified unowned files in shared workspace.",
                                    "recommendation": "Tighten task owned_paths or move shared contracts to Wave 1.",
                                    "tags": ["owned-paths", "inherit-guard"],
                                })
                        if res.get("status") == "completed":
                            task_results_cp[task["id"]] = res
                            save_checkpoint(checkpoint)
                            tracker.mark_task(w_idx, task["id"], "completed", len(res.get("changed_files") or []))
                        else:
                            tracker.mark_task(w_idx, task["id"], "blocked", note=str(res.get("notes") or "")[:80])
                        return {"task": task, "result": res, "expected_branch": branch_name, "from_checkpoint": False}
                    except Exception as exc:
                        err_msg = str(exc)
                        is_quota = _is_quota_or_rate_limit_error(exc)
                        if is_quota:
                            quota_abort_ref[0] = err_msg
                            tracker.mark_task(w_idx, task["id"], "blocked", note="quota exhausted (429)")
                            return {
                                "task": task,
                                "expected_branch": branch_name,
                                "from_checkpoint": False,
                                "result": {
                                    "task_id": task["id"],
                                    "status": "blocked",
                                    "changed_files": [],
                                    "branch_or_commit": "",
                                    "verification_summary": f"Builder halted on quota exhaustion (HTTP 429): {err_msg}",
                                    "notes": err_msg,
                                    "quota_exhausted": True,
                                    "lessons": [],
                                },
                            }
                        exec_label = "Serial" if wave_runner is pipeline else "Parallel"
                        tracker.mark_task(w_idx, task["id"], "blocked", note=err_msg[:80])
                        return {
                            "task": task,
                            "expected_branch": branch_name,
                            "from_checkpoint": False,
                            "result": {
                                "task_id": task["id"],
                                "status": "blocked",
                                "changed_files": [],
                                "branch_or_commit": "",
                                "verification_summary": f"Builder execution failed: {err_msg}",
                                "notes": err_msg,
                                "lessons": [
                                    {
                                        "id": f"L-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}",
                                        "agent_role": "factory_builder",
                                        "scope": "process",
                                        "category": "workflow",
                                        "severity": "high",
                                        "symptom": f"{exec_label} builder for task {task['id']} failed in Wave {w_idx}: {err_msg[:200]}",
                                        "root_cause": f"Builder raised an exception before calling finish: {err_msg[:200]}",
                                        "recommendation": "Check the error text and builder transcript before changing task instructions or owned_paths.",
                                        "tags": ["workflow", "serial-builder" if wave_runner is pipeline else "parallel-builder"],
                                    }
                                ],
                            },
                        }
                    finally:
                        if builder_agent is not None:
                            record_agent_conversation(
                                builder_agent,
                                f"Wave {w_idx} Build: {task['id']}",
                                "phase2_waves",
                                builder_model,
                            )

                wave_before_snap = (
                    snapshot_workspace_files(workspace_root, target_project)
                    if (shared_parallel_inherit and pending_tasks)
                    else None
                )
                new_outputs = (
                    await wave_runner(pending_tasks, lambda t, _ws=ws_mode, _defer=shared_parallel_inherit: run_builder_safe(t, _ws, _defer))
                    if pending_tasks
                    else []
                )
                if wave_before_snap is not None:
                    wave_after_snap = snapshot_workspace_files(workspace_root, target_project)
                    wave_union_paths = [p for t in pending_tasks for p in (t.get("owned_paths") or [])]
                    wave_inh_violations = audit_inherit_ownership(
                        wave_before_snap, wave_after_snap, wave_union_paths, target_project
                    )
                    if wave_inh_violations:
                        log(f"  [OWNERSHIP VIOLATION] Parallel inherit Wave {w_idx} modified files outside combined owned_paths: {wave_inh_violations}")
                        for entry in new_outputs:
                            r = entry["result"]
                            if r.get("status") == "completed":
                                r["status"] = "blocked"
                                r["notes"] = f"Wave {w_idx} inherit ownership violation: {wave_inh_violations}"
                                task_results_cp.pop(entry["task"]["id"], None)
                                tracker.mark_task(w_idx, entry["task"]["id"], "blocked", note="wave ownership violation")
                        save_checkpoint(checkpoint)
                        harvest_lessons(
                            {
                                "lessons": [
                                    {
                                        "agent_role": "factory_builder",
                                        "scope": "process",
                                        "category": "workflow",
                                        "severity": "high",
                                        "symptom": f"Parallel inherit Wave {w_idx} edited files outside combined owned_paths: {wave_inh_violations}",
                                        "root_cause": "One or more parallel builders edited unowned files in shared inherit workspace.",
                                        "recommendation": "Tighten wave owned_paths or isolate shared edits in Wave 1.",
                                        "tags": ["owned-paths", "inherit-guard"],
                                    }
                                ]
                            },
                            "factory_builder",
                            model_tier=builder_model,
                        )
                wave_outputs = restored_entries + list(new_outputs)
                res_by_task_id = {entry["task"]["id"]: entry["result"] for entry in wave_outputs}
                branches_to_merge = []
                wave_results = []
                integration_ok = True
                for entry in wave_outputs:
                    res = entry["result"]
                    task = entry["task"]
                    if not entry.get("from_checkpoint"):
                        harvest_lessons(res, "factory_builder", model_tier=builder_model)
                    wave_results.append(res)
                    all_build_results.append(res)

                    if ws_mode == "share" and res.get("status") == "completed":
                        branch = res.get("branch_or_commit") or entry["expected_branch"]
                        violations, audit_err = audit_branch_ownership(branch, task.get("owned_paths", []))
                        if audit_err:
                            log(f"  [WARN] {audit_err}")
                        if violations:
                            log(f"  [OWNERSHIP VIOLATION] Task {task['id']} modified out-of-bounds files: {violations}")
                            res["status"] = "blocked"
                            res["notes"] = f"Ownership violation on branch {branch}: {violations}"
                            task_results_cp.pop(task["id"], None)
                            save_checkpoint(checkpoint)
                            tracker.mark_task(w_idx, task["id"], "blocked", note="ownership violation")
                            harvest_lessons(
                                {
                                    "lessons": [
                                        {
                                            "agent_role": "factory_builder",
                                            "scope": "process",
                                            "category": "workflow",
                                            "severity": "high",
                                            "symptom": f"Task {task['id']} edited files outside owned_paths: {violations}",
                                            "root_cause": "Builder modified unowned shared files during parallel wave.",
                                            "recommendation": "Move shared contracts/files to Wave 1 or tighten task owned_paths.",
                                            "tags": ["owned-paths", "parallel-wave"],
                                        }
                                    ]
                                },
                                "factory_builder",
                                model_tier=builder_model,
                            )
                        else:
                            branches_to_merge.append({"task_id": task["id"], "branch": branch})

                # Deterministic Git branch wave integration for workspace="share"
                if ws_mode == "share" and branches_to_merge and quota_abort_ref[0] is None:
                    log(f"Integrating {len(branches_to_merge)} Wave {w_idx} branch(es) into workspace...")
                    integ_agent = agent(
                        f"""Integrate the completed Wave {w_idx} task branches into the current working branch for '{target_project}'.

Branches to merge (in order):
{json.dumps(branches_to_merge, indent=2)}

Stack Profile:
{stack_json}

Instructions:
1. Merge all listed branches in ONE chained command (checking exit code after each merge, skipping branches already ancestors of HEAD) rather than separate per-branch commands. Example: `git merge --no-ff <branch1> -m "Merge Wave {w_idx} task <task_id1>"; ...`. If sandbox ACLs deny creating `.git/*.lock` files (e.g. `ORIG_HEAD.lock`), retry ALL unmerged wave branches together in ONE single unsandboxed/elevated command so the user sees at most one approval prompt.
2. If any merge conflict occurs, resolve it cleanly preserving all tasks' contracts. Do NOT silently copy file diffs into the working tree as a substitute for merging a branch ref.
3. Before finishing, verify every listed branch is an ancestor of HEAD via `git merge-base --is-ancestor <branch> HEAD` (and inspect `git branch --no-merged HEAD`). Return `status: "completed"` ONLY when every listed branch is merged; otherwise return `status: "blocked"` listing the unmerged branch(es).
4. Run the stack profile build/lint/test smoke check on '{target_project}' to confirm the integrated wave compiles cleanly.
5. Report any merge conflicts, sandbox ACL denials, or integration issues in finish.lessons[].""",
                        schema=BUILD_RESULT_SCHEMA,
                        role=f"Wave {w_idx} Integrator",
                        type_name="factory_builder",
                        workspace="inherit",
                        model=builder_model,
                    )
                    integration = None
                    integ_exc_msg = ""
                    try:
                        integration = await integ_agent
                    except Exception as exc:
                        integ_exc_msg = str(exc)
                    finally:
                        record_agent_conversation(integ_agent, f"Wave {w_idx} Integrator", "phase2_waves", builder_model)
                    if isinstance(integration, dict):
                        harvest_lessons(integration, "factory_builder", model_tier=builder_model)

                    integ_status = integration.get("status") if isinstance(integration, dict) else "error"
                    integ_status_ok = integ_status == "completed"
                    unmerged = []
                    for item in branches_to_merge:
                        merged_ok, merge_err = is_branch_merged_into_head(workspace_root, item["branch"])
                        if not merged_ok:
                            unmerged.append((item["task_id"], item["branch"], merge_err))

                    integration_ok = integ_status_ok and not unmerged
                    if not integration_ok:
                        reason_parts = []
                        if not integ_status_ok:
                            integ_note = (
                                integ_exc_msg
                                or (integration.get("notes") if isinstance(integration, dict) else "")
                                or (integration.get("verification_summary") if isinstance(integration, dict) else "")
                                or f"status={integ_status!r}"
                            )
                            reason_parts.append(f"integrator status={integ_status!r} ({integ_note})")
                        if unmerged:
                            unmerged_desc = [f"{tid}:{br} ({err})" for tid, br, err in unmerged]
                            reason_parts.append(f"unmerged branches={unmerged_desc}")
                        reason_msg = "; ".join(reason_parts)
                        log(f"  [INTEGRATION FAILURE] Wave {w_idx} integration incomplete: {reason_msg}")

                        for tid, br, err in unmerged:
                            res = res_by_task_id.get(tid)
                            if res is not None:
                                res["status"] = "blocked"
                                res["notes"] = f"Wave {w_idx} integration failed: branch '{br}' is not an ancestor of HEAD ({err})"
                            task_results_cp.pop(tid, None)
                            tracker.mark_task(w_idx, tid, "blocked", note=f"unmerged branch {br}")

                        completed_waves.discard(w_idx)
                        checkpoint["completed_waves"] = sorted(completed_waves)
                        save_checkpoint(checkpoint)
                        harvest_lessons(
                            {
                                "lessons": [
                                    {
                                        "agent_role": "factory_builder",
                                        "scope": "process",
                                        "category": "workflow",
                                        "severity": "high",
                                        "symptom": f"Wave {w_idx} share-mode integration incomplete: {reason_msg[:240]}",
                                        "root_cause": "Wave Integrator did not complete cleanly or left branch(es) unmerged relative to HEAD.",
                                        "recommendation": "Verify integrator status=='completed' and git merge-base --is-ancestor for all merged branches before advancing completed_waves.",
                                        "tags": ["wave-integration", "git-merge", "share-mode"],
                                    }
                                ]
                            },
                            "factory_builder",
                            model_tier=builder_model,
                        )
                elif ws_mode == "branch" and len(tasks) > 1:
                    log(f"[WARN] Wave {w_idx} ran with workspace='branch' (isolated clones). Prefer builder_workspace='share' for automatic git branch merging.")
                elif shared_parallel_inherit and quota_abort_ref[0] is None and any(r.get("status") == "completed" for r in wave_results):
                    log(f"Running serialized post-wave smoke check for parallel inherit Wave {w_idx}...")
                    verify_agent = agent(
                        f"""All Wave {w_idx} parallel tasks have finished in shared workspace '{target_project}'.

Stack Profile:
{stack_json}

Instructions:
1. Run the stack profile build/lint/test smoke check on '{target_project}' once in isolation to verify the combined Wave {w_idx} changes compile and pass cleanly.
2. Do NOT modify product files unless resolving a trivial cross-task syntax/import glitch left by the wave.
3. Report any integration issues in finish.lessons[].""",
                        schema=BUILD_RESULT_SCHEMA,
                        role=f"Wave {w_idx} Verify",
                        type_name="factory_builder",
                        workspace="inherit",
                        model=builder_model,
                    )
                    try:
                        wave_check = await verify_agent
                    finally:
                        record_agent_conversation(verify_agent, f"Wave {w_idx} Verify", "phase2_waves", builder_model)
                    harvest_lessons(wave_check, "factory_builder", model_tier=builder_model)

                if integration_ok and all(r.get("status") == "completed" for r in wave_results):
                    completed_waves.add(w_idx)
                    checkpoint["completed_waves"] = sorted(completed_waves)
                    save_checkpoint(checkpoint)
                    tracker.mark_wave_complete(w_idx, ok=True)
                else:
                    completed_waves.discard(w_idx)
                    checkpoint["completed_waves"] = sorted(completed_waves)
                    save_checkpoint(checkpoint)
                    tracker.mark_wave_complete(w_idx, ok=False)

                phase_durations["phase2_waves"] = time.monotonic() - _p2_start
                if quota_abort_ref[0] is not None:
                    q_msg = quota_abort_ref[0]
                    reset_hint = _extract_quota_reset_hint(q_msg)
                    checkpoint["quota_exhausted"] = {
                        "phase": f"phase2_wave_{w_idx}",
                        "error": q_msg[:300],
                        "resetHint": reset_hint,
                        "haltedAtUtc": _utc_now(),
                    }
                    save_checkpoint(checkpoint)
                    harvest_lessons(
                        {
                            "lessons": [
                                {
                                    "agent_role": "factory_builder",
                                    "scope": "process",
                                    "category": "workflow",
                                    "severity": "high",
                                    "symptom": f"Wave {w_idx} halted on provider quota exhaustion (HTTP 429): {q_msg[:200]}",
                                    "root_cause": "Provider returned HTTP 429 / RESOURCE_EXHAUSTED; remaining tasks and Phase 3 were paused to avoid doomed calls.",
                                    "recommendation": "Wait for quota reset and re-run with resume=True from the saved checkpoint.",
                                    "tags": ["workflow", "quota", "http-429"],
                                }
                            ]
                        },
                        "factory_builder",
                        model_tier=builder_model,
                    )
                    log(f"  [QUOTA PAUSE] Halting Wave {w_idx} and skipping Phase 3 after HTTP 429 ({reset_hint or 'reset time unavailable'}). Resume with resume=True.")
                    raise _QuotaExhausted(q_msg)
                if check_budget_caps(f"phase2_wave_{w_idx}"):
                    raise _BudgetCapExceeded()

            all_waves_ok = all(w["wave_index"] in completed_waves for w in sorted_waves)
            if all_waves_ok:
                save_checkpoint(checkpoint, "phase2_waves")
            else:
                log("[WARN] Not all waves completed cleanly; Phase 2 remains resumable for blocked tasks.")
        finally:
            if serial_builder_ref[0] is not None:
                _sb_cleanup = serial_builder_ref[0]
                serial_builder_ref[0] = None
                del _sb_cleanup
    phase_durations["phase2_waves"] = time.monotonic() - _p2_start

    # -----------------------------------------------------------------------
    # Phase 3: Parallel Adversarial Review & QA Verification (Stateful Agents)
    # -----------------------------------------------------------------------
    phase("3. Parallel Adversarial Review & QA Verification")
    _p3_start = time.monotonic()
    update_active_run("verifying")
    tracker.write_md("verifying")

    def make_reviewer():
        return agent(
            f"""You are the adversarial read-only Security & Code Reviewer for run {run_id}.
Spec: {spec_path}
Target Project: {target_project}
Stack Profile:
{stack_json}
{env_prompt_block}
Keep full memory of every defect you report across remediation turns.
Epistemic Honesty: Every blocking defect must cite exact file, line, and observed evidence; put unverifiable questions in open_questions[]; returning 0 blocking defects is valid when code is sound.
Set approved=true ONLY when zero critical or high blocking defects remain.
Never edit product files. Emit structured lessons[] for recurring/systemic issues.""",
            role="Reviewer (Stateful)",
            type_name="factory_reviewer",
            workspace="inherit",
            model=reviewer_model,
        )

    def make_qa():
        return agent(
            f"""You are the QA & Verification Engineer for run {run_id}.
Spec: {spec_path}
Target Project: {target_project}
Stack Profile:
{stack_json}
{env_prompt_block}
Verify every AC-1..N ({json.dumps(expected_ac_ids)}) with real executed non-interactive tests/commands (pass CI=true / --no-daemon / -NonInteractive where applicable). Never fabricate pass results.
If factory/config/lint-baseline.json exists, follow factory-qa-gate and capture fresh normalized findings with quality.py before approving.
When all checks exit 0 and all AC-N pass, write a schema-complete 'factory/runs/{run_id}/verification-passed.json' and return approved=true.
Emit structured lessons[] for test flakiness, environment quirks, or untestable designs.""",
            role="QA Engineer (Stateful)",
            type_name="factory_qa",
            workspace="inherit",
            model=qa_model,
        )

    async def run_fresh_visual_qa(round_label, phase_name="phase3_verify"):
        """Dispatch a fresh read-only subagent for visual inspection free of generator confirmation bias."""
        vqa_agent = agent(
            f"""Perform Fresh-Eye Visual QA ({round_label}) for run {run_id} on '{target_project}' against '{spec_path}'.
Read '{visual_qa_checklist}' first.
Instructions:
1. Locate or render screenshots/previews for the modified UI screens or visual artifacts (never edit product source files).
2. Inspect every rendered viewport/page fresh for blocking defects: text overflow/clipping, element overlap/collisions, broken responsive layout, or severe contrast/a11y regressions.
3. Cite exact file/screen evidence for every blocking defect. Put unrendered/unverifiable screens in open_questions[].""",
            schema=VERDICT_SCHEMA,
            role=f"Fresh-Eye Visual QA ({round_label})",
            type_name="factory_reviewer",
            workspace="inherit",
            model=visual_qa_model,
        )
        try:
            return await vqa_agent
        finally:
            record_agent_conversation(
                vqa_agent,
                f"Fresh-Eye Visual QA ({round_label})",
                phase_name,
                visual_qa_model,
            )

    reviewer = None
    qa = None
    resumed_verdicts = False

    if (
        resume_run
        and _phase_done(checkpoint, "phase3_verify")
        and checkpoint.get("review_verdict")
        and checkpoint.get("qa_verdict")
    ):
        review_verdict = checkpoint["review_verdict"]
        qa_verdict = checkpoint["qa_verdict"]
        visual_verdict = checkpoint.get("visual_verdict") or {
            "approved": True,
            "summary": "Visual QA disabled (visual_qa=False).",
            "blocking_defects": [],
        }
        fix_round = int(checkpoint.get("fix_round") or 0)
        resumed_verdicts = True
        log(
            f"[RESUME] Restored Phase 3/4 verdicts (fix_round={fix_round}): "
            f"Review={review_verdict['approved']} | QA={qa_verdict['approved']} | Visual={visual_verdict['approved']}"
        )
    else:
        reviewer = make_reviewer()
        qa = make_qa()
        initial_test_audit = refresh_test_audit()
        initial_review_prompt = f"""Perform initial adversarial security, correctness, and spec-fidelity review on '{target_project}' against '{spec_path}'.
Build summary:
{json.dumps(all_build_results, indent=2)}
{_format_test_audit_prompt(initial_test_audit)}"""

        initial_qa_prompt = f"""Perform full QA verification on '{target_project}' against all AC-1..N in '{spec_path}'.
Run build, lint, typecheck, and full test commands from the stack profile. Add missing integration/regression tests if needed.
Write 'factory/runs/{run_id}/verification-passed.json' if and only if everything passes.
{_format_test_audit_prompt(initial_test_audit)}"""

        phase3_tasks = [
            ("review", reviewer(initial_review_prompt, VERDICT_SCHEMA)),
            ("qa", qa(initial_qa_prompt, VERDICT_SCHEMA)),
        ]
        if visual_qa:
            phase3_tasks.append(("visual_qa", run_fresh_visual_qa("Initial", "phase3_verify")))

        try:
            verdicts = await parallel(phase3_tasks, lambda pair: pair[1])
        finally:
            record_agent_conversation(reviewer, "Reviewer (Stateful)", "phase3_verify", reviewer_model)
            record_agent_conversation(qa, "QA Engineer (Stateful)", "phase3_verify", qa_model)
        review_verdict, qa_verdict = verdicts[0], verdicts[1]
        visual_verdict = (
            verdicts[2]
            if visual_qa
            else {"approved": True, "summary": "Visual QA disabled (visual_qa=False).", "blocking_defects": []}
        )
        # Recheck the tree after QA, which may add regression tests.
        initial_test_audit = refresh_test_audit()
        apply_deterministic_verdict_gates(review_verdict, qa_verdict, initial_test_audit)
        harvest_lessons(review_verdict, "factory_reviewer", model_tier=reviewer_model)
        harvest_lessons(qa_verdict, "factory_qa", model_tier=qa_model)
        if visual_qa:
            harvest_lessons(visual_verdict, "factory_reviewer", model_tier=visual_qa_model)
        fix_round = 0
        checkpoint["review_verdict"] = review_verdict
        checkpoint["qa_verdict"] = qa_verdict
        checkpoint["visual_verdict"] = visual_verdict
        checkpoint["fix_round"] = fix_round
        save_checkpoint(checkpoint, "phase3_verify")
        log(f"Initial Review    approved={review_verdict['approved']} ({len(review_verdict['blocking_defects'])} blocking)")
        log(f"Initial QA        approved={qa_verdict['approved']} ({len(qa_verdict['blocking_defects'])} blocking)")
        if visual_qa:
            log(f"Initial Visual QA approved={visual_verdict['approved']} ({len(visual_verdict['blocking_defects'])} blocking)")
    phase_durations["phase3_verify"] = time.monotonic() - _p3_start
    if check_budget_caps("phase3_verify"):
        if reviewer is not None:
            del reviewer
        if qa is not None:
            del qa
        raise _BudgetCapExceeded()

    # -----------------------------------------------------------------------
    # Phase 4: Bounded Autonomous Remediation Loop
    # -----------------------------------------------------------------------
    phase("4. Bounded Autonomous Remediation Loop")
    _p4_start = time.monotonic()

    if (not review_verdict["approved"] or not qa_verdict["approved"] or not visual_verdict["approved"]) and fix_round < max_fix_rounds:
        if reviewer is None:
            reviewer = make_reviewer()
        if qa is None:
            qa = make_qa()

    while (not review_verdict["approved"] or not qa_verdict["approved"] or not visual_verdict["approved"]) and fix_round < max_fix_rounds:
        fix_round += 1
        round_builder_model = escalation_model if fix_round >= 2 else builder_model
        had_visual_defects = not visual_verdict["approved"]
        combined_defects = (
            list(review_verdict.get("blocking_defects", []))
            + list(qa_verdict.get("blocking_defects", []))
            + list(visual_verdict.get("blocking_defects", []))
        )
        log(f"Remediation Round {fix_round}/{max_fix_rounds} (model={round_builder_model}): {len(combined_defects)} blocking defect(s)")

        by_file = {}
        for d in combined_defects:
            key = d.get("file") or target_project
            by_file.setdefault(key, []).append(d)
        defect_groups = [{"scope": k, "defects": v} for k, v in by_file.items()]
        parallel_fix_verify_note = (
            "do NOT run full-module stack build/test commands concurrently while sibling remediation tasks run in shared workspace='inherit' "
            "(the immediately following QA re-verification runs the full suite once all fixes land)"
            if len(defect_groups) > 1
            else "run stack verification"
        )

        async def run_fix_safe(grp, _m=round_builder_model):
            fix_agent = None
            try:
                fix_agent = agent(
                    f"""Fix all blocking defects in scope '{grp['scope']}' for run {run_id} (Round {fix_round}/{max_fix_rounds}).
Target Project: {target_project}
Stack Profile:
{stack_json}
Defects to resolve:
{json.dumps(grp['defects'], indent=2)}

Add regression tests where applicable, {parallel_fix_verify_note}, and emit lessons[] explaining root causes of any non-obvious rework.""",
                    schema=FIX_RESULT_SCHEMA,
                    role=f"Fix R{fix_round}: {Path(grp['scope']).name}",
                    type_name="factory_builder",
                    workspace="inherit",
                    model=_m,
                )
                return await fix_agent
            except Exception as exc:
                if _is_quota_or_rate_limit_error(exc):
                    return {
                        "scope": grp["scope"],
                        "resolved_defect_ids": [],
                        "changed_files": [],
                        "verification_summary": f"Fix halted on quota exhaustion (HTTP 429): {exc}",
                        "quota_exhausted": True,
                        "quota_error": str(exc),
                        "lessons": [],
                    }
                return {
                    "scope": grp["scope"],
                    "resolved_defect_ids": [],
                    "changed_files": [],
                    "verification_summary": f"Fix failed: {exc}",
                    "lessons": [],
                }
            finally:
                record_agent_conversation(
                    fix_agent,
                    f"Fix R{fix_round}: {Path(grp['scope']).name}",
                    "phase4_remediation",
                    _m,
                )

        fix_results = await parallel(defect_groups, run_fix_safe)
        quota_fix = next((fr for fr in fix_results if isinstance(fr, dict) and fr.get("quota_exhausted")), None)
        if quota_fix is not None:
            q_msg = quota_fix.get("quota_error") or quota_fix.get("verification_summary") or "HTTP 429"
            checkpoint["quota_exhausted"] = {
                "phase": f"phase4_round_{fix_round}",
                "error": q_msg[:300],
                "resetHint": _extract_quota_reset_hint(q_msg),
                "haltedAtUtc": _utc_now(),
            }
            save_checkpoint(checkpoint)
            raise _QuotaExhausted(q_msg)
        round_diff_rel = f"factory/runs/{run_id}/traces/round-{fix_round}.diff"
        has_round_diff = capture_round_diff(workspace_root, base_head_ref, traces_dir / f"round-{fix_round}.diff")
        for fr in fix_results:
            harvest_lessons(
                fr,
                "factory_builder",
                model_tier=round_builder_model,
                trace_ref=round_diff_rel if has_round_diff else None,
            )

        round_test_audit = refresh_test_audit()

        recheck_payload = json.dumps(fix_results, indent=2)
        prior_review_ctx = (
            f"\nPreviously open review defects:\n{json.dumps(review_verdict.get('blocking_defects', []), indent=2)}\n"
            if resumed_verdicts
            else ""
        )
        recheck_tasks = [
            (
                "review",
                reviewer(
                    f"Remediation Round {fix_round} fixes applied:\n{recheck_payload}{prior_review_ctx}{_format_test_audit_prompt(round_test_audit)}\nRe-verify all previously reported defects and check for regressions.",
                    VERDICT_SCHEMA,
                ),
            ),
            (
                "qa",
                qa(
                    f"Remediation Round {fix_round} fixes applied:\n{recheck_payload}\nRe-run the full verification suite and update 'factory/runs/{run_id}/verification-passed.json' if all checks pass.{_format_test_audit_prompt(round_test_audit)}",
                    VERDICT_SCHEMA,
                ),
            ),
        ]
        if visual_qa and had_visual_defects:
            recheck_tasks.append(("visual_qa", run_fresh_visual_qa(f"Round {fix_round}", "phase4_remediation")))

        try:
            verdicts = await parallel(recheck_tasks, lambda pair: pair[1])
        finally:
            record_agent_conversation(reviewer, "Reviewer (Stateful)", "phase4_remediation", reviewer_model)
            record_agent_conversation(qa, "QA Engineer (Stateful)", "phase4_remediation", qa_model)
        review_verdict, qa_verdict = verdicts[0], verdicts[1]
        if visual_qa and had_visual_defects:
            visual_verdict = verdicts[2]
            harvest_lessons(
                visual_verdict,
                "factory_reviewer",
                model_tier=visual_qa_model,
                trace_ref=round_diff_rel if has_round_diff else None,
            )
        # Recheck the tree after QA, which may add regression tests.
        round_test_audit = refresh_test_audit()
        apply_deterministic_verdict_gates(review_verdict, qa_verdict, round_test_audit)
        harvest_lessons(
            review_verdict,
            "factory_reviewer",
            model_tier=reviewer_model,
            trace_ref=round_diff_rel if has_round_diff else None,
        )
        harvest_lessons(
            qa_verdict,
            "factory_qa",
            model_tier=qa_model,
            trace_ref=round_diff_rel if has_round_diff else None,
        )
        resumed_verdicts = False
        checkpoint["review_verdict"] = review_verdict
        checkpoint["qa_verdict"] = qa_verdict
        checkpoint["visual_verdict"] = visual_verdict
        checkpoint["fix_round"] = fix_round
        save_checkpoint(checkpoint, "phase4_remediation")
        log(
            f"Round {fix_round} Review approved={review_verdict['approved']} | "
            f"QA approved={qa_verdict['approved']} | Visual QA approved={visual_verdict['approved']}"
        )
        phase_durations["phase4_remediation"] = time.monotonic() - _p4_start
        if check_budget_caps(f"phase4_round_{fix_round}"):
            if reviewer is not None:
                del reviewer
            if qa is not None:
                del qa
            raise _BudgetCapExceeded()

    if reviewer is not None:
        del reviewer
    if qa is not None:
        del qa
    phase_durations["phase4_remediation"] = time.monotonic() - _p4_start

    # -----------------------------------------------------------------------
    # Phase 5: Gate 2 Release Packet & Complete Lesson Flush
    # -----------------------------------------------------------------------
    phase("5. Gate 2 Release Packet & Lesson Flush")
    _p5_start = time.monotonic()

    # Pre-flush so factory_release_manager can link to the captured lessons file & metrics.json
    pre_flush_path = flush_lessons()
    all_approved = bool(review_verdict["approved"] and qa_verdict["approved"] and visual_verdict["approved"])
    if all_approved:
        quality.check(workspace_root, run_dir, lint_pin)
    pre_readiness = "READY_FOR_GATE_2" if all_approved else "ESCALATED"
    pre_metrics = build_run_metrics(
        run_id,
        spec_path,
        target_project,
        time.monotonic() - run_start_mono,
        phase_durations,
        fix_round,
        fix_round == 0 and all_approved,
        pre_readiness,
        models_config,
        run_dir,
        workspace_root,
        CONVERSATION_ID or "",
        agent_conversations_list=agent_conversations,
        budget_caps_obj=budget_caps_state,
        pricing_cfg_obj=pricing_cfg,
        brain_dir_val=brain_dir_arg,
        plugin_ver_val=plugin_version,
        execution_mode_val=execution_mode,
        stateful_builder_val=stateful_builder,
    )
    write_run_metrics(pre_metrics, metrics_file)

    if resume_run and _phase_done(checkpoint, "phase5_release") and checkpoint.get("release_result"):
        release_result = checkpoint["release_result"]
        log(f"[RESUME] Skipping Phase 5; restored release packet '{release_result.get('packet_path')}'.")
    else:
        release_agent = agent(
            f"""Assemble the final handoff artifact for run '{run_id}'.
Spec: {spec_path}
Target Project: {target_project}
All Approved: {all_approved}
Remediation Rounds Used: {fix_round}/{max_fix_rounds}
Review Verdict: {json.dumps(review_verdict, indent=2)}
QA Verdict: {json.dumps(qa_verdict, indent=2)}
Visual QA Verdict: {json.dumps(visual_verdict, indent=2)}
Efficiency Metrics File: factory/runs/{run_id}/metrics.json
Captured Lessons File: {'factory/lessons/raw/' + run_id + '.jsonl' if pre_flush_path else 'None'}

Instructions:
- If All Approved is True: write 'factory/runs/{run_id}/release-packet.md' following '{release_template_path}' (including `## 4. Adversarial Review & Remediation Summary` with `### Patch Risk & Blast Radius` grading `Patch Risk` as `low | medium | high`, blast radius, rationale, and caveats — explicitly noting `low` risk means shippable as-is with no caveats and passing CI/tests alone never auto-qualifies a patch as `low` risk; `## 5. Efficiency & Cost Telemetry` from metrics.json; `## 6. Linear Walkthrough & Key Trade-Offs` with an ordered file-by-file control-flow walkthrough, non-obvious design trade-offs, and Rejected Alternatives; and `## 7. Spec Delta & Public Docs Reconciliation` with any Gate-1 to implementation divergences plus `README.md` / `docs/` Public Docs sync status) and set readiness='READY_FOR_GATE_2'. Do NOT edit '{spec_path}' prior to Gate 2 approval (keep `gate1-approved.json` `specSha256` intact for `resume: true`; reconcile recorded spec divergences into the spec only at Gate 2 execution alongside setting `Status: shipped`), and do NOT push or open a PR yet (Gate 2 human approval is required).
- If All Approved is False: write 'factory/runs/{run_id}/escalation-report.md' summarizing remaining blocking defects and set readiness='ESCALATED'.""",
            schema=RELEASE_SCHEMA,
            role="Release Manager: Gate 2 Packet",
            type_name="factory_release_manager",
            workspace="inherit",
            model=release_model,
        )
        try:
            release_result = await release_agent
        finally:
            record_agent_conversation(release_agent, "Release Manager: Gate 2 Packet", "phase5_release", release_model)
        harvest_lessons(release_result, "factory_release_manager", model_tier=release_model)
        checkpoint["release_result"] = release_result
        save_checkpoint(checkpoint, "phase5_release")
    phase_durations["phase5_release"] = time.monotonic() - _p5_start

    # Re-flush AFTER release_manager so its lessons are never dropped
    flushed_path = flush_lessons()
    if flushed_path:
        log(f"Flushed {len(collected_lessons)} structured lesson(s) to {flushed_path}")
    else:
        log("No worker lessons emitted during this run.")

    final_run_status = "gate2_pending" if release_result["readiness"] == "READY_FOR_GATE_2" else "escalated"

    # -----------------------------------------------------------------------
    # Phase 6: Kaizen Retrospective Trigger Check
    # -----------------------------------------------------------------------
    phase("6. Kaizen Retrospective Trigger Check")
    _p6_start = time.monotonic()
    has_critical_lesson = any(l.get("severity") == "critical" for l in collected_lessons)
    total_raw = count_raw_lessons()
    retro_result = None

    if has_critical_lesson or total_raw >= auto_retro_threshold:
        trigger_reason = "critical_lesson" if has_critical_lesson else f"raw_threshold ({total_raw} >= {auto_retro_threshold})"
        log(f"Kaizen retrospective triggered ({trigger_reason}). Running Process Improver...")
        retro_agent = agent(
            f"""Run a Kaizen retrospective over 'factory/lessons/raw/' triggered by '{trigger_reason}' after run '{run_id}'.

Instructions:
1. Read all *.jsonl and *.json files in 'factory/lessons/raw/' (ignore .gitkeep), inspect available raw traces under 'factory/runs/{run_id}/traces/', and check past rejected/rolled_back proposals in 'factory/proposals/' as Negative Memory.
2. Cluster lessons by scope (project vs process), module, model_tier, category, tags, and root_cause.
3. Promote ONLY patterns seen >= 2 times OR 1x with severity == 'critical' (max 3 atomic diffs). Mark one-offs for archival.
4. Run '{rules_budget_script}', '{validate_skills_script}', and '{plugin_root_str}/skills/retro-synthesizer/scripts/check_proposal_regularization.py'.
5. Write a gated Promotion Proposal to 'factory/proposals/retro-{run_id}.md' using '{proposal_template_path}' (including Pareto Cost Justification and Candidates to Prune / Simplify).
6. NEVER modify '{plugin_root_str}' or AGENTS.md directly — wait for human Retro Gate approval.""",
            schema=RETRO_SCHEMA,
            role="Process Improver: Retro Proposal",
            type_name="factory_process_improver",
            workspace="inherit",
            model=retro_model,
        )
        try:
            retro_result = await retro_agent
        finally:
            record_agent_conversation(retro_agent, "Process Improver: Retro Proposal", "phase6_retro", retro_model)
        log(f"Generated Kaizen Promotion Proposal: {retro_result['proposal_path']}")
    else:
        log(f"Kaizen threshold not reached ({total_raw}/{auto_retro_threshold} raw lessons, critical={has_critical_lesson}).")
    phase_durations["phase6_retro"] = time.monotonic() - _p6_start

    save_checkpoint(checkpoint, "phase6_retro")

    summary = {
        "run_id": run_id,
        "resumed": resume_run,
        "spec_path": spec_path,
        "target_project": target_project,
        "builder_workspace": builder_workspace,
        "executionMode": execution_mode,
        "statefulBuilder": stateful_builder,
        "readiness": release_result["readiness"],
        "packet_path": release_result["packet_path"],
        "progress_path": f"factory/runs/{run_id}/progress.md",
        "env_snapshot_path": f"factory/runs/{run_id}/env-snapshot.json" if env_snapshot_file.is_file() else None,
        "metrics_path": f"factory/runs/{run_id}/metrics.json",
        "remediation_rounds": fix_round,
        "lessons_captured": len(collected_lessons),
        "raw_lessons_total": total_raw,
        "retro_proposal": retro_result["proposal_path"] if retro_result else None,
        "models": models_config,
        "budget_caps": dict(budget_caps_state),
    }
    print(json.dumps(summary, indent=2))
except _BudgetCapExceeded:
    pass
except _QuotaExhausted as _qexc:
    print(json.dumps({
        "run_id": run_id,
        "status": "paused_quota",
        "resumable": True,
        "reset_hint": _extract_quota_reset_hint(_qexc),
        "error": str(_qexc)[:300],
        "resume_hint": "Re-run with resume=True after quota reset.",
    }, indent=2))
finally:
    try:
        save_checkpoint(checkpoint)
    except Exception:
        pass
    try:
        final_metrics_readiness = (
            "ESCALATED" if budget_caps_state.get("exceeded") else final_run_status
        )
        final_metrics = build_run_metrics(
            run_id,
            spec_path,
            target_project,
            time.monotonic() - run_start_mono,
            phase_durations,
            fix_round,
            fix_round == 0 and all_approved,
            final_metrics_readiness,
            models_config,
            run_dir,
            workspace_root,
            CONVERSATION_ID or "",
            agent_conversations_list=agent_conversations,
            budget_caps_obj=budget_caps_state,
            pricing_cfg_obj=pricing_cfg,
            brain_dir_val=brain_dir_arg,
            plugin_ver_val=plugin_version,
            execution_mode_val=execution_mode,
            stateful_builder_val=stateful_builder,
        )
        write_run_metrics(final_metrics, metrics_file)
    except Exception:
        pass
    if tracker is not None:
        try:
            tracker.write_md(final_run_status)
        except Exception:
            pass
    flushed = flush_lessons()
    if flushed and final_run_status == "failed":
        log(f"Flushed {len(collected_lessons)} partial lesson(s) to {flushed} before exiting.")
    update_active_run(final_run_status)
