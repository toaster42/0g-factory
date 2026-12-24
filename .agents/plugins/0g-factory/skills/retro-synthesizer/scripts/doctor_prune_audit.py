#!/usr/bin/env python3
"""Report possible stale model workarounds and zero-load skills. Never edits instructions."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re


# Match model and workaround on the same line within 100 characters of one another.
MODEL = re.compile(r"\b(?:(?:gemini|gpt|claude|o\d+)(?:-[\w.-]+)?|flash(?:[_-]lite)?|pro)\b", re.I)
CUE = re.compile(
    r"\b(?:workarounds?|does not support|fails on|older model|prior model|model-specific|downgrade|"
    r"capability caveat|known limitation|temporary until|avoid .{1,80}? because|flash needs|pro only)\b",
    re.I,
)


def find_zero_load_prune_candidates(ws_root, plug_root, global_data_dir):
    """Scan local + global skill activation telemetry to surface zero-load structural pruning candidates."""
    ws = Path(ws_root)
    skills_dir = Path(plug_root) / "skills"
    load_counts = {}
    if skills_dir.is_dir():
        for sd in sorted(skills_dir.iterdir(), key=lambda p: p.name):
            if sd.is_dir() and (sd / "SKILL.md").is_file():
                load_counts[sd.name] = 0

    events_scanned = 0
    for tf in (ws / "factory" / "runs" / "audit.jsonl", Path(global_data_dir) / "skill-telemetry.jsonl"):
        if not tf.is_file():
            continue
        for ln in tf.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
                events_scanned += 1
                loaded = ev.get("skillLoaded")
                if loaded:
                    s_name = str(loaded)
                    load_counts[s_name] = load_counts.get(s_name, 0) + 1
            except Exception:
                continue

    zero_load = sorted(k for k, v in load_counts.items() if v == 0)
    return {
        "events_scanned": events_scanned,
        "load_counts": load_counts,
        "zero_load_skills": zero_load,
    }


def audit(ws, plugin, data, current_models=(), target=None):
    ws, plugin = Path(ws).resolve(), Path(plugin).resolve()
    files = {ws / "AGENTS.md", plugin / "rules/AGENTS.md"}
    files.update((ws / "factory").rglob("AGENTS.md"))
    files.update((plugin / "agents").glob("*.md"))
    files.update((plugin / "skills").glob("*/SKILL.md"))
    if target:
        files.add((ws / target).resolve() / "AGENTS.md")

    candidates = []
    scanned = []
    for path in sorted(files, key=lambda item: item.as_posix()):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            name = path.relative_to(ws).as_posix()
        except ValueError:
            name = path.as_posix()
        scanned.append(name)
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            for cue in CUE.finditer(line):
                window = (max(0, cue.start() - 100), cue.end() + 100)
                model = min(MODEL.finditer(line, *window),
                            key=lambda m: abs(m.start() - cue.start()), default=None)
                if model:
                    candidates.append({
                        "id": f"DOC-{len(candidates)+1:02d}", "file": name, "line": number,
                        "snippet": line[window[0]:window[1]].strip(), "kind": "model_workaround",
                        "matchedModel": model.group(), "matchedCue": cue.group(),
                        "reason": "Check whether the current model still requires this workaround.",
                        "recommendation": "review_for_removal",
                    })
                    break

    telemetry = find_zero_load_prune_candidates(ws, plugin, data)
    return {
        "schemaVersion": "1", "auditMode": "doctor",
        "generatedAtUtc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "currentModels": sorted(set(current_models)), "scannedFiles": scanned,
        "candidates": candidates, "zeroLoadSkills": telemetry["zero_load_skills"],
        "loadCounts": telemetry["load_counts"],
        "summary": {"filesScanned": len(scanned), "candidatesFound": len(candidates),
                    "zeroLoadSkillsFound": len(telemetry["zero_load_skills"]),
                    "eventsScanned": telemetry["events_scanned"]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-root", type=Path, default=Path.cwd())
    parser.add_argument("--plugin-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--target-project", type=Path)
    parser.add_argument("--current-model", action="append", default=[])
    parser.add_argument("--global-data-dir", type=Path, default=os.getenv("PLUGIN_DATA") or
                        Path.home() / ".gemini/config/plugin-data/0g-factory")
    args = parser.parse_args()
    print(json.dumps(audit(args.workspace_root, args.plugin_root, args.global_data_dir,
                           args.current_model, args.target_project), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
