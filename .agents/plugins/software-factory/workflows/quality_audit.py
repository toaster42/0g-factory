"""Software Factory — Read-Only Parallel Codebase Quality & Security Audit (run_workflow).

Args:
    target_project (str, optional): Target project directory ("." for workspace root, or an optional workspace subdirectory; default: ".").
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    plugin_root (str, optional): Explicit software-factory plugin directory (auto-resolved if omitted).
    max_modules (int, optional): Maximum module partitions to fan out (default: 8).
    build_context_dossier (str, optional): "auto" (default: build DOSSIER.md when >= 3 modules),
        "always", or "never".
    discovery_model (str, optional): Model tier for module discovery (default: "flash").
    dossier_model (str, optional): Model tier for Phase 1.5 context dossier (default: "flash").
    audit_model (str, optional): Model tier for parallel module audits (default: "flash").
    report_model (str, optional): Model tier for master report synthesis (default: "pro").
"""

import datetime
import json
from pathlib import Path

VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}
VALID_DOSSIER_MODES = {"auto", "always", "never"}


def resolve_model(arg_name, default_tier):
    val = str(args.get(arg_name, default_tier))
    if val not in VALID_MODELS:
        raise ValueError(f"Invalid {arg_name}='{val}'. Must be one of: {sorted(VALID_MODELS)}")
    return val


target_project = str(args.get("target_project") or ".").strip() or "."
run_id = args.get("run_id") or f"AUDIT-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
max_modules = int(args.get("max_modules", 8))
build_context_dossier = str(args.get("build_context_dossier", "auto")).lower()
if build_context_dossier not in VALID_DOSSIER_MODES:
    raise ValueError(f"Invalid build_context_dossier='{build_context_dossier}'. Must be one of: {sorted(VALID_DOSSIER_MODES)}")

discovery_model = resolve_model("discovery_model", "flash")
dossier_model = resolve_model("dossier_model", "flash")
audit_model = resolve_model("audit_model", "flash")
report_model = resolve_model("report_model", "pro")
models_config = {"discovery": discovery_model, "dossier": dossier_model, "audit": audit_model, "report": report_model}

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

DOSSIER_SCHEMA = {
    "type": "object",
    "required": ["dossier_path", "trust_boundaries", "summary"],
    "properties": {
        "dossier_path": {"type": "string"},
        "trust_boundaries": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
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
                    "evidence": {"type": "string"},
                    "summary": {"type": "string"},
                    "recommendation": {"type": "string"},
                },
            },
        },
        "open_questions": {"type": "array", "items": {"type": "string"}},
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
log(f"Model routing: {json.dumps(models_config)}")
discovery = await agent(
    f"""Inspect '{target_project}' (read-only):
1. Run 'powershell -NoProfile -ExecutionPolicy Bypass -File "{detect_stack_script}" -TargetPath "{target_project}"'.
2. Partition the codebase into at most {max_modules} logical modules/directories for parallel auditing.""",
    schema=DISCOVERY_SCHEMA,
    role="Discover Modules",
    type_name="factory_architect",
    workspace="inherit",
    model=discovery_model,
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
        "models": models_config,
    }, indent=2))
else:
    # Phase 1.5: Optional Context Dossier (Build Understanding Only, Zero Verdicts)
    dossier_rel_path = None
    should_build_dossier = (
        build_context_dossier == "always"
        or (build_context_dossier == "auto" and len(modules) >= 3)
    )
    if should_build_dossier:
        phase("1.5. Audit Context Dossier (No Verdicts)")
        dossier_rel_path = f"factory/runs/{run_id}/audit-context/DOSSIER.md"
        (run_dir / "audit-context").mkdir(parents=True, exist_ok=True)
        dossier_res = await agent(
            f"""Build a concise architectural context dossier for '{target_project}' and write it to '{dossier_rel_path}'.
STRICT PHASE BOUNDARY: Build understanding ONLY — do NOT name vulnerabilities, rate severity, or suggest fixes yet.

Modules:
{json.dumps(modules, indent=2)}

Include:
1. Entry points, trust boundaries, and external inputs.
2. Core data flows, state ownership, and persistence/network boundaries.
3. Existing invariants or conflicting assumptions (quote both sources if any disagree).""",
            schema=DOSSIER_SCHEMA,
            role="Context Dossier (No Verdicts)",
            type_name="factory_architect",
            workspace="inherit",
            model=dossier_model,
        )
        log(f"Context dossier written to {dossier_res['dossier_path']} ({len(dossier_res.get('trust_boundaries', []))} trust boundaries).")
    else:
        log(f"Skipping Context Dossier (mode={build_context_dossier}, modules={len(modules)} < 3).")

    dossier_hint = (
        f"\nRead the shared architectural dossier at '{dossier_rel_path}' first before auditing."
        if dossier_rel_path
        else ""
    )

    # Phase 2: Parallel Read-Only Module Audit (Flash tier for cost-effective fan-out)
    phase("2. Parallel Security & Quality Fan-Out")
    module_audits = await parallel(
        modules,
        lambda m: agent(
            f"""Perform a read-only security, correctness, test-gap, and maintainability audit on module '{m['name']}'.
Paths: {json.dumps(m['paths'])}{dossier_hint}

Instructions:
1. If relevant read-only static analyzers are already installed on PATH (e.g. ruff, bandit, semgrep, gosec, cargo clippy, eslint), you may run them read-only against these paths.
2. Check for hardcoded secrets, injection/path traversal, unhandled errors, missing tests, and architectural coupling.
3. Epistemic Honesty (STRICT):
   - Every finding MUST cite exact file, line, and observed evidence.
   - Put unverifiable suspicions in open_questions[], never in findings[].
   - Returning findings=[] (nothing found) is valid when code is sound; never invent speculative nits.""",
            schema=MODULE_AUDIT_SCHEMA,
            role=f"Audit: {m['name']}",
            type_name="factory_reviewer",
            workspace="inherit",
            model=audit_model,
        ),
    )

    # Phase 3: Aggregate Master Audit Report
    phase("3. Compile Master Audit Report")
    report = await agent(
        f"""Aggregate all module audit findings for '{target_project}' into a prioritized Markdown report at 'factory/runs/{run_id}/audit-report.md'.
Group findings by severity (critical -> high -> medium -> low), preserve any open_questions[] verbatim in a dedicated section, include clickable file links, and recommend top follow-up specs.

Context Dossier: {dossier_rel_path or 'Skipped'}
Raw module audits:
{json.dumps(module_audits, indent=2)}""",
        schema=REPORT_SCHEMA,
        role="Compile Audit Report",
        type_name="factory_architect",
        workspace="inherit",
        model=report_model,
    )

    report_out = dict(report)
    report_out["dossier_path"] = dossier_rel_path
    report_out["models"] = models_config
    log(f"Audit report saved to {report['report_path']} (critical={report['critical_count']}, high={report['high_count']})")
    print(json.dumps(report_out, indent=2))
