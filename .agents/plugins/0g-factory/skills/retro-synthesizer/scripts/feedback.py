"""Load opt-in, pre-redacted operator evidence without trusting arbitrary lesson fields."""

import json
import re
from pathlib import Path


KINDS = {"review", "correction", "gate_rejection", "manual_fix", "escaped_defect"}
FIELDS = {"source", "actor", "kind", "summary", "classification", "trace_ref"}
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
TRACE = re.compile(r"factory/runs/(RUN-\d{8}-\d+)/traces/[A-Za-z0-9][\w.-]*")
SENSITIVE = re.compile(
    r"(?i)https?://\S+|\S+@\S+|(?:authorization|password|secret|token|api[_-]?key)"
    r"\s*[:=].*|bearer\s+\S+|\b(?:gh[pousr]_|github_pat_|sk-)[\w-]+|\b[\w-]{32,}\b"
)


def load_feedback(root):
    root = Path(root).resolve()
    path = root / "factory/lessons/feedback.jsonl"
    if path.resolve() != path:
        raise ValueError("Redirected feedback file")
    if not path.exists():
        return [], []
    evidence, preferences = [], []
    sources, occurrences = {}, set()
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        error = f"Invalid feedback.jsonl line {number}"
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            raise ValueError(error) from None
        if (not isinstance(obj, dict) or set(obj) - FIELDS
                or any(not isinstance(v, str) or not v.strip() for v in obj.values())
                or obj.get("kind") not in KINDS
                or not LABEL.fullmatch(obj.get("actor", ""))
                or not LABEL.fullmatch(obj.get("source", ""))
                or SENSITIVE.search(obj["actor"]) or SENSITIVE.search(obj["source"])
                or not 0 < len(obj.get("summary", "")) <= 500):
            raise ValueError(error)
        source = obj["source"]
        obj["summary"] = SENSITIVE.sub("[redacted]", " ".join(obj["summary"].split()))
        if source in sources:
            if sources[source] != obj:
                raise ValueError(f"Conflicting source on feedback.jsonl line {number}")
            continue
        sources[source] = obj
        if (obj.get("classification") == "preference" and obj["kind"] != "manual_fix"
                and "trace_ref" not in obj):
            preferences.append(obj)
            continue
        expected = "verified_fix" if obj["kind"] == "manual_fix" else "verified_defect"
        trace = obj.get("trace_ref", "")
        match = TRACE.fullmatch(trace)
        file = root / trace
        if (obj.get("classification") != expected or not match or SENSITIVE.search(file.name)
                or file.resolve() != file
                or not file.is_file() or not file.stat().st_size):
            raise ValueError(error + ": expected classification and local verification evidence")
        occurrence = (trace, expected, obj["summary"].casefold())
        if occurrence in occurrences:
            continue
        occurrences.add(occurrence)
        evidence.append(dict(obj, id="L-feedback-" + source, scope="project", project=".",
                             run_id=match.group(1), severity="medium",
                             outcome="verified_fix" if expected == "verified_fix" else "failure",
                             _source_file=f"factory/lessons/feedback.jsonl:{number}"))
    return evidence, preferences
