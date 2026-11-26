"""Software Factory — Three-Question Skill Evaluation Harness (run_workflow).

Validates skills as versioned, tested software artifacts across three empirical questions:
  0. Static Packaging, Rules Budget & Supply-Chain Gate (always runs deterministically)
  1. Was it selected? (Trigger precision & recall on train/val queries, N trials/query)
  2. Did it follow through? (Activation telemetry & dead-skill audit from factory/runs/audit.jsonl)
  3. Did it beat baseline? (Optional paired with_skill vs. baseline A/B benchmark)

Args:
    mode (str, optional): "static" (default), "triggers", "audit", "paired", or "full".
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    plugin_root (str, optional): Explicit software-factory plugin directory (auto-resolved if omitted).
    suite_path (str, optional): Path to trigger-suite.json (checks workspace path first, then plugin evals/trigger-suite.json).
    split (str, optional): Query split for trigger eval: "val" (default), "train", or "all".
    trials (int, optional): Trials per trigger query to account for nondeterminism (default: 3).
    target_skills (list[str], optional): Subset of skill names to evaluate (default: all in suite).
    router_model (str, optional): Model tier for trigger routing evaluation (default: "flash").
    paired_tasks (list[dict], optional): For mode="paired", list of
        {"id": str, "skill": str, "prompt": str, "assertion_command": str}.
    eval_model (str, optional): Model tier for paired A/B execution (default: "flash").
"""

import datetime
import json
import re
import subprocess
from pathlib import Path

VALID_MODES = {"static", "triggers", "audit", "paired", "full"}
VALID_SPLITS = {"train", "val", "all"}
VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}


def resolve_model(arg_name, default_tier):
    val = str(args.get(arg_name, default_tier))
    if val not in VALID_MODELS:
        raise ValueError(f"Invalid {arg_name}='{val}'. Must be one of: {sorted(VALID_MODELS)}")
    return val


mode = str(args.get("mode", "static")).lower()
if mode not in VALID_MODES:
    raise ValueError(f"Invalid mode='{mode}'. Must be one of: {sorted(VALID_MODES)}")

split = str(args.get("split", "val")).lower()
if split not in VALID_SPLITS:
    raise ValueError(f"Invalid split='{split}'. Must be one of: {sorted(VALID_SPLITS)}")

trials = max(1, int(args.get("trials", 3)))
run_id = args.get("run_id") or f"EVAL-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
suite_rel = str(args.get("suite_path", "factory/evals/skills/trigger-suite.json"))
target_skills = args.get("target_skills") or []
paired_tasks = args.get("paired_tasks") or []
router_model = resolve_model("router_model", "flash")
eval_model = resolve_model("eval_model", "flash")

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
skills_root = plugin_root / "skills"
run_dir = workspace_root / "factory" / "runs" / run_id
run_dir.mkdir(parents=True, exist_ok=True)


def run_ps_json(script_path, extra_args=None):
    cmd = ["powershell", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)]
    if extra_args:
        cmd.extend(extra_args)
    proc = subprocess.run(cmd, cwd=str(workspace_root), capture_output=True, text=True, timeout=60)
    parsed = None
    try:
        parsed = json.loads(proc.stdout)
    except Exception:
        parsed = {"raw_stdout": proc.stdout.strip(), "raw_stderr": proc.stderr.strip()}
    return {"exit_code": proc.returncode, "result": parsed}


def load_skill_catalog():
    catalog = {}
    for sdir in sorted(skills_root.iterdir()):
        sm = sdir / "SKILL.md"
        if not sdir.is_dir() or not sm.is_file():
            continue
        raw = sm.read_text(encoding="utf-8")
        m = re.match(r"(?s)\A---\r?\n(.*?)\r?\n---", raw)
        desc = ""
        if m:
            fm = m.group(1)
            lines = fm.splitlines()
            for idx, line in enumerate(lines):
                dm = re.match(r"^\s*description\s*:\s*(.*)$", line)
                if dm:
                    rest = dm.group(1).strip()
                    if rest in (">-", ">", "|-", "|"):
                        parts = []
                        for nxt in lines[idx + 1 :]:
                            if re.match(r"^\s+\S", nxt) or not nxt.strip():
                                if nxt.strip():
                                    parts.append(nxt.strip())
                            else:
                                break
                        desc = " ".join(parts).strip()
                    else:
                        desc = rest.strip('"').strip("'")
                    break
        catalog[sdir.name] = desc
    return catalog


