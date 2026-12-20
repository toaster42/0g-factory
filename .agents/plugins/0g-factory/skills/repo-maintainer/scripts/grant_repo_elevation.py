#!/usr/bin/env python3
"""Human-run helper for minting, listing, and revoking scoped 0G Factory elevation grants."""
import argparse
import datetime
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

VALID_ACTIONS = ("push_main", "pr_merge", "reset_hard")
VALID_BRANCHES = ("main", "master")
VALID_CONFIRM_MODES = ("force_ask", "allow")
DEFAULT_TTL_MINUTES = 15
MAX_TTL_MINUTES = 60
GRANT_ID_RE = re.compile(r"^grant-[A-Za-z0-9TZ-]+$")
SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
ISO_FRAC_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|z|[+-]\d{2}:\d{2})?$")


def resolve_grants_dir(override=""):
    if override and str(override).strip():
        return Path(override).expanduser().resolve()
    env_dir = os.environ.get("FACTORY_GRANTS_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            return (Path(local_app) / "0g-factory" / "grants").resolve()
        user_prof = os.environ.get("USERPROFILE", "").strip()
        base = Path(user_prof) if user_prof else Path.home()
        return (base / ".local" / "state" / "0g-factory" / "grants").resolve()
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".local" / "state")
    return (base / "0g-factory" / "grants").resolve()


def ensure_grants_dir(grants_dir):
    grants_dir.mkdir(parents=True, exist_ok=True)
    consumed = grants_dir / "consumed"
    consumed.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        for d in (grants_dir, consumed):
            try:
                os.chmod(d, 0o700)
            except OSError:
                pass


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)


def fmt_utc(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(raw):
    text = str(raw or "").strip()
    m = ISO_FRAC_RE.match(text)
    if m:
        base_part, frac, tz_part = m.group(1).replace(" ", "T"), m.group(2), m.group(3)
        if frac:
            frac = (frac + "000000")[:6]
            text = f"{base_part}.{frac}"
        else:
            text = base_part
        if not tz_part or tz_part in ("Z", "z"):
            text += "+00:00"
        else:
            text += tz_part
    elif text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    dt = datetime.datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def append_audit(grants_dir, record):
    audit_path = grants_dir / "audit.jsonl"
    line = json.dumps(record, separators=(",", ":")) + "\n"
    flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
    fd = os.open(str(audit_path), flags, 0o600)
    try:
        os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)


def run_git(repo_path, git_args):
    return subprocess.run(
        ["git", "-C", str(repo_path)] + list(git_args),
        capture_output=True,
        text=True,
        timeout=15,
    )


def resolve_repo_root(repo_path):
    p = Path(repo_path).expanduser().resolve()
    if not p.is_dir():
        raise ValueError(f"Repository path does not exist or is not a directory: {p}")
    res = run_git(p, ["rev-parse", "--show-toplevel"])
    if res.returncode != 0 or not res.stdout.strip():
        raise ValueError(f"Path is not inside a git repository: {p}")
    return Path(res.stdout.strip()).resolve()


def resolve_commit_sha(repo_root, ref_name):
    ref = str(ref_name or "").strip()
    if not ref or ref.startswith("-"):
        raise ValueError(f"Invalid target ref: {ref!r}")
    res = run_git(repo_root, ["rev-parse", "--verify", f"{ref}^{{commit}}"])
    sha = res.stdout.strip().lower()
    if res.returncode != 0 or not SHA40_RE.match(sha):
        raise ValueError(f"Could not resolve '{ref}' to a 40-char commit SHA in '{repo_root}': {res.stderr.strip()}")
    return sha


