"""Exercise the agent/runner boundary using synthetic host events."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/codex"))
import waves


class Waves(unittest.TestCase):
    def setUp(self):
        self.a = dict(id="A", owned_paths=["lib"])
        self.b = dict(id="B", owned_paths=["other.py"])
        self.plan = dict(stack_profile={"host_hint": "t3_code"}, waves=[
            dict(tasks=[self.a, self.b]), dict(tasks=[dict(id="C", owned_paths=["last"])])])
        self.progress = dict(completed={})

    def event(self, *args):
        return waves.event(self.plan, self.progress, "rev", *args)

    def start(self):
        self.event("plan", "native", "auto", "2")
        for k in "AB":
            self.event("reserve", k)
            self.event("attach", k, "child-" + k)

    def test_routing(self):
        for host, mode, expected in [("other", "auto", "default"), ("native", "serial", "sequential"),
                                     ("denied", "auto", "sequential"), ("unavailable", "auto", "sequential")]:
            self.assertEqual(waves.route(self.plan, host, mode, 2)[0], expected)
        del self.plan["stack_profile"]["host_hint"]
        for host in ("native", "worktree"):
            self.assertEqual(waves.route(self.plan, host, "auto", 2)[0], host)
        self.assertEqual(waves.route(dict(waves=[dict(tasks=[self.a])]), "native", "auto", 2)[0], "sequential")

    def test_ownership_and_order(self):
        self.assertEqual(waves.batch(self.plan, {}, 1), ["A"])
        self.b.update(depends_on=["A"])
        self.assertEqual(waves.batch(self.plan, {}, 2), ["A"])
        self.b.update(depends_on=[], owned_paths=["LIB/file.py"])
        self.assertEqual(waves.batch(self.plan, {}, 2), ["A"])
        self.b.update(owned_paths=["other.py"])
        self.start()
        self.event("passed", "B", "ok", "other.py")
        with self.assertRaises(ValueError):
            waves.integrate(self.progress, "A")
        for f in ("../lib/a", "lib2/a", "/lib/a"):
            with self.assertRaises(ValueError):
                self.event("passed", "A", "bad", f)
        self.event("passed", "A", "ok", "lib/a")
        for k in "AB":
            waves.integrate(self.progress, k)
            self.progress["completed"][k] = "done"
        self.assertEqual(list(self.event("plan", "native", "auto", "2")["batch"]), ["C"])

    def test_reconciliation(self):
        self.start()
        self.progress = json.loads(json.dumps(self.progress))
        self.assertEqual(self.event("status")["batch"]["A"]["ref"], "child-A")
        with self.assertRaises(ValueError):
            self.event("plan", "denied", "auto", "2")
        self.event("failed", "A", "merge conflict")
        with self.assertRaises(ValueError):
            self.event("retry", "A", "premature")
        self.event("cancelled", "B", "confirmed")
        self.event("retry", "A", "resolved")
        self.event("retry", "B", "clean")
        self.event("reserve", "A")
        with self.assertRaises(ValueError):
            self.event("reserve", "A")
        self.assertEqual(len(self.event("status")["history"]), 2)
        self.event("unlaunched", "A", "host rejected launch")
        self.assertEqual(self.event("status")["batch"]["A"]["status"], "cancelled")

    def test_checks(self):
        self.progress["completed"] = dict.fromkeys("ABC", "ok")
        s = self.event("plan", "native", "auto", "2")
        for k in ("review", "qa"):
            self.event("reserve", k)
            self.event("attach", k, k)
        self.event("passed", "review", "ok")
        self.assertFalse(waves.passing(s, "rev"))
        with self.assertRaises(ValueError):
            waves.event(self.plan, self.progress, "dirty", "passed", "qa", "bad")
        self.event("passed", "qa", "ok")
        self.assertTrue(waves.passing(s, "rev"))
        self.assertFalse(waves.passing(s, "changed"))
        waves.event(self.plan, self.progress, "changed", "recheck", "fix")
        self.assertFalse(waves.passing(s, "changed"))
        self.assertEqual(s["checks"]["qa"]["status"], "ready")

    def test_checkpoint_freshness(self):
        from test_codex_run import Runtime
        fixture = Runtime()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        plan = json.loads(fixture.plan.read_text())
        plan["waves"][0]["tasks"].append(dict(plan["waves"][0]["tasks"][0],
                                             id="T2", owned_paths=["b"]))
        fixture.plan.write_text(json.dumps(plan))
        fixture.call("start", fixture.plan)
        args = ("plan", "native", "auto", "2")
        fixture.call("wave", *args)
        progress = fixture.folder / "codex-progress.json"
        before = progress.stat().st_mtime_ns
        fixture.call("wave", "status")
        fixture.call("wave", *args)
        self.assertEqual(progress.stat().st_mtime_ns, before)
        (fixture.folder / "release-packet.md").write_text("frozen")
        fixture.call("wave", "reserve", "T1", ok=False)
        self.assertEqual(fixture.call("wave", "status")["batch"]["T1"]["status"], "ready")


if __name__ == "__main__":
    unittest.main()
