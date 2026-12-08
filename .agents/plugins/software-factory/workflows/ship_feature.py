"""Software Factory — End-to-End Feature Delivery & Kaizen Workflow (run_workflow).

Args:
    spec_path (str, required): Workspace-relative path to the Gate-1 approved spec.
    target_project (str, optional): Target project directory ("." for single-repo workspaces, or "projects/my-app"; default: ".").
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    resume (bool, optional): Resume an interrupted run from factory/runs/<run-id>/checkpoint.json (default: False).
    plugin_root (str, optional): Explicit software-factory plugin directory (auto-resolved if omitted).
    max_fix_rounds (int, optional): Max autonomous remediation loops (default: 3).
    builder_workspace (str, optional): "share" (default, shared .git store for clean merges),
        "inherit", or "branch".
    auto_retro_threshold (int, optional): Raw lesson count that triggers automatic
        Kaizen Promotion Proposal generation at run end (default: 5).
    visual_qa (bool, optional): Dispatch a fresh read-only visual QA subagent in Phase 3
        against rendered UI/document screenshots (default: False).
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
import json
import re
import subprocess
import uuid
from pathlib import Path

# ---------------------------------------------------------------------------
# Inputs, Model Tiers & Paths
# ---------------------------------------------------------------------------
VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}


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


spec_path = args.get("spec_path")
target_project = str(args.get("target_project") or ".").strip() or "."
run_id = args.get("run_id") or f"RUN-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
resume_run = _parse_bool(args.get("resume"), False)
max_fix_rounds = int(args.get("max_fix_rounds", 3))
requested_builder_workspace = args.get("builder_workspace", "share")
auto_retro_threshold = int(args.get("auto_retro_threshold", 5))
visual_qa = _parse_bool(args.get("visual_qa"), False)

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


def resolve_template_path(ws_root, plug_root, filename):
    ws_tpl = ws_root / "factory" / "templates" / filename
    if ws_tpl.is_file():
        return ws_tpl.as_posix()
    return (plug_root / "templates" / filename).as_posix()


plugin_root = resolve_plugin_root(workspace_root)
plugin_root_str = plugin_root.as_posix()
detect_stack_script = (plugin_root / "skills" / "factory-stack-detect" / "scripts" / "detect_stack.ps1").as_posix()
visual_qa_checklist = (plugin_root / "skills" / "factory-qa-gate" / "references" / "visual-qa-checklist.md").as_posix()
rules_budget_script = (plugin_root / "skills" / "retro-synthesizer" / "scripts" / "check_rules_budget.ps1").as_posix()
validate_skills_script = (plugin_root / "skills" / "retro-synthesizer" / "scripts" / "validate_skills.ps1").as_posix()
release_template_path = resolve_template_path(workspace_root, plugin_root, "release-packet.template.md")
proposal_template_path = resolve_template_path(workspace_root, plugin_root, "promotion-proposal.template.md")

target_project_path = (workspace_root / target_project).resolve()
is_nested_git_repo = (
    target_project_path != workspace_root.resolve()
    and (target_project_path / ".git").exists()
)
builder_workspace = "inherit" if is_nested_git_repo else requested_builder_workspace
run_dir = workspace_root / "factory" / "runs" / run_id
raw_lessons_dir = workspace_root / "factory" / "lessons" / "raw"
active_run_file = workspace_root / "factory" / "runs" / ".active_run"
run_dir.mkdir(parents=True, exist_ok=True)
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


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def harvest_lessons(payload, default_role):
    """Collect and normalize optional lessons[] returned by any worker agent."""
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
    return str(p).replace("\\", "/").strip("/")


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
save_checkpoint(checkpoint)
tracker = None


# ---------------------------------------------------------------------------
# Main Pipeline (wrapped in try/finally for guaranteed lesson flush & state)
# ---------------------------------------------------------------------------
update_active_run("implementing")

try:
    # -----------------------------------------------------------------------
    # Phase 1: Architecture & Task Decomposition
    # -----------------------------------------------------------------------
    phase("1. Architecture & Task Decomposition")
    log(f"Starting Software Factory run {run_id} (resume={resume_run}) for {spec_path} -> {target_project}")
    log(f"Model routing: {json.dumps(models_config)}")
    task_graph_path = run_dir / "task-graph.json"

    if resume_run and _phase_done(checkpoint, "phase1_architect") and task_graph_path.is_file():
        task_graph = json.loads(task_graph_path.read_text(encoding="utf-8"))
        log(f"[RESUME] Skipping Phase 1; loaded existing task-graph.json ({len(task_graph.get('waves', []))} wave(s)).")
    else:
        if is_nested_git_repo:
            log(
                f"Detected standalone nested Git repo at '{target_project}'; "
                f"enforcing builder_workspace='inherit' (requested='{requested_builder_workspace}')."
            )
        architect_nested_note = ""
        if is_nested_git_repo:
            architect_nested_note = (
                f"\n7. Note: '{target_project}' is a standalone nested Git repository (gitignored by the root workspace), "
                f"so parallel builders run with workspace='inherit' — strictly disjoint owned_paths are mandatory."
            )

        task_graph = await agent(
            f"""Architect and decompose approved specification '{spec_path}' for target project '{target_project}'.

