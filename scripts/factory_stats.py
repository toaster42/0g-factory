#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True

import argparse
import importlib.util
import json
import math
import os
import tempfile
from pathlib import Path


def _read_json_dict(file_path):
    if not file_path:
        return None
    try:
        p = Path(file_path)
        if not p.is_file():
            return None
        data = json.loads(p.read_text(encoding="utf-8-sig", errors="replace"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _safe_float(value, default=None):
    if value is None or isinstance(value, bool):
        return default
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return num if math.isfinite(num) else default


def _safe_int(value, default=None):
    if value is None or isinstance(value, bool):
        return default
    try:
        if isinstance(value, float) and not math.isfinite(value):
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _first_nonempty_str(*values, default=""):
    for val in values:
        if isinstance(val, str) and val.strip():
            return val.strip()
    return default


def _empty_tokens_dict():
    return {
        "input": 0,
        "cacheRead": 0,
        "output": 0,
        "total": 0,
        "cacheHitRatePct": 0.0,
    }


def _normalize_tokens_dict(raw):
    if not isinstance(raw, dict):
        return _empty_tokens_dict()
    inp = max(0, _safe_int(raw.get("input"), 0) or 0)
    cache_read = max(0, _safe_int(raw.get("cacheRead"), 0) or 0)
    out = max(0, _safe_int(raw.get("output"), 0) or 0)
    tot = _safe_int(raw.get("total"), None)
    if tot is None or tot < 0:
        tot = inp + cache_read + out
    hit_rate = _safe_float(raw.get("cacheHitRatePct"), None)
    if hit_rate is None:
        denom = inp + cache_read
        hit_rate = round((float(cache_read) / float(denom)) * 100.0, 1) if denom > 0 else 0.0
    return {
        "input": inp,
        "cacheRead": cache_read,
        "output": out,
        "total": tot,
        "cacheHitRatePct": round(float(hit_rate), 1),
    }


def _load_telemetry_utils(ws, skills_root):
    candidates = []
    if skills_root:
        candidates.append(Path(skills_root) / "factory-orchestrator" / "scripts" / "telemetry_utils.py")
    candidates.append(
        ws / ".agents" / "plugins" / "software-factory" / "skills" / "factory-orchestrator" / "scripts" / "telemetry_utils.py"
    )
    try:
        candidates.append(
            Path(__file__).resolve().parents[1]
            / ".agents"
            / "plugins"
            / "software-factory"
            / "skills"
            / "factory-orchestrator"
            / "scripts"
            / "telemetry_utils.py"
        )
    except (IndexError, OSError):
        pass
    candidates.append(
        Path.home()
        / ".gemini"
        / "config"
        / "plugins"
        / "software-factory"
        / "skills"
        / "factory-orchestrator"
        / "scripts"
        / "telemetry_utils.py"
    )

    for cand in candidates:
        try:
            if cand.is_file():
                spec = importlib.util.spec_from_file_location("telemetry_utils", str(cand))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    plugin_root = cand.parents[3] if len(cand.parents) > 3 else None
                    return mod, plugin_root
        except Exception:
            continue
    return None, None


def _atomic_write_json(target_path, payload):
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(target_path.parent),
            prefix=f".{target_path.stem}-",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = Path(fh.name)
            json.dump(payload, fh, indent=2)
            fh.write("\n")
        os.replace(str(tmp_path), str(target_path))
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _compute_trends(runs_detail, baseline_arg):
    comparable = [
        r
        for r in runs_detail
        if r.get("tokenSource") != "unavailable"
        and (r.get("acPassed") or 0) > 0
        and r.get("costPerAcUsd") is not None
        and r.get("tokensPerAc") is not None
    ]

    if not comparable:
        return {
            "baselineRunId": None,
            "baselineVersion": None,
            "latestRunId": None,
            "costPerAcDeltaPct": None,
            "tokensPerAcDeltaPct": None,
            "durationPerAcDeltaPct": None,
        }

    latest = comparable[-1]
    if len(comparable) < 2:
        return {
            "baselineRunId": None,
            "baselineVersion": None,
            "latestRunId": latest["runId"],
            "costPerAcDeltaPct": None,
            "tokensPerAcDeltaPct": None,
            "durationPerAcDeltaPct": None,
        }

    baseline = None
    baseline_str = str(baseline_arg or "").strip()
    if baseline_str:
        for r in comparable:
            if r["runId"] == baseline_str:
                baseline = r
                break
        if baseline is None:
            for r in comparable:
                if r.get("pluginVersion") == baseline_str:
                    baseline = r
                    break
        if baseline is None:
            return {
                "baselineRunId": None,
                "baselineVersion": None,
                "latestRunId": latest["runId"],
                "costPerAcDeltaPct": None,
                "tokensPerAcDeltaPct": None,
                "durationPerAcDeltaPct": None,
            }
    else:
        baseline = comparable[0]

    def _delta_pct(base_val, latest_val):
        if base_val is None or latest_val is None or base_val <= 0:
            return None
        return round(((float(latest_val) - float(base_val)) / float(base_val)) * 100.0, 1)

    base_dur = _safe_float(baseline.get("totalDurationSec"))
    latest_dur = _safe_float(latest.get("totalDurationSec"))
    base_dur_per_ac = (base_dur / float(baseline["acPassed"])) if (base_dur is not None and baseline["acPassed"] > 0) else None
    latest_dur_per_ac = (latest_dur / float(latest["acPassed"])) if (latest_dur is not None and latest["acPassed"] > 0) else None

    return {
        "baselineRunId": baseline["runId"],
        "baselineVersion": baseline.get("pluginVersion"),
        "latestRunId": latest["runId"],
        "costPerAcDeltaPct": _delta_pct(baseline.get("costPerAcUsd"), latest.get("costPerAcUsd")),
        "tokensPerAcDeltaPct": _delta_pct(baseline.get("tokensPerAc"), latest.get("tokensPerAc")),
        "durationPerAcDeltaPct": _delta_pct(base_dur_per_ac, latest_dur_per_ac),
    }


def _format_delta(val):
    if val is None:
        return "n/a"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.1f}%"


def _print_runs_table(runs_detail):
    headers = [
        "Run ID",
        "Version",
        "ACs",
        "Status",
        "Rounds",
        "Duration",
        "Tool Calls",
        "Tokens",
        "Est. Cost",
        "$/AC",
        "Tok/AC",
    ]
    right_align = {4, 5, 6, 7, 8, 9, 10}

    rows = []
    for r in runs_detail:
        ac_total = r.get("acTotal") or 0
        ac_passed = r.get("acPassed") or 0
        acs_str = f"{ac_passed}/{ac_total}" if (ac_total > 0 or ac_passed > 0) else "-"
        dur = r.get("totalDurationSec")
        dur_str = f"{dur:.1f}s" if dur is not None else "-"
        tc = r.get("toolCalls")
        tc_str = str(tc) if tc is not None else "-"
        has_tok = r.get("tokenSource") != "unavailable"
        tok_total = (r.get("tokens") or {}).get("total", 0)
        tok_str = f"{tok_total:,}" if has_tok else "-"
        cost = r.get("estimatedCostUsd")
        cost_str = f"${cost:.4f}" if (has_tok and cost is not None) else "-"
        cost_ac = r.get("costPerAcUsd")
        cost_ac_str = f"${cost_ac:.4f}" if cost_ac is not None else "-"
        tok_ac = r.get("tokensPerAc")
        tok_ac_str = f"{tok_ac:,.1f}" if tok_ac is not None else "-"

        rows.append([
            str(r.get("runId") or "-"),
            str(r.get("pluginVersion") or "unknown"),
            acs_str,
            str(r.get("readiness") or "-"),
            str(r.get("remediationRounds") if r.get("remediationRounds") is not None else 0),
            dur_str,
            tc_str,
            tok_str,
            cost_str,
            cost_ac_str,
            tok_ac_str,
        ])

    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            if len(cell) > widths[idx]:
                widths[idx] = len(cell)

    def _fmt_row(cols):
        parts = []
        for idx, col in enumerate(cols):
            if idx in right_align:
                parts.append(col.rjust(widths[idx]))
            else:
                parts.append(col.ljust(widths[idx]))
        return " | ".join(parts)

    print("\n=== Per-Run Efficiency Table ===")
    print(_fmt_row(headers))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(_fmt_row(row))


def main():
    p = argparse.ArgumentParser(description="Aggregate cross-run Software Factory verification, failure, and skill telemetry.")
    p.add_argument("--workspace-root", "-WorkspaceRoot", default="")
    p.add_argument("--plugin-data-dir", "-PluginDataDir", default="")
    p.add_argument("--skills-root", "-SkillsRoot", default="")
    p.add_argument("--brain-dir", "-BrainDir", default="")
    p.add_argument("--pricing-config", "-PricingConfig", default="")
    p.add_argument("--baseline", "-Baseline", default="")
    p.add_argument("--dead-skill-min-runs", "-DeadSkillMinRuns", type=int, default=3)
    p.add_argument("--no-backfill", "-NoBackfill", action="store_true")
    p.add_argument("--write-backfill", "-WriteBackfill", action="store_true")
    p.add_argument("--json", "-Json", action="store_true")
    args = p.parse_args()

    ws = Path(args.workspace_root).resolve() if args.workspace_root and Path(args.workspace_root).exists() else Path.cwd().resolve()

    if args.plugin_data_dir:
        plugin_data_dir = Path(args.plugin_data_dir)
    else:
        env_pd = os.environ.get("PLUGIN_DATA", "").strip()
        plugin_data_dir = Path(env_pd) if env_pd else Path.home() / ".gemini" / "config" / "plugin-data" / "software-factory"

    if args.skills_root:
        skills_root = Path(args.skills_root)
    else:
        ws_skills = ws / ".agents" / "plugins" / "software-factory" / "skills"
        global_skills = Path.home() / ".gemini" / "config" / "plugins" / "software-factory" / "skills"
        skills_root = ws_skills if ws_skills.is_dir() else (global_skills if global_skills.is_dir() else None)

    telemetry_utils, discovered_plugin_root = _load_telemetry_utils(ws, skills_root)
    pricing_cfg = None
    if telemetry_utils is not None:
        pricing_arg = str(args.pricing_config or "").strip()
        if pricing_arg and Path(pricing_arg).is_file():
            pricing_arg = str(Path(pricing_arg).resolve())
        pricing_cfg = telemetry_utils.load_pricing_config(
            ws,
            discovered_plugin_root,
            pricing_path=pricing_arg or None,
        )

    runs_dir = ws / "factory" / "runs"
    active_run_data = _read_json_dict(runs_dir / ".active_run")

    total_runs = 0
    verified_runs = 0
    approved_runs = 0
    shipped_runs = 0
    remediation_samples = []

    runs_with_metrics = 0
    duration_samples = []
    tool_call_samples = []
    total_tool_calls = 0
    timeout_events = 0
    first_pass_approved_runs = 0
    phase_samples = {}

    runs_detail = []

    if runs_dir.is_dir():
        for rd in sorted((d for d in runs_dir.iterdir() if d.is_dir()), key=lambda d: d.name):
            if rd.name.startswith("EVAL-"):
                continue
            total_runs += 1
            ver_path = rd / "verification-passed.json"
            ver_data = _read_json_dict(ver_path)
            if ver_path.is_file():
                verified_runs += 1
                if ver_data and ver_data.get("reviewerApproved") is True and ver_data.get("qaApproved") is True:
                    approved_runs += 1

            has_gate2 = (rd / "gate2-approved.json").is_file()
            if has_gate2:
                shipped_runs += 1

            gate1_data = _read_json_dict(rd / "gate1-approved.json")
            cp_data = _read_json_dict(rd / "checkpoint.json")
            if cp_data and cp_data.get("fix_round") is not None:
                fix_val = _safe_int(cp_data.get("fix_round"))
                if fix_val is not None:
                    remediation_samples.append(fix_val)

            metrics_path = rd / "metrics.json"
            m = _read_json_dict(metrics_path)
            has_valid_metrics = m is not None
            if has_valid_metrics:
                runs_with_metrics += 1
                dur_f = _safe_float(m.get("totalDurationSec"))
                if dur_f is not None:
                    duration_samples.append(dur_f)
                tc_int = _safe_int(m.get("toolCalls"))
                if tc_int is not None:
                    total_tool_calls += tc_int
                    tool_call_samples.append(tc_int)
                te_int = _safe_int(m.get("timeoutEvents"))
                if te_int is not None:
                    timeout_events += te_int
                if m.get("firstPassApproved") is True:
                    first_pass_approved_runs += 1
                phase_durs = m.get("phaseDurationsSec")
                if isinstance(phase_durs, dict):
                    for p_name, p_val in phase_durs.items():
                        p_f = _safe_float(p_val)
                        if p_f is not None:
                            phase_samples.setdefault(str(p_name), []).append(p_f)

            if not has_valid_metrics:
                events_path = rd / "traces" / "events.jsonl"
                if events_path.is_file():
                    for ln in events_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                        if not ln.strip():
                            continue
                        try:
                            ev = json.loads(ln)
                            if isinstance(ev, dict) and ev.get("timedOut") is True:
                                timeout_events += 1
                        except Exception:
                            pass

            # Build per-run detail & perform in-memory backfill if needed
            run_id = _first_nonempty_str(
                m.get("runId") if m else None,
                ver_data.get("runId") if ver_data else None,
                gate1_data.get("runId") if gate1_data else None,
                rd.name,
                default=rd.name,
            )
            spec_path = _first_nonempty_str(
                m.get("specPath") if m else None,
                ver_data.get("specPath") if ver_data else None,
                gate1_data.get("specPath") if gate1_data else None,
                cp_data.get("spec_path") if cp_data else None,
                default="",
            )
            plugin_version = _first_nonempty_str(
                m.get("pluginVersion") if m else None,
                cp_data.get("pluginVersion") if cp_data else None,
                cp_data.get("plugin_version") if cp_data else None,
                gate1_data.get("pluginVersion") if gate1_data else None,
                default="unknown",
            )

            readiness = _first_nonempty_str(m.get("readiness") if m else None, default="")
            if not readiness:
                if has_gate2:
                    readiness = "SHIPPED_GATE_2"
                elif (rd / "escalation-report.md").is_file():
                    readiness = "ESCALATED"
                elif ver_data and ver_data.get("reviewerApproved") is True and ver_data.get("qaApproved") is True:
                    readiness = "READY_FOR_GATE_2"
                elif ver_path.is_file():
                    readiness = "VERIFIED"
                elif gate1_data is not None:
                    readiness = "IN_PROGRESS"
                else:
                    readiness = "UNKNOWN"

            remediation_rounds = _safe_int(m.get("remediationRounds") if m else None)
            if remediation_rounds is None:
                remediation_rounds = _safe_int(ver_data.get("remediationRounds") if ver_data else None)
            if remediation_rounds is None:
                remediation_rounds = _safe_int(cp_data.get("fix_round") if cp_data else None)
            if remediation_rounds is None:
                remediation_rounds = 0

            run_duration_sec = _safe_float(m.get("totalDurationSec") if m else None)
            run_tool_calls = _safe_int(m.get("toolCalls") if m else None)

            has_token_fields = (
                m is not None
                and isinstance(m.get("tokens"), dict)
                and m.get("tokenSource") is not None
                and m.get("acTotal") is not None
                and m.get("acPassed") is not None
                and m.get("estimatedCostUsd") is not None
            )

            backfilled = False
            if has_token_fields:
                ac_total = max(0, _safe_int(m.get("acTotal"), 0) or 0)
                ac_passed = max(0, _safe_int(m.get("acPassed"), 0) or 0)
                token_source = str(m.get("tokenSource") or "unavailable")
                tokens_obj = _normalize_tokens_dict(m.get("tokens"))
                estimated_cost = round(max(0.0, _safe_float(m.get("estimatedCostUsd"), 0.0) or 0.0), 6)
                eff_ratios = m.get("efficiencyRatios") if isinstance(m.get("efficiencyRatios"), dict) else None
                if eff_ratios is None and telemetry_utils is not None:
                    eff_ratios = telemetry_utils.compute_efficiency_ratios(
                        run_duration_sec,
                        run_tool_calls,
                        tokens_obj["total"],
                        estimated_cost,
                        ac_total,
                        ac_passed,
                    )
                if ac_passed <= 0 or token_source == "unavailable" or not isinstance(eff_ratios, dict):
                    cost_per_ac = None
                    tokens_per_ac = None
                else:
                    cost_per_ac = _safe_float(eff_ratios.get("costPerAcUsd"))
                    tokens_per_ac = _safe_float(eff_ratios.get("tokensPerAc"))
                    if cost_per_ac is None:
                        cost_per_ac = round(estimated_cost / float(ac_passed), 4)
                    if tokens_per_ac is None:
                        tokens_per_ac = round(float(tokens_obj["total"]) / float(ac_passed), 1)
                backfilled = bool(m.get("backfilled", False))
            elif not args.no_backfill and telemetry_utils is not None:
                ac_counts = telemetry_utils.extract_ac_counts(rd, spec_path=spec_path or None, workspace_root=ws)
                ac_total = int(ac_counts.get("acTotal", 0))
                ac_passed = int(ac_counts.get("acPassed", 0))

                owner_cid = ""
                if cp_data:
                    owner_cid = str(cp_data.get("ownerConversationId") or cp_data.get("owner_conversation_id") or "").strip()
                if not owner_cid and active_run_data and str(active_run_data.get("runId") or "") == rd.name:
                    owner_cid = str(active_run_data.get("ownerConversationId") or "").strip()

                tok_metrics = telemetry_utils.collect_run_token_metrics(
                    rd,
                    brain_dir=args.brain_dir or None,
                    pricing_config=pricing_cfg,
                    owner_conversation_id=owner_cid or None,
                )
                token_source = str(tok_metrics.get("tokenSource") or "unavailable")
                tokens_obj = _normalize_tokens_dict(tok_metrics.get("tokens"))
                estimated_cost = round(max(0.0, _safe_float(tok_metrics.get("estimatedCostUsd"), 0.0) or 0.0), 6)

                eff_ratios = telemetry_utils.compute_efficiency_ratios(
                    run_duration_sec,
                    run_tool_calls,
                    tokens_obj["total"],
                    estimated_cost,
                    ac_total,
                    ac_passed,
                )
                if ac_passed <= 0 or token_source == "unavailable":
                    cost_per_ac = None
                    tokens_per_ac = None
                else:
                    cost_per_ac = eff_ratios.get("costPerAcUsd")
                    tokens_per_ac = eff_ratios.get("tokensPerAc")

                backfilled = True

                if args.write_backfill:
                    enriched = dict(m) if isinstance(m, dict) else {}
                    enriched.setdefault("runId", run_id)
                    if spec_path and not enriched.get("specPath"):
                        enriched["specPath"] = spec_path
                    if plugin_version and not enriched.get("pluginVersion"):
                        enriched["pluginVersion"] = plugin_version
                    if not enriched.get("readiness"):
                        enriched["readiness"] = readiness
                    if "remediationRounds" not in enriched:
                        enriched["remediationRounds"] = remediation_rounds
                    enriched["acTotal"] = ac_total
                    enriched["acPassed"] = ac_passed
                    enriched["tokenSource"] = token_source
                    enriched["conversationsTotal"] = int(tok_metrics.get("conversationsTotal", 0))
                    enriched["conversationsReadable"] = int(tok_metrics.get("conversationsReadable", 0))
                    enriched["turns"] = int(tok_metrics.get("turns", 0))
                    enriched["tokens"] = tokens_obj
                    enriched["estimatedCostUsd"] = estimated_cost
                    enriched["efficiencyRatios"] = eff_ratios
                    enriched["byPhase"] = tok_metrics.get("byPhase", {})
                    enriched["byModel"] = tok_metrics.get("byModel", {})
                    enriched["backfilled"] = True
                    _atomic_write_json(metrics_path, enriched)
            else:
                ac_total = max(0, _safe_int(m.get("acTotal") if m else None, 0) or 0)
                ac_passed = max(0, _safe_int(m.get("acPassed") if m else None, 0) or 0)
                token_source = str(m.get("tokenSource") or "unavailable") if m else "unavailable"
                tokens_obj = _normalize_tokens_dict(m.get("tokens") if m else None)
                estimated_cost = round(max(0.0, _safe_float(m.get("estimatedCostUsd") if m else None, 0.0) or 0.0), 6)
                cost_per_ac = None
                tokens_per_ac = None
                backfilled = False

            runs_detail.append({
                "runId": run_id,
                "specPath": spec_path,
                "pluginVersion": plugin_version,
                "readiness": readiness,
                "acTotal": ac_total,
                "acPassed": ac_passed,
                "remediationRounds": remediation_rounds,
                "totalDurationSec": run_duration_sec,
                "toolCalls": run_tool_calls,
                "tokens": tokens_obj,
                "estimatedCostUsd": estimated_cost,
                "costPerAcUsd": cost_per_ac,
                "tokensPerAc": tokens_per_ac,
                "tokenSource": token_source,
                "backfilled": backfilled,
            })

    avg_remediation = round(sum(remediation_samples) / float(len(remediation_samples)), 2) if remediation_samples else 0.0
    pass_rate_pct = round((approved_runs / float(total_runs)) * 100, 1) if total_runs > 0 else 0.0

    avg_duration_sec = round(sum(duration_samples) / float(len(duration_samples)), 2) if duration_samples else 0.0
    avg_tool_calls = round(sum(tool_call_samples) / float(len(tool_call_samples)), 2) if tool_call_samples else 0.0
    first_pass_approval_rate_pct = round((first_pass_approved_runs / float(runs_with_metrics)) * 100, 1) if runs_with_metrics > 0 else 0.0
    avg_phase_durations = {
        k: round(sum(vals) / float(len(vals)), 2)
        for k, vals in sorted(phase_samples.items())
        if vals
    }

    runs_with_tokens = [r for r in runs_detail if r.get("tokenSource") != "unavailable"]
    comparable_runs = [
        r
        for r in runs_with_tokens
        if (r.get("acPassed") or 0) > 0
        and r.get("costPerAcUsd") is not None
        and r.get("tokensPerAc") is not None
    ]

    if comparable_runs:
        avg_cost_per_ac = round(sum(r["costPerAcUsd"] for r in comparable_runs) / float(len(comparable_runs)), 4)
        avg_tokens_per_ac = round(sum(r["tokensPerAc"] for r in comparable_runs) / float(len(comparable_runs)), 1)
        avg_cache_hit_rate = round(
            sum(r["tokens"]["cacheHitRatePct"] for r in comparable_runs) / float(len(comparable_runs)),
            1,
        )
    else:
        avg_cost_per_ac = None
        avg_tokens_per_ac = None
        avg_cache_hit_rate = None

    total_estimated_cost_usd = round(sum(r.get("estimatedCostUsd") or 0.0 for r in runs_with_tokens), 6) if runs_with_tokens else 0.0
    total_tokens = int(sum((r.get("tokens") or {}).get("total", 0) for r in runs_with_tokens)) if runs_with_tokens else 0

    trends = _compute_trends(runs_detail, args.baseline)

    tool_fail_counts = {}
    total_tool_failures = 0
    fail_files = []
    if runs_dir.is_dir():
        fail_files.extend(p for p in runs_dir.glob(".session-failures-*.jsonl") if p.is_file())
        for d in runs_dir.iterdir():
            if d.is_dir():
                tf = d / "tool-failures.jsonl"
                if tf.is_file():
                    fail_files.append(tf)

    for ff in fail_files:
        for ln in ff.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
                t_name = str(ev.get("tool") or "unknown")
                tool_fail_counts[t_name] = tool_fail_counts.get(t_name, 0) + 1
                total_tool_failures += 1
            except Exception:
                pass

    top_tool_failures = [
        {"tool": k, "count": v}
        for k, v in sorted(tool_fail_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    skill_loads = {}
    installed_skills = []
    if skills_root and skills_root.is_dir():
        for d in sorted((p for p in skills_root.iterdir() if p.is_dir()), key=lambda p: p.name):
            if (d / "SKILL.md").is_file():
                installed_skills.append(d.name)
                skill_loads[d.name] = 0

    events_scanned = 0
    for tf in (runs_dir / "audit.jsonl", plugin_data_dir / "skill-telemetry.jsonl"):
        if not tf.is_file():
            continue
        for ln in tf.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
                events_scanned += 1
                if ev.get("skillLoaded"):
                    s_name = str(ev["skillLoaded"])
                    skill_loads[s_name] = skill_loads.get(s_name, 0) + 1
            except Exception:
                pass

    zero_load_skills = [s for s in installed_skills if skill_loads.get(s, 0) == 0]
    dead_skill_threshold = max(0, int(args.dead_skill_min_runs))
    dead_skill_candidates = list(zero_load_skills) if total_runs >= dead_skill_threshold else []

    summary = {
        "workspaceRoot": str(ws),
        "runs": {
            "total": total_runs,
            "verified": verified_runs,
            "approved": approved_runs,
            "shippedGate2": shipped_runs,
            "approvalRatePct": pass_rate_pct,
            "avgRemediationRounds": avg_remediation,
        },
        "runsDetail": runs_detail,
        "toolFailures": {
            "total": total_tool_failures,
            "byTool": top_tool_failures,
        },
        "skillTelemetry": {
            "eventsScanned": events_scanned,
            "loadCounts": skill_loads,
            "zeroLoadSkills": zero_load_skills,
            "deadSkillThresholdRuns": dead_skill_threshold,
            "deadSkillCandidates": dead_skill_candidates,
        },
        "efficiency": {
            "runsWithMetrics": runs_with_metrics,
            "avgDurationSec": avg_duration_sec,
            "avgToolCalls": avg_tool_calls,
            "totalToolCalls": total_tool_calls,
            "timeoutEvents": timeout_events,
            "firstPassApprovedRuns": first_pass_approved_runs,
            "firstPassApprovalRatePct": first_pass_approval_rate_pct,
            "avgPhaseDurationsSec": avg_phase_durations,
            "avgCostPerAcUsd": avg_cost_per_ac,
            "avgTokensPerAc": avg_tokens_per_ac,
            "avgCacheHitRatePct": avg_cache_hit_rate,
            "totalEstimatedCostUsd": total_estimated_cost_usd,
            "totalTokens": total_tokens,
        },
        "trends": trends,
    }

    if args.json:
        print(json.dumps(summary, indent=2))
        return

    print("=== Software Factory Telemetry Summary ===")
    print(
        f"Runs            : {total_runs} total | {verified_runs} verified | {approved_runs} approved ({pass_rate_pct}%) | "
        f"{shipped_runs} shipped (Gate 2) | avg remediation: {avg_remediation}"
    )
    print(
        f"Efficiency      : {runs_with_metrics} run(s) w/ metrics | "
        f"avg duration: {avg_duration_sec}s | avg tool calls: {avg_tool_calls} ({total_tool_calls} total) | "
        f"timeouts: {timeout_events} | first-pass: {first_pass_approved_runs}/{runs_with_metrics} ({first_pass_approval_rate_pct}%)"
    )
    avg_cost_str = f"${avg_cost_per_ac:.4f}" if avg_cost_per_ac is not None else "n/a"
    avg_tok_str = f"{avg_tokens_per_ac:,.1f}" if avg_tokens_per_ac is not None else "n/a"
    avg_hit_str = f"{avg_cache_hit_rate:.1f}%" if avg_cache_hit_rate is not None else "n/a"
    print(
        f"Token & Cost    : {len(comparable_runs)} comparable run(s) | total tokens: {total_tokens:,} | "
        f"total est. cost: ${total_estimated_cost_usd:.4f} | avg $/AC: {avg_cost_str} | "
        f"avg tok/AC: {avg_tok_str} | avg cache hit: {avg_hit_str}"
    )
    if avg_phase_durations:
        phases_str = ", ".join(f"{k}={v}s" for k, v in avg_phase_durations.items())
        print(f"  Avg Phases    : {phases_str}")
    if trends.get("baselineRunId"):
        b_ver = trends.get("baselineVersion") or "unknown"
        print(
            f"Trends          : latest {trends['latestRunId']} vs baseline {trends['baselineRunId']} ({b_ver}) -> "
            f"$/AC {_format_delta(trends['costPerAcDeltaPct'])}, "
            f"tok/AC {_format_delta(trends['tokensPerAcDeltaPct'])}, "
            f"dur/AC {_format_delta(trends['durationPerAcDeltaPct'])}"
        )
    else:
        print("Trends          : insufficient comparable runs (<2) or no matching baseline")

    if runs_detail:
        _print_runs_table(runs_detail)

    print(f"\nTool Failures   : {total_tool_failures} total")
    for item in top_tool_failures[:5]:
        print(f"  - {item['tool']}: {item['count']}")
    print(f"Skill Telemetry : {events_scanned} audit events scanned")
    for k, v in skill_loads.items():
        print(f"  - {k}: {v} load(s)")
    if zero_load_skills:
        print(f"Zero-Load Skills: {', '.join(zero_load_skills)}")
    dead_str = ", ".join(dead_skill_candidates) if dead_skill_candidates else "none"
    print(f"Dead Candidates : {dead_str} (threshold >= {dead_skill_threshold} runs; observed {total_runs})")


if __name__ == "__main__":
    main()