report = {
    "run_id": run_id,
    "mode": mode,
    "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "static_gate": {},
    "trigger_eval": None,
    "telemetry_audit": None,
    "paired_eval": None,
}

# ---------------------------------------------------------------------------
# Phase 0: Deterministic Static Packaging, Rules Budget & Supply-Chain Gate
# ---------------------------------------------------------------------------
phase("0. Static Packaging, Rules Budget & Supply-Chain Gate")
validate_script = skills_root / "retro-synthesizer" / "scripts" / "validate_skills.ps1"
budget_script = skills_root / "retro-synthesizer" / "scripts" / "check_rules_budget.ps1"
audit_script = skills_root / "factory-qa-gate" / "scripts" / "audit_skill_package.ps1"

report["static_gate"]["validate_skills"] = run_ps_json(validate_script)
report["static_gate"]["rules_budget"] = run_ps_json(budget_script)
if audit_script.is_file():
    report["static_gate"]["supply_chain_audit"] = run_ps_json(audit_script, ["-TargetPath", str(skills_root)])

static_ok = (
    report["static_gate"]["validate_skills"]["exit_code"] == 0
    and report["static_gate"]["rules_budget"]["exit_code"] == 0
    and (
        "supply_chain_audit" not in report["static_gate"]
        or report["static_gate"]["supply_chain_audit"]["exit_code"] == 0
    )
)
report["static_gate"]["passed"] = static_ok
log(f"Static gate passed={static_ok}")

catalog = load_skill_catalog()