Instructions:
1. Read '{spec_path}' completely (including all AC-1..N acceptance criteria).
2. Run stack detection via 'powershell -NoProfile -ExecutionPolicy Bypass -File "{detect_stack_script}" -TargetPath "{target_project}"'.
3. Produce a wave-based Task Graph where tasks inside the same wave have strictly DISJOINT owned_paths (no exact or parent/child directory overlaps).
4. Put shared interfaces/scaffolding in Wave 1 and parallel feature/component tasks in Wave 2+.
5. Map every AC-N to at least one task's acceptance_criteria.
6. If you encounter any non-obvious repo/tooling constraint, include it in lessons[].{architect_nested_note}""",
            schema=TASK_GRAPH_SCHEMA,
            role="Architect: Decompose Spec",
            type_name="factory_architect",
            workspace="inherit",
            model=architect_model,
        )
        harvest_lessons(task_graph, "factory_architect")

        task_graph_path.write_text(json.dumps(task_graph, indent=2) + "\n", encoding="utf-8")
        save_checkpoint(checkpoint, "phase1_architect")
        log(f"Decomposed into {len(task_graph.get('waves', []))} wave(s). Saved task-graph.json & checkpoint.")

    # -----------------------------------------------------------------------
    # Phase 2: Wave-Based Parallel Implementation
    # -----------------------------------------------------------------------
    phase("2. Wave-Based Parallel Implementation")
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
                branch_name = f"factory/{_safe_branch_slug(run_id)}/{_safe_branch_slug(task['id'])}"
                git_instructions = ""
                if ws in ("share", "branch"):
                    git_instructions = (
                        f"\nGit Isolation Requirement (MANDATORY):\n"
                        f"- Create and switch to branch '{branch_name}' (`git checkout -B {branch_name}`).\n"
                        f"- Stage and commit all your changes on '{branch_name}' before finishing.\n"
                        f"- Set branch_or_commit to '{branch_name}' in your finish output."
                    )
                elif is_nested_git_repo:
                    git_instructions = (
                        f"\nNested Git Repo Requirement (MANDATORY):\n"
                        f"- '{target_project}' is a standalone nested Git repository; use `git -C \"{target_project}\"` for read-only status/diff inspection.\n"
                        f"- Do NOT run `git checkout`, `git switch`, `git commit`, or `git push` during parallel waves (leave feature-branch commits and PRs for Gate 2)."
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
Stack Profile:
{stack_json}

Task Instructions:
{task['instructions']}
{git_instructions}

Requirements:
- Stay strictly within owned_paths.
- Never edit software-factory plugin files ('{plugin_root_str}') or root AGENTS.md.
- {verify_req}
- If you hit any non-obvious failure, retry loop, or OS/tooling quirk, record it in finish.lessons[]."""
                try:
                    res = await agent(
                        prompt,
                        schema=BUILD_RESULT_SCHEMA,
                        role=f"Wave {w_idx} Build: {task['id']}",
                        type_name="factory_builder",
                        workspace=ws,
                        model=builder_model,
                    )
                    if res.get("status") == "completed":
                        task_results_cp[task["id"]] = res
                        save_checkpoint(checkpoint)
                        tracker.mark_task(w_idx, task["id"], "completed", len(res.get("changed_files") or []))
                    else:
                        tracker.mark_task(w_idx, task["id"], "blocked", note=str(res.get("notes") or "")[:80])
                    return {"task": task, "result": res, "expected_branch": branch_name, "from_checkpoint": False}
                except Exception as exc:
                    err_msg = str(exc)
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
                                    "symptom": f"Parallel builder for task {task['id']} failed in Wave {w_idx}: {err_msg[:200]}",
                                    "root_cause": "Builder agent exited with error before calling finish.",
                                    "recommendation": "Inspect builder transcript and tighten task instructions or owned_paths scope.",
                                    "tags": ["workflow", "parallel-builder"],
                                }
                            ],
                        },
                    }

            new_outputs = (
                await wave_runner(pending_tasks, lambda t, _ws=ws_mode, _defer=shared_parallel_inherit: run_builder_safe(t, _ws, _defer))
                if pending_tasks
                else []
            )
            wave_outputs = restored_entries + list(new_outputs)
            branches_to_merge = []
            wave_results = []
            for entry in wave_outputs:
                res = entry["result"]
                task = entry["task"]
                if not entry.get("from_checkpoint"):
                    harvest_lessons(res, "factory_builder")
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
                        )
                    else:
                        branches_to_merge.append({"task_id": task["id"], "branch": branch})

            # Deterministic Git branch wave integration for workspace="share"
            if ws_mode == "share" and branches_to_merge:
                log(f"Integrating {len(branches_to_merge)} Wave {w_idx} branch(es) into workspace...")
                integration = await agent(
                    f"""Integrate the completed Wave {w_idx} task branches into the current working branch for '{target_project}'.

Branches to merge (in order):
{json.dumps(branches_to_merge, indent=2)}

Stack Profile:
{stack_json}

Instructions:
1. Run `git merge --no-ff <branch> -m "Merge Wave {w_idx} task <task_id>"` for each branch listed above (skip if already merged).
2. If any merge conflict occurs, resolve it cleanly preserving all tasks' contracts.
3. Run the stack profile build/lint/test smoke check on '{target_project}' to confirm the integrated wave compiles cleanly.
4. Report any merge conflicts or integration issues in finish.lessons[].""",
                    schema=BUILD_RESULT_SCHEMA,
                    role=f"Wave {w_idx} Integrator",
                    type_name="factory_builder",
                    workspace="inherit",
                    model=builder_model,
                )
                harvest_lessons(integration, "factory_builder")
            elif ws_mode == "branch" and len(tasks) > 1:
                log(f"[WARN] Wave {w_idx} ran with workspace='branch' (isolated clones). Prefer builder_workspace='share' for automatic git branch merging.")
            elif shared_parallel_inherit and any(r.get("status") == "completed" for r in wave_results):
                log(f"Running serialized post-wave smoke check for parallel inherit Wave {w_idx}...")
                wave_check = await agent(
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
                harvest_lessons(wave_check, "factory_builder")

            if all(r.get("status") == "completed" for r in wave_results):
                completed_waves.add(w_idx)
                checkpoint["completed_waves"] = sorted(completed_waves)
                save_checkpoint(checkpoint)
                tracker.mark_wave_complete(w_idx, ok=True)
            else:
                tracker.mark_wave_complete(w_idx, ok=False)

        all_waves_ok = all(w["wave_index"] in completed_waves for w in sorted_waves)
        if all_waves_ok:
            save_checkpoint(checkpoint, "phase2_waves")
        else:
            log("[WARN] Not all waves completed cleanly; Phase 2 remains resumable for blocked tasks.")

    # -----------------------------------------------------------------------
    # Phase 3: Parallel Adversarial Review & QA Verification (Stateful Agents)
    # -----------------------------------------------------------------------
    phase("3. Parallel Adversarial Review & QA Verification")
    update_active_run("verifying")
    tracker.write_md("verifying")

    reviewer_nested_note = ""
    if is_nested_git_repo:
        reviewer_nested_note = (
            f"\nInspect product diffs inside '{target_project}' using `git -C \"{target_project}\" status` and "
            f"`git -C \"{target_project}\" diff` (not the parent workspace root)."
        )

    def make_reviewer():
        return agent(
            f"""You are the adversarial read-only Security & Code Reviewer for run {run_id}.
Spec: {spec_path}
Target Project: {target_project}
Stack Profile:
{stack_json}

Keep full memory of every defect you report across remediation turns.
Epistemic Honesty: Every blocking defect must cite exact file, line, and observed evidence; put unverifiable questions in open_questions[]; returning 0 blocking defects is valid when code is sound.
Set approved=true ONLY when zero critical or high blocking defects remain.
Never edit product files. Emit structured lessons[] for recurring/systemic issues.{reviewer_nested_note}""",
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

Verify every AC-1..N with real executed tests/commands. Never fabricate pass results.
When all checks pass and all AC-N are verified, write 'factory/runs/{run_id}/verification-passed.json' and return approved=true.
Emit structured lessons[] for test flakiness, environment quirks, or untestable designs.""",
            role="QA Engineer (Stateful)",
            type_name="factory_qa",
            workspace="inherit",
            model=qa_model,
        )

    async def run_fresh_visual_qa(round_label):
        """Dispatch a fresh read-only subagent for visual inspection free of generator confirmation bias."""
        return await agent(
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
        initial_review_prompt = f"""Perform initial adversarial security, correctness, and spec-fidelity review on '{target_project}' against '{spec_path}'.
Build summary:
{json.dumps(all_build_results, indent=2)}"""

        initial_qa_prompt = f"""Perform full QA verification on '{target_project}' against all AC-1..N in '{spec_path}'.
Run build, lint, typecheck, and full test commands from the stack profile. Add missing integration/regression tests if needed.
Write 'factory/runs/{run_id}/verification-passed.json' if and only if everything passes."""

        phase3_tasks = [
            ("review", reviewer(initial_review_prompt, VERDICT_SCHEMA)),
            ("qa", qa(initial_qa_prompt, VERDICT_SCHEMA)),
        ]
        if visual_qa:
            phase3_tasks.append(("visual_qa", run_fresh_visual_qa("Initial")))

        verdicts = await parallel(phase3_tasks, lambda pair: pair[1])
        review_verdict, qa_verdict = verdicts[0], verdicts[1]
        visual_verdict = (
            verdicts[2]
            if visual_qa
            else {"approved": True, "summary": "Visual QA disabled (visual_qa=False).", "blocking_defects": []}
        )
        harvest_lessons(review_verdict, "factory_reviewer")
        harvest_lessons(qa_verdict, "factory_qa")
        if visual_qa:
            harvest_lessons(visual_verdict, "factory_reviewer")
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

    # -----------------------------------------------------------------------
    # Phase 4: Bounded Autonomous Remediation Loop
    # -----------------------------------------------------------------------
    phase("4. Bounded Autonomous Remediation Loop")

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
            try:
                return await agent(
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
            except Exception as exc:
                return {
                    "scope": grp["scope"],
                    "resolved_defect_ids": [],
                    "changed_files": [],
                    "verification_summary": f"Fix failed: {exc}",
                    "lessons": [],
                }

        fix_results = await parallel(defect_groups, run_fix_safe)
        for fr in fix_results:
            harvest_lessons(fr, "factory_builder")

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
                    f"Remediation Round {fix_round} fixes applied:\n{recheck_payload}{prior_review_ctx}\nRe-verify all previously reported defects and check for regressions.",
                    VERDICT_SCHEMA,
                ),
            ),
            (
                "qa",
                qa(
                    f"Remediation Round {fix_round} fixes applied:\n{recheck_payload}\nRe-run the full verification suite and update 'factory/runs/{run_id}/verification-passed.json' if all checks pass.",
                    VERDICT_SCHEMA,
                ),
            ),
        ]
        if visual_qa and had_visual_defects:
            recheck_tasks.append(("visual_qa", run_fresh_visual_qa(f"Round {fix_round}")))

        verdicts = await parallel(recheck_tasks, lambda pair: pair[1])
        review_verdict, qa_verdict = verdicts[0], verdicts[1]
        if visual_qa and had_visual_defects:
            visual_verdict = verdicts[2]
            harvest_lessons(visual_verdict, "factory_reviewer")
        harvest_lessons(review_verdict, "factory_reviewer")
        harvest_lessons(qa_verdict, "factory_qa")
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

    if reviewer is not None:
        del reviewer
    if qa is not None:
        del qa

    # -----------------------------------------------------------------------
    # Phase 5: Gate 2 Release Packet & Complete Lesson Flush
    # -----------------------------------------------------------------------
    phase("5. Gate 2 Release Packet & Lesson Flush")

    # Pre-flush so factory_release_manager can link to the captured lessons file
    pre_flush_path = flush_lessons()
    all_approved = bool(review_verdict["approved"] and qa_verdict["approved"] and visual_verdict["approved"])

    if resume_run and _phase_done(checkpoint, "phase5_release") and checkpoint.get("release_result"):
        release_result = checkpoint["release_result"]
        log(f"[RESUME] Skipping Phase 5; restored release packet '{release_result.get('packet_path')}'.")
    else:
        release_vcs_note = ""
        if is_nested_git_repo:
            release_vcs_note = (
                f"\n- Nested Git Repo VCS Note: '{target_project}' is a standalone nested repository. "
                f"Gather `git status --short`, `git diff --stat`, branch, and commit range via `git -C \"{target_project}\" ...` "
                f"and document in release-packet.md that Gate 2 branch creation (`factory/{run_id}`), commit, push, and PR creation "
                f"run inside '{target_project}' against its own remote while `factory/` artifacts remain in the parent workspace."
            )

        release_result = await agent(
            f"""Assemble the final handoff artifact for run '{run_id}'.
Spec: {spec_path}
Target Project: {target_project}
All Approved: {all_approved}
Remediation Rounds Used: {fix_round}/{max_fix_rounds}
Review Verdict: {json.dumps(review_verdict, indent=2)}
QA Verdict: {json.dumps(qa_verdict, indent=2)}
Visual QA Verdict: {json.dumps(visual_verdict, indent=2)}
Captured Lessons File: {'factory/lessons/raw/' + run_id + '.jsonl' if pre_flush_path else 'None'}

Instructions:
- If All Approved is True: write 'factory/runs/{run_id}/release-packet.md' following '{release_template_path}' and set readiness='READY_FOR_GATE_2'. Do NOT push or open a PR yet (Gate 2 human approval is required).
- If All Approved is False: write 'factory/runs/{run_id}/escalation-report.md' summarizing remaining blocking defects and set readiness='ESCALATED'.{release_vcs_note}""",
            schema=RELEASE_SCHEMA,
            role="Release Manager: Gate 2 Packet",
            type_name="factory_release_manager",
            workspace="inherit",
            model=release_model,
        )
        harvest_lessons(release_result, "factory_release_manager")
        checkpoint["release_result"] = release_result
        save_checkpoint(checkpoint, "phase5_release")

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
    has_critical_lesson = any(l.get("severity") == "critical" for l in collected_lessons)
    total_raw = count_raw_lessons()
    retro_result = None

    if has_critical_lesson or total_raw >= auto_retro_threshold:
        trigger_reason = "critical_lesson" if has_critical_lesson else f"raw_threshold ({total_raw} >= {auto_retro_threshold})"
        log(f"Kaizen retrospective triggered ({trigger_reason}). Running Process Improver...")
        retro_result = await agent(
            f"""Run a Kaizen retrospective over 'factory/lessons/raw/' triggered by '{trigger_reason}' after run '{run_id}'.

Instructions:
1. Read all *.jsonl and *.json files in 'factory/lessons/raw/' (ignore .gitkeep).
2. Cluster lessons by scope (project vs process), category, tags, and root_cause.
3. Promote ONLY patterns seen >= 2 times OR 1x with severity == 'critical'. Mark one-offs for archival.
4. Run '{rules_budget_script}' and '{validate_skills_script}'.
5. Write a gated Promotion Proposal to 'factory/proposals/retro-{run_id}.md' using '{proposal_template_path}'.
6. NEVER modify '{plugin_root_str}' or AGENTS.md directly — wait for human Retro Gate approval.""",
            schema=RETRO_SCHEMA,
            role="Process Improver: Retro Proposal",
            type_name="factory_process_improver",
            workspace="inherit",
            model=retro_model,
        )
        log(f"Generated Kaizen Promotion Proposal: {retro_result['proposal_path']}")
    else:
        log(f"Kaizen threshold not reached ({total_raw}/{auto_retro_threshold} raw lessons, critical={has_critical_lesson}).")

    save_checkpoint(checkpoint, "phase6_retro")

    summary = {
        "run_id": run_id,
        "resumed": resume_run,
        "spec_path": spec_path,
        "target_project": target_project,
        "nested_git_repo": is_nested_git_repo,
        "builder_workspace": builder_workspace,
        "readiness": release_result["readiness"],
        "packet_path": release_result["packet_path"],
        "progress_path": f"factory/runs/{run_id}/progress.md",
        "remediation_rounds": fix_round,
        "lessons_captured": len(collected_lessons),
        "raw_lessons_total": total_raw,
        "retro_proposal": retro_result["proposal_path"] if retro_result else None,
        "models": models_config,
    }
    print(json.dumps(summary, indent=2))
finally:
    if tracker is not None:
        try:
            tracker.write_md(final_run_status)
        except Exception:
            pass
    flushed = flush_lessons()
    if flushed and final_run_status == "failed":
        log(f"Flushed {len(collected_lessons)} partial lesson(s) to {flushed} before exiting.")
    update_active_run(final_run_status)
