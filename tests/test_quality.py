"""End-to-end context and lint regression checks, including authenticated modes."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

import test_policy_runner as fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       ".agents/plugins/0g-factory/skills/factory-qa-gate/scripts"))
import quality


class Quality(unittest.TestCase):
    def fixture(self, mode="standard"):
        f = fixtures.PolicyRunner()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.event.update(mode=mode)
        f.policy.launch()
        if mode == "standard":
            f.event["approvals"]["gate1"] = dict(ref="human", digest=f.repo.gate["specSha256"])
        return f

    def test_stale_context_blocks_all_modes(self):
        for mode in ("standard", "dim", "dark"):
            f = self.fixture(mode)
            plan = json.loads(f.repo.plan.read_text())
            task = plan["waves"][0]["tasks"][0]
            task["context"] = dict(specSha256=f.repo.gate["specSha256"], exclusions=["No release"],
                                   contracts=[], terminology=[], decisions=[], lessons=[])
            ref = f.root / "contract"
            ref.write_bytes(b"api")
            task["context"]["contracts"].append(dict(path="contract", sha256=hashlib.sha256(b"api").hexdigest()))
            f.repo.plan.write_text(json.dumps(plan))
            self.assertEqual(f.start()["mode"], mode)
            ref.write_bytes(b"changed")
            for args in [("resume",), ("wave", "plan", "native", "auto", "2")]:
                with self.assertRaisesRegex(ValueError, "T1.*contract"):
                    f.execute(*args)

    def test_context_validation(self):
        f = self.fixture()
        task = dict(id="A", acceptance_criteria=["AC-1"])
        digest = f.repo.gate["specSha256"]
        quality.context(f.root, [task], digest, ["AC-1"])
        for data in [None, {}, dict(specSha256=digest, contracts=[], terminology=[], decisions=[],
                                    exclusions=[""], lessons=[])]:
            with self.assertRaisesRegex(ValueError, "A"):
                quality.context(f.root, [dict(task, context=data)], digest, ["AC-1"])

    def test_ratchet(self):
        f = self.fixture()
        path = f.root / quality.BASELINE
        path.parent.mkdir(exist_ok=True)
        old = [dict(path="x.py", rule="R", identity=i) for i in ("foo", "bar", "baz")]
        path.write_text(json.dumps(old))
        pin = quality.baseline(f.root)
        f.start()
        with self.assertRaisesRegex(ValueError, "missing"):
            quality.check(f.root, f.folder, pin)
        report = f.folder / "report.json"
        for bad in [None, {}, [old[0], old[0]], [dict(old[0], path="../escape")]]:
            report.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                quality.capture(f.root, f.folder, report)
        report.write_text(json.dumps([old[0], dict(old[1], identity="new")]))
        quality.capture(f.root, f.folder, report)
        with self.assertRaisesRegex(ValueError, "new"):
            quality.check(f.root, f.folder, pin)
        report.write_text(json.dumps(old[:1]))
        quality.capture(f.root, f.folder, report)
        self.assertEqual(quality.check(f.root, f.folder, pin), old[:1])
        # The plugin flushes its own lessons between QA and packet creation.
        raw = f.root / "factory/lessons/raw"
        raw.mkdir(parents=True)
        (raw / (f.folder.name + ".jsonl")).write_text("{}\n")
        self.assertEqual(quality.check(f.root, f.folder, pin), old[:1])
        other = raw / "RUN-20261224-099.jsonl"
        other.write_text("{}\n")
        with self.assertRaisesRegex(ValueError, "stale"):
            quality.check(f.root, f.folder, pin)
        other.unlink()
        source = f.root / "x.py"
        source.write_bytes(b"drift")
        with self.assertRaisesRegex(ValueError, "stale"):
            quality.check(f.root, f.folder, pin)
        source.unlink()
        (f.folder / "release-packet.md").write_text("reviewed")
        quality.accept(f.root, f.folder)
        self.assertEqual(json.loads(path.read_text()), old[:1])
        new_pin = quality.baseline(f.root)
        report.write_text(json.dumps(old))
        quality.capture(f.root, f.folder, report)
        with self.assertRaisesRegex(ValueError, "new"):
            quality.check(f.root, f.folder, new_pin)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "baseline"):
            f.execute("resume")


if __name__ == "__main__":
    unittest.main()
