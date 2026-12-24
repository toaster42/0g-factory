#!/usr/bin/env python3
"""Deterministic proposal regularization and process-leakage critic (SPEC-006)."""
import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
from pathlib import Path

ALLOWED_MODULES = frozenset({
    "intake",
    "orchestration",
    "verification",
    "context",
    "release",
    "kaizen",
})

LEAKAGE_PATTERNS = (
    ("hardcoded_project_path", re.compile(r"projects[/\\]([A-Za-z0-9._-]+)")),
    ("workspace_project_identifier", re.compile(r"\b(?:GlidePad|md-link-doctor)\b", re.IGNORECASE)),
    ("windows_user_home_path", re.compile(r"[A-Za-z]:[/\\]Users[/\\][^\s\"'`]+", re.IGNORECASE)),
    ("macos_user_home_path", re.compile(r"/Users/[^\s\"'`]+")),
    ("linux_user_home_path", re.compile(r"/home/[^\s\"'`]+")),
)

PROCESS_PATH_PREFIXES = (
    ".agents/",
    "skills/",
    "hooks/",
    "workflows/",
    "agents/",
    "rules/",
    "templates/",
    "evals/",
    "scripts/",
)

CHANGE_HEADING_RE = re.compile(r"^###\s+Change\s+\d+\b(.*)$")
DIFF_TARGET_RE = re.compile(r"^\+\+\+\s+b/(.+?)\s*$")
LESSON_ID_RE = re.compile(r"\b(?:L|LSN|LESSON)-[A-Za-z0-9][A-Za-z0-9._-]*\b")
TRACE_REF_RE = re.compile(r"factory/runs/[A-Za-z0-9._-]+/traces/[^\s`\"')]+")
PATTERN_ID_RE = re.compile(r"\b(P-\d+)\b")


def _is_placeholder_text(text):
    """Return True when section or field text is empty or unreplaced template placeholder."""
    raw = text or ""
    lines_clean = [re.sub(r"^\s*(?:>\s*|[-*]\s+)+", "", ln) for ln in raw.splitlines()]
    cleaned = re.sub(r"[`*\s]+", " ", " ".join(lines_clean)).strip()
    if not cleaned:
        return True
    if cleaned.lower() in {"tbd", "todo", "placeholder", "none", "..."}:
        return True
    if re.fullmatch(r"<[^>\n]{2,180}>", cleaned):
        return True
    if re.search(
        r"<(?:quality|cost|prune|condition|describe|insert|fill|todo|tbd|placeholder|reason|summary|skill|editcount|pass|telemetry|none|list)[^>]*>",
        cleaned,
        re.IGNORECASE,
    ):
        return True
    return False


def _extract_section_lines(lines, heading_regex):
    """Return list of (1-based line_no, text) inside the first matching H2 section."""
    start_idx = None
    for idx, line in enumerate(lines):
        if heading_regex.match(line):
            start_idx = idx + 1
            break
    if start_idx is None:
        return None
    collected = []
    for idx in range(start_idx, len(lines)):
        if re.match(r"^##\s+(?!#)", lines[idx]):
            break
        collected.append((idx + 1, lines[idx]))
    return collected


def _split_md_row(row):
    """Split a Markdown table row into stripped cells, respecting escaped pipes."""
    stripped = row.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    cells = re.split(r"(?<!\\)\|", stripped)
    return [c.replace("\\|", "|").strip() for c in cells]


