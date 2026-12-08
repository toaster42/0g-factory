#!/usr/bin/env python3
import argparse
import json
import math
import os
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description="Aggregate cross-run Software Factory verification, failure, and skill telemetry.")
    p.add_argument("--workspace-root", "-WorkspaceRoot", default="")
    p.add_argument("--plugin-data-dir", "-PluginDataDir", default="")
    p.add_argument("--skills-root", "-SkillsRoot", default="")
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

    runs_dir = ws / "factory" / "runs"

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

    if runs_dir.is_dir():
        for rd in sorted((d for d in runs_dir.iterdir() if d.is_dir()), key=lambda d: d.name):
            if rd.name.startswith("EVAL-"):
                continue
            total_runs += 1
            ver_path = rd / "verification-passed.json"
            if ver_path.is_file():
                verified_runs += 1
                try:
                    ver = json.loads(ver_path.read_text(encoding="utf-8"))
                    if ver.get("reviewerApproved") is True and ver.get("qaApproved") is True:
                        approved_runs += 1
                except Exception:
                    pass
            if (rd / "gate2-approved.json").is_file():
                shipped_runs += 1
            cp_path = rd / "checkpoint.json"
            if cp_path.is_file():
                try:
                    cp = json.loads(cp_path.read_text(encoding="utf-8"))
                    if cp.get("fix_round") is not None:
                        remediation_samples.append(int(cp["fix_round"]))
                except Exception:
                    pass

            metrics_path = rd / "metrics.json"
            has_valid_metrics = False
            if metrics_path.is_file():
                try:
                    m = json.loads(metrics_path.read_text(encoding="utf-8"))
                    if isinstance(m, dict):
                        has_valid_metrics = True
                        runs_with_metrics += 1
                        dur = m.get("totalDurationSec")
                        if dur is not None and not isinstance(dur, bool):
                            try:
                                dur_f = float(dur)
                                if math.isfinite(dur_f):
                                    duration_samples.append(dur_f)
                            except (TypeError, ValueError):
                                pass
                        tc = m.get("toolCalls")
                        if tc is not None and not isinstance(tc, bool):
                            try:
                                tc_int = int(tc)
                                total_tool_calls += tc_int
                                tool_call_samples.append(tc_int)
                            except (TypeError, ValueError):
                                pass
                        te = m.get("timeoutEvents")
                        if te is not None and not isinstance(te, bool):
                            try:
                                timeout_events += int(te)
                            except (TypeError, ValueError):
                                pass
                        if m.get("firstPassApproved") is True:
                            first_pass_approved_runs += 1
                        phase_durs = m.get("phaseDurationsSec")
                        if isinstance(phase_durs, dict):
                            for p_name, p_val in phase_durs.items():
                                if p_val is not None and not isinstance(p_val, bool):
                                    try:
                                        p_f = float(p_val)
                                        if math.isfinite(p_f):
                                            phase_samples.setdefault(str(p_name), []).append(p_f)
                                    except (TypeError, ValueError):
                                        pass
                except Exception:
                    has_valid_metrics = False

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
        "toolFailures": {
            "total": total_tool_failures,
            "byTool": top_tool_failures,
        },
        "skillTelemetry": {
            "eventsScanned": events_scanned,
            "loadCounts": skill_loads,
            "zeroLoadSkills": zero_load_skills,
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
        },
    }

    if args.json:
        print(json.dumps(summary, indent=2))
        return

    print("=== Software Factory Telemetry Summary ===")
    print(f"Runs            : {total_runs} total | {verified_runs} verified | {approved_runs} approved ({pass_rate_pct}%) | {shipped_runs} shipped (Gate 2) | avg remediation: {avg_remediation}")
    print(
        f"Efficiency      : {runs_with_metrics} run(s) w/ metrics | "
        f"avg duration: {avg_duration_sec}s | avg tool calls: {avg_tool_calls} ({total_tool_calls} total) | "
        f"timeouts: {timeout_events} | first-pass: {first_pass_approved_runs}/{runs_with_metrics} ({first_pass_approval_rate_pct}%)"
    )
    if avg_phase_durations:
        phases_str = ", ".join(f"{k}={v}s" for k, v in avg_phase_durations.items())
        print(f"  Avg Phases    : {phases_str}")
    print(f"Tool Failures   : {total_tool_failures} total")
    for item in top_tool_failures[:5]:
        print(f"  - {item['tool']}: {item['count']}")
    print(f"Skill Telemetry : {events_scanned} audit events scanned")
    for k, v in skill_loads.items():
        print(f"  - {k}: {v} load(s)")
    if zero_load_skills:
        print(f"Zero-Load Skills: {', '.join(zero_load_skills)}")


if __name__ == "__main__":
    main()