def list_grants(grants_dir):
    now = utc_now()
    items = []
    if grants_dir.is_dir():
        for fp in sorted(grants_dir.glob("grant-*.json")):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                exp = parse_utc(data.get("expiresAtUtc"))
                nonce = str(data.get("nonce", "")).strip().lower()
                used = bool(nonce) and (grants_dir / "consumed" / f"{nonce}.used").exists()
                items.append({
                    "grantId": data.get("grantId", fp.stem),
                    "action": data.get("action"),
                    "repoPath": data.get("repoPath"),
                    "targetBranch": data.get("targetBranch"),
                    "targetSha": data.get("targetSha"),
                    "targetPr": data.get("targetPr"),
                    "confirmMode": data.get("confirmMode"),
                    "expiresAtUtc": data.get("expiresAtUtc"),
                    "expired": exp <= now,
                    "consumed": used,
                    "path": str(fp),
                })
            except Exception as exc:
                items.append({"grantId": fp.stem, "path": str(fp), "error": str(exc)})
    print(json.dumps({"grantsDir": str(grants_dir), "grants": items}, indent=2))
    return 0


def revoke_grant(grants_dir, grant_id):
    gid = str(grant_id or "").strip()
    if not GRANT_ID_RE.match(gid):
        raise ValueError(f"Invalid grantId format: {gid!r}")
    target = (grants_dir / f"{gid}.json").resolve()
    if target.parent != grants_dir.resolve():
        raise ValueError("Grant path escapes grants directory.")
    if not target.is_file():
        print(json.dumps({"status": "NOT_FOUND", "grantId": gid, "grantsDir": str(grants_dir)}, indent=2))
        return 1
    nonce = ""
    action = ""
    repo_path = ""
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        nonce = str(data.get("nonce", "")).strip().lower()
        action = str(data.get("action", ""))
        repo_path = str(data.get("repoPath", ""))
    except Exception:
        pass
    # Claim tombstone BEFORE deleting grant file to eliminate revoke/consume race
    if re.match(r"^[0-9a-f]{32,}$", nonce):
        consumed_dir = grants_dir / "consumed"
        consumed_dir.mkdir(parents=True, exist_ok=True)
        marker = consumed_dir / f"{nonce}.used"
        try:
            fd = os.open(str(marker), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                os.write(fd, f"{gid}\nREVOKED\n{fmt_utc(utc_now())}\n".encode("utf-8"))
            finally:
                os.close(fd)
        except FileExistsError:
            pass
    target.unlink()
    append_audit(grants_dir, {
        "event": "grant_revoked",
        "timestampUtc": fmt_utc(utc_now()),
        "grantId": gid,
        "noncePrefix": nonce[:8],
        "action": action,
        "repoPath": repo_path,
    })
    print(json.dumps({"status": "REVOKED", "grantId": gid, "grantsDir": str(grants_dir)}, indent=2))
    return 0


def mint_grant(args, grants_dir):
    if args.action not in VALID_ACTIONS:
        raise ValueError(f"Invalid action {args.action!r}. Must be one of {VALID_ACTIONS}.")
    if args.confirm_mode not in VALID_CONFIRM_MODES:
        raise ValueError(f"Invalid confirm_mode {args.confirm_mode!r}. Must be one of {VALID_CONFIRM_MODES}.")
    if args.ttl_minutes < 1 or args.ttl_minutes > MAX_TTL_MINUTES:
        raise ValueError(f"TTL must be between 1 and {MAX_TTL_MINUTES} minutes (got {args.ttl_minutes}).")

    repo_root = resolve_repo_root(args.repo_path)
    target_branch = None
    target_sha = None
    target_pr = None

    if args.action == "push_main":
        branch = str(args.target_branch or "").strip()
        if branch not in VALID_BRANCHES:
            raise ValueError(f"push_main requires --target-branch main or master (got {branch!r}).")
        ref = str(args.target_ref or branch).strip()
        target_branch = branch
        target_sha = resolve_commit_sha(repo_root, ref)
    elif args.action == "pr_merge":
        if args.target_pr is None or args.target_pr < 1:
            raise ValueError("pr_merge requires --target-pr <positive integer>.")
        target_pr = int(args.target_pr)
    elif args.action == "reset_hard":
        if not args.target_ref or not str(args.target_ref).strip():
            raise ValueError("reset_hard requires --target-ref <ref-or-sha>.")
        target_sha = resolve_commit_sha(repo_root, args.target_ref)

    now = utc_now()
    expires = now + datetime.timedelta(minutes=int(args.ttl_minutes))
    nonce = secrets.token_hex(16)
    grant_id = f"grant-{now.strftime('%Y%m%dT%H%M%SZ')}-{nonce[:8]}"
    issued_by = str(args.issued_by or os.environ.get("USERNAME") or os.environ.get("USER") or "human").strip()

    doc = {
        "schemaVersion": "1",
        "grantId": grant_id,
        "nonce": nonce,
        "action": args.action,
        "repoPath": str(repo_root).replace("\\", "/"),
        "targetBranch": target_branch,
        "targetSha": target_sha,
        "targetPr": target_pr,
        "confirmMode": args.confirm_mode,
        "issuedAtUtc": fmt_utc(now),
        "expiresAtUtc": fmt_utc(expires),
        "issuedBy": issued_by,
        "reason": str(args.reason or "").strip(),
    }

    grant_path = grants_dir / f"{grant_id}.json"
    raw = (json.dumps(doc, indent=2) + "\n").encode("utf-8")
    fd = os.open(str(grant_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.write(fd, raw)
    finally:
        os.close(fd)

    append_audit(grants_dir, {
        "event": "grant_created",
        "timestampUtc": doc["issuedAtUtc"],
        "grantId": grant_id,
        "noncePrefix": nonce[:8],
        "action": doc["action"],
        "repoPath": doc["repoPath"],
        "targetBranch": target_branch,
        "targetSha": target_sha,
        "targetPr": target_pr,
        "confirmMode": doc["confirmMode"],
        "expiresAtUtc": doc["expiresAtUtc"],
        "issuedBy": issued_by,
        "reason": doc["reason"],
    })

    out = dict(doc)
    out["grantFile"] = str(grant_path)
    out["status"] = "GRANTED"
    print(json.dumps(out, indent=2))
    return 0


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Mint, list, or revoke scoped single-use 0G Factory elevation grants (human-only).",
        allow_abbrev=False,
    )
    p.add_argument("--action", "-Action", choices=VALID_ACTIONS, help="Action to grant")
    p.add_argument("--repo-path", "-RepoPath", default=".", help="Path inside target git repository")
    p.add_argument("--target-branch", "-TargetBranch", default="", help="Target branch (main|master) for push_main")
    p.add_argument("--target-ref", "-TargetRef", default="", help="Commit ref/SHA for push_main or reset_hard")
    p.add_argument("--target-pr", "-TargetPr", type=int, default=None, help="Positive integer PR number for pr_merge")
    p.add_argument("--ttl-minutes", "-TtlMinutes", type=int, default=DEFAULT_TTL_MINUTES, help="TTL in minutes (1..60)")
    p.add_argument("--confirm-mode", "-ConfirmMode", choices=VALID_CONFIRM_MODES, default="force_ask", help="Hook decision on match")
    p.add_argument("--reason", "-Reason", default="", help="Human approval reason")
    p.add_argument("--issued-by", "-IssuedBy", default="", help="Issuer label")
    p.add_argument("--list", "-List", action="store_true", help="List grants in grants dir")
    p.add_argument("--revoke", "-Revoke", default="", help="Revoke grant by grantId")
    p.add_argument("--grants-dir", "-GrantsDir", default="", help="Override grants dir (primarily for tests)")
    return p.parse_args(argv)


def main(argv=None):
    try:
        args = parse_args(argv)
        modes = sum([bool(args.list), bool(args.revoke), bool(args.action)])
        if modes != 1:
            raise ValueError("Specify exactly one mode: --action (push_main|pr_merge|reset_hard), --list, or --revoke <grantId>.")
        grants_dir = resolve_grants_dir(args.grants_dir)
        ensure_grants_dir(grants_dir)
        if args.list:
            return list_grants(grants_dir)
        if args.revoke:
            return revoke_grant(grants_dir, args.revoke)
        return mint_grant(args, grants_dir)
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
