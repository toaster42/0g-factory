"""Authenticated stack launch, packet and disposable forged remote."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest

import test_codex_native as fixture
from approvals import Policy
from native_release import release, stack_section
from t3_host import T3Run, LAUNCH


class Stack(unittest.TestCase):
    def prepare(self, mode="dark"):
        f = fixture.Parent()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.folder = f.folder.with_name("RUN-20261224-456")
        self.spec = f.spec
        self.head = f.head
        launch = LAUNCH.fullmatch(f"Run SPEC-001 in {mode} mode, pr stack core,ui into main")
        self.event = T3Run._event(self.folder.name, "message", "owner/test", launch, [])
        self.policy = Policy(self.folder, "owner/test", lambda _: self.event, automation=True)
        self.assertEqual(self.policy.launch()["status"], "ready")
        digest = f.expected["specSha256"]
        self.event["approvals"]["gate1"] = dict(digest=digest, ref="spec")
        self.assertEqual(self.policy.gate("gate1", digest)["status"], "ready")
        receipt = json.loads(f.receipt.read_text())
        receipt["runId"] = self.folder.name
        (self.folder / f.receipt.name).write_text(json.dumps(receipt))
        (self.folder / "traces").mkdir()
        (self.folder / "traces/test-diff-audit.json").write_text(
            json.dumps(dict(newTestFiles=[], newTestFunctions=[])))
        core = dict(branch="core", base="main", dependsOn=None, head="b"*40, baseSha="c"*40,
                    reversible=True, risk="low", verification="check-1", activation="off", rollback="revert")
        ui = dict(core, branch="ui", base="core", dependsOn="core", head=self.head,
                  baseSha=core["head"], risk="high", reversible=False, verification="check-2")
        self.layers = [core, ui]
        self.path = self.folder / "stack-plan.json"
        self.path.write_text(json.dumps(self.layers))
        self.scope = self.event["scope"]
        packet = stack_section(self.folder, self.scope)
        self.assertLess(packet.index("ui into core"), packet.index("core into main"))
        self.packet = self.folder / "release-packet.md"
        self.packet.write_text(packet)
        self.digest = sha256(self.packet.read_bytes()).hexdigest()
        self.remotes = {x["branch"]: dict(repository="owner/test", branch=x["branch"], base=x["base"],
                                          baseSha=x["baseSha"], branchHead=None, pr=None) for x in self.layers}
        self.writes = []
        self.interrupt = self.revoke = False
        self.support = True

    def verified(self, binding):
        return binding["layers"] == self.layers and binding["packetSha256"] == self.digest

    def within_limits(self, run_id, limits):
        return True

    def probe(self, target):
        return ["push", "pr", "stack"] if self.support else ["push", "pr"]

    def inspect(self, target, head):
        return deepcopy(self.remotes[target["scope"]["branch"]])

    def apply(self, step, target, head, observed, key):
        branch = target["scope"]["branch"]
        remote = self.remotes[branch]
        self.assertEqual(observed, remote)
        self.writes.append((branch, step))
        if step == "push":
            remote["branchHead"] = head
        else:
            remote["pr"] = dict(state="open", url="https://example.org/" + branch, head=head)
        if self.revoke:
            self.event["revoked"] = True
        if self.interrupt:
            raise TimeoutError()

    def check(self, expected="blocked"):
        outcome = release(self.policy, self.spec, self.head, self)
        self.assertEqual(outcome["status"], expected, outcome)
        return outcome

    def test_modes_and_interruption(self):
        for mode in ("standard", "dim", "dark"):
            with self.subTest(mode=mode):
                self.prepare(mode)
                if mode != "dark":
                    self.assertEqual(self.check("awaiting_approval")["reviewOrder"], ["ui", "core"])
                    self.assertFalse(self.writes)
                    self.event["approvals"]["gate2"] = dict(ref="approval", digest=self.digest)
                self.interrupt = True
                self.check()
                self.interrupt = False
                self.check("ready")
                self.check("ready")
                self.assertEqual(self.writes, [(b, s) for b in ("core", "ui") for s in ("push", "pr")])
                self.remotes["core"]["baseSha"] = "f"*40
                self.check()
                self.assertEqual(len(self.writes), 4)

    def test_revoke_and_missing_support(self):
        self.prepare()
        self.support = False
        self.check()
        self.assertFalse(self.writes)
        self.support = True
        self.revoke = True
        self.check("revoked")
        self.assertEqual(self.writes, [("core", "push")])

    def test_scope_and_packet_drift(self):
        self.prepare()
        for patch in (dict(base="main"), dict(dependsOn=None), dict(baseSha="c"*40),
                      dict(rollback=""), dict(reversible=1), dict(branch="elsewhere")):
            self.path.write_text(json.dumps([self.layers[0], dict(self.layers[1], **patch)]))
            with self.assertRaises(ValueError):
                stack_section(self.folder, self.scope)
        self.scope["stack"].reverse()
        self.check()
        self.scope["stack"].reverse()
        self.packet.write_text(self.packet.read_text().replace("core", "other"))
        self.check()
        self.assertFalse(self.writes)


if __name__ == "__main__":
    unittest.main()
