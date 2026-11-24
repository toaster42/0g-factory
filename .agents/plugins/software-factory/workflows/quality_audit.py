"""Software Factory — Read-Only Parallel Codebase Quality & Security Audit (run_workflow).

Args:
    target_project (str, required): Target project directory (e.g. "projects/my-app").
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    max_modules (int, optional): Maximum module partitions to fan out (default: 8).
"""

import datetime
import json
from pathlib import Path

target_project = args.get("target_project")
run_id = args.get("run_id") or f"AUDIT-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
max_modules = int(args.get("max_modules", 8))

if not target_project:
    raise ValueError("'target_project' must be provided in Args.")

workspace_root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
run_dir = workspace_root / "factory" / "runs" / run_id
run_dir.mkdir(parents=True, exist_ok=True)

DISCOVERY_SCHEMA = {
    "type": "object",
    "required": ["stack_profile", "modules"],
    "properties": {
        "stack_profile": {"type": "object"},
        "modules": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "paths"],
                "properties": {
                    "name": {"type": "string"},
                    "paths": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
}

MODULE_AUDIT_SCHEMA = {
    "type": "object",
    "required": ["module", "findings"],
    "properties": {
        "module": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["severity", "category", "file", "summary", "recommendation"],
                "properties": {
                    "severity": {"type": "string", "enum": ["critical", "high", "medium", "low"]},
                    "category": {"type": "string", "enum": ["security", "correctness", "testing", "architecture", "tooling"]},
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "summary": {"type": "string"},
                    "recommendation": {"type": "string"},
                },
            },
        },
    },
}

REPORT_SCHEMA = {
    "type": "object",
    "required": ["report_path", "critical_count", "high_count", "summary"],
    "properties": {
        "report_path": {"type": "string"},
        "critical_count": {"type": "integer"},
        "high_count": {"type": "integer"},
        "summary": {"type": "string"},
    },
}

# Phase 1: Discover Modules
phase("1. Stack & Module Discovery")
discovery = await agent(
    f"""Inspect '{target_project}' (read-only):
1. Run '.agents/plugins/software-factory/skills/factory-stack-detect/scripts/detect_stack.ps1 -TargetPath "{target_project}"'.
2. Partition the codebase into at most {max_modules} logical modules/directories for parallel auditing.""",
    schema=DISCOVERY_SCHEMA,
    role="Discover Modules",
    type_name="factory_architect",
    workspace="inherit",
)
modules = discovery.get("modules", [])[:max_modules]
log(f"Discovered {len(modules)} module(s) in {target_project}.")

if not modules:
    log(f"No auditable modules found under '{target_project}'. Stopping early.")
    print(json.dumps({
        "report_path": None,
        "critical_count": 0,
        "high_count": 0,
        "summary": f"No auditable modules discovered under '{target_project}'.",
    }, indent=2))
else:
    # Phase 2: Parallel Read-Only Module Audit (Flash tier for cost-effective fan-out)
    phase("2. Parallel Security & Quality Fan-Out")
    module_audits = await parallel(
        modules,
        lambda m: agent(
            f"""Perform a read-only security, correctness, test-gap, and maintainability audit on module '{m['name']}'.
Paths: {json.dumps(m['paths'])}
Check for hardcoded secrets, injection/path traversal, unhandled errors, missing tests, and architectural coupling.
Cite exact file paths and line numbers.""",
            schema=MODULE_AUDIT_SCHEMA,
            role=f"Audit: {m['name']}",
            type_name="factory_reviewer",
            workspace="inherit",
            model="flash",
        ),
    )

    # Phase 3: Aggregate Master Audit Report
    phase("3. Compile Master Audit Report")
    report = await agent(
        f"""Aggregate all module audit findings for '{target_project}' into a prioritized Markdown report at 'factory/runs/{run_id}/audit-report.md'.
Group findings by severity (critical -> high -> medium -> low), include clickable file links, and recommend top follow-up specs.

Raw module audits:
{json.dumps(module_audits, indent=2)}""",
        schema=REPORT_SCHEMA,
        role="Compile Audit Report",
        type_name="factory_architect",
        workspace="inherit",
    )

    log(f"Audit report saved to {report['report_path']} (critical={report['critical_count']}, high={report['high_count']})")
    print(json.dumps(report, indent=2))
