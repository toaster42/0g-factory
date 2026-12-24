#!/usr/bin/env python3
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
NONCE_RE = re.compile(r"^[0-9a-f]{32,}$")
GRANT_ID_RE = re.compile(r"^grant-[A-Za-z0-9TZ-]+$")
ASCII_PR_RE = re.compile(r"^[0-9]+$")
VALID_ACTIONS = {"push_main", "pr_merge", "reset_hard"}
VALID_CONFIRM_MODES = {"force_ask", "allow"}
COMPOUND_RE = re.compile(r"[;&|`\r\n<>]|\$\(|\$\{")
ISO_FRAC_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|z|[+-]\d{2}:\d{2})?$")
MAX_GRANT_TTL_SEC = 60 * 60

GIT_VALUE_FLAGS = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace",
    "--exec-path", "--config-env", "--attr-source", "--super-prefix",
}
GIT_BOOL_FLAGS = {
    "--no-pager", "--paginate", "-p", "-P", "--bare",
    "--no-replace-objects", "--literal-pathspecs", "--glob-pathspecs",
    "--noglob-pathspecs", "--icase-pathspecs", "--no-optional-locks",
    "--no-advice", "--no-lazy-fetch", "-v", "--version", "-h", "--help",
}


def resolve_workspace_root(payload):
    if isinstance(payload, dict):
        cwd = payload.get("cwd")
        if cwd and Path(cwd).exists():
            return Path(cwd)
        ws_paths = payload.get("workspacePaths")
        if isinstance(ws_paths, list) and ws_paths and Path(ws_paths[0]).exists():
            return Path(ws_paths[0])
    return Path(__file__).resolve().parents[4]


def resolve_grants_dir():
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


def emit_decision(decision, reason=""):
    obj = {"decision": decision}
    if reason and reason.strip():
        obj["reason"] = reason
    print(json.dumps(obj, separators=(",", ":")))
    sys.exit(0)


def get_target_file_path(args_obj):
    if not isinstance(args_obj, dict):
        return ""
    for prop in ("Path", "TargetFile", "AbsolutePath", "file_path"):
        val = args_obj.get(prop)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def is_case_insensitive_fs():
    return os.name == "nt" or sys.platform == "darwin"


def is_strict_absolute(p):
    s = str(p or "").strip()
    if os.name == "nt":
        return bool(re.match(r"^[A-Za-z]:[/\\]", s)) or bool(re.match(r"^\\\\[^\\]+\\[^\\]+", s))
    return s.startswith("/")


def is_absolute_any(p):
    s = str(p or "").strip()
    return bool(re.match(r"^[A-Za-z]:[/\\]", s)) or bool(re.match(r"^\\\\[^\\]+\\[^\\]+", s)) or s.startswith("/")


def strip_win_extended(s):
    if s.startswith("//?/UNC/"):
        return "//" + s[8:]
    if s.startswith("\\\\?\\UNC\\"):
        return "\\\\" + s[8:]
    if s.startswith("//?/") or s.startswith("\\\\?\\"):
        return s[4:]
    return s


def norm_path(p):
    s = strip_win_extended(str(p or "").replace("\\", "/"))
    parts = []
    for seg in s.split("/"):
        if os.name == "nt" and seg not in ("", ".", ".."):
            seg = seg.rstrip(" .")
        parts.append(seg)
    joined = "/".join(parts).rstrip("/")
    if is_case_insensitive_fs():
        joined = joined.lower()
    return joined


def norm_real_path(p, base=None):
    s = str(p or "").strip()
    if not s:
        return ""
    if base is not None and not is_absolute_any(s):
        candidate = Path(base) / s
    else:
        candidate = Path(s)
    try:
        resolved = candidate.resolve()
        return norm_path(resolved)
    except Exception:
        return norm_path(candidate)


def parse_utc(raw):
    text = str(raw or "").strip()
    if not text:
        raise ValueError("empty timestamp")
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


def tokenize_strict(cmd):
    """Strict tokenizer rejecting quote-escape differentials, mid-token quotes, and trailing backslash before quotes."""
    tokens = []
    i = 0
    n = len(cmd)
    while i < n:
        while i < n and cmd[i].isspace():
            i += 1
        if i >= n:
            break
        if cmd[i] in ("'", '"'):
            quote = cmd[i]
            i += 1
            buf = []
            while i < n and cmd[i] != quote:
                if cmd[i] == "\\" and i + 1 < n and cmd[i + 1] == quote:
                    return None
                if cmd[i] in ("'", '"'):
                    return None
                buf.append(cmd[i])
                i += 1
            if i >= n:
                return None
            if buf and buf[-1] == "\\":
                return None
            i += 1
            if i < n and not cmd[i].isspace():
                return None
            tokens.append("".join(buf))
        else:
            buf = []
            while i < n and not cmd[i].isspace():
                ch = cmd[i]
                if ch in ("'", '"'):
                    return None
                if ch == "\\" and i + 1 < n and cmd[i + 1] in ("'", '"', "\\"):
                    return None
                buf.append(ch)
                i += 1
            tokens.append("".join(buf))
    return tokens


