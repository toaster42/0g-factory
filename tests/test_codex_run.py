import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/codex"


class Runtime(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Factory checkout ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run_id = "RUN-20261224-001"
        self.folder = self.root / "factory/runs" / self.run_id
        self.folder.mkdir(parents=True)
        self.spec = self.root / "factory/specs/SPEC-001-test.md"
        self.spec.parent.mkdir()
        self.spec.write_text("- **AC-1**: verified\n")
        self.gate = dict(runId=self.run_id, specPath="factory/specs/SPEC-001-test.md",
                         targetProject=".", approvedBy="user", approvedAtUtc="2026-01-01T00:00:00Z",
                         specSha256=hashlib.sha256(self.spec.read_bytes()).hexdigest())
        self.write("gate1-approved.json", self.gate)
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.org", "commit", "-qm", "base")
        self.plan = self.root / "plan.json"
        self.plan.write_text(json.dumps(dict(stack_profile={"test_cmd":"test"}, waves=[
            dict(wave_index=1, tasks=[dict(id="T1", title="test", owned_paths=["a"],
                acceptance_criteria=["AC-1"], instructions="test")])])))

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, name, data):
        (self.folder / name).write_text(json.dumps(data))

    def call(self, action, *args, ok=True):
        p = subprocess.run([sys.executable, "-B", SCRIPTS / "run.py", action, self.run_id, *args],
                           cwd=self.root, text=True, capture_output=True)
        self.assertEqual(p.returncode, 0 if ok else 1, p.stderr + p.stdout)
        return json.loads(p.stdout)

    def test_resume(self):
        self.call("start", self.plan)
        (self.root / "a").write_text("work")
        self.call("checkpoint", "T1", "test passed")
        self.assertEqual(self.call("resume")["remaining"], [])
        old_spec = self.spec.read_bytes()
        self.spec.write_text("changed")
        self.call("resume", ok=False)
        self.spec.write_bytes(old_spec)
        self.call("review", ok=False)
        self.write("verification-passed.json", {})
        self.call("review", ok=False)
        self.write("verification-passed.json", dict(runId=self.run_id, specPath=self.gate["specPath"],
            verifiedAtUtc="2026-12-24T00:00:00Z", commands=[dict(command="test",exitCode=0)],
            acceptanceCriteria=[dict(id="AC-1",status="pass",evidence="test")]))
        self.call("review", ok=False)
        (self.folder / "traces").mkdir()
        self.write("traces/test-diff-audit.json", dict(newTestFiles=[], newTestFunctions=[]))
        self.assertEqual(self.call("review")["status"], "gate2_pending")
        self.assertTrue((self.folder / "release-packet.md").exists())
        (self.root / "a").write_text("conflict")
        self.call("resume", ok=False)
        self.call("review", ok=False)
        self.assertFalse((self.folder / "gate2-approved.json").exists())

    def test_bad_gate(self):
        self.spec.write_text("- **AC-1**: changed after approval\n")
        failure = self.call("start", self.plan, ok=False)
        self.assertIn("Restore the approved spec", failure["reason"])
        self.spec.write_text("- **AC-1**: verified\n")
        self.write("gate1-approved.json", dict(self.gate, runId="wrong"))
        self.call("start", self.plan, ok=False)
        (self.folder / "gate1-approved.json").unlink()
        self.call("start", self.plan, ok=False)
        self.assertFalse((self.folder / "task-graph.json").exists())

    def hook(self, event, cmd="git status"):
        payload = dict(hook_event_name=event, cwd=str(self.root), session_id="fixture",
                       tool_name="Bash", tool_input=dict(command=cmd))
        p = subprocess.run([sys.executable, "-B", SCRIPTS / "hook.py", self.root],
                           input=json.dumps(payload), text=True, capture_output=True, cwd=self.root)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_events(self):
        self.write("../.active_run", dict(runId=self.run_id, status="implementing", ownerConversationId="fixture"))
        self.assertIn("additionalContext", self.hook("SessionStart")["hookSpecificOutput"])
        self.assertEqual(self.hook("PreToolUse"), {})
        denied = self.hook("PreToolUse", "git push origin main")
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.hook("PreToolUse", "")["hookSpecificOutput"]["permissionDecision"], "deny")
        self.hook("PostToolUse", "echo redaction-sentinel")
        self.assertNotIn("redaction-sentinel", (self.folder.parent / "audit.jsonl").read_text())
        self.write("verification-passed.json", {})
        self.assertEqual(self.hook("Stop")["decision"], "block")


if __name__ == "__main__":
    unittest.main()
