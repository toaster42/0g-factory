"""Shared pre-dispatch checks and opt-in, identity-based lint ratchet."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile

BASELINE = "factory/config/lint-baseline.json"
GROUPS = ("contracts", "terminology", "decisions", "lessons")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def text(value):
    return isinstance(value, str) and value.strip() == value and bool(value)


def relative(value):
    return (text(value) and value != "." and ":" not in value and "\\" not in value
            and not value.startswith("/") and ".." not in PurePosixPath(value).parts
            and PurePosixPath(value).as_posix() == value)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def context(root, tasks, spec_sha, expected):
    for task in tasks:
        if "context" not in task:  # Legacy graphs use runner-level Gate 1 and AC checks.
            continue
        prefix = f"Task {task['id']} context: "
        ctx = task["context"]
        if not isinstance(ctx, dict) or ctx.get("specSha256") != spec_sha:
            raise ValueError(prefix + "missing or stale specSha256")
        acs = task.get("acceptance_criteria")
        if not isinstance(acs, list) or not acs or not all(ac in expected for ac in acs):
            raise ValueError(prefix + "missing or unknown assigned criteria")
        if not isinstance(ctx.get("exclusions"), list) or not all(map(text, ctx["exclusions"])):
            raise ValueError(prefix + "declare scope exclusions")
        for key in GROUPS:
            if not isinstance(ctx.get(key), list):
                raise ValueError(prefix + "declare " + key)
            for ref in ctx[key]:
                if not isinstance(ref, dict) or not relative(ref.get("path")):
                    raise ValueError(prefix + "invalid " + key + " path")
                path = root / ref["path"]
                if (not path.resolve().is_relative_to(root.resolve()) or not path.is_file()
                        or digest(path) != ref.get("sha256")):
                    raise ValueError(prefix + "missing or stale " + key + " " + ref["path"])


def keys(rows):
    result = set()
    if not isinstance(rows, list):
        raise ValueError("Expected an array of lint findings")
    for item in rows:
        if (not isinstance(item, dict) or set(item) != {"rule", "path", "identity"}
                or not all(map(text, item.values())) or not relative(item["path"])):
            raise ValueError("Invalid lint finding")
        key = (item["rule"], item["path"], item["identity"])
        if key in result:
            raise ValueError("Duplicate lint identity: " + str(key))
        result.add(key)
    return result


def baseline(root):
    path = root / BASELINE
    if path.resolve() != root.resolve() / BASELINE:
        raise ValueError("Redirected lint baseline")
    if not path.exists():
        return None
    keys(read(path))
    return digest(path)


def revision(root, run_id):
    """Fingerprint tracked and non-ignored sources, excluding mutable run evidence."""
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
         "--", ".", ":(exclude)factory/runs"], cwd=root)
    h = hashlib.sha256()
    # Phase 5 flushes lessons for this run after QA capture.
    generated = os.fsencode(f"factory/lessons/raw/{run_id}.jsonl")
    for name in sorted(set(paths.split(b"\0")) - {b"", generated}):
        path = root / os.fsdecode(name)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("Unsupported lint input " + str(path))
        h.update(name + b"\0" + (digest(path) if path.exists() else "deleted").encode() + b"\0")
    return h.hexdigest()


def save(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as tmp:
        json.dump(value, tmp, indent=2)
        tmp.write("\n")
    os.replace(tmp.name, path)


def capture(root, folder, report):
    pin = baseline(root)
    if pin is None:
        raise ValueError("Configure the lint baseline first")
    findings = read(report)
    keys(findings)
    save(folder / "lint-findings.json", dict(runId=folder.name, baselineSha256=pin,
                                             revision=revision(root, folder.name), findings=findings))


def check(root, folder, pin):
    if baseline(root) != pin:
        raise ValueError("Lint baseline changed since start")
    if pin is None:
        return
    path = folder / "lint-findings.json"
    if not path.is_file():
        raise ValueError("Lint evidence missing: " + str(path))
    data = read(path)
    if (not isinstance(data, dict) or data.get("runId") != folder.name or
            data.get("baselineSha256") != pin or data.get("revision") != revision(root, folder.name)):
        raise ValueError("Invalid or stale lint evidence")
    added = keys(data.get("findings")) - keys(read(root / BASELINE))
    if added:
        raise ValueError("Blocked new lint findings: " + str(sorted(added)[:10]))
    return data["findings"]


def accept(root, folder):
    """Explicit operator maintenance after accepting a reviewed cleanup."""
    if not (folder / "release-packet.md").is_file():
        raise ValueError("Review the release packet first")
    pin = baseline(root)
    if pin is None:
        raise ValueError("Missing lint baseline")
    rows = check(root, folder, pin)
    if keys(rows) < keys(read(root / BASELINE)):
        save(root / BASELINE, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["capture", "check", "accept"])
    parser.add_argument("run")
    parser.add_argument("report", nargs="?", type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    folder = root / "factory/runs" / args.run
    if (not re.fullmatch(r"RUN-\d{8}-\d{3,}", args.run) or folder.resolve() != folder
            or not folder.is_dir() or bool(args.report) != (args.action == "capture")):
        parser.error("Provide an existing run ID and a report only for capture")
    if args.action == "capture":
        capture(root, folder, args.report)
    elif args.action == "accept":
        accept(root, folder)
    else:
        check(root, folder, baseline(root))
