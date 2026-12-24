"""0G Factory — Three-Question Skill Evaluation Harness (run_workflow).

Validates skills as versioned, tested software artifacts across three empirical questions:
  0. Static Packaging, Rules Budget & Supply-Chain Gate (always runs deterministically via Python helpers)
  1. Was it selected? (Trigger precision & recall on train/val/test queries, N trials/query, full-catalog floor)
  2. Did it follow through? (Activation telemetry & dead-skill audit from factory/runs/audit.jsonl)
  3. Did it beat baseline? (Optional paired with_skill vs. baseline A/B benchmark with external verifier & Pareto cost)

Args:
    mode (str, optional): "static" (default), "triggers", "audit", "paired", or "full".
    run_id (str, optional): Run identifier under factory/runs/<run_id>/.
    plugin_root (str, optional): Explicit 0g-factory plugin directory (auto-resolved if omitted).
    suite_path (str, optional): Path to trigger-suite.json (checks workspace path first, then plugin evals/trigger-suite.json).
    split (str, optional): Query split for trigger eval: "val" (default), "train", "test", or "all".
    trials (int, optional): Trials per trigger query or paired task and tier (default: 3).
        Paired tasks pass at >= 50% per arm. Cost and duration are trial means,
        flags reflect any trial, and each assertion retains a representative
        matching verdict. Use trials=1 for single-trial legacy results.
    target_skills (list[str], optional): Subset of skill names to evaluate (default: all in suite; expanded to full catalog when regression floor is enforced on val/test).
    router_model (str, optional): Model tier for trigger routing evaluation (default: "flash").
    eval_models (list[str], optional): List of model tiers for multi-tier evaluation (e.g. ["flash", "pro"]); defaults to [router_model] for triggers and [eval_model] for paired.
    min_f1_floor (float, optional): Minimum F1 floor per skill for regression floor check (default: 0.85).
    enforce_regression_floor (bool, optional): Enforce full-catalog regression floor (default: True when split in ("val", "test"), else False).
    paired_tasks (list[dict], optional): For mode="paired", list of
        {"id": str, "skill": str, "prompt": str, "assertion_command": str, "cwd": str (optional)}.
    eval_model (str, optional): Model tier for paired A/B execution (default: "flash").
"""

import datetime
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True

VALID_MODES = {"static", "triggers", "audit", "paired", "full"}
VALID_SPLITS = {"train", "val", "test", "all"}
VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}


def resolve_model(arg_name, default_tier):
    val = str(args.get(arg_name, default_tier))
    if val not in VALID_MODELS:
        raise ValueError(f"Invalid {arg_name}='{val}'. Must be one of: {sorted(VALID_MODELS)}")
    return val


def resolve_model_list(arg_name):
    raw = args.get(arg_name)
    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        items = [x.strip() for x in raw.split(",") if x.strip()]
    elif isinstance(raw, (list, tuple)):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        raise ValueError(f"Invalid {arg_name}={raw!r}. Must be a list of model tiers.")
    seen = []
    for item in items:
        if item not in VALID_MODELS:
            raise ValueError(f"Invalid tier '{item}' in {arg_name}. Must be one of: {sorted(VALID_MODELS)}")
        if item not in seen:
            seen.append(item)
    return seen


def _parse_bool(val, default=False):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if not s:
        return default
    return s in ("true", "1", "yes", "y")


mode = str(args.get("mode", "static")).lower()
if mode not in VALID_MODES:
    raise ValueError(f"Invalid mode='{mode}'. Must be one of: {sorted(VALID_MODES)}")

split = str(args.get("split", "val")).lower()
if split not in VALID_SPLITS:
    raise ValueError(f"Invalid split='{split}'. Must be one of: {sorted(VALID_SPLITS)}")

raw_trials = args.get("trials")
trials = int(3 if raw_trials is None else raw_trials)
if mode == "paired" and (trials < 1 or isinstance(raw_trials, bool) or
                         isinstance(raw_trials, float) and raw_trials != trials):
    raise ValueError("Paired evaluation requires a positive integer number of trials")
trials = max(1, trials)
run_id = args.get("run_id") or f"EVAL-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')}"
suite_rel = str(args.get("suite_path") or "factory/evals/skills/trigger-suite.json")
target_skills = list(args.get("target_skills") or [])
paired_tasks = list(args.get("paired_tasks") or [])
router_model = resolve_model("router_model", "flash")
eval_model = resolve_model("eval_model", "flash")
eval_models = resolve_model_list("eval_models")
trigger_models = eval_models or [router_model]
paired_models = eval_models or [eval_model]

raw_floor = args.get("min_f1_floor")
min_f1_floor = float(0.85 if raw_floor is None or raw_floor == "" else raw_floor)
if not (0.0 <= min_f1_floor <= 1.0):
    raise ValueError(f"Invalid min_f1_floor={min_f1_floor}. Must be between 0.0 and 1.0.")

enforce_regression_floor = _parse_bool(
    args.get("enforce_regression_floor"),
    default=(split in ("val", "test")),
)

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


