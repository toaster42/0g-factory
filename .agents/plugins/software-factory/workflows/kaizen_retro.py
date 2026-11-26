"""Software Factory — Kaizen Retrospective Pattern Mining & Proposal Workflow (run_workflow).

Reads all unclustered lessons in factory/lessons/raw/ (*.jsonl and *.json),
separates project-scoped vs process-scoped lessons, mines qualifying patterns
(>= 2 occurrences OR 1x critical), checks AGENTS.md rules budgets, and emits
a human-gated Promotion Proposal in factory/proposals/retro-<id>.md.

Never edits .agents/plugins/software-factory/ or AGENTS.md directly.

Args:
    retro_id (str, optional): Custom proposal ID (default: UTC timestamp).
    min_occurrences (int, optional): Minimum count to promote non-critical patterns (default: 2).
    include_global_lessons (bool, optional): Also ingest global process lessons from ~/.gemini/config/plugin-data/software-factory/lessons/raw/ (default: True).
    plugin_root (str, optional): Explicit software-factory plugin directory (auto-resolved if omitted).
    cluster_model (str, optional): Model tier for parallel scope clustering (default: "flash").
    proposal_model (str, optional): Model tier for final diff authoring & budget verification (default: "pro").
"""

import datetime
import json
import os
from pathlib import Path

VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}


def resolve_model(arg_name, default_tier):
    val = str(args.get(arg_name, default_tier))
    if val not in VALID_MODELS:
        raise ValueError(f"Invalid {arg_name}='{val}'. Must be one of: {sorted(VALID_MODELS)}")
    return val


retro_id = args.get("retro_id") or datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
min_occurrences = int(args.get("min_occurrences", 2))
include_global_lessons = bool(args.get("include_global_lessons", True))
cluster_model = resolve_model("cluster_model", "flash")
proposal_model = resolve_model("proposal_model", "pro")
models_config = {"cluster": cluster_model, "proposal": proposal_model}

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
plugin_root_str = plugin_root.as_posix()
rules_budget_script = (plugin_root / "skills" / "retro-synthesizer" / "scripts" / "check_rules_budget.ps1").as_posix()
validate_skills_script = (plugin_root / "skills" / "retro-synthesizer" / "scripts" / "validate_skills.ps1").as_posix()
ws_tpl = workspace_root / "factory" / "templates" / "promotion-proposal.template.md"
proposal_template_path = ws_tpl.as_posix() if ws_tpl.is_file() else (plugin_root / "templates" / "promotion-proposal.template.md").as_posix()

raw_dir = workspace_root / "factory" / "lessons" / "raw"
global_plugin_data = Path(os.environ.get("PLUGIN_DATA") or (Path.home() / ".gemini" / "config" / "plugin-data" / "software-factory"))
global_raw_dir = global_plugin_data / "lessons" / "raw"
proposals_dir = workspace_root / "factory" / "proposals"
proposals_dir.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Phase 1: Ingest & Partition Raw Lessons (Deterministic Python)
# ---------------------------------------------------------------------------
phase("1. Ingest & Deduplicate Raw Lessons")

raw_lessons = []
seen_ids = set()
scan_dirs = [raw_dir]
if include_global_lessons and global_raw_dir.exists() and global_raw_dir.resolve() != raw_dir.resolve():
    scan_dirs.append(global_raw_dir)

for cur_dir in scan_dirs:
    if not cur_dir.exists():
        continue
    for path in sorted(cur_dir.iterdir()):
        if not path.is_file() or path.name == ".gitkeep":
            continue
        if path.suffix == ".json":
            try:
                obj = json.loads(path.read_text(encoding="utf-8"))
                lid = obj.get("id") or path.stem
                if lid not in seen_ids:
                    seen_ids.add(lid)
                    obj["_source_file"] = str(path)
                    raw_lessons.append(obj)
            except Exception as exc:
                log(f"Skipping malformed lesson file {path.name}: {exc}")
        elif path.suffix == ".jsonl":
            for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                    lid = obj.get("id") or f"{path.stem}-{idx}"
                    if lid not in seen_ids:
                        seen_ids.add(lid)
                        obj["_source_file"] = f"{path}:{idx}"
                        raw_lessons.append(obj)
                except Exception as exc:
                    log(f"Skipping malformed line {idx} in {path.name}: {exc}")

if not raw_lessons:
    log("No raw lessons found in factory/lessons/raw/. Nothing to synthesize.")
    print(json.dumps({"status": "empty", "raw_lessons_reviewed": 0, "proposal_path": None}, indent=2))
