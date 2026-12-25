"""SPEC-016 discovery artifacts and feedback ingestion."""

import asyncio
import contextlib
import io
import json
import runpy
import tempfile
import unittest
from pathlib import Path

from test_workflows import _run_wf_mock


PLUGIN = Path(__file__).resolve().parents[1] / ".agents/plugins/0g-factory"
SKILLS = PLUGIN / "skills"
compare = runpy.run_path(str(SKILLS / "factory-prototype/scripts/compare.py"))["compare"]
load_feedback = runpy.run_path(str(SKILLS / "retro-synthesizer/scripts/feedback.py"))["load_feedback"]


class Discovery(unittest.TestCase):
    def test_example_and_unresolved_choices(self):
        guide = (SKILLS / "factory-prototype/SKILL.md").read_text(encoding="utf-8")
        record = json.loads(guide.split("```json")[1].split("```")[0])
        spec = "- AC-2: Restore with one click."
        report = compare(record, spec)
        self.assertIn("Keep", report)
        self.assertIn("Reject", report)
        for update in (dict(selected=""), dict(criteria=["AC-4"]),
                       dict(variants=record["variants"][:1]), dict(variants=record["variants"] * 2),
                       dict(variants=record["variants"] + record["variants"][:1])):
            with self.assertRaises(ValueError):
                compare(dict(record, **update), spec)

    def test_trigger_fixture(self):
        suite = json.loads((PLUGIN / "evals/prototype-triggers.json").read_text())
        cases = suite["skills"]["factory-prototype"]
        self.assertEqual(len(cases), len({item["id"] for item in cases}))
        for split in ("train", "val", "test"):
            self.assertEqual({True, False}, {c["should_trigger"] for c in cases if c["split"] == split})

        async def route(role, tname, prompt, schema, model):
            self.assertIn("factory-prototype", prompt)
            self.assertIn("FP-TP01", prompt)
            self.assertNotIn("FP-P01", prompt)
            return {"decisions": [{"id": "FP-TP01", "selected_skill": "factory-prototype"},
                                  {"id": "FP-TN01", "selected_skill": "NONE"}]}

        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            args = dict(plugin_root=str(PLUGIN), mode="triggers", run_id="EVAL-PROTOTYPE",
                        split="test", trials=1, eval_models=["flash", "pro"],
                        suite_path=str(PLUGIN / "evals/prototype-triggers.json"))
            asyncio.run(_run_wf_mock("eval_skills.py", Path(tmp), args, route))
            report = Path(tmp) / "factory/runs/EVAL-PROTOTYPE/skill-eval-report.json"
            tiers = json.loads(report.read_text(encoding="utf-8"))["trigger_eval"]["by_tier"]
            for model in ("flash", "pro"):
                self.assertEqual(tiers[model]["metrics"]["factory-prototype"]["f1"], 1)

    def test_decision_and_review_guidance(self):
        for path in [SKILLS / "factory-intake/SKILL.md", SKILLS / "factory-prototype/SKILL.md",
                     SKILLS / "retro-synthesizer/SKILL.md", PLUGIN / "agents/factory_reviewer.md"]:
            self.assertIn("Standard, Dim and Dark", path.read_text(encoding="utf-8"))


class Feedback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "factory/lessons/feedback.jsonl"
        self.path.parent.mkdir(parents=True)
        trace = "factory/runs/RUN-20261225-001/traces/repro.txt"
        (self.root / trace).parent.mkdir(parents=True)
        (self.root / trace).write_text("Expected 1, got 2")
        self.record = dict(kind="review", source="pr-45", actor="reviewer",
                           summary="Quota wrong for test@example.org, token=private",
                           classification="verified_defect", trace_ref=trace)

    def write(self, *records):
        self.path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    def test_kinds_and_evidence(self):
        self.assertEqual(load_feedback(self.root), ([], []))
        for kind in ("review", "gate_rejection", "correction", "manual_fix", "escaped_defect"):
            cls = "verified_fix" if kind == "manual_fix" else "verified_defect"
            self.write(dict(self.record, kind=kind, classification=cls))
            rows, _ = load_feedback(self.root)
            self.assertEqual(rows[0]["scope"], "project")
            self.assertEqual(rows[0]["outcome"], "verified_fix" if kind == "manual_fix" else "failure")
        for change in (dict(kind="manual_fix"), dict(trace_ref="../escaped"),
                       dict(trace_ref=self.record["trace_ref"] + ".missing"),
                       dict(actor=""), dict(severity="critical"), dict(scope="process")):
            self.write(dict(self.record, **change))
            with self.assertRaises(ValueError):
                load_feedback(self.root)
        self.write(self.record, dict(self.record, summary="different"))
        with self.assertRaises(ValueError):
            load_feedback(self.root)

    def test_workflow_dedup_and_threshold(self):
        self.write(self.record, self.record, dict(self.record, source="same-report"),
                   dict(source="pr-46", actor="operator",
                   classification="preference", summary="Use tabs", kind="correction"))
        prompts = []

        async def handler(role, tname, prompt, schema, model):
            if role.startswith("Synthesize:"):
                prompts.append(prompt)
                return dict(bucket="project::.", qualifying_patterns=[], archive_candidates=[])
            return dict(proposal_path="factory/proposals/retro-TEST.md", qualifying_count=0,
                        archive_count=0, rules_budget_status="PASS", skill_lint_status="PASS",
                        regularization_status="PASS", summary="test")

        with contextlib.redirect_stdout(io.StringIO()):
            asyncio.run(_run_wf_mock("kaizen_retro.py", self.root,
                        dict(plugin_root=str(PLUGIN), include_global_lessons=False, min_occurrences=1), handler))
        self.assertEqual(len(prompts), 1)
        self.assertEqual(prompts[0].count("L-feedback-pr-45"), 1)
        self.assertNotIn("same-report", prompts[0])
        self.assertIn(">= 2 times", prompts[0])
        for sensitive in ("test@example.org", "private", "Use tabs"):
            self.assertNotIn(sensitive, prompts[0])


if __name__ == "__main__":
    unittest.main()
