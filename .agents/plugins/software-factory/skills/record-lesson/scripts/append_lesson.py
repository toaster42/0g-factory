#!/usr/bin/env python3
import argparse
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path


MODEL_TIER_CHOICES = ("flash_lite", "flash", "pro", "inherit", "unknown")


def main():
    p = argparse.ArgumentParser(description="Append a structured Kaizen lesson JSON file.")
    p.add_argument("--agent-role", "-AgentRole", required=True)
    p.add_argument("--scope", "-Scope", required=True, choices=["project", "process"])
    p.add_argument("--category", "-Category", required=True, choices=["tooling", "architecture", "testing", "security", "workflow"])
    p.add_argument("--severity", "-Severity", required=True, choices=["low", "medium", "high", "critical"])
    p.add_argument("--symptom", "-Symptom", required=True)
    p.add_argument("--root-cause", "-RootCause", required=True)
    p.add_argument("--recommendation", "-Recommendation", required=True)
    p.add_argument("--tags", "-Tags", required=True)
    p.add_argument("--outcome", "-Outcome", default="failure", choices=["failure", "verified_fix", "verified_procedure"])
    p.add_argument("--verified-pattern", "-VerifiedPattern", default="")
    p.add_argument("--evidence-ref", "-EvidenceRef", default="")
    p.add_argument("--project", "-Project", default="")
    p.add_argument("--run-id", "-RunId", default="")
    p.add_argument("--model-tier", "-ModelTier", default="")
    p.add_argument("--trace-ref", "-TraceRef", default="")
    p.add_argument("--slug", "-Slug", default="")
    p.add_argument("--workspace-root", "-WorkspaceRoot", default="")
    p.add_argument("--global-ledger", "-GlobalLedger", action="store_true")
    args = p.parse_args()

    model_tier = args.model_tier.strip()
    if model_tier and model_tier not in MODEL_TIER_CHOICES:
        p.error(f"invalid --model-tier '{model_tier}': must be one of {', '.join(MODEL_TIER_CHOICES)}")
    trace_ref = args.trace_ref.strip()

    ws = Path(args.workspace_root).resolve() if args.workspace_root and Path(args.workspace_root).exists() else Path.cwd().resolve()
    project = args.project.strip()
    if args.scope == "project" and not project:
        project = "."

    tag_list = []
    for raw_tag in args.tags.split(","):
        t = raw_tag.strip().lower()
        if t and t not in tag_list:
            tag_list.append(t)
    if not tag_list:
        raise ValueError("At least one non-empty tag is required in --tags.")

    now_utc = datetime.now(timezone.utc)
    date_compact = now_utc.strftime("%Y%m%d")
    time_compact = now_utc.strftime("%Y%m%d-%H%M%S")
    rand_hex = uuid.uuid4().hex[:6]

    raw_slug = args.slug if args.slug else f"{args.category}-{tag_list[0]}"
    slug = re.sub(r"[^a-z0-9\-]+", "-", raw_slug.lower()).strip("-") or "lesson"
    lesson_id = f"L-{date_compact}-{rand_hex}"

    lesson_obj = {
        "id": lesson_id,
        "agent_role": args.agent_role.strip(),
        "scope": args.scope,
        "category": args.category,
        "severity": args.severity,
        "outcome": args.outcome,
        "symptom": args.symptom.strip(),
        "root_cause": args.root_cause.strip(),
        "recommendation": args.recommendation.strip(),
        "tags": tag_list,
        "created_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if args.verified_pattern.strip():
        lesson_obj["verified_pattern"] = args.verified_pattern.strip()
    if args.evidence_ref.strip():
        lesson_obj["evidence_ref"] = args.evidence_ref.strip()
    if project:
        lesson_obj["project"] = project
    if args.run_id.strip():
        lesson_obj["run_id"] = args.run_id.strip()
    if model_tier:
        lesson_obj["model_tier"] = model_tier
    if trace_ref:
        lesson_obj["trace_ref"] = trace_ref

    has_workspace_factory = (ws / "factory").exists()
    if args.global_ledger or (args.scope == "process" and not has_workspace_factory):
        plugin_data = os.environ.get("PLUGIN_DATA", "").strip()
        global_base = Path(plugin_data) if plugin_data else Path.home() / ".gemini" / "config" / "plugin-data" / "software-factory"
        out_dir = global_base / "lessons" / "raw"
    else:
        out_dir = ws / "factory" / "lessons" / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)

    out_path = out_dir / f"{time_compact}-{rand_hex}-{slug}.json"
    out_path.write_text(json.dumps(lesson_obj, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"status": "recorded", "id": lesson_id, "path": str(out_path)}, separators=(",", ":")))


if __name__ == "__main__":
    main()
