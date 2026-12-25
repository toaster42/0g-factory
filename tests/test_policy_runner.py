"""Integration checks for the parent-only policy path through the checkpoint runner."""
import json
import shutil
import subprocess
import sys
import unittest

import test_codex_run as fixtures

sys.path.insert(0, str(fixtures.SCRIPTS))
import run
from approvals import Policy


class PolicyRunner(unittest.TestCase):
    def setUp(self):
        self.repo = fixtures.Runtime()
        self.repo.setUp()
        self.addCleanup(self.repo.doCleanups)
        self.root = self.repo.root.resolve()
        self.run_id = "RUN-20261224-002"
        self.folder = self.root / "factory/runs" / self.run_id
        self.event = dict(runId=self.run_id, repository="owner/project", source="operator",
                          role="parent", ref="launch", approvals={})
        self.policy = Policy(self.folder, self.event["repository"], lambda _: self.event, automation=True)

    def execute(self, action, *args):
        return run.execute(self.root, action, self.run_id, *args, policy=self.policy)

    def start(self):
        return self.execute("start", "plan.json", self.repo.gate["specPath"])

    def test_resume_and_dispatch_require_live_parent(self):
        self.policy.launch()
        self.assertEqual(self.start()["status"], "awaiting_approval")
        self.assertFalse((self.folder / "gate1-approved.json").exists())
        self.event["approvals"]["gate1"] = dict(ref="human", digest=self.repo.gate["specSha256"])
        self.assertEqual(self.start()["status"], "implementing")
        self.assertEqual(self.execute("resume")["mode"], "standard")
        before = (self.folder / "codex-progress.json").read_bytes()
        self.event["role"] = "child"
        self.assertEqual(self.execute("wave", "plan", "native", "auto", "2")["status"], "blocked")
        self.event["role"] = "parent"
        self.policy.clarify("Which format?")
        self.assertEqual(self.execute("checkpoint", "T1", "ok")["status"], "awaiting_clarification")
        self.policy.answer("CSV")
        self.event["revoked"] = True
        self.assertEqual(self.execute("resume")["status"], "revoked")
        self.assertEqual((self.folder / "codex-progress.json").read_bytes(), before)

    def test_policy_decision_and_packet(self):
        self.event.update(mode="dim", scope=dict(steps=["push", "pr"], branch="topic", base="trunk"))
        self.policy.launch()
        self.assertEqual(self.start()["mode"], "dim")
        self.assertEqual(run.read(self.folder / "gate1-approved.json")["approvedBy"], "policy")
        self.assertEqual(self.execute("resume")["scope"], self.event["scope"])
        self.execute("checkpoint", "T1", "done")
        (self.folder / "traces").mkdir()
        run.write(self.folder / "traces/test-diff-audit.json", dict(newTestFiles=[], newTestFunctions=[]))
        run.write(self.folder / "verification-passed.json", dict(
            runId=self.run_id, specPath=self.repo.gate["specPath"], verifiedAtUtc="2026-12-24T00:00:00Z",
            specSha256=self.repo.gate["specSha256"], qaApproved=True, reviewerApproved=True,
            commands=[dict(command="test", exitCode=0)],
            acceptanceCriteria=[dict(id="AC-1", status="pass", evidence="test")]))
        self.assertEqual(self.execute("review")["status"], "gate2_pending")
        packet = (self.folder / "release-packet.md").read_text()
        for text in ("Approval mode dim", "owner/project", "trunk", "topic", '"push", "pr"'):
            self.assertIn(text, packet)
        self.assertFalse((self.folder / "gate2-approved.json").exists())

    def test_build_only_finishes_without_delivery_prompt(self):
        self.event.update(mode="dim")
        self.policy.launch()
        self.start()
        self.execute("checkpoint", "T1", "done")
        (self.folder / "traces").mkdir()
        run.write(self.folder / "traces/test-diff-audit.json", dict(newTestFiles=[], newTestFunctions=[]))
        run.write(self.folder / "verification-passed.json", dict(
            runId=self.run_id, specPath=self.repo.gate["specPath"], verifiedAtUtc="2026-12-24T00:00:00Z",
            specSha256=self.repo.gate["specSha256"], qaApproved=True, reviewerApproved=True,
            commands=[dict(command="test", exitCode=0)],
            acceptanceCriteria=[dict(id="AC-1", status="pass", evidence="test")]))
        for action in ("review", "resume"):
            self.assertEqual(self.execute(action)["status"], "build_complete")
        self.assertEqual(run.read(self.folder / "gate2-decision.json")["decisionBasis"], "build_only")
        self.assertEqual(self.repo.call("start", self.repo.plan)["status"], "implementing")

    def test_no_standalone_policy_fallback(self):
        self.event.update(mode="dark")
        self.policy.launch()
        self.start()
        with self.assertRaisesRegex(ValueError, "authenticated parent"):
            run.execute(self.root, "resume", self.run_id)
        self.policy.path.unlink()
        (self.folder / "gate1-decision.json").unlink()
        with self.assertRaisesRegex(ValueError, "Standard"):
            run.execute(self.root, "resume", self.run_id)

    @unittest.skipUnless(shutil.which("powershell"), "Windows PowerShell unavailable")
    def test_powershell_preflight_parity(self):
        self.policy.launch()
        for run_id, code in [(self.repo.run_id, 0), (self.run_id, 1)]:
            py = subprocess.run([sys.executable, "-B", fixtures.SCRIPTS / "run.py", "status", run_id],
                                capture_output=True, text=True, cwd=self.root)
            ps = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                 fixtures.SCRIPTS / "approval.ps1", "-RunId", run_id],
                                capture_output=True, text=True, cwd=self.root)
            self.assertEqual((py.returncode, ps.returncode), (code, code), ps.stderr)
            self.assertEqual(json.loads(py.stdout), json.loads(ps.stdout))


if __name__ == "__main__":
    unittest.main()