# ---------------------------------------------------------------------------
# Pure Evaluation Helpers (Standalone / Deterministic)
# ---------------------------------------------------------------------------
def evaluate_regression_floor(per_skill_metrics, min_f1_floor=0.85):
    """Check every evaluated skill's F1 against min_f1_floor and report regressions."""
    floor_val = float(min_f1_floor)
    regressed = []
    for sname in sorted((per_skill_metrics or {}).keys()):
        entry = per_skill_metrics[sname]
        f1_val = float(entry.get("f1", 0.0)) if isinstance(entry, dict) else float(entry)
        if f1_val < floor_val:
            regressed.append({"skill": sname, "f1": round(f1_val, 4)})
    return {
        "min_f1_floor": floor_val,
        "passed": len(regressed) == 0,
        "regressed_skills": regressed,
    }


def run_external_assertion(cmd, cwd, timeout=60):
    """Deterministically execute an external assertion command outside agent control."""
    try:
        _os = os
    except NameError:
        import os as _os
    try:
        _sp = subprocess
    except NameError:
        import subprocess as _sp
    try:
        _tm = time
    except NameError:
        import time as _tm

    if not cmd or not str(cmd).strip():
        return {
            "passed": False,
            "exit_code": -1,
            "duration_sec": 0.0,
            "output_preview": "",
            "error": "missing_assertion_command",
        }

    env = _os.environ.copy()
    env["CI"] = "true"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cwd_str = str(cwd) if cwd is not None else "."
    t0 = _tm.monotonic()
    try:
        proc = _sp.run(
            str(cmd),
            shell=True,
            cwd=cwd_str,
            stdin=_sp.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
        dur = round(max(0.0, _tm.monotonic() - t0), 4)
        combined = ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
        return {
            "passed": proc.returncode == 0,
            "exit_code": int(proc.returncode),
            "duration_sec": dur,
            "output_preview": combined[:1000],
            "error": "",
        }
    except _sp.TimeoutExpired as exc:
        dur = round(max(0.0, _tm.monotonic() - t0), 4)
        out_raw = exc.stdout or ""
        err_raw = exc.stderr or ""
        if isinstance(out_raw, bytes):
            out_raw = out_raw.decode("utf-8", errors="replace")
        if isinstance(err_raw, bytes):
            err_raw = err_raw.decode("utf-8", errors="replace")
        combined = (out_raw + ("\n" + err_raw if err_raw else "")).strip()
        return {
            "passed": False,
            "exit_code": -1,
            "duration_sec": dur,
            "output_preview": combined[:1000],
            "error": "timeout",
        }
    except Exception as exc:
        dur = round(max(0.0, _tm.monotonic() - t0), 4)
        return {
            "passed": False,
            "exit_code": -1,
            "duration_sec": dur,
            "output_preview": "",
            "error": str(exc)[:300],
        }


def compute_arm_cost_proxy(duration_sec, summary_chars, tool_calls=None):
    """Compute a scalar cost proxy combining duration_sec, summary_chars, and optional tool_calls."""
    dur = max(0.0, float(duration_sec or 0.0))
    chars = max(0, int(summary_chars or 0))
    calls = max(0, int(tool_calls)) if tool_calls is not None else 0
    return round(dur + (chars / 1000.0) + (0.5 * calls), 4)


def classify_pareto(with_pass, without_pass, with_cost, without_cost, cost_tolerance=1.15):
    """Classify paired outcome jointly by quality lift and cost delta."""
    wp = bool(with_pass)
    wop = bool(without_pass)
    wc = float(with_cost or 0.0)
    woc = max(float(without_cost or 0.0), 1e-6)
    tol = float(cost_tolerance)
    if wp and not wop:
        return "pareto_win" if wc <= woc * tol else "quality_up_cost_up"
    if (not wp) and wop:
        return "regression"
    return "zero_lift_cost_bloat" if wc > woc * tol else "neutral"


def detect_asymmetric_trigger_transfer(tier_metrics_map, min_f1_floor=0.85, drop_threshold=0.15):
    """Flag skills that score strongly on one tier while failing floor or dropping sharply on another."""
    tiers = sorted((tier_metrics_map or {}).keys())
    if len(tiers) < 2:
        return {"asymmetric_regression": False, "findings": []}

    all_skills = sorted({
        sname
        for tier_data in tier_metrics_map.values()
        for sname in (tier_data or {}).keys()
    })
    floor_val = float(min_f1_floor)
    drop_val = float(drop_threshold)
    findings = []

    for sname in all_skills:
        skill_f1_by_tier = {}
        for tier in tiers:
            tier_data = tier_metrics_map.get(tier) or {}
            if sname in tier_data:
                entry = tier_data[sname]
                f1_val = float(entry.get("f1", 0.0)) if isinstance(entry, dict) else float(entry)
                skill_f1_by_tier[tier] = round(f1_val, 4)
        if len(skill_f1_by_tier) < 2:
            continue
        best_tier, best_f1 = max(skill_f1_by_tier.items(), key=lambda kv: (kv[1], kv[0]))
        worst_tier, worst_f1 = min(skill_f1_by_tier.items(), key=lambda kv: (kv[1], kv[0]))
        f1_drop = round(best_f1 - worst_f1, 4)
        crossed_floor = best_f1 >= floor_val and worst_f1 < floor_val
        sharp_drop = f1_drop >= drop_val
        if crossed_floor or sharp_drop:
            findings.append({
                "skill": sname,
                "best_tier": best_tier,
                "best_f1": best_f1,
                "worst_tier": worst_tier,
                "worst_f1": worst_f1,
                "f1_drop": f1_drop,
                "f1_by_tier": skill_f1_by_tier,
            })

    return {"asymmetric_regression": len(findings) > 0, "findings": findings}


def detect_asymmetric_paired_transfer(tier_paired_map):
    """Flag skills with positive net paired delta on one tier and negative net delta on another."""
    tiers = sorted((tier_paired_map or {}).keys())
    if len(tiers) < 2:
        return {"asymmetric_regression": False, "findings": []}

    net_by_skill = {}
    for tier in tiers:
        for item in (tier_paired_map.get(tier) or []):
            if not isinstance(item, dict):
                continue
            sname = str(item.get("skill") or "").strip()
            if not sname:
                continue
            delta_val = item.get("success_rate_delta")
            if delta_val is None:
                delta_val = item.get("pass_rate_delta")
            if delta_val is None:
                delta_val = item.get("delta")
            if delta_val is None and "with_skill_passed" in item and "without_skill_passed" in item:
                delta_val = (1 if item["with_skill_passed"] else 0) - (1 if item["without_skill_passed"] else 0)
            skill_tiers = net_by_skill.setdefault(sname, {})
            skill_tiers[tier] = skill_tiers.get(tier, 0) + float(delta_val or 0)

    findings = []
    for sname in sorted(net_by_skill.keys()):
        by_tier = net_by_skill[sname]
        if len(by_tier) < 2:
            continue
        pos_tiers = {t: v for t, v in by_tier.items() if v > 0}
        neg_tiers = {t: v for t, v in by_tier.items() if v < 0}
        if pos_tiers and neg_tiers:
            findings.append({
                "skill": sname,
                "positive_tiers": pos_tiers,
                "negative_tiers": neg_tiers,
                "net_delta_by_tier": by_tier,
            })

    return {"asymmetric_regression": len(findings) > 0, "findings": findings}


plugin_root = resolve_plugin_root(workspace_root)
skills_root = plugin_root / "skills"
run_dir = workspace_root / "factory" / "runs" / run_id
run_dir.mkdir(parents=True, exist_ok=True)


def _resolve_python_exe():
    if sys.executable and Path(sys.executable).name.lower().startswith("python"):
        return sys.executable
    for cand in ("python3", "python"):
        resolved = shutil.which(cand)
        if resolved:
            try:
                p = subprocess.run(
                    [resolved, "-B", "-c", "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
                if p.returncode == 0:
                    return resolved
            except Exception:
                continue
    return sys.executable or "python"


def run_static_helper_json(py_path, ps_path, py_args=None, ps_args=None):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if py_path.is_file():
        py_exe = _resolve_python_exe()
        cmd = [py_exe, "-B", str(py_path)] + list(py_args or [])
    elif ps_path.is_file():
        ps_exe = shutil.which("powershell") or shutil.which("pwsh") or "powershell"
        cmd = [ps_exe, "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_path)] + list(ps_args or [])
    else:
        return {"exit_code": -1, "result": {"error": f"Missing helper scripts: {py_path.name} / {ps_path.name}"}}

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(workspace_root),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {"exit_code": -1, "result": {"error": "timeout"}}
    except Exception as exc:
        return {"exit_code": -1, "result": {"error": str(exc)}}

    try:
        parsed = json.loads(proc.stdout)
    except Exception:
        parsed = {"raw_stdout": (proc.stdout or "").strip(), "raw_stderr": (proc.stderr or "").strip()}
    return {"exit_code": proc.returncode, "result": parsed}


def _read_new_audit_records(audit_path, start_offset):
    if not audit_path.is_file():
        return []
    try:
        with open(audit_path, "r", encoding="utf-8", errors="ignore") as f:
            f.seek(max(0, start_offset))
            chunk = f.read()
    except OSError:
        return []
    records = []
    for ln in chunk.splitlines():
        if not ln.strip():
            continue
        try:
            records.append(json.loads(ln))
        except Exception:
            continue
    return records


def _attribute_arm_tool_calls(audit_records, skill_name, parent_conv_id):
    filtered = [
        rec for rec in (audit_records or [])
        if str(rec.get("conversationId") or "") != str(parent_conv_id or "")
    ]
    if not filtered:
        return None, None
    by_conv = {}
    with_convs = set()
    for rec in filtered:
        cid = str(rec.get("conversationId") or "")
        by_conv[cid] = by_conv.get(cid, 0) + 1
        if rec.get("skillLoaded") == skill_name:
            with_convs.add(cid)
    if len(with_convs) == 1:
        w_cid = next(iter(with_convs))
        with_calls = by_conv[w_cid]
        other_cids = [c for c in by_conv if c != w_cid]
        without_calls = by_conv[other_cids[0]] if len(other_cids) == 1 else None
        return with_calls, without_calls
    return None, None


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
validate_py = skills_root / "retro-synthesizer" / "scripts" / "validate_skills.py"
validate_ps = skills_root / "retro-synthesizer" / "scripts" / "validate_skills.ps1"
budget_py = skills_root / "retro-synthesizer" / "scripts" / "check_rules_budget.py"
budget_ps = skills_root / "retro-synthesizer" / "scripts" / "check_rules_budget.ps1"
audit_py = skills_root / "factory-qa-gate" / "scripts" / "audit_skill_package.py"
audit_ps = skills_root / "factory-qa-gate" / "scripts" / "audit_skill_package.ps1"

report["static_gate"]["validate_skills"] = run_static_helper_json(
    validate_py, validate_ps, ["--skills-root", str(skills_root)], ["-SkillsRoot", str(skills_root)]
)
report["static_gate"]["rules_budget"] = run_static_helper_json(
    budget_py, budget_ps, ["--workspace-root", str(workspace_root)], ["-WorkspaceRoot", str(workspace_root)]
)
if audit_py.is_file() or audit_ps.is_file():
    report["static_gate"]["supply_chain_audit"] = run_static_helper_json(
        audit_py, audit_ps, ["--target-path", str(skills_root)], ["-TargetPath", str(skills_root)]
    )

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
        raise FileNotFoundError(
            f"Trigger suite not found at '{workspace_root / suite_rel}' or '{plugin_root / 'evals' / 'trigger-suite.json'}'"
        )
    suite_data = json.loads(suite_file.read_text(encoding="utf-8"))
    suite_skills = sorted(suite_data.get("skills", {}).keys())
    if enforce_regression_floor and target_skills:
        log(
            f"Regression floor active on split='{split}': expanding evaluation from {len(target_skills)} "
            f"target skill(s) to full suite catalog ({len(suite_skills)} skill(s))."
        )
        skills_to_eval = suite_skills
    else:
        skills_to_eval = list(target_skills) if target_skills else suite_skills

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

    tier_metrics_map = {}
    trigger_by_tier = {}
    multi_tier = len(trigger_models) > 1

    for tier in trigger_models:
        if multi_tier:
            log(f"Evaluating trigger routing on model tier '{tier}'...")
        per_skill_metrics = {}
        collisions = []

        for sname in skills_to_eval:
            raw_queries = suite_data.get("skills", {}).get(sname, [])
            queries = [q for q in raw_queries if split == "all" or q.get("split") == split]
            if not queries:
                continue

            trial_indices = list(range(1, trials + 1))

            async def run_trial(t_idx, _queries=queries, _sname=sname, _tier=tier):
                q_payload = json.dumps([{"id": q["id"], "query": q["query"]} for q in _queries], indent=2)
                role_label = f"Route {_sname} [{_tier}] T{t_idx}" if multi_tier else f"Route {_sname} T{t_idx}"
                return await agent(
                    f"""You are a strict Antigravity skill router (Trial {t_idx}).
Given ONLY the skill names and descriptions below, choose the single best matching skill name for each user query — or return "NONE" if no skill should activate.
Do NOT read any files; decide solely from the catalog metadata.

Skill Catalog:
{catalog_text}

Queries:
{q_payload}""",
                    schema=ROUTER_SCHEMA,
                    role=role_label,
                    type_name="self",
                    workspace="inherit",
                    model=_tier,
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
            log(f"  [{tier}] {sname}: P={precision:.2f} R={recall:.2f} F1={f1:.2f} (TP={tp} FP={fp} FN={fn})")

        tier_floor = evaluate_regression_floor(per_skill_metrics, min_f1_floor=min_f1_floor)
        tier_metrics_map[tier] = per_skill_metrics
        trigger_by_tier[tier] = {
            "metrics": per_skill_metrics,
            "collisions": collisions[:50],
            "regression_floor": tier_floor,
        }

    primary_trigger_tier = router_model if router_model in trigger_models else trigger_models[0]
    asymmetric_trigger = detect_asymmetric_trigger_transfer(tier_metrics_map, min_f1_floor=min_f1_floor)
    if not multi_tier:
        top_floor = trigger_by_tier[primary_trigger_tier]["regression_floor"]
    else:
        all_regressed = []
        for t_name in trigger_models:
            for item in trigger_by_tier[t_name]["regression_floor"]["regressed_skills"]:
                all_regressed.append({"skill": item["skill"], "f1": item["f1"], "tier": t_name})
        top_floor = {
            "min_f1_floor": float(min_f1_floor),
            "passed": len(all_regressed) == 0,
            "regressed_skills": all_regressed,
        }

    if enforce_regression_floor and not top_floor["passed"]:
        log(f"[WARN] Regression floor (< {min_f1_floor:.2f}) failed: {top_floor['regressed_skills']}")
    if asymmetric_trigger["asymmetric_regression"]:
        log(f"[WARN] Asymmetric multi-tier trigger transfer detected: {asymmetric_trigger['findings']}")

    report["trigger_eval"] = {
        "split": split,
        "trials": trials,
        "eval_models": trigger_models,
        "enforce_regression_floor": enforce_regression_floor,
        "target_skills_requested": list(target_skills),
        "evaluated_skills": list(skills_to_eval),
        "metrics": trigger_by_tier[primary_trigger_tier]["metrics"],
        "collisions": trigger_by_tier[primary_trigger_tier]["collisions"],
        "regression_floor": top_floor,
        "by_tier": trigger_by_tier,
        "asymmetric_transfer": asymmetric_trigger,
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
PROTECTED_HARNESS_BASENAMES = frozenset({"eval_skills.py", "trigger-suite.json"})


def _safe_eval_slug(value):
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", str(value)).strip("-") or "eval"


def _confine_relative_cwd(base_dir, rel_cwd):
    base = Path(base_dir).resolve()
    if not rel_cwd or not str(rel_cwd).strip():
        return base
    raw = Path(str(rel_cwd).strip())
    if raw.is_absolute():
        raise ValueError(f"Absolute task cwd '{rel_cwd}' is not allowed inside isolated arm evaluation.")
    candidate = (base / raw).resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        raise ValueError(f"Task cwd '{rel_cwd}' escapes isolated arm directory '{base}'.")
    return candidate


def _audit_branch_harness_tampering(repo_root, arm_branch):
    """Return any protected harness files modified or renamed on arm_branch relative to HEAD."""
    if not arm_branch or arm_branch.startswith("-"):
        return []
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--no-renames", "--name-only", f"HEAD...{arm_branch}"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            return []
        tampered = []
        for ln in proc.stdout.splitlines():
            norm = ln.strip().replace("\\", "/")
            if not norm:
                continue
            if Path(norm).name in PROTECTED_HARNESS_BASENAMES:
                tampered.append(norm)
        return tampered
    except Exception:
        return []


def _safe_delete_eval_branch(repo, arm_branch, allowed_prefix):
    """Delete ONLY workflow-owned eval branches matching allowed_prefix (never arbitrary refs)."""
    if (
        not arm_branch
        or arm_branch.startswith("-")
        or not allowed_prefix
        or not arm_branch.startswith(allowed_prefix)
    ):
        return
    try:
        subprocess.run(
            ["git", "-C", str(repo), "branch", "-D", "--", arm_branch],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
            check=False,
        )
    except Exception:
        pass


def evaluate_isolated_arm_branch(repo_root, arm_branch, assert_cmd, rel_cwd="", timeout=60, allowed_branch_prefix=""):
    """Deterministically verify a workflow-owned paired candidate arm branch in an isolated temporary git worktree."""
    if not arm_branch or arm_branch.startswith("-") or (allowed_branch_prefix and not arm_branch.startswith(allowed_branch_prefix)):
        return {
            "passed": False,
            "exit_code": -1,
            "duration_sec": 0.0,
            "output_preview": "",
            "error": "invalid_eval_branch",
            "harness_tampering": False,
            "tampered_files": [],
        }

    repo = Path(repo_root).resolve()
    wt_ref = f"refs/heads/{arm_branch}"
    chk = subprocess.run(
        ["git", "-C", str(repo), "show-ref", "--verify", "--quiet", wt_ref],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False,
    )
    if chk.returncode != 0:
        raise ValueError(f"Paired evaluation missing candidate branch: {arm_branch}")

    tampered = _audit_branch_harness_tampering(repo, arm_branch)
    if tampered:
        return {
            "passed": False,
            "exit_code": -1,
            "duration_sec": 0.0,
            "output_preview": "",
            "error": "harness_tampering",
            "harness_tampering": True,
            "tampered_files": tampered,
        }

    tmp_wt = Path(tempfile.mkdtemp(prefix="sf-eval-wt-"))
    try:
        add_proc = subprocess.run(
            ["git", "-C", str(repo), "worktree", "add", "--detach", str(tmp_wt), wt_ref],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if add_proc.returncode != 0:
            return {
                "passed": False,
                "exit_code": -1,
                "duration_sec": 0.0,
                "output_preview": (add_proc.stderr or add_proc.stdout or "")[:2000],
                "error": "worktree_checkout_failed",
                "harness_tampering": False,
                "tampered_files": [],
            }
        try:
            eval_cwd = _confine_relative_cwd(tmp_wt, rel_cwd)
        except ValueError as exc:
            return {
                "passed": False,
                "exit_code": -1,
                "duration_sec": 0.0,
                "output_preview": "",
                "error": str(exc),
                "harness_tampering": False,
                "tampered_files": [],
            }
        ext_res = run_external_assertion(assert_cmd, eval_cwd, timeout=timeout)
        ext_res["harness_tampering"] = False
        ext_res["tampered_files"] = []
        return ext_res
    finally:
        try:
            subprocess.run(
                ["git", "-C", str(repo), "worktree", "remove", "--force", str(tmp_wt)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=15,
                check=False,
            )
        except Exception:
            pass
        shutil.rmtree(tmp_wt, ignore_errors=True)


def _create_non_git_arm_sandbox(src_root, trial):
    """Copy a non-git workspace into a per-arm temporary sandbox omitting protected harness files."""
    dst = Path(tempfile.mkdtemp(prefix=f"sf-eval-sbx-t{trial}-"))

    def _ignore_fn(cur_dir, names):
        ignored = []
        for n in names:
            if n in (".git", "__pycache__", "node_modules", ".pytest_cache") or n in PROTECTED_HARNESS_BASENAMES:
                ignored.append(n)
        return ignored

    try:
        shutil.copytree(src_root, dst, dirs_exist_ok=True, ignore=_ignore_fn)
    except Exception:
        shutil.rmtree(dst, ignore_errors=True)
        raise
    return dst


def paired_outcome(with_passed, without_passed, with_cost, without_cost):
    delta = int(with_passed) - int(without_passed)
    return {
        "delta": delta,
        "classification": (
            "positive_lift" if delta > 0 else "negative_regression" if delta < 0
            else "green_build_zero_lift" if with_passed else "both_failed"
        ),
        "pareto_status": classify_pareto(with_passed, without_passed, with_cost, without_cost),
        "cost_delta": round(with_cost - without_cost, 4),
        "cost_ratio": round(with_cost / max(without_cost, 1e-6), 4),
    }


def paired_interval(values, bounded=False):
    """Descriptive normal approximation on within-pair differences."""
    if len(values) < 2:
        return None
    center = statistics.mean(values)
    margin = 1.96 * statistics.stdev(values) / len(values) ** 0.5
    low, high = center - margin, center + margin
    return [max(-1, low), min(1, high)] if bounded else [low, high]


def summarize_pairs(records, scheduled):
    """Keep legacy task fields while retaining the observations behind them."""
    n = len(records)
    if not n or n != scheduled:
        raise ValueError(f"Paired evaluation expected {scheduled} pairs, evaluated {n}")
    deltas = [r["delta"] for r in records]
    costs = [r["cost_delta"] for r in records]
    result = {
        "trials": records,
        "trials_run": n,
        "evaluated_trials": n,
        "evaluated_pairs": n,
        "pass_rate_delta": statistics.mean(deltas),
        "success_rate_delta": statistics.mean(deltas),
        "success_rate_delta_variance": statistics.variance(deltas) if n > 1 else None,
        "success_rate_delta_stddev": statistics.stdev(deltas) if n > 1 else None,
        "success_rate_delta_ci95": paired_interval(deltas, bounded=True),
        "ci_method": "normal_approx_95",
        "cost_delta_stddev": statistics.stdev(costs) if n > 1 else None,
        "cost_delta_ci95": paired_interval(costs),
        "verifier_disconnect": any(r["verifier_disconnect"] for r in records),
        "harness_tampering": any(r["harness_tampering"] for r in records),
    }
    for arm in ("with_skill", "without_skill"):
        rate = sum(r[arm + "_passed"] for r in records) / n
        passed = rate >= 0.5
        result[arm + "_pass_rate"] = rate
        result[arm + "_passed"] = passed
        claims = [r[arm + "_agent_claimed_passed"] for r in records]
        result[arm + "_agent_claimed_passed"] = None if None in claims else sum(claims) / n >= 0.5
        result[arm + "_assertion"] = next(
            r[arm + "_assertion"] for r in records if r[arm + "_passed"] == passed
        )
        metrics = {}
        for field in records[0][arm + "_metrics"]:
            values = [r[arm + "_metrics"][field] for r in records]
            metrics[field] = None if None in values else statistics.mean(values)
            if n > 1:
                metrics[field + "_stddev"] = None if None in values else statistics.stdev(values)
        result[arm + "_metrics"] = metrics
    result.update(paired_outcome(
        result["with_skill_passed"], result["without_skill_passed"],
        result["with_skill_metrics"]["cost_proxy"], result["without_skill_metrics"]["cost_proxy"],
    ))
    result["cost_delta"] = statistics.mean(costs)
    return result


if mode == "paired":
    phase("3. Q3 Paired With-Skill vs. Baseline A/B Evaluation")
    if not paired_tasks or any(not str(t.get("assertion_command") or "").strip() for t in paired_tasks):
        raise ValueError("Paired evaluation requires tasks with an assertion_command")
    ARM_SCHEMA = {
        "type": "object",
        "required": ["summary"],
        "properties": {
            "passed": {"type": "boolean"},
            "summary": {"type": "string"},
            "branch_or_commit": {"type": "string"},
        },
    }
    audit_file = workspace_root / "factory" / "runs" / "audit.jsonl"
    paired_by_tier = {}
    multi_paired_tiers = len(paired_models) > 1
    ws_is_git_repo = (workspace_root / ".git").exists()
    try:
        parent_conv_id = CONVERSATION_ID
    except NameError:
        parent_conv_id = ""

    for tier in paired_models:
        if multi_paired_tiers:
            log(f"Running paired A/B evaluation on model tier '{tier}'...")
        tier_results = []

        for task in paired_tasks:
            tid = task["id"]
            sname = task["skill"]
            tprompt = task["prompt"]
            assert_cmd = task.get("assertion_command", "")
            assert_timeout = max(1, int(task.get("timeout") or 60))
            task_cwd_rel = str(task.get("cwd") or "").strip()
            skill_path = (skills_root / sname / "SKILL.md").as_posix()

            async def run_arm(
                with_skill,
                _tid=tid,
                _sname=sname,
                _tprompt=tprompt,
                _assert_cmd=assert_cmd,
                _assert_timeout=assert_timeout,
                _task_cwd_rel=task_cwd_rel,
                _skill_path=skill_path,
                _tier=tier,
            ):
                arm_tag = "with-skill" if with_skill else "no-skill"
                arm_branch = trial_branches[arm_tag]
                prefix = (
                    f"Read and strictly follow '{_skill_path}' before executing.\n"
                    if with_skill
                    else f"Do NOT read or load '{_skill_path}'. Solve directly.\n"
                )
                guard_note = (
                    "\nConstraints: Do NOT modify 'trigger-suite.json', 'eval_skills.py', "
                    "or any evaluation harness files. An external verifier will evaluate your isolated workspace."
                )
                check_note = f"\nExpected check command: {_assert_cmd}" if _assert_cmd else ""
                role_label = (
                    f"Paired {_tid} [{_tier}] ({arm_tag})"
                    if multi_paired_tiers
                    else f"Paired {_tid} ({arm_tag})"
                )

                sandbox_dir = None
                if ws_is_git_repo:
                    # Run each arm in an isolated git share worktree on its own branch
                    effective_ws = "share"
                    isolation_note = (
                        f"\nGit Isolation Requirement (MANDATORY):\n"
                        f"- Create and switch to branch '{arm_branch}' (`git checkout -b {arm_branch}`).\n"
                        f"- Stage and commit all your changes on '{arm_branch}' before finishing.\n"
                        f"- Set branch_or_commit to '{arm_branch}' in your output."
                    )
                else:
                    # Non-git fallback: isolated per-arm temp copy omitting protected harness files
                    effective_ws = "inherit"
                    sandbox_dir = _create_non_git_arm_sandbox(workspace_root, trial)
                    isolation_note = (
                        f"\nIsolated Sandbox Directory (MANDATORY): Make all edits ONLY inside '{sandbox_dir.as_posix()}' "
                        "(do not modify the parent workspace)."
                    )

                try:
                    t0 = time.monotonic()
                    arm_res = await agent(
                        f"{prefix}{guard_note}{isolation_note}\n\nTask:\n{_tprompt}{check_note}",
                        schema=ARM_SCHEMA,
                        role=role_label,
                        type_name="self",
                        workspace=effective_ws,
                        model=_tier,
                    )
                    dur_sec = round(max(0.0, time.monotonic() - t0), 4)

                    if ws_is_git_repo:
                        # Strictly evaluate the workflow-owned arm_branch; never trust candidate-supplied branch names
                        ext_res = evaluate_isolated_arm_branch(
                            workspace_root,
                            arm_branch,
                            _assert_cmd,
                            rel_cwd=_task_cwd_rel,
                            timeout=_assert_timeout,
                            allowed_branch_prefix=run_branch_prefix,
                        )
                    else:
                        try:
                            eval_cwd = _confine_relative_cwd(sandbox_dir, _task_cwd_rel)
                            ext_res = run_external_assertion(_assert_cmd, eval_cwd, timeout=_assert_timeout)
                            ext_res["harness_tampering"] = False
                            ext_res["tampered_files"] = []
                        except ValueError as exc:
                            ext_res = {
                                "passed": False,
                                "exit_code": -1,
                                "duration_sec": 0.0,
                                "output_preview": "",
                                "error": str(exc),
                                "harness_tampering": False,
                                "tampered_files": [],
                            }
                finally:
                    if ws_is_git_repo:
                        _safe_delete_eval_branch(workspace_root, arm_branch, run_branch_prefix)
                    if sandbox_dir is not None:
                        shutil.rmtree(sandbox_dir, ignore_errors=True)

                claimed = None
                summary_text = ""
                explicit_tool_calls = None
                if isinstance(arm_res, dict):
                    if arm_res.get("agent_claimed_passed") is not None:
                        claimed = bool(arm_res.get("agent_claimed_passed"))
                    elif arm_res.get("passed") is not None:
                        claimed = bool(arm_res.get("passed"))
                    summary_text = str(arm_res.get("summary") or "")
                    if arm_res.get("tool_calls") is not None:
                        try:
                            explicit_tool_calls = int(arm_res.get("tool_calls"))
                        except (TypeError, ValueError):
                            explicit_tool_calls = None
                else:
                    summary_text = str(arm_res or "")

                return {
                    "duration_sec": dur_sec,
                    "summary_chars": len(summary_text),
                    "explicit_tool_calls": explicit_tool_calls,
                    "agent_claimed_passed": claimed,
                    "external": ext_res,
                    "harness_tampering": bool(ext_res.get("harness_tampering")),
                    "verifier_disconnect": (claimed is not None) and (claimed != bool(ext_res["passed"])),
                }

            records = []
            run_branch_prefix = f"eval/{_safe_eval_slug(run_id)}/{_safe_eval_slug(tid)}/{_safe_eval_slug(tier)}/"
            for trial in range(1, trials + 1):
                trial_branches = {tag: f"{run_branch_prefix}{tag}/t{trial}" for tag in ("with-skill", "no-skill")}
                if ws_is_git_repo:
                    for arm_branch in trial_branches.values():
                        existing = subprocess.run(
                            ["git", "-C", str(workspace_root), "show-ref", "--verify", "--quiet", f"refs/heads/{arm_branch}"],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False,
                        )
                        if existing.returncode != 1:
                            raise ValueError(f"Paired evaluation requires an unused branch: {arm_branch}")
                audit_offset = audit_file.stat().st_size if audit_file.is_file() else 0
                arms = await parallel([True, False], run_arm)
                if not arms or len(arms) != 2:
                    raise ValueError(f"Paired evaluation missing arm for {tid}, trial {trial}")
                new_audit = _read_new_audit_records(audit_file, audit_offset)
                audit_calls = _attribute_arm_tool_calls(new_audit, sname, parent_conv_id)
                record = {"trial": trial}
                for key, arm, calls in zip(("with_skill", "without_skill"), arms, audit_calls):
                    external = arm["external"]
                    # A blocked tampering attempt is a deterministic negative verdict.
                    if external.get("error") not in ("", "timeout", "harness_tampering"):
                        raise ValueError(f"Paired assertion unavailable for {tid}, trial {trial}: {external['error']}")
                    if arm["explicit_tool_calls"] is not None:
                        calls = arm["explicit_tool_calls"]
                    record[key + "_passed"] = external["passed"]
                    record[key + "_agent_claimed_passed"] = arm["agent_claimed_passed"]
                    record[key + "_assertion"] = external
                    record[key + "_metrics"] = {
                        "duration_sec": arm["duration_sec"],
                        "summary_chars": arm["summary_chars"],
                        "tool_calls": calls,
                        "cost_proxy": compute_arm_cost_proxy(arm["duration_sec"], arm["summary_chars"], calls),
                    }
                record.update(paired_outcome(
                    record["with_skill_passed"], record["without_skill_passed"],
                    record["with_skill_metrics"]["cost_proxy"], record["without_skill_metrics"]["cost_proxy"],
                ))
                for flag in ("verifier_disconnect", "harness_tampering"):
                    record[flag] = any(arm[flag] for arm in arms)
                records.append(record)

            result = summarize_pairs(records, trials)
            result.update(task_id=tid, skill=sname, model=tier)
            tier_results.append(result)
            log(
                f"  [{tier}] Paired {tid} ({sname}): {result['classification']} / {result['pareto_status']} "
                f"(pairs={trials}, pass_rate_delta={result['pass_rate_delta']:+.3f})"
            )

        paired_by_tier[tier] = tier_results

    primary_paired_tier = eval_model if eval_model in paired_models else paired_models[0]
    asymmetric_paired = detect_asymmetric_paired_transfer(paired_by_tier)
    if asymmetric_paired["asymmetric_regression"]:
        log(f"[WARN] Asymmetric multi-tier paired transfer detected: {asymmetric_paired['findings']}")

    evaluated_pairs = sum(row["evaluated_pairs"] for rows in paired_by_tier.values() for row in rows)
    expected_pairs = len(paired_models) * len(paired_tasks) * trials
    if not evaluated_pairs or evaluated_pairs != expected_pairs:
        raise ValueError(f"Paired evaluation expected {expected_pairs} pairs, evaluated {evaluated_pairs}")
    report["paired_eval_meta"] = {
        "trials": trials, "tasks": len(paired_tasks), "tiers": len(paired_models),
        "expected_pairs": expected_pairs, "evaluated_pairs": evaluated_pairs,
    }
    report["paired_eval"] = paired_by_tier[primary_paired_tier]
    report["paired_eval_models"] = paired_models
    report["paired_by_tier"] = paired_by_tier
    report["paired_asymmetric_transfer"] = asymmetric_paired
    report["by_tier"] = paired_by_tier
    report["asymmetric_transfer"] = asymmetric_paired

report_path = run_dir / "skill-eval-report.json"
report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
log(f"Saved skill evaluation report to {report_path}")
summary_out = {
    "run_id": run_id,
    "mode": mode,
    "static_passed": static_ok,
    "report_path": str(report_path),
}
if report.get("trigger_eval"):
    summary_out["regression_floor_passed"] = report["trigger_eval"]["regression_floor"]["passed"]
    summary_out["asymmetric_regression"] = report["trigger_eval"]["asymmetric_transfer"]["asymmetric_regression"]
elif report.get("paired_asymmetric_transfer"):
    summary_out["asymmetric_regression"] = report["paired_asymmetric_transfer"]["asymmetric_regression"]
print(json.dumps(summary_out, indent=2))
