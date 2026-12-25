"""Project-scoped Factory skill links. Never edit host trust or shared settings."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1] / ".agents/plugins/0g-factory"
SHARED = Path.home() / ".agents/skills"
NAMES = ("factory-intake", "factory-prototype", "factory-orchestrator", "factory-qa-gate", "factory-release",
         "factory-stack-detect", "record-lesson", "repo-maintainer", "retro-synthesizer")
STATE = ".codex/0g-factory.json"
HOOKS = ".codex/hooks.json"


def link(path, source):
    try:
        path.symlink_to(source, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
                        "-Path $env:FACTORY_LINK -Target $env:FACTORY_SOURCE | Out-Null"],
                       env=dict(os.environ, FACTORY_LINK=str(path), FACTORY_SOURCE=str(source)),
                       check=True)


def unlink(path):
    if path.is_symlink():
        path.unlink()
    else:
        path.rmdir()  # Windows directory junction only, never recursive


def validate_root(root):
    if not root.is_dir():
        raise ValueError("Missing project directory")
    for name in (".agents", ".agents/skills", ".codex", STATE, HOOKS):
        p = root / name
        if p.resolve() != p or p.is_symlink():
            raise ValueError("Redirected installation path: " + name)


def check(root):
    validate_root(root)
    issues, skills = [], {}
    if not shutil.which("codex"):
        issues.append("missing-cli")
    for name in NAMES:
        source = PLUGIN / "skills" / name
        paths = [p for p in (root / ".agents/skills" / name, SHARED / name)
                 if os.path.lexists(p)]
        if not (source / "SKILL.md").is_file():
            issues.append("missing-helper:" + name)
        if not paths:
            issues.append("missing:" + name)
        elif len(paths) > 1 or paths[0].resolve() != source:
            issues.append("conflict:" + name)
        else:
            skills[name] = dict(path=str(paths[0]), source=str(source))
    for relative in ("skills/factory-intake/scripts/approve_gate1.py",
                     "skills/factory-prototype/scripts/compare.py",
                     "skills/factory-qa-gate/scripts/quality.py",
                     "skills/retro-synthesizer/scripts/feedback.py",
                     "skills/factory-stack-detect/scripts/detect_stack.py",
                     "templates/prd.template.md", "templates/tech-spec.template.md",
                     "hooks/pre_tool_safety.py", "hooks/stop_quality_gate.py",
                     "hooks/session_start.py", "hooks/post_tool_audit.py"):
        if not (PLUGIN / relative).is_file():
            issues.append("missing-helper:" + relative)
    if (root / HOOKS).exists():
        issues.append("trust-unverified")
        if digest(root / HOOKS) != state(root).get("hooks"):
            issues.append("foreign-hooks")
    return dict(status="attention" if issues else "skills-ready", issues=issues,
                skills=skills, plugin=str(PLUGIN))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def state(root):
    p = root / STATE
    if not p.exists():
        return {"source": str(PLUGIN), "links": []}
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("source") != str(PLUGIN) or not isinstance(data.get("links"), list):
        raise ValueError("Conflicting installation record")
    return data


def hooks(root):
    # No untrusted project text is interpolated into shell commands.
    args = [str(Path(sys.executable).resolve()), "-B", str(HERE / "hook.py"), str(root)]
    if any(any(c in arg for c in '"$%!' + chr(96) + "\r\n") for arg in args):
        raise ValueError("Unsupported shell metacharacters in hook path")
    command = " ".join('"' + arg + '"' for arg in args)
    if os.name == "nt":
        # Codex invokes Windows hooks through PowerShell. A quoted path alone is a string.
        command = "& " + command
    return {"hooks": {event: [{"hooks": [{"type": "command", "command": command}]}]
                      for event in ("SessionStart", "PreToolUse", "PostToolUse", "Stop")}}


def setup(root, enable):
    report = check(root)
    if any(i.startswith(("conflict:", "missing-helper:")) or i == "missing-cli"
           or (enable and i == "foreign-hooks") for i in report["issues"]):
        raise ValueError(", ".join(report["issues"]))
    data = state(root)
    made = []
    config = root / HOOKS
    created = False
    pending = root / (STATE + ".tmp")
    try:
        (root / ".codex").mkdir(exist_ok=True)
        for name in NAMES:
            if name not in report["skills"]:
                dest = root / ".agents/skills" / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                link(dest, PLUGIN / "skills" / name)
                made.append(dest)
                if name not in data["links"]:
                    data["links"].append(name)
        if enable and not config.exists():
            encoded = json.dumps(hooks(root), indent=2)
            with config.open("x", encoding="utf-8") as stream:
                created = True
                stream.write(encoded)
            data["hooks"] = digest(config)
        with pending.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(data, indent=2))
        pending.replace(root / STATE)
    except Exception:
        if created:
            config.unlink()
        for path in made:
            unlink(path)
        raise


def remove(root):
    validate_root(root)
    data = state(root)
    kept = []
    for name in NAMES:
        path = root / ".agents/skills" / name
        if name in data["links"] and os.path.lexists(path):
            if path.resolve() == PLUGIN / "skills" / name:
                unlink(path)
            else:
                kept.append(name)
    config = root / HOOKS
    if data.get("hooks") and config.exists():
        if digest(config) == data["hooks"]:
            config.unlink()
        else:
            kept.append(HOOKS)
    (root / STATE).unlink(missing_ok=True)
    return dict(status="removed", preserved=kept)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    modes = parser.add_mutually_exclusive_group()
    for flag in ("check", "remove", "hooks"):
        modes.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    try:
        project = args.project.resolve(strict=True)
        if args.remove:
            result = remove(project)
        else:
            if not args.check:
                setup(project, args.hooks)
            result = check(project)
        print(json.dumps(result))
        sys.exit(int(args.check and bool(result["issues"])))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(status="error", error=str(error))))
        sys.exit(1)
