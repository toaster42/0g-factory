#!/usr/bin/env python3
import json
import os
import re
import sys
from pathlib import Path


def resolve_workspace_root(payload):
    if isinstance(payload, dict):
        cwd = payload.get("cwd")
        if cwd and Path(cwd).exists():
            return Path(cwd)
        ws_paths = payload.get("workspacePaths")
        if isinstance(ws_paths, list) and ws_paths and Path(ws_paths[0]).exists():
            return Path(ws_paths[0])
    return Path(__file__).resolve().parents[4]


def main():
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else None
        ws = resolve_workspace_root(payload)

        factory_dir = ws / "factory"
        if not factory_dir.exists():
            print("{}")
            return

        lines = []

        # 1. Specs awaiting Gate 1
        specs_dir = factory_dir / "specs"
        if specs_dir.is_dir():
            draft_specs = []
            for p in sorted(specs_dir.glob("*.md")):
                if p.is_file():
                    try:
                        txt = p.read_text(encoding="utf-8", errors="ignore")
                        if re.search(r"\*\*Status\*\*:\s*`?draft`?", txt):
                            draft_specs.append(p.name)
                    except OSError:
                        pass
            if draft_specs:
                lines.append(
                    f"- Specs awaiting Gate 1 approval ({len(draft_specs)}): {', '.join(draft_specs)}"
                )

        # 2. Active run status
        runs_dir = factory_dir / "runs"
        active_run_file = runs_dir / ".active_run"
        if active_run_file.is_file():
            try:
                active = json.loads(active_run_file.read_text(encoding="utf-8"))
                if active.get("runId"):
                    lines.append(
                        f"- Active factory run: {active.get('runId')} (status: {active.get('status')}, target: {active.get('targetProject')})"
                    )
            except Exception:
                lines.append("- Active factory run marker present at factory/runs/.active_run")

        # 3. Release packets awaiting Gate 2
        if runs_dir.is_dir():
            pending_gate2 = [
                d.name
                for d in sorted(runs_dir.iterdir())
                if d.is_dir()
                and (d / "release-packet.md").is_file()
                and not (d / "gate2-approved.json").is_file()
            ]
            if pending_gate2:
                lines.append(
                    f"- Release packets awaiting Gate 2 approval ({len(pending_gate2)}): {', '.join(pending_gate2)}"
                )

        # 4. Unclustered Kaizen raw lessons
        raw_lessons_dir = factory_dir / "lessons" / "raw"
        if raw_lessons_dir.is_dir():
            lesson_count = sum(1 for p in raw_lessons_dir.glob("*.json") if p.is_file())
            for p in raw_lessons_dir.glob("*.jsonl"):
                if p.is_file():
                    try:
                        lesson_count += sum(
                            1
                            for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines()
                            if ln.strip()
                        )
                    except OSError:
                        pass
            if lesson_count > 0:
                lines.append(
                    f"- Unclustered Kaizen lessons in factory/lessons/raw/: {lesson_count} (run retro-synthesizer when ready)"
                )

        # 5. Pending Kaizen Promotion Proposals
        proposals_dir = factory_dir / "proposals"
        if proposals_dir.is_dir():
            pending_proposals = []
            for p in sorted(proposals_dir.glob("*.md")):
                if p.is_file():
                    try:
                        txt = p.read_text(encoding="utf-8", errors="ignore")
                        if re.search(r"\*\*Status\*\*:\s*`?pending_review`?", txt):
                            pending_proposals.append(p.name)
                    except OSError:
                        pass
            if pending_proposals:
                lines.append(
                    f"- Kaizen Promotion Proposals awaiting Retro Gate ({len(pending_proposals)}): {', '.join(pending_proposals)}"
                )

        # 6. Global-vs-Repo Plugin Version Sync Check
        ws_manifest = ws / ".agents" / "plugins" / "software-factory" / "plugin.json"
        global_dir_env = os.environ.get("FACTORY_GLOBAL_PLUGIN_DIR", "").strip()
        global_plugin_dir = (
            Path(global_dir_env)
            if global_dir_env
            else Path.home() / ".gemini" / "config" / "plugins" / "software-factory"
        )
        global_manifest = global_plugin_dir / "plugin.json"
        if ws_manifest.is_file() and global_manifest.is_file():
            try:
                res_ws = os.path.normcase(str(ws_manifest.resolve()))
                res_global = os.path.normcase(str(global_manifest.resolve()))
                if res_ws != res_global:
                    ws_ver = str(json.loads(ws_manifest.read_text(encoding="utf-8")).get("version", ""))
                    global_ver = str(
                        json.loads(global_manifest.read_text(encoding="utf-8")).get("version", "")
                    )
                    if ws_ver and global_ver and ws_ver != global_ver:
                        cmd_hint = (
                            r".\scripts\install-plugin.ps1"
                            if os.name == "nt"
                            else "./scripts/install-plugin.sh"
                        )
                        lines.append(
                            f"- Global plugin copy is out of sync (global v{global_ver} vs repo v{ws_ver}) — run {cmd_hint} to update"
                        )
            except Exception:
                pass

        if not lines:
            print("{}")
            return

        summary = "Software Factory Status:\n" + "\n".join(lines)
        out = {"injectSteps": [{"systemMessage": {"systemMessage": summary}}]}
        print(json.dumps(out, separators=(",", ":")))
    except Exception:
        print("{}")


if __name__ == "__main__":
    main()
