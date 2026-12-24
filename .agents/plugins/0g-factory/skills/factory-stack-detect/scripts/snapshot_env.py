#!/usr/bin/env python3
"""Capture a compact, token-bounded environment snapshot for a target project."""
import argparse
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

NOISY_DIRS = frozenset({
    ".git",
    "node_modules",
    "build",
    "dist",
    "target",
    "__pycache__",
    ".venv",
    "venv",
    ".gradle",
    ".dart_tool",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".next",
    ".turbo",
    "htmlcov",
    ".coverage",
})

ENV_FLAG_NAMES = ("CI", "JAVA_HOME", "ANDROID_HOME", "VIRTUAL_ENV", "GITHUB_ACTIONS")

TOOLCHAIN_PROBES = (
    ("python", ["--version"]),
    ("python3", ["--version"]),
    ("node", ["--version"]),
    ("npm", ["--version"]),
    ("pnpm", ["--version"]),
    ("git", ["--version"]),
    ("go", ["version"]),
    ("cargo", ["--version"]),
    ("java", ["-version"]),
    ("dotnet", ["--version"]),
    ("flutter", ["--version"]),
    ("dart", ["--version"]),
    ("pwsh", ["--version"]),
    ("powershell", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command", "$PSVersionTable.PSVersion.ToString()"]),
)

PROBE_TIMEOUT_SEC = 3.0


def _run_probe(cmd, cwd=None, timeout=PROBE_TIMEOUT_SEC):
    """Run a short non-interactive subprocess probe with strict timeout."""
    env = os.environ.copy()
    env.setdefault("CI", "true")
    env.setdefault("FLUTTER_SUPPRESS_ANALYTICS", "true")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except (OSError, subprocess.SubprocessError, ValueError):
        return None, "", ""


def _first_line(text, max_len=100):
    for raw in text.splitlines():
        cleaned = " ".join(raw.strip().split())
        if cleaned:
            return cleaned[:max_len]
    return ""


def _probe_runtimes():
    runtimes = {}
    for tool, args in TOOLCHAIN_PROBES:
        resolved = shutil.which(tool)
        if not resolved:
            continue
        rc, out, err = _run_probe([resolved] + args)
        if rc != 0:
            # Skip non-functional aliases (e.g. Windows Store Python stub or macOS Java stub)
            continue
        combined = f"{out}\n{err}" if out.strip() else err
        version = _first_line(combined, max_len=100)
        runtimes[tool] = {
            "path": resolved,
            "version": version,
        }
    return runtimes


def _extract_leading_executable(command):
    if not command or not command.strip():
        return ""
    try:
        tokens = shlex.split(command, posix=(os.name != "nt"))
    except ValueError:
        tokens = command.strip().split()
    for tok in tokens:
        cleaned = tok.strip().strip('"').strip("'")
        if not cleaned:
            continue
        # Skip inline env assignments like CI=true
        if "=" in cleaned and not cleaned.startswith(("/", "./", ".\\", "\\")):
            key = cleaned.split("=", 1)[0]
            if key.replace("_", "").isalnum():
                continue
        return cleaned
    return ""


def _is_executable_available(exe, target_path):
    if not exe:
        return False
    norm = exe.replace("\\", "/")
    if "/" in norm or norm.startswith("."):
        candidate = target_path / norm
        if candidate.is_file():
            return True
    if shutil.which(exe) is not None:
        return True
    if exe == "python" and sys.executable:
        return True
    return False


def _probe_command_availability(target_path, stack_commands):
    if stack_commands is None:
        stack_commands = {}
        try:
            scripts_dir = str(Path(__file__).resolve().parent)
            if scripts_dir not in sys.path:
                sys.path.insert(0, scripts_dir)
            import detect_stack as ds  # noqa: E402

            detected = ds.detect_stack(str(target_path))
            stack_commands = detected.get("commands", {})
        except Exception:
            stack_commands = {}

    availability = {}
    for key in ("install", "build", "lint", "typecheck", "test"):
        cmd = str(stack_commands.get(key, "") or "").strip()
        exe = _extract_leading_executable(cmd)
        availability[key] = {
            "command": cmd,
            "executable": exe,
            "available": _is_executable_available(exe, target_path) if cmd else False,
        }
    return availability


def _probe_git(target_path):
    fallback = {
        "isRepo": False,
        "branch": "",
        "headShort": "",
        "dirtyCount": 0,
        "coreAutocrlf": "",
        "coreLongpaths": "",
        "hasGitattributes": False,
        "maxRelPathLen": 0,
    }
    git_bin = shutil.which("git")
    if not git_bin or not target_path.exists():
        return fallback

    rc, out, _ = _run_probe([git_bin, "-C", str(target_path), "rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out.strip().lower() != "true":
        return fallback

    rc_b, out_b, _ = _run_probe([git_bin, "-C", str(target_path), "rev-parse", "--abbrev-ref", "HEAD"])
    branch = out_b.strip() if rc_b == 0 else ""

    rc_h, out_h, _ = _run_probe([git_bin, "-C", str(target_path), "rev-parse", "--short", "HEAD"])
    head_short = out_h.strip() if rc_h == 0 else ""

    rc_s, out_s, _ = _run_probe([git_bin, "-C", str(target_path), "status", "--porcelain"])
    dirty_count = sum(1 for ln in out_s.splitlines() if ln.strip()) if rc_s == 0 else 0

    rc_ac, out_ac, _ = _run_probe([git_bin, "-C", str(target_path), "config", "--get", "core.autocrlf"])
    core_autocrlf = out_ac.strip() if rc_ac == 0 else ""

    rc_lp, out_lp, _ = _run_probe([git_bin, "-C", str(target_path), "config", "--get", "core.longpaths"])
    core_longpaths = out_lp.strip() if rc_lp == 0 else ""

    has_gitattributes = (target_path / ".gitattributes").is_file()
    rc_ls, out_ls, _ = _run_probe([git_bin, "-C", str(target_path), "ls-files"])
    max_rel_path_len = max((len(ln) for ln in out_ls.splitlines() if ln.strip()), default=0) if rc_ls == 0 else 0

    return {
        "isRepo": True,
        "branch": branch,
        "headShort": head_short,
        "dirtyCount": dirty_count,
        "coreAutocrlf": core_autocrlf,
        "coreLongpaths": core_longpaths,
        "hasGitattributes": has_gitattributes,
        "maxRelPathLen": max_rel_path_len,
    }


def _collect_directory_tree(target_path, max_tree_entries=60):
    if not target_path.is_dir():
        return []
    entries = []

    def _safe_children(directory):
        try:
            items = list(directory.iterdir())
        except OSError:
            return []
        filtered = [p for p in items if p.name not in NOISY_DIRS]
        filtered.sort(key=lambda p: (p.name.lower(), p.name))
        return filtered

    for depth1 in _safe_children(target_path):
        is_dir1 = False
        try:
            is_dir1 = depth1.is_dir()
        except OSError:
            is_dir1 = False
        rel1 = f"{depth1.name}/" if is_dir1 else depth1.name
        entries.append(rel1)
        if is_dir1:
            for depth2 in _safe_children(depth1):
                is_dir2 = False
                try:
                    is_dir2 = depth2.is_dir()
                except OSError:
                    is_dir2 = False
                rel2 = f"{depth1.name}/{depth2.name}/" if is_dir2 else f"{depth1.name}/{depth2.name}"
                entries.append(rel2)

    if max_tree_entries <= 0:
        return ["..."] if entries else []
    if len(entries) > max_tree_entries:
        keep = max(0, max_tree_entries - 1)
        return entries[:keep] + ["..."]
    return entries


def capture_env_snapshot(target_path, max_tree_entries=60, stack_commands=None):
    """Capture host OS, runtimes, command availability, env flags, git status, and depth-2 tree."""
    target = Path(target_path)
    shell = os.environ.get("SHELL", "")
    if not shell and os.name == "nt":
        shell = "powershell"

    env_flags = {name: bool(os.environ.get(name)) for name in ENV_FLAG_NAMES}

    return {
        "targetPath": str(target_path),
        "capturedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "shell": shell,
        "pythonVersion": platform.python_version(),
        "runtimes": _probe_runtimes(),
        "commandAvailability": _probe_command_availability(target, stack_commands),
        "envFlags": env_flags,
        "git": _probe_git(target),
        "directoryTree": _collect_directory_tree(target, max_tree_entries=max_tree_entries),
    }


def format_env_snapshot_text(snapshot, max_chars=2400):
    """Format an environment snapshot dict into a compact [Environment Snapshot] block."""
    os_info = snapshot.get("os") or {}
    git_info = snapshot.get("git") or {}
    runtimes = snapshot.get("runtimes") or {}
    cmd_avail = snapshot.get("commandAvailability") or {}
    env_flags = snapshot.get("envFlags") or {}
    tree = snapshot.get("directoryTree") or []

    if git_info.get("isRepo"):
        git_line = (
            f"branch={git_info.get('branch', '') or '?'} "
            f"head={git_info.get('headShort', '') or '?'} "
            f"dirty={git_info.get('dirtyCount', 0)}"
            f" autocrlf={git_info.get('coreAutocrlf') or 'unset'}"
            f" longpaths={git_info.get('coreLongpaths') or 'unset'}"
            f" gitattributes={'true' if git_info.get('hasGitattributes') else 'false'}"
            f" maxRelPath={git_info.get('maxRelPathLen', 0)}"
        )
    else:
        git_line = "not a git repo"

    rt_parts = []
    for name, info in runtimes.items():
        ver = (info or {}).get("version", "")
        rt_parts.append(f"{name} ({ver})" if ver else name)

    cmd_parts = []
    for key in ("install", "build", "lint", "typecheck", "test"):
        entry = cmd_avail.get(key) or {}
        cmd = entry.get("command", "")
        if cmd:
            status = "ok" if entry.get("available") else "missing"
            exe = entry.get("executable", "")
            cmd_parts.append(f"{key}={status}[{exe}]")

    flag_parts = [f"{k}={'true' if env_flags.get(k) else 'false'}" for k in ENV_FLAG_NAMES]

    lines = [
        "[Environment Snapshot]",
        f"- Target: {snapshot.get('targetPath', '.')} ({snapshot.get('capturedAtUtc', '')})",
        f"- Host: {os_info.get('system', '')} {os_info.get('release', '')} ({os_info.get('machine', '')}) | Shell: {snapshot.get('shell', '') or 'unknown'} | Python: {snapshot.get('pythonVersion', '')}",
        f"- Git: {git_line}",
        f"- Env Flags: {', '.join(flag_parts)}",
        f"- Runtimes: {', '.join(rt_parts) if rt_parts else 'none'}",
        f"- Command Availability: {', '.join(cmd_parts) if cmd_parts else 'none'}",
        f"- Tree (depth<=2): {', '.join(tree) if tree else '(empty)'}",
    ]
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[: max_chars - 4].rstrip() + "\n..."
    return text


def main():
    p = argparse.ArgumentParser(description="Capture a compact environment snapshot.")
    p.add_argument("--target-path", "-TargetPath", default=".")
    p.add_argument("--max-tree-entries", type=int, default=60)
    p.add_argument("--json", action="store_true", help="Output JSON (default).")
    args = p.parse_args()

    snap = capture_env_snapshot(args.target_path, max_tree_entries=args.max_tree_entries)
    print(json.dumps(snap, indent=2))


if __name__ == "__main__":
    main()