def split_segments_lenient(cmd):
    """Split a command line into segments on ;, &&, ||, |, &, and newlines (respecting quotes)."""
    segments = []
    cur = []
    quote = None
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
            i += 1
            continue
        if ch in (";", "|", "\r", "\n"):
            seg = "".join(cur).strip()
            if seg:
                segments.append(seg)
            cur = []
            if ch == "|" and i + 1 < n and cmd[i + 1] == "|":
                i += 2
            else:
                i += 1
            continue
        if ch == "&":
            seg = "".join(cur).strip()
            if seg:
                segments.append(seg)
            cur = []
            if i + 1 < n and cmd[i + 1] == "&":
                i += 2
            else:
                i += 1
            continue
        cur.append(ch)
        i += 1
    seg = "".join(cur).strip()
    if seg:
        segments.append(seg)
    return segments


def tokenize_lenient(seg):
    """Lenient quote-stripping tokenizer for outer block/ask classification (stops at unquoted #)."""
    tokens = []
    i = 0
    n = len(seg)
    while i < n:
        while i < n and seg[i].isspace():
            i += 1
        if i >= n:
            break
        if seg[i] == "#":
            break
        buf = []
        while i < n and not seg[i].isspace():
            ch = seg[i]
            if ch in ("'", '"'):
                q = ch
                i += 1
                while i < n and seg[i] != q:
                    if seg[i] == "\\" and i + 1 < n and seg[i + 1] == q:
                        buf.append(q)
                        i += 2
                        continue
                    buf.append(seg[i])
                    i += 1
                if i < n:
                    i += 1
            else:
                if ch == "\\" and i + 1 < n and not seg[i + 1].isspace():
                    buf.append(seg[i + 1])
                    i += 2
                    continue
                buf.append(ch)
                i += 1
        tokens.append("".join(buf))
    return tokens