def _parse_section1_table(lines):
    """Parse Pattern ID -> scope and module tags from Section 1 table."""
    sec1 = _extract_section_lines(lines, re.compile(r"^##\s+1\.", re.IGNORECASE))
    scan_lines = [line for _, line in sec1] if sec1 is not None else lines

    pattern_scopes = {}
    has_project_scope_row = False
    module_tags = []
    invalid_modules = []

    col_map = None
    for line in scan_lines:
        if "|" not in line:
            if col_map is not None and not line.strip():
                col_map = None
            continue
        cells = _split_md_row(line)
        if not cells:
            continue
        lowered = [c.lower().strip("` ") for c in cells]
        if col_map is None:
            if any("pattern" in c for c in lowered) and any("scope" in c for c in lowered):
                col_map = {
                    "pattern": next((i for i, c in enumerate(lowered) if "pattern" in c), 0),
                    "scope": next((i for i, c in enumerate(lowered) if "scope" in c), 1),
                    "module": next((i for i, c in enumerate(lowered) if "module" in c), None),
                }
            continue
        # Skip separator row
        if all(re.fullmatch(r"[:\-\s]+", c) or not c for c in cells):
            continue

        pat_idx = col_map["pattern"]
        scope_idx = col_map["scope"]
        mod_idx = col_map["module"]

        pat_cell = cells[pat_idx].strip("` ") if pat_idx < len(cells) else ""
        scope_cell = cells[scope_idx].strip("` ").lower() if scope_idx < len(cells) else ""

        pat_match = PATTERN_ID_RE.search(pat_cell)
        if pat_match:
            pid = pat_match.group(1)
            if "project" in scope_cell and "process" not in scope_cell:
                pattern_scopes[pid] = "project"
                has_project_scope_row = True
            elif "process" in scope_cell:
                pattern_scopes[pid] = "process"

        if mod_idx is not None and mod_idx < len(cells):
            raw_mod = cells[mod_idx].strip()
            if "|" not in raw_mod and "<" not in raw_mod and "..." not in raw_mod:
                for token in re.split(r"[,/]", raw_mod):
                    clean_tok = token.strip("` \t").lower()
                    if not clean_tok:
                        continue
                    if clean_tok in ALLOWED_MODULES:
                        if clean_tok not in module_tags:
                            module_tags.append(clean_tok)
                    else:
                        invalid_modules.append(clean_tok)

    # Also allow explicit Module metadata lines outside the table
    for line in lines:
        m = re.match(r"^\s*(?:[-*]\s*)?\*\*Modules?\*\*\s*:\s*(.+)$", line, re.IGNORECASE)
        if not m:
            m = re.match(r"^\s*Modules?\s*:\s*(.+)$", line, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            if "|" not in val and "<" not in val and "..." not in val:
                for token in re.split(r"[,/]", val):
                    clean_tok = token.strip("` \t").lower()
                    if clean_tok in ALLOWED_MODULES and clean_tok not in module_tags:
                        module_tags.append(clean_tok)

    return pattern_scopes, has_project_scope_row, sorted(module_tags), invalid_modules


def _extract_heading_targets(heading_rest):
    """Extract plausible file paths from a '### Change N — <target>' heading."""
    targets = []
    for bt in re.findall(r"`([^`]+)`", heading_rest):
        cand = bt.strip().lstrip("./")
        if ("/" in cand or cand.lower().endswith((".md", ".py", ".ps1", ".json", ".yml", ".yaml"))) and not PATTERN_ID_RE.fullmatch(cand):
            targets.append(cand)
    if not targets:
        cleaned = re.sub(r"^\s*[—\-–:]+\s*", "", heading_rest)
        cleaned = re.split(r"\s*\(", cleaned, maxsplit=1)[0].strip()
        cand = cleaned.lstrip("./")
        if "/" in cand or cand.lower().endswith((".md", ".py", ".ps1", ".json", ".yml", ".yaml")):
            targets.append(cand)
    return targets


def _normalize_target_path(path_str):
    return path_str.strip().replace("\\", "/").lstrip("./")


def _extract_named_section_or_field(lines, heading_re, field_re):
    """Extract text for a section heading or bold field; returns (found, body_text)."""
    for idx, line in enumerate(lines):
        if heading_re.match(line):
            level_m = re.match(r"^(#{2,4})\s+", line)
            cur_level = len(level_m.group(1)) if level_m else 2
            body = []
            for j in range(idx + 1, len(lines)):
                nxt = lines[j]
                hm = re.match(r"^(#{1,4})\s+", nxt)
                if hm and len(hm.group(1)) <= cur_level:
                    break
                body.append(nxt)
            return True, "\n".join(body).strip()

    for idx, line in enumerate(lines):
        fm = field_re.match(line)
        if fm:
            parts = [fm.group(1).strip()]
            for j in range(idx + 1, len(lines)):
                nxt = lines[j]
                if re.match(r"^#{1,4}\s+", nxt) or re.match(r"^\s*[-*]\s+\*\*", nxt):
                    break
                if not nxt.strip():
                    if parts and parts[-1]:
                        break
                    continue
                parts.append(nxt.strip())
            return True, "\n".join(p for p in parts if p).strip()

    return False, ""


def check_proposal_file(proposal_path, max_edits=3):
    """Validate a Kaizen promotion proposal for edit budget, process leakage, and completeness."""
    p = Path(proposal_path)
    if not p.is_file():
        return {
            "status": "FAIL",
            "proposalPath": str(p),
            "editCount": 0,
            "maxEdits": max_edits,
            "moduleTags": [],
            "leakageFindings": [],
            "missingSections": [],
            "violations": [f"Proposal file not found: {p}"],
        }

    raw_text = p.read_text(encoding="utf-8", errors="replace")
    lines = raw_text.splitlines()

    pattern_scopes, has_project_scope_row, module_tags, invalid_modules = _parse_section1_table(lines)

    # Locate Section 3: Proposed Diffs (fallback to entire document if missing)
    sec3 = _extract_section_lines(lines, re.compile(r"^##\s+3\.\s*Proposed\s+Diffs\b", re.IGNORECASE))
    if sec3 is None:
        sec3 = [(idx + 1, line) for idx, line in enumerate(lines)]

    # Split Section 3 into Change blocks
    blocks = []
    current = {"heading": "", "heading_rest": "", "lines": []}
    for line_no, line in sec3:
        cm = CHANGE_HEADING_RE.match(line)
        if cm:
            if current["heading"] or current["lines"]:
                blocks.append(current)
            current = {
                "heading": line,
                "heading_rest": cm.group(1),
                "lines": [(line_no, line)],
            }
        else:
            current["lines"].append((line_no, line))
    if current["heading"] or current["lines"]:
        blocks.append(current)

    change_headings = sum(1 for b in blocks if b["heading"])
    unique_diff_targets = set()
    leakage_findings = []
    violations = []

    for blk in blocks:
        blk_diff_targets = set()
        for _, line in blk["lines"]:
            dm = DIFF_TARGET_RE.match(line)
            if dm:
                target = _normalize_target_path(dm.group(1))
                if target and target != "/dev/null" and target != "dev/null":
                    unique_diff_targets.add(target)
                    blk_diff_targets.add(target)

        heading_targets = [_normalize_target_path(t) for t in _extract_heading_targets(blk["heading_rest"])]
        all_blk_targets = list(blk_diff_targets) + heading_targets
        ref_pids = PATTERN_ID_RE.findall(blk["heading_rest"])
        ref_scopes = [pattern_scopes[pid] for pid in ref_pids if pid in pattern_scopes]

        is_process_path = any(
            t.lower() == "agents.md" or any(t.lower().startswith(pref) for pref in PROCESS_PATH_PREFIXES)
            for t in all_blk_targets
        )
        is_project_path = any(t.lower().startswith("projects/") for t in all_blk_targets) and not is_process_path

        if is_process_path:
            is_process_block = True
        elif "process" in ref_scopes:
            is_process_block = True
        elif "project" in ref_scopes or is_project_path:
            is_process_block = False
        else:
            is_process_block = not has_project_scope_row

        if not is_process_block:
            continue

        has_fence = any(line.strip().startswith("```") for _, line in blk["lines"])
        in_fence = False
        for line_no, line in blk["lines"]:
            if has_fence:
                if line.strip().startswith("```"):
                    in_fence = not in_fence
                    continue
                if not in_fence:
                    continue
            if not line.startswith("+") or line.startswith("+++"):
                continue
            added = line[1:]
            seen_patterns_on_line = set()
            for label, regex in LEAKAGE_PATTERNS:
                for match in regex.finditer(added):
                    if label == "hardcoded_project_path":
                        sub = match.group(1)
                        if re.fullmatch(r"\.+", sub):
                            continue
                    if label in seen_patterns_on_line:
                        continue
                    seen_patterns_on_line.add(label)
                    snippet = line.strip()[:160]
                    leakage_findings.append({
                        "line": line_no,
                        "pattern": label,
                        "snippet": snippet,
                    })
                    violations.append(
                        f"Process-leakage ({label}) at line {line_no}: {snippet}"
                    )

    edit_count = max(change_headings, len(unique_diff_targets))
    if edit_count > max_edits:
        violations.append(
            f"Atomic edit budget exceeded: {edit_count} distinct target edits > maxEdits ({max_edits})."
        )

    # Evidence & regularization completeness checks
    missing_sections = []

    lesson_ids = [
        lid for lid in LESSON_ID_RE.findall(raw_text)
        if not lid.endswith(".") and lid.split("-", 1)[1].lower() not in {"id", "nnn", "xxx"}
    ]
    trace_refs = [
        tr for tr in TRACE_REF_RE.findall(raw_text)
        if not tr.endswith("...")
    ]
    if not lesson_ids and not trace_refs:
        missing_sections.append("Supporting Lesson IDs / Trace Refs")
        violations.append("Missing cited supporting lesson IDs (L-...) or trace refs (factory/runs/.../traces/...).")

    if invalid_modules:
        violations.append(
            f"Invalid module tag(s): {', '.join(sorted(set(invalid_modules)))}. Allowed: {', '.join(sorted(ALLOWED_MODULES))}."
        )
    if not module_tags:
        missing_sections.append("Module Tag")
        violations.append(
            f"Missing valid module tag from allowed set ({', '.join(sorted(ALLOWED_MODULES))})."
        )

    pareto_found, pareto_body = _extract_named_section_or_field(
        lines,
        re.compile(r"^#{2,4}\s+.*Pareto\s+Cost\s+Justification\b", re.IGNORECASE),
        re.compile(r"^\s*(?:[-*]\s*)?\*\*Pareto\s+Cost\s+Justification\*\*\s*:\s*(.*)$", re.IGNORECASE),
    )
    if not pareto_found or _is_placeholder_text(pareto_body):
        missing_sections.append("Pareto Cost Justification")
        violations.append("Missing or placeholder 'Pareto Cost Justification' section/field.")

    prune_found, prune_body = _extract_named_section_or_field(
        lines,
        re.compile(r"^#{2,4}\s+.*Candidates\s+to\s+Prune(?:\s*/\s*Simplify)?\b", re.IGNORECASE),
        re.compile(r"^\s*(?:[-*]\s*)?\*\*Candidates\s+to\s+Prune(?:\s*/\s*Simplify)?\*\*\s*:\s*(.*)$", re.IGNORECASE),
    )
    if not prune_found or _is_placeholder_text(prune_body):
        missing_sections.append("Candidates to Prune / Simplify")
        violations.append("Missing or placeholder 'Candidates to Prune / Simplify' section.")

    doctor_heading = "Model-Upgrade Subtraction Audit (/doctor)"
    doctor = re.search(r"(?ms)^###[ \t]+" + re.escape(doctor_heading) +
                       r"[ \t]*$\n(.*?)(?=^#{1,3}\s|\Z)", raw_text)
    body = doctor.group(1) if doctor else ""
    artifact = re.search(r"\bfactory/runs/[A-Za-z0-9][A-Za-z0-9_.-]*/doctor-audit\.json\b", body)
    finding = re.search(r"\b(?:DOC-\d+|none found)\b", body, re.I)
    if not artifact or not finding or _is_placeholder_text(body):
        missing_sections.append(doctor_heading)
        violations.append(f"Missing or incomplete '{doctor_heading}'. Cite the run's doctor-audit.json "
                          "and candidate IDs or state 'None found'.")

    status = "PASS" if not violations else "FAIL"
    return {
        "status": status,
        "proposalPath": str(p),
        "editCount": edit_count,
        "maxEdits": max_edits,
        "moduleTags": module_tags,
        "leakageFindings": leakage_findings,
        "missingSections": missing_sections,
        "violations": violations,
    }


def main():
    parser = argparse.ArgumentParser(description="Validate Kaizen proposal regularization and process leakage.")
    parser.add_argument("--proposal", "-Proposal", required=True, help="Path to proposal markdown file.")
    parser.add_argument("--max-edits", "-MaxEdits", type=int, default=3, help="Max atomic edits allowed (default: 3).")
    parser.add_argument("--json", "-Json", action="store_true", help="Print JSON report to stdout.")
    args = parser.parse_args()

    report = check_proposal_file(args.proposal, max_edits=args.max_edits)
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
