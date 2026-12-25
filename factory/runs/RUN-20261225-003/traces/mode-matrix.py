"""SPEC-016 local integration rehearsal. Run from the Factory root."""
from pathlib import Path
import sys
import json
import runpy

sys.path.insert(0, str(Path("tests").resolve()))
from test_policy_runner import PolicyRunner, run
import quality

skills = Path(".agents/plugins/0g-factory/skills")
def example(guide):
    return json.loads((skills / guide).read_text(encoding="utf8").split("```json")[1].split("```")[0])

compare = runpy.run_path(str(skills / "factory-prototype/scripts/compare.py"))["compare"]
feedback = runpy.run_path(str(skills / "retro-synthesizer/scripts/feedback.py"))["load_feedback"]
layers = example("factory-release/references/stack.md")
for mode in ("standard", "dim", "dark"):
    f = PolicyRunner()
    f.setUp()
    try:
        f.event.update(mode=mode, scope=dict(steps=["push", "pr"], stack=["feat/core", "feat/ui"], base="main"))
        assert f.policy.launch()["status"] == "ready"
        f.policy.clarify("Does undo restore the same draft?")
        assert f.start()["status"] == "awaiting_clarification"
        f.policy.answer("Restore the same draft")
        draft = example("factory-prototype/SKILL.md")
        draft["criteria"] = ["AC-1"]
        assert "Reject" in compare(draft, f.repo.spec.read_text())
        glossary = f.root / "factory/knowledge/GLOSSARY.md"
        glossary.parent.mkdir()
        glossary.write_text("Draft | Same ID after undo | AC-1")
        sha = f.repo.gate["specSha256"]
        plan = run.read(f.repo.plan)
        plan["waves"][0]["tasks"][0]["context"] = dict(specSha256=sha, exclusions=["No merge"],
            terminology=[dict(path="factory/knowledge/GLOSSARY.md", sha256=quality.digest(glossary))],
            lessons=[], decisions=[], contracts=[])
        run.write(f.repo.plan, plan)
        baseline = f.root / quality.BASELINE
        baseline.parent.mkdir()
        run.write(baseline, [])
        if mode == "standard":
            assert f.start()["status"] == "awaiting_approval"
            f.event["approvals"]["gate1"] = dict(ref="fixture", digest=sha)
        assert f.start()["status"] == "implementing"
        f.execute("checkpoint", "T1", "fixture")
        (f.folder / "traces").mkdir()
        run.write(f.folder / "traces/test-diff-audit.json", dict(newTestFiles=[], newTestFunctions=[]))
        run.write(f.folder / "stack-plan.json", layers)
        run.write(f.folder / "verification-passed.json", dict(runId=f.run_id, specPath=f.repo.gate["specPath"],
            verifiedAtUtc="2026-12-25T00:00:00Z", specSha256=sha, qaApproved=True, reviewerApproved=True,
            commands=[dict(command="test", exitCode=0)], acceptanceCriteria=[dict(id="AC-1", status="pass", evidence="fixture")]))
        report = f.folder / "report.json"
        run.write(report, [dict(rule="cast", path="a", identity="symbol")])
        quality.capture(f.root, f.folder, report)
        try:
            f.execute("review")
        except ValueError as exc:
            assert "new lint" in str(exc)
        else:
            raise AssertionError("lint regression accepted")
        run.write(report, [])
        quality.capture(f.root, f.folder, report)
        assert f.execute("review")["status"] == "gate2_pending"
        assert "factory-stack" in (f.folder / "release-packet.md").read_text()
        source = f.root / "factory/lessons/feedback.jsonl"
        source.parent.mkdir()
        source.write_text(json.dumps(dict(actor="reviewer", kind="review", classification="preference",
            source="note-1", summary="Keep API documentation")))
        assert len(feedback(f.root)[1]) == 1
        print(mode, "passed")
    finally:
        f.doCleanups()