def strip_segment_wrappers(tokens):
    """Strip leading wrapper commands and their option flags, returning (remaining_tokens, nested_payload_str_or_None)."""
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        low = tok.lower()
        base = os.path.basename(tok).lower()
        if low in ("&", ".", "exec"):
            i += 1
            continue
        if base == "sudo":
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                fl = tokens[i].lower()
                if fl in ("-u", "-g", "-c", "-p", "-r", "-t", "-h", "--user", "--group", "--chdir", "--prompt", "--role", "--type", "--host"):
                    i += 2
                else:
                    i += 1
            continue
        if base == "env":
            i += 1
            while i < len(tokens) and (tokens[i].startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=.*", tokens[i])):
                fl = tokens[i].lower()
                if fl in ("-u", "-c", "--unset", "--chdir"):
                    i += 2
                else:
                    i += 1
            continue
        if base in ("cmd", "cmd.exe"):
            j = i + 1
            while j < len(tokens):
                fl = tokens[j].lower()
                if fl in ("/c", "/k"):
                    return [], " ".join(tokens[j + 1:])
                if fl.startswith("/"):
                    j += 1
                    continue
                break
            i = j
            continue
        if base in ("powershell", "powershell.exe", "pwsh", "pwsh.exe"):
            j = i + 1
            while j < len(tokens):
                fl = tokens[j].lower()
                if fl in ("-c", "-command") or (fl.startswith("-co") and "command".startswith(fl[1:])):
                    return [], " ".join(tokens[j + 1:])
                if fl in ("-executionpolicy", "-ep", "-windowstyle", "-w", "-outputformat", "-of", "-inputformat", "-if", "-configurationname", "-workingdirectory", "-wd"):
                    j += 2
                    continue
                if fl.startswith("-"):
                    j += 1
                    continue
                break
            break
        if base in ("bash", "bash.exe", "sh", "sh.exe", "zsh", "dash"):
            j = i + 1
            while j < len(tokens):
                fl = tokens[j].lower()
                if fl == "-c" or (fl.startswith("-") and not fl.startswith("--") and fl.endswith("c")):
                    return [], " ".join(tokens[j + 1:])
                if fl in ("-o", "--rcfile", "--init-file"):
                    j += 2
                    continue
                if fl.startswith("-"):
                    j += 1
                    continue
                break
            break
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=.*", tok):
            i += 1
            continue
        break
    return tokens[i:], None


def resolve_git_toplevel(ws):
    try:
        res = subprocess.run(
            ["git", "-C", str(ws), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return ""
        return norm_real_path(res.stdout.strip())
    except Exception:
        return ""


def resolve_current_branch(ws):
    try:
        res = subprocess.run(
            ["git", "-C", str(ws), "symbolic-ref", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode != 0:
            return ""
        return res.stdout.strip().lower()
    except Exception:
        return ""


def resolve_git_commit(ws, ref_name):
    ref = str(ref_name or "").strip()
    if not ref or ref.startswith("-"):
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", str(ws), "rev-parse", "--verify", f"{ref}^{{commit}}"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        sha = res.stdout.strip().lower()
        if res.returncode != 0 or not SHA40_RE.match(sha):
            return ""
        return sha
    except Exception:
        return ""


def strip_git_prefix_strict(tokens, ws_norm, ws):
    if not tokens:
        return None
    exe = os.path.basename(tokens[0]).lower()
    if exe not in ("git", "git.exe"):
        return None
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if tok == "-C":
            if i + 1 >= len(tokens):
                return None
            if norm_real_path(tokens[i + 1], ws) != ws_norm:
                return None
            i += 2
        elif tok.startswith("-C") and len(tok) > 2:
            if norm_real_path(tok[2:], ws) != ws_norm:
                return None
            i += 1
        elif tok == "--no-pager":
            i += 1
        elif tok.startswith("-"):
            return None
        else:
            break
    return tokens[i:]


def parse_elevated_action(cmd, ws, ws_norm):
    """Parse a single non-compound git/gh command into a normalized action spec, or None."""
    if COMPOUND_RE.search(cmd):
        return None
    tokens = tokenize_strict(cmd)
    if not tokens:
        return None

    exe = os.path.basename(tokens[0]).lower()
    if exe in ("git", "git.exe"):
        rest = strip_git_prefix_strict(tokens, ws_norm, ws)
        if not rest:
            return None
        sub = rest[0].lower()
        if sub == "push":
            allowed_flags = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--porcelain"}
            positionals = []
            for tok in rest[1:]:
                if tok.startswith("-"):
                    if tok in allowed_flags:
                        continue
                    return None
                positionals.append(tok)
            if len(positionals) != 2:
                return None
            remote, refspec = positionals
            if not remote or re.search(r"[:/\\@]", remote):
                return None
            if not refspec or refspec.startswith("+"):
                return None
            if ":" in refspec:
                parts = refspec.split(":")
                if len(parts) != 2 or not parts[0] or not parts[1]:
                    return None
                src_ref, dst_ref = parts
            else:
                src_ref = refspec
                dst_ref = refspec
            if dst_ref in ("main", "refs/heads/main"):
                branch = "main"
            elif dst_ref in ("master", "refs/heads/master"):
                branch = "master"
            else:
                return None
            sha = resolve_git_commit(ws, src_ref)
            if not sha:
                return None
            return {"action": "push_main", "targetBranch": branch, "targetSha": sha}

        if sub == "reset":
            has_hard = False
            positionals = []
            for tok in rest[1:]:
                if tok == "--hard":
                    has_hard = True
                elif tok in ("-q", "--quiet"):
                    continue
                elif tok.startswith("-"):
                    return None
                else:
                    positionals.append(tok)
            if not has_hard or len(positionals) != 1:
                return None
            sha = resolve_git_commit(ws, positionals[0])
            if not sha:
                return None
            return {"action": "reset_hard", "targetSha": sha}
        return None

    if exe in ("gh", "gh.exe") and len(tokens) >= 4:
        if os.environ.get("GH_REPO", "").strip():
            return None
        if tokens[1].lower() != "pr" or tokens[2].lower() != "merge":
            return None
        simple_flags = {"--merge", "-m", "--squash", "-s", "--rebase", "-r", "--delete-branch", "-d"}
        value_flags = {"-t", "--subject", "-b", "--body"}
        positionals = []
        i = 3
        while i < len(tokens):
            tok = tokens[i]
            if tok in simple_flags:
                i += 1
            elif tok in value_flags:
                if i + 1 >= len(tokens):
                    return None
                val = tokens[i + 1]
                if val.startswith("-") or '"' in val or "'" in val or "\\" in val:
                    return None
                i += 2
            elif tok == "--match-head-commit":
                if i + 1 >= len(tokens):
                    return None
                if not SHA40_RE.match(tokens[i + 1].lower()):
                    return None
                i += 2
            elif tok.startswith("--match-head-commit="):
                if not SHA40_RE.match(tok.split("=", 1)[1].lower()):
                    return None
                i += 1
            elif tok.startswith("--subject=") or tok.startswith("--body="):
                val = tok.split("=", 1)[1]
                if val.startswith("-") or '"' in val or "'" in val or "\\" in val:
                    return None
                i += 1
            elif tok.startswith("-"):
                return None
            else:
                positionals.append(tok)
                i += 1
        if len(positionals) != 1 or not ASCII_PR_RE.match(positionals[0]):
            return None
        pr_num = int(positionals[0])
        if pr_num < 1:
            return None
        return {"action": "pr_merge", "targetPr": pr_num}

    return None


def skip_git_global_flags(tokens):
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--":
            return tokens[i + 1:]
        if tok in GIT_VALUE_FLAGS:
            i += 2
            continue
        if tok.startswith("-C") and len(tok) > 2:
            i += 1
            continue
        if tok.startswith("-c") and len(tok) > 2:
            i += 1
            continue
        if any(tok.startswith(vf + "=") for vf in GIT_VALUE_FLAGS if vf.startswith("--")):
            i += 1
            continue
        if tok in GIT_BOOL_FLAGS:
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        break
    return tokens[i:]


def extract_git_repo_and_rest(tokens, ws):
    i = 1
    repo_dir = ws
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--":
            return repo_dir, tokens[i + 1:]
        if tok == "-C" and i + 1 < len(tokens):
            p = tokens[i + 1]
            repo_dir = Path(p) if is_absolute_any(p) else (Path(repo_dir) / p)
            i += 2
            continue
        if tok.startswith("-C") and len(tok) > 2:
            p = tok[2:]
            repo_dir = Path(p) if is_absolute_any(p) else (Path(repo_dir) / p)
            i += 1
            continue
        if tok in GIT_VALUE_FLAGS:
            i += 2
            continue
        if tok.startswith("-c") and len(tok) > 2:
            i += 1
            continue
        if any(tok.startswith(vf + "=") for vf in GIT_VALUE_FLAGS if vf.startswith("--")):
            i += 1
            continue
        if tok in GIT_BOOL_FLAGS:
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        break
    return repo_dir, tokens[i:]


def classify_git_gh_segments(cmd, ws, depth=0):
    """Tokenizer-based classifier returning set of matched policy tags across all segments (recursing into shell wrappers)."""
    tags = set()
    if depth > 3:
        # Fail closed when shell wrappers nest deeper than the recursion cap
        tags.add("wrapper_depth_exceeded")
        return tags
    for seg in split_segments_lenient(cmd):
        raw_tokens = tokenize_lenient(seg)
        tokens, nested_payload = strip_segment_wrappers(raw_tokens)
        if nested_payload:
            tags.update(classify_git_gh_segments(nested_payload, ws, depth + 1))
            continue
        if not tokens:
            continue
        exe = os.path.basename(tokens[0]).lower()
        if exe in (
            "cat",
            "type",
            "get-content",
            "gc",
            "head",
            "tail",
            "less",
            "more",
            "bat",
            "sed",
            "awk",
            "grep",
            "rg",
            "rg.exe",
            "select-string",
        ):
            for tok in tokens[1:]:
                if not tok.startswith("-") and is_secret_path(tok):
                    tags.add("secret_file_read")
                    break
        if exe in ("git", "git.exe"):
            repo_dir, rest = extract_git_repo_and_rest(tokens, ws)
            if not rest:
                continue
            sub = rest[0].lower()
            args = rest[1:]
            if sub == "commit":
                skip_next = False
                after_dd = False
                val_flags = {"-m", "--message", "-f", "-F", "--file", "-C", "--reuse-message", "-c", "--reedit-message", "--author", "--date", "--trailer", "--cleanup", "--fixup", "--squash", "-S", "--gpg-sign", "-t", "--template", "--pathspec-from-file"}
                for tok in args:
                    if skip_next:
                        skip_next = False
                        continue
                    if not after_dd and tok == "--":
                        after_dd = True
                        continue
                    if after_dd:
                        continue
                    if tok == "--no-verify":
                        tags.add("commit_no_verify")
                        break
                    if tok in val_flags:
                        skip_next = True
                        continue
                    if tok.startswith("-") and not tok.startswith("--"):
                        short_chars = tok[1:]
                        if "m" in short_chars or "F" in short_chars or "C" in short_chars or "c" in short_chars or "t" in short_chars or "S" in short_chars:
                            # If 'n' appears before the value-taking flag (e.g. -nm msg), still catch it
                            idx_n = short_chars.find("n")
                            if idx_n != -1:
                                first_val = min(
                                    [short_chars.find(ch) for ch in ("m", "F", "C", "c", "t", "S") if short_chars.find(ch) != -1]
                                )
                                if idx_n < first_val:
                                    tags.add("commit_no_verify")
                                    break
                            if short_chars[-1] in ("m", "F", "C", "c", "t", "S"):
                                skip_next = True
                        elif "n" in short_chars:
                            tags.add("commit_no_verify")
                            break
            if sub == "push":
                tags.add("git_push")
                has_force = False
                has_explicit_force = False
                has_lease = False
                targets_protected = False
                all_or_mirror = False
                pos = []
                after_dd = False
                for tok in args:
                    if not after_dd and tok == "--":
                        after_dd = True
                        continue
                    if not after_dd and tok.startswith("-"):
                        low = tok.lower()
                        if low == "--force":
                            has_force = True
                            has_explicit_force = True
                        elif low.startswith("--force-with-lease"):
                            has_lease = True
                        elif low in ("--all", "--mirror"):
                            all_or_mirror = True
                        elif not low.startswith("--") and "f" in low[1:]:
                            has_force = True
                            has_explicit_force = True
                        continue
                    pos.append(tok)
                if has_explicit_force or (has_force and not has_lease):
                    tags.add("push_force_no_lease")
                if all_or_mirror:
                    targets_protected = True
                for p in pos:
                    ref = p.lstrip("+")
                    dst = ref.split(":")[-1] if ":" in ref else ref
                    dst_low = dst.lower()
                    if dst_low in ("main", "master", "refs/heads/main", "refs/heads/master"):
                        targets_protected = True
                    elif dst_low == "head" and resolve_current_branch(repo_dir) in ("main", "master"):
                        targets_protected = True
                if len(pos) <= 1 and resolve_current_branch(repo_dir) in ("main", "master"):
                    targets_protected = True
                if targets_protected:
                    tags.add("push_main")
            elif sub == "reset":
                for tok in args:
                    if tok == "--":
                        break
                    if tok.lower() == "--hard":
                        tags.add("reset_hard")
                        break
            elif sub == "clean":
                flags = set()
                for tok in args:
                    if tok == "--":
                        break
                    low = tok.lower()
                    if low == "--force":
                        flags.add("f")
                    elif low == "--directories":
                        flags.add("d")
                    elif low.startswith("-") and not low.startswith("--"):
                        for ch in low[1:]:
                            flags.add(ch)
                if {"f", "d", "x"}.issubset(flags):
                    tags.add("clean_fdx")
        elif exe in ("gh", "gh.exe"):
            i = 1
            sub_pos = []
            while i < len(tokens) and len(sub_pos) < 2:
                tok = tokens[i]
                low = tok.lower()
                if low in ("-r", "--repo", "--hostname"):
                    i += 2
                    continue
                if low.startswith("--repo=") or (low.startswith("-r") and len(low) > 2):
                    i += 1
                    continue
                if low.startswith("-"):
                    i += 1
                    continue
                sub_pos.append(low)
                i += 1
            if sub_pos == ["pr", "merge"]:
                tags.add("pr_merge")
            elif sub_pos in (["pr", "create"], ["release", "create"]):
                tags.add("external_publish")
    return tags


def append_grant_audit(grants_dir, record):
    try:
        grants_dir.mkdir(parents=True, exist_ok=True)
        audit_path = grants_dir / "audit.jsonl"
        line = json.dumps(record, separators=(",", ":")) + "\n"
        fd = os.open(str(audit_path), os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
    except Exception:
        pass


def try_consume_elevation_grant(expected_action, cmd, ws):
    """Attempt to match and atomically consume a single-use human grant. Returns (decision, reason) or None."""
    grants_dir = None
    has_active_files = False
    try:
        grants_dir = resolve_grants_dir()
        if not grants_dir.is_dir():
            return None
        grant_files = sorted(grants_dir.glob("grant-*.json"))
        has_active_files = bool(grant_files)
        if not has_active_files:
            return None

        ws_norm = norm_real_path(ws)
        parsed = parse_elevated_action(cmd, ws, ws_norm)
        if not parsed or parsed.get("action") != expected_action:
            append_grant_audit(grants_dir, {
                "event": "grant_denied",
                "timestampUtc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "action": expected_action,
                "repoPath": ws_norm,
                "reason": "command_parse_or_compound_rejected",
                "command": cmd,
            })
            return None

        toplevel_norm = resolve_git_toplevel(ws)
        if not toplevel_norm:
            return None

        now = datetime.datetime.now(datetime.timezone.utc)
        consumed_dir = grants_dir / "consumed"

        for fp in grant_files:
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            if str(data.get("schemaVersion", "")) != "1":
                continue
            grant_id = str(data.get("grantId", "")).strip()
            nonce = str(data.get("nonce", "")).strip().lower()
            action = str(data.get("action", "")).strip()
            repo_raw = str(data.get("repoPath", "")).strip()
            confirm_mode = data.get("confirmMode")

            if not GRANT_ID_RE.match(grant_id) or not NONCE_RE.match(nonce):
                continue
            if action != expected_action or action not in VALID_ACTIONS:
                continue
            if not isinstance(confirm_mode, str) or confirm_mode not in VALID_CONFIRM_MODES:
                continue
            if not repo_raw or not is_strict_absolute(repo_raw):
                continue
            repo_norm = norm_real_path(repo_raw)
            if repo_norm != ws_norm or repo_norm != toplevel_norm:
                continue
            try:
                issued = parse_utc(data.get("issuedAtUtc"))
                expires = parse_utc(data.get("expiresAtUtc"))
            except Exception:
                continue
            if expires <= now or issued > expires or issued > (now + datetime.timedelta(seconds=60)) or (expires - issued).total_seconds() > MAX_GRANT_TTL_SEC:
                continue

            if action == "push_main":
                if str(data.get("targetBranch", "")).strip() != parsed.get("targetBranch"):
                    continue
                if str(data.get("targetSha", "")).strip().lower() != parsed.get("targetSha"):
                    continue
            elif action == "reset_hard":
                if str(data.get("targetSha", "")).strip().lower() != parsed.get("targetSha"):
                    continue
            elif action == "pr_merge":
                pr_val = data.get("targetPr")
                if not isinstance(pr_val, int) or isinstance(pr_val, bool) or pr_val != parsed.get("targetPr"):
                    continue

            # Atomic single-use nonce claim
            consumed_dir.mkdir(parents=True, exist_ok=True)
            marker = consumed_dir / f"{nonce}.used"
            try:
                fd = os.open(str(marker), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                try:
                    os.write(fd, f"{grant_id}\n{now.strftime('%Y-%m-%dT%H:%M:%SZ')}\n".encode("utf-8"))
                finally:
                    os.close(fd)
            except (FileExistsError, OSError):
                continue

            try:
                fp.replace(fp.with_suffix(".json.consumed"))
            except OSError:
                try:
                    fp.unlink()
                except OSError:
                    pass

            append_grant_audit(grants_dir, {
                "event": "grant_consumed",
                "timestampUtc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "grantId": grant_id,
                "noncePrefix": nonce[:8],
                "action": action,
                "repoPath": repo_norm,
                "decision": confirm_mode,
                "command": cmd,
            })
            return (
                confirm_mode,
                f"Factory Elevation Grant ({grant_id}) consumed for '{action}' on pinned target.",
            )

        append_grant_audit(grants_dir, {
            "event": "grant_denied",
            "timestampUtc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "action": expected_action,
            "repoPath": ws_norm,
            "reason": "no_matching_valid_grant",
            "command": cmd,
        })
    except Exception:
        return None
    return None


SECRET_ALLOWLIST_BASENAMES = {
    ".env.example",
    ".env.sample",
    ".env.template",
}

SECRET_DENY_BASENAMES = {
    ".env",
    "credentials.json",
    ".npmrc",
    ".pypirc",
    ".netrc",
    ".git-credentials",
}


def is_secret_path(target_path):
    """Return True if path refers to a secret/credential file (allowing safe .env templates)."""
    if not target_path:
        return False
    norm = str(target_path).replace("\\", "/").strip()
    if not norm:
        return False
    base = os.path.basename(norm.rstrip("/")).lower()
    if not base:
        return False
    if base in SECRET_ALLOWLIST_BASENAMES:
        return False
    if base in SECRET_DENY_BASENAMES:
        return True
    if base.startswith(".env."):
        return True
    if base.endswith((".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")):
        return True
    if base.startswith(("id_rsa", "id_ed25519", "id_dsa", "service-account")) and not base.endswith(".pub"):
        return True
    if re.search(r"(^|/)\.ssh/(?!.*\.pub$)", norm, re.I):
        return True
    return False


def is_protected_builder_path(target_path, ws=None):
    """Protect .github/workflows/* and acceptance tests when FACTORY_WAVE_ROLE=builder."""
    if os.environ.get("FACTORY_WAVE_ROLE", "").strip().lower() != "builder":
        return False
    if not target_path:
        return False
    norm_t = norm_real_path(target_path, ws) if ws else norm_path(target_path)
    norm_raw = norm_path(target_path)
    for cand in (norm_t, norm_raw):
        if re.search(r"(^|/)\.github/workflows(/|$)", cand, re.I):
            return True
        if re.search(r"(^|/)(?:tests?/)?acceptance(/|$)", cand, re.I):
            return True
        if re.search(r"(^|/)test_acceptance[^/]*\.(?:py|js|ts|ps1)$", cand, re.I):
            return True
    return False


def is_grants_path(target_path, ws=None):
    norm_target = norm_real_path(target_path, ws)
    if re.search(r"(^|/)0g-factory/grants(/|$)", norm_target, re.I):
        return True
    norm_raw = norm_path(target_path)
    if re.search(r"(^|/)0g-factory/grants(/|$)", norm_raw, re.I):
        return True
    env_dir = os.environ.get("FACTORY_GRANTS_DIR", "").strip()
    if env_dir:
        norm_env = norm_real_path(env_dir)
        if norm_target == norm_env or norm_target.startswith(norm_env + "/"):
            return True
    try:
        default_dir = norm_real_path(resolve_grants_dir())
        if norm_target == default_dir or norm_target.startswith(default_dir + "/"):
            return True
    except Exception:
        pass
    return False


def is_benign_script_inspection(cmd):
    if COMPOUND_RE.search(cmd):
        return False
    tokens = tokenize_strict(cmd)
    if not tokens:
        return False
    exe = os.path.basename(tokens[0]).lower()
    if exe in ("git", "git.exe"):
        i = 1
        while i < len(tokens):
            tok = tokens[i]
            if tok == "-C" and i + 1 < len(tokens):
                i += 2
            elif tok.startswith("-C") and len(tok) > 2:
                i += 1
            elif tok == "--no-pager":
                i += 1
            elif tok.startswith("-"):
                return False
            else:
                break
        return i < len(tokens) and tokens[i].lower() in ("status", "diff", "log", "show", "add", "blame", "ls-files", "rev-parse")
    return exe in ("select-string", "rg", "rg.exe", "grep", "grep.exe")


def is_grant_tamper_command(cmd):
    # PowerShell encoded commands cannot be statically verified
    if re.search(r"(?im)\b(?:powershell|pwsh)(?:\.exe)?\b[^\r\n]*\s-(?:e|en|ec|enc[a-z]*)(?:[\s:]|$)", cmd):
        return True

    # Any mention of grant_repo_elevation.{ps1,py} is denied unless strictly a benign read-only git/search inspection
    if re.search(r"(?im)grant_repo_elevation\.(?:ps1|py)\b", cmd):
        if not is_benign_script_inspection(cmd):
            return True

    # Any shell command referencing the grants directory is denied
    if re.search(r"(?im)0g-factory[\\/]+grants(?:\b|[\\/.:])", cmd):
        return True
    env_dir = os.environ.get("FACTORY_GRANTS_DIR", "").strip()
    if env_dir:
        norm_cmd = cmd.replace("\\", "/").lower()
        norm_env = strip_win_extended(env_dir.replace("\\", "/")).rstrip("/").lower()
        if norm_env and norm_env in norm_cmd:
            return True
    return False


def main():
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            emit_decision(
                "ask",
                "Factory Safety Gate: Empty PreToolUse payload; deferring to standard confirmation.",
            )
        payload = json.loads(raw)
        ws = resolve_workspace_root(payload)

        tool_call = payload.get("toolCall") if isinstance(payload, dict) else None
        tool_name = str(tool_call.get("name", "")) if isinstance(tool_call, dict) else ""
        args_obj = tool_call.get("args") if isinstance(tool_call, dict) else None

        # 1. Command safety & Gate 2 release protection
        if tool_name == "run_command" and isinstance(args_obj, dict) and args_obj.get("CommandLine"):
            cmd = str(args_obj["CommandLine"])

            # Unconditional anti-tamper guard (never grantable)
            if is_grant_tamper_command(cmd):
                emit_decision(
                    "deny",
                    "Factory Security Gate: Agents cannot invoke grant_repo_elevation, run encoded PowerShell commands, or access the elevation grants directory.",
                )

            tags = classify_git_gh_segments(cmd, ws)

            # Permanently non-grantable hard-deny patterns
            if "wrapper_depth_exceeded" in tags:
                emit_decision(
                    "deny",
                    "Factory Security Gate: Nested shell wrapper depth exceeded limit (>3); failing closed.",
                )
            if "secret_file_read" in tags:
                emit_decision(
                    "deny",
                    "Factory Security Gate: Reading secret or credential files (.env, *.pem, *.key, credentials.json, etc.) is blocked to prevent secrets entering context.",
                )
            if "commit_no_verify" in tags:
                emit_decision(
                    "deny",
                    "Factory Safety Gate: 'git commit --no-verify' / '-n' is blocked. Fix the hook failure instead of bypassing git hooks.",
                )
            if "push_force_no_lease" in tags:
                emit_decision(
                    "deny",
                    "Factory Safety Gate: Force-pushing without --force-with-lease is blocked. Use a feature branch and Gate 2 approval.",
                )
            if "clean_fdx" in tags:
                emit_decision(
                    "deny",
                    "Factory Safety Gate: 'git clean -fdx' is blocked to protect untracked artifacts and local state.",
                )
            if re.search(r"\brm\s+-rf\s+(/|\*|\.\.)\b", cmd, re.I) or re.search(
                r"""Remove-Item[^\r\n]*-Recurse[^\r\n]*-Force[^\r\n]*([A-Za-z]:\\["']?(\s|$)|/\s*$)""",
                cmd,
                re.I,
            ):
                emit_decision(
                    "deny",
                    "Factory Safety Gate: Destructive root/wildcard recursive deletion is blocked.",
                )
            if (
                re.search(r"\b(curl|wget)\s+[^\r\n|]+?\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", cmd, re.I)
                or re.search(
                    r"\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\s+[^\r\n|]+?\|\s*(?:iex|Invoke-Expression)\b",
                    cmd,
                    re.I,
                )
                or re.search(
                    r"\b(iex|Invoke-Expression)\s*\(\s*(?:New-Object\s+Net\.WebClient|\(?.*?(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm))",
                    cmd,
                    re.I,
                )
            ):
                emit_decision(
                    "deny",
                    "Factory Supply-Chain Gate: Piped remote script execution (curl/wget | sh or iwr/irm | iex) is blocked.",
                )

            # Grant-eligible hard-deny patterns (Option B scoped single-use human grants)
            if "push_main" in tags:
                granted = try_consume_elevation_grant("push_main", cmd, ws)
                if granted:
                    emit_decision(granted[0], granted[1])
                emit_decision(
                    "deny",
                    "Factory Safety Gate: Direct pushes to main/master are blocked. Push a feature branch and open a PR, or request a human-minted 'push_main' elevation grant.",
                )
            if "reset_hard" in tags:
                granted = try_consume_elevation_grant("reset_hard", cmd, ws)
                if granted:
                    emit_decision(granted[0], granted[1])
                emit_decision(
                    "deny",
                    "Factory Safety Gate: 'git reset --hard' is blocked to prevent silent work loss. Request a human-minted 'reset_hard' elevation grant if explicitly approved.",
                )
            if "pr_merge" in tags:
                granted = try_consume_elevation_grant("pr_merge", cmd, ws)
                if granted:
                    emit_decision(granted[0], granted[1])
                emit_decision(
                    "deny",
                    "Factory Gate 2: Merging PRs autonomously is blocked. Human approval or a human-minted 'pr_merge' elevation grant is required.",
                )

            if (
                "external_publish" in tags
                or "git_push" in tags
                or re.search(
                    r"\b(npm\s+publish|pnpm\s+publish|twine\s+upload|cargo\s+publish|docker\s+push)\b",
                    cmd,
                    re.I,
                )
            ):
                emit_decision(
                    "force_ask",
                    "Factory Gate 2: External publish, push, or PR creation requires explicit human confirmation.",
                )
            if re.search(r"\bnpm\s+config\s+set\s+registry\b", cmd, re.I) or re.search(
                r"\bpip\s+install[^\r\n]*--(extra-)?index-url\b", cmd, re.I
            ):
                emit_decision(
                    "force_ask",
                    "Factory Supply-Chain Gate: Overriding a package registry URL requires explicit human confirmation.",
                )

            if args_obj.get("BypassSandbox") is True:
                emit_decision(
                    "ask",
                    "Command requests sandbox bypass; deferring to user permission policy.",
                )

            emit_decision("allow")

        # 1b. Secret-read protection on read/search tools (before contents enter context)
        read_tools = {"read_file", "view_file", "grep_search"}
        if tool_name in read_tools and isinstance(args_obj, dict):
            read_target = get_target_file_path(args_obj) or str(
                args_obj.get("SearchPath") or args_obj.get("DirectoryPath") or ""
            ).strip()
            if read_target and is_secret_path(read_target):
                emit_decision(
                    "deny",
                    "Factory Security Gate: Reading secret or credential files (.env, *.pem, *.key, credentials.json, etc.) is blocked to prevent secrets entering context.",
                )
            emit_decision("allow")

        # 2. Anti-tamper & Kaizen No-Silent-Self-Modification Guard on file write/edit tools
        file_edit_tools = {
            "write_file",
            "edit_file",
            "write_to_file",
            "replace_file_content",
            "multi_replace_file_content",
        }
        if tool_name in file_edit_tools:
            target_path = get_target_file_path(args_obj)
            if target_path:
                if is_grants_path(target_path, ws):
                    emit_decision(
                        "deny",
                        "Factory Security Gate: Direct writes to the elevation grants directory are permanently blocked.",
                    )
                if is_protected_builder_path(target_path, ws):
                    emit_decision(
                        "deny",
                        "Factory Safety Gate: Builder waves cannot modify .github/workflows/* or acceptance tests.",
                    )

                norm_target = norm_real_path(target_path, ws)
                norm_ws = norm_real_path(ws)

                env_plugin_root = os.environ.get("PLUGIN_ROOT", "").strip()
                if env_plugin_root and Path(env_plugin_root).exists():
                    resolved_plugin_root = Path(env_plugin_root).resolve()
                else:
                    resolved_plugin_root = Path(__file__).resolve().parents[1]

                global_plugin_root = norm_real_path(resolved_plugin_root)
                ws_plugin_root = norm_real_path(ws / ".agents" / "plugins" / "0g-factory")
                active_run_file = ws / "factory" / "runs" / ".active_run"

                if active_run_file.is_file():
                    active_status = ""
                    try:
                        active = json.loads(active_run_file.read_text(encoding="utf-8"))
                        active_status = str(active.get("status", ""))
                    except Exception:
                        active_status = "implementing"

                    if active_status in ("implementing", "verifying"):
                        root_agents = norm_real_path(ws / "AGENTS.md")
                        is_plugin_edit = (
                            norm_target.startswith(ws_plugin_root + "/")
                            or norm_target == ws_plugin_root
                            or norm_target.startswith(global_plugin_root + "/")
                            or norm_target == global_plugin_root
                            or bool(re.search(r"/\.agents/plugins/0g-factory(/|$)", norm_target, re.I))
                            or bool(re.search(r"/\.gemini/config/plugins/0g-factory(/|$)", norm_target, re.I))
                        )
                        is_root_rule_edit = norm_target == root_agents or norm_path(target_path) == "agents.md"
                        if is_plugin_edit or is_root_rule_edit:
                            emit_decision(
                                "force_ask",
                                "Kaizen Gate (No Silent Self-Modification): Direct edits to 0g-factory plugin files or root AGENTS.md during an active product run require explicit approval. Record a lesson in factory/lessons/raw/ or author a Promotion Proposal in factory/proposals/ instead.",
                            )

                targets_plugin_or_agents = bool(
                    re.search(r"(^|/)\.agents/", norm_target, re.I)
                ) or norm_target.startswith(global_plugin_root + "/")
                if targets_plugin_or_agents and re.search(
                    r"\.(pyc|pyo|exe|dll|so|dylib|wasm)$", norm_target, re.I
                ):
                    emit_decision(
                        "force_ask",
                        "Factory Supply-Chain Gate: Writing binary or compiled bytecode artifacts into .agents/ or plugin directories requires explicit human confirmation.",
                    )

                in_workspace = norm_target.startswith(norm_ws + "/") or norm_target == norm_ws
                in_brain = "/.gemini/antigravity/brain/" in norm_target.lower()
                if is_absolute_any(target_path) and not in_workspace and not in_brain:
                    emit_decision(
                        "ask",
                        "Write targets a path outside the active workspace; deferring to user permission policy.",
                    )

            emit_decision("allow")

        emit_decision("allow")
    except Exception:
        emit_decision(
            "ask",
            "Factory Safety Gate encountered an internal error; deferring to standard confirmation.",
        )


if __name__ == "__main__":
    main()
