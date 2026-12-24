"""Local host boundary and standalone regression tests. No external calls."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / ".agents/plugins/0g-factory"
sys.path.insert(0, str(ROOT / "scripts/codex"))
from approvals import Policy
from native_release import release, T3Parent


class Parent(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "factory/runs/RUN-20261224-123"
        self.spec = self.root / "factory/specs/SPEC-001-test.md"
        self.spec.parent.mkdir(parents=True)
        self.spec.write_text("- **AC-1**: example")
        self.packet = self.folder / "release-packet.md"
        self.receipt = self.folder / "verification-passed.json"
        self.head = "a" * 40
        self.scope = dict(branch="topic", base="main", steps=["push", "pr", "merge"])
        self.event = dict(runId=self.folder.name, source="operator", role="parent", ref="launch",
                          repository="owner/test", scope=self.scope, approvals={})
        self.policy = Policy(self.folder, "owner/test", lambda _: self.event)
        self.assertEqual(self.policy.launch()["status"], "ready")
        digest = sha256(self.spec.read_bytes()).hexdigest()
        self.event["approvals"]["gate1"] = dict(ref="human-1", digest=digest)
        self.assertEqual(self.policy.gate("gate1", digest)["status"], "ready")
        (self.folder / "traces").mkdir()
        (self.folder / "traces/test-diff-audit.json").write_text(
            json.dumps(dict(newTestFiles=[], newTestFunctions=[])))
        self.packet.write_text("Push topic, open PR and merge to main")
        data = dict(runId=self.folder.name, specPath="factory/specs/SPEC-001-test.md",
                    verifiedAtUtc="2026-12-24T12:00:00Z", specSha256=digest, qaApproved=True,
                    reviewerApproved=True, commands=[dict(command="test", exitCode=0)],
                    acceptanceCriteria=[dict(id="AC-1", status="pass", evidence="tested")])
        self.receipt.write_text(json.dumps(data))
        self.expected = dict(runId=self.folder.name, specPath=data["specPath"], head=self.head,
                             repository="owner/test", scope=self.scope, specSha256=digest,
                             packetSha256=sha256(self.packet.read_bytes()).hexdigest(),
                             receiptSha256=sha256(json.dumps(data, sort_keys=True).encode()).hexdigest())
        self.allowed = True
        self.writes = []
        self.remote = dict(repository="owner/test", branch="topic", base="main", branchHead=None, pr=None)

    def verified(self, binding):
        return binding == self.expected

    def within_limits(self, run_id, limits):
        return self.allowed

    def probe(self, plan):
        return self.scope["steps"]

    def inspect(self, plan, head):
        return self.remote

    def apply(self, step, plan, head, observed, key):
        self.writes.append(step)
        if step == "push":
            self.remote["branchHead"] = head
        elif step == "pr":
            self.remote["pr"] = dict(head=head, state="open", url="https://example.org/pr/1",
                                     reviews="approved", checks="passed", mergeable=True)
        else:
            self.remote["pr"].update(state="merged", mergeSha="b" * 40, verifiedHead=head)

    def check(self):
        return release(self.policy, self.spec, self.head, self)

    def approve(self):
        self.event["approvals"]["gate2"] = dict(ref="human-2", digest=self.expected["packetSha256"])

    def test_one_native_decision_and_resume(self):
        self.assertEqual(self.check()["status"], "awaiting_approval")
        self.assertFalse(self.writes)
        self.approve()
        for _ in range(2):
            self.assertEqual(self.check()["results"]["merge"], "b" * 40)
        self.assertEqual(self.writes, self.scope["steps"])
        self.packet.write_text("Revised packet")
        self.expected["packetSha256"] = sha256(self.packet.read_bytes()).hexdigest()
        self.assertEqual(self.check()["status"], "awaiting_approval")

    def test_finish_only_matching_run(self):
        active = self.folder.parent / ".active_run"
        self.approve()
        for run_id in ("other", self.folder.name):
            active.write_text(json.dumps(dict(runId=run_id, status="gate2_pending")))
            self.assertEqual(self.check()["status"], "ready")
            self.assertEqual(json.loads(active.read_text())["status"],
                             "shipped" if run_id == self.folder.name else "gate2_pending")

    def test_stale_qa_or_budget(self):
        self.approve()
        self.allowed = False
        self.assertEqual(self.check()["status"], "blocked")
        self.allowed = True
        self.head = "b" * 40
        self.assertEqual(self.check()["status"], "blocked")
        self.head = "a" * 40
        original = json.loads(self.receipt.read_text())
        original["commands"][0]["exitCode"] = 1
        self.receipt.write_text(json.dumps(original))
        self.expected["receiptSha256"] = sha256(json.dumps(original, sort_keys=True).encode()).hexdigest()
        self.assertEqual(self.check()["status"], "blocked")
        self.receipt.unlink()
        self.assertEqual(self.check()["status"], "blocked")
        self.assertFalse(self.writes)

    def test_t3_pins_merge_and_watches_pending_checks(self):
        self.approve()
        self.remote.update(branchHead=self.head)
        self.remote["pr"] = dict(head=self.head, number=39, state="open", checks="passed",
                                 reviews="approved", mergeable=True, url="https://example.org/pr/39")
        self.tools = lambda: {"pull_request_read", "pull_request_merge", "watch_pull_request"}
        pending = [1]
        watched = []

        def call(tool, args):
            if tool == "watch_pull_request":
                watched.append(args)
                return
            self.assertEqual(tool, "pull_request_read")
            return dict(repository="owner/test", number=39, headSha=self.head, headBranch="topic",
                        baseBranch="main", url=self.remote["pr"]["url"], state=self.remote["pr"]["state"],
                        checks=dict(failed=[], pending=pending[0]), unresolvedThreads=0,
                        mergeability="mergeable", isDraft=False)

        def guarded(tool, args, plan, head, remote, key):
            self.assertEqual(tool, "pull_request_merge")
            self.assertEqual(args, dict(repository="owner/test", number=39, expectedHeadSha=self.head,
                                        auto=False, stack=False))
            self.apply("merge", plan, head, remote, key)

        self.call, self.guarded_call = call, guarded
        provider = T3Parent(self)
        self.assertEqual(release(self.policy, self.spec, self.head, provider)["status"], "blocked")
        self.assertEqual(watched, [dict(url=self.remote["pr"]["url"], until="merged")])
        self.assertFalse(self.writes)
        pending[0] = 0
        self.assertEqual(release(self.policy, self.spec, self.head, provider)["status"], "ready")
        self.assertEqual(self.writes, ["merge"])

    def test_standalone_cannot_stamp_reserved_run(self):
        script = PLUGIN / "skills/factory-intake/scripts/approve_gate1"
        commands = [[sys.executable, "-B", script.with_suffix(".py"), "--spec-path", self.spec,
                     "--target-project", ".", "--run-id", self.folder.name, "--workspace-root", self.root]]
        if shutil.which("powershell"):
            commands.append(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                             script.with_suffix(".ps1"), "-SpecPath", self.spec,
                             "-TargetProject", ".", "-RunId", self.folder.name, "-WorkspaceRoot", self.root])
        for cmd in commands:
            p = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("authenticated parent", p.stderr)
            self.assertFalse((self.folder / "gate1-approved.json").exists())
            self.assertEqual(self.spec.read_text(), "- **AC-1**: example")


if __name__ == "__main__":
    unittest.main()
