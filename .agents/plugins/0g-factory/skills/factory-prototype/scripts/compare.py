"""Validate an intake decision and render a plain Markdown comparison."""

import argparse
import html
import json
import re
from pathlib import Path


def cell(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Every variant needs a name, behavior and decision reason")
    text = html.escape(" ".join(value.split()))
    return re.sub(r"[\[\]|]", lambda m: f"&#{ord(m[0])};", text)


def compare(record, spec):
    variants = record.get("variants")
    if not isinstance(variants, list) or len(variants) not in (2, 3):
        raise ValueError("Compare two or three variants")
    names, behaviors = set(), set()
    rows = [f"## {cell(record.get('question'))}", "",
            "| Variant | Behavior | Decision | Reason |", "| --- | --- | --- | --- |"]
    selected = record.get("selected")
    for item in variants:
        if not isinstance(item, dict):
            raise ValueError("Invalid variant")
        name, behavior, reason = (cell(item.get(k)) for k in ("name", "behavior", "reason"))
        if name.casefold() in names or behavior.casefold() in behaviors:
            raise ValueError("Give each variant a distinct name and behavior")
        names.add(name.casefold())
        behaviors.add(behavior.casefold())
        status = "Keep" if item["name"] == selected else "Reject"
        rows.append(f"| {name} | {behavior} | {status} | {reason} |")
    if selected not in [item["name"] for item in variants]:
        raise ValueError("Unresolved choice: ask the operator before proceeding")
    criteria = record.get("criteria")
    known = re.findall(r"(?m)^\s*(?:[-*]|\d+\.|\|)?\s*(?:\*\*)?(AC-\d+)(?:\*\*)?"
                       r"(?:\s*\([^)]*\))?(?:\*\*)?\s*[:|]", spec)
    if not isinstance(criteria, list) or not criteria or any(c not in known for c in criteria):
        raise ValueError("Reference existing numbered criteria from the draft spec")
    return "\n".join(rows + ["", "Verify against " + ", ".join(criteria)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("spec", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.record.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("Expected a decision object")
        print(compare(data, args.spec.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