else:
    # Partition by scope so project quirks never bleed into global process rules
    buckets = {}
    for l in raw_lessons:
        scope = l.get("scope", "process")
        if scope == "project":
            proj = l.get("project") or "unknown-project"
            key = f"project::{proj}"
        else:
            key = "process::software-factory"
        buckets.setdefault(key, []).append(l)

    log(f"Loaded {len(raw_lessons)} unique raw lesson(s) across {len(buckets)} scope bucket(s).")

    CLUSTER_SCHEMA = {
        "type": "object",
        "required": ["bucket", "qualifying_patterns", "archive_candidates"],
        "properties": {
            "bucket": {"type": "string"},
            "qualifying_patterns": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "pattern_id",
                        "scope",
                        "category",
                        "occurrences",
                        "max_severity",
                        "lesson_ids",
                        "root_cause_summary",
                        "export_target",
                        "target_file",
                        "proposed_change_summary",
                    ],
                    "properties": {
                        "pattern_id": {"type": "string"},
                        "scope": {"type": "string", "enum": ["project", "process"]},
                        "category": {"type": "string"},
                        "occurrences": {"type": "integer"},
                        "max_severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                        "lesson_ids": {"type": "array", "items": {"type": "string"}},
                        "root_cause_summary": {"type": "string"},
                        "export_target": {
                            "type": "string",
                            "enum": ["rules_agents_md", "skill_md", "hook_guard", "agent_or_workflow"],
                        },
                        "target_file": {"type": "string"},
                        "proposed_change_summary": {"type": "string"},
                    },
                },
            },
            "archive_candidates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["lesson_id", "reason"],
                    "properties": {
                        "lesson_id": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                },
            },
        },
    }

    PROPOSAL_SCHEMA = {
        "type": "object",
        "required": [
            "proposal_path",
            "qualifying_count",
            "archive_count",
            "rules_budget_status",
            "skill_lint_status",
            "summary",
        ],
        "properties": {
            "proposal_path": {"type": "string"},
            "qualifying_count": {"type": "integer"},
            "archive_count": {"type": "integer"},
            "rules_budget_status": {"type": "string", "enum": ["PASS", "FAIL", "DEMOTED_TO_SKILL"]},
            "skill_lint_status": {"type": "string", "enum": ["PASS", "WARN", "FAIL"]},
            "summary": {"type": "string"},
        },
    }

    # -----------------------------------------------------------------------
    # Phase 2: Parallel Scope Synthesis
    # -----------------------------------------------------------------------
    phase("2. Parallel Scope Pattern Clustering")
    log(f"Model routing: {json.dumps(models_config)}")
    bucket_items = [{"bucket": k, "lessons": v} for k, v in buckets.items()]

    synthesized = await parallel(
        bucket_items,
        lambda b: agent(
            f"""Cluster and evaluate raw Kaizen lessons for scope bucket '{b['bucket']}'.

Promotion Thresholds (STRICT):
- Promote ONLY patterns seen >= {min_occurrences} times across lessons, OR seen 1x with severity == 'critical'.
- Put all other single low/medium/high one-off lessons into archive_candidates.
- Annotated Success/Failure Distillation: Preserve each lesson's 'outcome' ('failure' vs 'verified_fix' / 'verified_procedure'). Pair failures with verified winning commands/patterns (targeting ~3:2 success-to-failure evidence where available) and clearly flag any recommendation lacking verified evidence.
- Procedural Anchoring & Anti-Blank-Page Rule: Distill skill changes into compact ordered commands, flags, pitfall warnings, and validation checks — never verbose factual essays or speculative ungrounded skills.

Primitive Routing Rules:
- Hard invariant / short 'never do X' -> export_target='rules_agents_md' (project AGENTS.md for project scope; {plugin_root_str}/rules/AGENTS.md for process scope)
- Multi-step fix, stack quirk, playbook -> export_target='skill_md'
- Deterministic check or safety guard -> export_target='hook_guard'
- Role handoff, tool allowlist, or workflow schema gap -> export_target='agent_or_workflow'

Lessons in this bucket:
{json.dumps(b['lessons'], indent=2)}""",
            schema=CLUSTER_SCHEMA,
            role=f"Synthesize: {b['bucket']}",
            type_name="factory_process_improver",
            workspace="inherit",
            model=cluster_model,
        ),
    )

    # -----------------------------------------------------------------------
    # Phase 3: Rules Budget Verification & Gated Promotion Proposal
    # -----------------------------------------------------------------------
    phase("3. Rules Budget Check & Promotion Proposal")
    proposal_rel_path = f"factory/proposals/retro-{retro_id}.md"

    proposal = await agent(
        f"""Compile the final human-gated Kaizen Promotion Proposal at '{proposal_rel_path}'.

Strict Constraints:
- Do NOT edit '{plugin_root_str}' or any AGENTS.md file directly.
- Run '{rules_budget_script}' to get real current byte/token counts for every AGENTS.md.
- Run '{validate_skills_script}' to verify current skill token budgets, routing metadata, links, and catalog size; record skill_lint_status.
- If any proposed AGENTS.md edit would exceed 24,000 bytes or push aggregate rules tokens over 20,000, demote that change to a Skill and set rules_budget_status='DEMOTED_TO_SKILL'.
- Enforce procedural anchoring (ordered steps, exact verified commands/flags, pitfall warnings, validation checks) and Anti-Blank-Page discipline (every skill diff must cite supporting lesson IDs from real runs).
- Read the actual target files before drafting exact unified diffs so every diff applies cleanly.
- Follow '{proposal_template_path}' and set Status to 'pending_review'.

Total Raw Lessons Reviewed: {len(raw_lessons)}
Synthesized Scope Results:
{json.dumps(synthesized, indent=2)}""",
        schema=PROPOSAL_SCHEMA,
        role="Author Promotion Proposal",
        type_name="factory_process_improver",
        workspace="inherit",
        model=proposal_model,
    )

    proposal_out = dict(proposal)
    proposal_out["models"] = models_config
    log(
        f"Created {proposal['proposal_path']} "
        f"(patterns={proposal['qualifying_count']}, archive={proposal['archive_count']}, budget={proposal['rules_budget_status']})"
    )
    print(json.dumps(proposal_out, indent=2))