# ---------------------------------------------------------------------------
# Phase 1: Q1 — Trigger Precision & Recall (mode: triggers | full)
# ---------------------------------------------------------------------------
if mode in ("triggers", "full"):
    phase("1. Q1 Trigger Precision & Recall")
    suite_file = workspace_root / suite_rel
    if not suite_file.is_file():
        bundled_suite = plugin_root / "evals" / "trigger-suite.json"
        if bundled_suite.is_file():
            suite_file = bundled_suite
    if not suite_file.is_file():
        raise FileNotFoundError(f"Trigger suite not found at '{workspace_root / suite_rel}' or '{plugin_root / 'evals' / 'trigger-suite.json'}'")
    suite_data = json.loads(suite_file.read_text(encoding="utf-8"))
    skills_to_eval = target_skills or sorted(suite_data.get("skills", {}).keys())

    catalog_text = "\n".join(f"- {name}: {desc}" for name, desc in sorted(catalog.items()))
    ROUTER_SCHEMA = {
        "type": "object",
        "required": ["decisions"],
        "properties": {
            "decisions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id", "selected_skill"],
                    "properties": {
                        "id": {"type": "string"},
                        "selected_skill": {"type": "string"},
                    },
                },
            }
        },
    }

    per_skill_metrics = {}
    collisions = []

    for sname in skills_to_eval:
        raw_queries = suite_data.get("skills", {}).get(sname, [])
        queries = [q for q in raw_queries if split == "all" or q.get("split") == split]
        if not queries:
            continue

        trial_indices = list(range(1, trials + 1))

        async def run_trial(t_idx, _queries=queries, _sname=sname):
            q_payload = json.dumps([{"id": q["id"], "query": q["query"]} for q in _queries], indent=2)
            return await agent(
                f"""You are a strict Antigravity skill router (Trial {t_idx}).
Given ONLY the skill names and descriptions below, choose the single best matching skill name for each user query — or return "NONE" if no skill should activate.
Do NOT read any files; decide solely from the catalog metadata.

Skill Catalog:
{catalog_text}

Queries:
{q_payload}""",
                schema=ROUTER_SCHEMA,
                role=f"Route {_sname} T{t_idx}",
                type_name="self",
                workspace="inherit",
                model=router_model,
            )

        trial_results = await parallel(trial_indices, run_trial)
        tp = fp = tn = fn = 0
        q_lookup = {q["id"]: q for q in queries}
        for tres in trial_results:
            for dec in tres.get("decisions", []):
                qid = dec.get("id")
                sel = str(dec.get("selected_skill", "NONE")).strip()
                q = q_lookup.get(qid)
                if not q:
                    continue
                expected = bool(q["should_trigger"])
                matched = sel == sname
                if expected and matched:
                    tp += 1
                elif expected and not matched:
                    fn += 1
                    if sel and sel != "NONE":
                        collisions.append({"expected": sname, "selected": sel, "query_id": qid})
                elif (not expected) and matched:
                    fp += 1
                    collisions.append({"expected": "NOT_" + sname, "selected": sel, "query_id": qid})
                else:
                    tn += 1

        precision = round(tp / (tp + fp), 4) if (tp + fp) else 1.0
        recall = round(tp / (tp + fn), 4) if (tp + fn) else 1.0
        f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0
        per_skill_metrics[sname] = {
            "queries": len(queries),
            "trials": trials,
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
        log(f"  {sname}: P={precision:.2f} R={recall:.2f} F1={f1:.2f} (TP={tp} FP={fp} FN={fn})")

    report["trigger_eval"] = {
        "split": split,
        "trials": trials,
        "metrics": per_skill_metrics,
        "collisions": collisions[:50],
    }

# ---------------------------------------------------------------------------
# Phase 2: Q2 — Activation Telemetry & Dead-Skill Audit (mode: audit | full)
# ---------------------------------------------------------------------------
if mode in ("audit", "full"):
    phase("2. Q2 Activation Telemetry & Dead-Skill Audit")
    audit_file = workspace_root / "factory" / "runs" / "audit.jsonl"
    load_counts = {name: 0 for name in catalog}
    total_events = 0
    if audit_file.is_file():
        for line in audit_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                total_events += 1
                loaded = ev.get("skillLoaded")
                if loaded:
                    load_counts[loaded] = load_counts.get(loaded, 0) + 1
            except Exception:
                continue
    dead_skills = sorted([k for k, v in load_counts.items() if v == 0])
    report["telemetry_audit"] = {
        "audit_events_scanned": total_events,
        "skill_load_counts": load_counts,
        "zero_load_candidates": dead_skills,
    }
    log(f"Scanned {total_events} audit events; zero-load skills: {dead_skills}")

# ---------------------------------------------------------------------------
# Phase 3: Q3 — Paired A/B Delta Benchmark (mode: paired)
# ---------------------------------------------------------------------------
if mode == "paired":
    phase("3. Q3 Paired With-Skill vs. Baseline A/B Evaluation")
    ARM_SCHEMA = {
        "type": "object",
        "required": ["passed", "summary"],
        "properties": {
            "passed": {"type": "boolean"},
            "summary": {"type": "string"},
        },
    }
    paired_results = []
    for task in paired_tasks:
        tid = task["id"]
        sname = task["skill"]
        tprompt = task["prompt"]
        assert_cmd = task.get("assertion_command", "")
        skill_path = (skills_root / sname / "SKILL.md").as_posix()

        async def run_arm(with_skill):
            prefix = (
                f"Read and strictly follow '{skill_path}' before executing.\n"
                if with_skill
                else f"Do NOT read or load '{skill_path}'. Solve directly.\n"
            )
            check_note = f"\nThen verify using: {assert_cmd}" if assert_cmd else ""
            return await agent(
                f"{prefix}\nTask:\n{tprompt}{check_note}",
                schema=ARM_SCHEMA,
                role=f"Paired {tid} ({'with' if with_skill else 'no'}-skill)",
                type_name="self",
                workspace="branch",
                model=eval_model,
            )

        arms = await parallel([True, False], run_arm)
        with_res, without_res = arms[0], arms[1]
        delta = (1 if with_res["passed"] else 0) - (1 if without_res["passed"] else 0)
        classification = (
            "positive_lift"
            if delta > 0
            else "negative_regression"
            if delta < 0
            else "green_build_zero_lift"
            if with_res["passed"]
            else "both_failed"
        )
        paired_results.append({
            "task_id": tid,
            "skill": sname,
            "with_skill_passed": with_res["passed"],
            "without_skill_passed": without_res["passed"],
            "delta": delta,
            "classification": classification,
        })
        log(f"  Paired {tid} ({sname}): {classification} (delta={delta:+d})")

    report["paired_eval"] = paired_results

report_path = run_dir / "skill-eval-report.json"
report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
log(f"Saved skill evaluation report to {report_path}")
print(json.dumps({"run_id": run_id, "mode": mode, "static_passed": static_ok, "report_path": str(report_path)}, indent=2))
