#!/usr/bin/env python3
import argparse
import json
import math
import re
import sys
from pathlib import Path


def parse_skill_frontmatter(raw_text):
    result = {"valid": False, "name": "", "description": "", "body": raw_text}
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", raw_text, re.S)
    if not m:
        return result
    fm = m.group(1)
    result["body"] = m.group(2)
    result["valid"] = True

    nm = re.search(r"(?m)^\s*name\s*:\s*(.+?)\s*$", fm)
    if nm:
        result["name"] = nm.group(1).strip().strip('"').strip("'")

    fm_lines = fm.splitlines()
    for i, line in enumerate(fm_lines):
        dm = re.match(r"^\s*description\s*:\s*(.*)$", line)
        if dm:
            rest = dm.group(1).strip()
            if rest in (">-", ">", "|-", "|"):
                parts = []
                for j in range(i + 1, len(fm_lines)):
                    if re.match(r"^\s+\S", fm_lines[j]) or not fm_lines[j].strip():
                        trimmed = fm_lines[j].strip()
                        if trimmed:
                            parts.append(trimmed)
                    else:
                        break
                result["description"] = " ".join(parts).strip()
            else:
                result["description"] = rest.strip('"').strip("'")
            break
    return result


def main():
    p = argparse.ArgumentParser(description="Lint SKILL.md files and catalog budget.")
    p.add_argument("--skills-root", "-SkillsRoot", default="")
    p.add_argument("--max-description-chars", "-MaxDescriptionChars", type=int, default=1024)
    p.add_argument("--warn-tokens", "-WarnTokens", type=int, default=2500)
    p.add_argument("--max-tokens", "-MaxTokens", type=int, default=4500)
    p.add_argument("--warn-lines", "-WarnLines", type=int, default=300)
    p.add_argument("--max-lines", "-MaxLines", type=int, default=500)
    p.add_argument("--catalog-warn-count", "-CatalogWarnCount", type=int, default=12)
    p.add_argument("--catalog-fail-count", "-CatalogFailCount", type=int, default=18)
    p.add_argument("--allow-large-catalog", "-AllowLargeCatalog", action="store_true")
    args = p.parse_args()

    if args.skills_root:
        sr = Path(args.skills_root)
        if not sr.exists():
            raise FileNotFoundError(f"Skills root directory not found: '{args.skills_root}'")
        skills_root = sr.resolve()
    else:
        skills_root = Path(__file__).resolve().parents[2]

    skill_dirs = sorted([d for d in skills_root.iterdir() if d.is_dir()], key=lambda d: d.name)
    entries = []
    warnings = []
    violations = []

    for d in skill_dirs:
        skill_md = d / "SKILL.md"
        if not skill_md.is_file():
            violations.append(f"Skill directory '{d.name}' is missing required SKILL.md.")
            continue

        raw_bytes = skill_md.read_bytes()
        raw = raw_bytes.decode("utf-8", errors="replace")
        file_bytes = len(raw_bytes)
        line_count = len(re.split(r"\r?\n", raw))
        est_tokens = int(math.ceil(file_bytes / 3.5))

        fm = parse_skill_frontmatter(raw)
        skill_violations = []
        skill_warnings = []

        if not fm["valid"]:
            skill_violations.append("Missing or malformed YAML frontmatter ('---' delimiters).")
        else:
            if not fm["name"].strip():
                skill_violations.append("Missing required frontmatter field 'name'.")
            else:
                if fm["name"] != d.name:
                    skill_violations.append(f"Frontmatter name '{fm['name']}' does not match directory name '{d.name}'.")
                if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", fm["name"]):
                    skill_violations.append(f"Skill name '{fm['name']}' must be lowercase kebab-case.")

            if not fm["description"].strip():
                skill_violations.append("Missing required frontmatter field 'description'.")
            else:
                if len(fm["description"]) > args.max_description_chars:
                    skill_violations.append(
                        f"Description length ({len(fm['description'])} chars) exceeds {args.max_description_chars}-char limit."
                    )
                if not re.search(r"\b(use when|use for|trigger)\b", fm["description"], re.I):
                    skill_warnings.append("Description lacks imperative trigger phrasing ('Use when...').")
                if not re.search(r"(don't use|do not use|not for|never use)", fm["description"], re.I):
                    skill_warnings.append("Description lacks explicit negative boundary ('Don't use for...').")

        if line_count > args.max_lines:
            skill_violations.append(f"Line count ({line_count}) exceeds hard limit of {args.max_lines} lines.")
        elif line_count > args.warn_lines:
            skill_warnings.append(f"Line count ({line_count}) exceeds compact warning threshold ({args.warn_lines} lines).")

        if est_tokens > args.max_tokens:
            skill_violations.append(
                f"Estimated tokens ({est_tokens}) exceeds hard cap of {args.max_tokens} tokens (5,000-token compaction cliff)."
            )
        elif est_tokens > args.warn_tokens:
            skill_warnings.append(
                f"Estimated tokens ({est_tokens}) exceeds compact/standard sweet-spot threshold ({args.warn_tokens} tokens)."
            )

        h1_match = re.search(r"(?m)^#\s+(.+?)\s*$", fm["body"])
        if h1_match and h1_match.group(1).strip() == d.name:
            skill_warnings.append(f"H1 heading duplicates raw kebab-case skill name '{d.name}'.")

        for lm in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", fm["body"]):
            href = lm.group(1).strip()
            if re.match(r"^(https?://|mailto:|file://|#)", href, re.I):
                continue
            clean_href = href.split("#")[0].split("?")[0].strip()
            if not clean_href:
                continue
            resolved_target = d / clean_href
            if not resolved_target.exists():
                skill_violations.append(f"Broken relative link '{href}' (resolved target does not exist).")
            else:
                norm_href = re.sub(r"^\./", "", clean_href.replace("\\", "/"))
                m_sub = re.match(r"^(references|scripts|assets)/(.+)$", norm_href)
                if m_sub and "/" in m_sub.group(2):
                    skill_warnings.append(f"Link '{href}' is nested deeper than one subdirectory level inside skill folder.")

        for v in skill_violations:
            violations.append(f"[{d.name}] {v}")
        for w in skill_warnings:
            warnings.append(f"[{d.name}] {w}")

        entries.append({
            "name": d.name,
            "path": str(skill_md),
            "lines": line_count,
            "bytes": file_bytes,
            "estimatedTokens": est_tokens,
            "descriptionChars": len(fm["description"]),
            "hasTrigger": bool(re.search(r"\b(use when|use for|trigger)\b", fm["description"], re.I)),
            "hasNegBoundary": bool(re.search(r"(don't use|do not use|not for|never use)", fm["description"], re.I)),
            "warnings": skill_warnings,
            "violations": skill_violations,
            "status": "PASS" if not skill_violations else "FAIL",
        })

    catalog_status = "PASS"
    if len(skill_dirs) >= args.catalog_fail_count:
        if args.allow_large_catalog:
            catalog_status = "WARN"
            warnings.append(
                f"Skill catalog has {len(skill_dirs)} skills (>= {args.catalog_fail_count}); two-level routing is required (-AllowLargeCatalog specified)."
            )
        else:
            catalog_status = "FAIL"
            violations.append(
                f"Skill catalog has {len(skill_dirs)} skills (>= {args.catalog_fail_count}). Consolidate into references/ or adopt two-level routing to avoid semantic confusability."
            )
    elif len(skill_dirs) >= args.catalog_warn_count:
        catalog_status = "WARN"
        warnings.append(
            f"Skill catalog has {len(skill_dirs)} skills (>= {args.catalog_warn_count} warning threshold). Prefer references/ over adding new skills."
        )

    overall_pass = len(violations) == 0
    report = {
        "status": "PASS" if overall_pass else "FAIL",
        "skillsRoot": str(skills_root),
        "skillCount": len(skill_dirs),
        "catalogStatus": catalog_status,
        "limits": {
            "maxDescriptionChars": args.max_description_chars,
            "warnTokens": args.warn_tokens,
            "maxTokens": args.max_tokens,
            "warnLines": args.warn_lines,
            "maxLines": args.max_lines,
            "catalogWarnCount": args.catalog_warn_count,
            "catalogFailCount": args.catalog_fail_count,
        },
        "skills": entries,
        "warnings": warnings,
        "violations": violations,
    }
    print(json.dumps(report, indent=2))
    sys.exit(0 if overall_pass else 1)


if __name__ == "__main__":
    main()
