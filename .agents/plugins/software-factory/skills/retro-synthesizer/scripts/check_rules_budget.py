#!/usr/bin/env python3
import argparse
import json
import math
import os
import re
import sys
from pathlib import Path


IGNORED_DIRS = {
    "node_modules", ".git", ".venv", "venv", "target", "dist", "build",
    "bin", "obj", ".next", ".dart_tool", "__pycache__",
}


def main():
    p = argparse.ArgumentParser(description="Check AGENTS.md / GEMINI.md rules budget.")
    p.add_argument("--workspace-root", "-WorkspaceRoot", default="")
    p.add_argument("--extra-files", "-ExtraFiles", nargs="*", default=[])
    p.add_argument("--per-file-byte-cap", "-PerFileByteCap", type=int, default=24000)
    p.add_argument("--aggregate-token-budget", "-AggregateTokenBudget", type=int, default=20000)
    args = p.parse_args()

    ws = Path(args.workspace_root).resolve() if args.workspace_root and Path(args.workspace_root).exists() else Path.cwd().resolve()

    rule_files = []
    seen = set()

    def add_rule_file(path_obj):
        if path_obj and path_obj.is_file():
            resolved = path_obj.resolve()
            key = os.path.normcase(str(resolved))
            if key not in seen:
                seen.add(key)
                rule_files.append(resolved)

    plugin_rules = Path(__file__).resolve().parents[3] / "rules" / "AGENTS.md"
    for cand in (
        ws / "AGENTS.md",
        ws / "GEMINI.md",
        ws / ".agents" / "plugins" / "software-factory" / "rules" / "AGENTS.md",
        plugin_rules,
    ):
        add_rule_file(cand)

    projects_dir = ws / "projects"
    if projects_dir.is_dir():
        for root, dirs, files in os.walk(projects_dir):
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
            for fn in files:
                if fn in ("AGENTS.md", "GEMINI.md"):
                    add_rule_file(Path(root) / fn)

    for ef in args.extra_files:
        if ef:
            add_rule_file(Path(ef))

    entries = []
    total_bytes = 0
    total_est_tokens = 0
    violations = []

    for rf in rule_files:
        file_bytes = rf.stat().st_size
        first_line = ""
        try:
            with open(rf, "r", encoding="utf-8", errors="ignore") as f:
                first_line = f.readline().strip()
        except OSError:
            pass
        has_frontmatter = first_line == "---"
        est_tokens = int(math.ceil(file_bytes / 3.5))

        file_ok = True
        if file_bytes > args.per_file_byte_cap:
            file_ok = False
            violations.append(f"File '{rf}' is {file_bytes} bytes (exceeds {args.per_file_byte_cap}-byte cap).")
        if has_frontmatter:
            file_ok = False
            violations.append(f"Rule file '{rf}' starts with '---' YAML frontmatter (AGENTS.md / GEMINI.md rules must be plain Markdown).")

        total_bytes += file_bytes
        total_est_tokens += est_tokens

        entries.append({
            "path": str(rf),
            "bytes": file_bytes,
            "perFileByteCap": args.per_file_byte_cap,
            "estimatedTokens": est_tokens,
            "hasFrontmatter": has_frontmatter,
            "status": "PASS" if file_ok else "FAIL",
        })

    if total_est_tokens > args.aggregate_token_budget:
        violations.append(
            f"Aggregate estimated rules tokens ({total_est_tokens}) exceeds {args.aggregate_token_budget}-token budget. Demote verbose guidance to Skills."
        )

    overall_pass = len(violations) == 0
    report = {
        "status": "PASS" if overall_pass else "FAIL",
        "perFileByteCap": args.per_file_byte_cap,
        "aggregateTokenBudget": args.aggregate_token_budget,
        "totalBytes": total_bytes,
        "totalEstimatedTokens": total_est_tokens,
        "budgetUtilizationPct": round((total_est_tokens / float(args.aggregate_token_budget)) * 100, 2),
        "files": entries,
        "violations": violations,
    }
    print(json.dumps(report, indent=2))
    sys.exit(0 if overall_pass else 1)


if __name__ == "__main__":
    main()
