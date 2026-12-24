"""A fake authenticated parent. The checkout supplies no authority."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/codex"))
from approvals import Policy, STEPS, select_mode


SPEC, PACKET = "1"*64, "2"*64


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # Windows runners may expose TEMP through an 8.3 alias.
        self.root = Path(temp.name).resolve()

    def new(self, number=1, **changes):
        run = f"RUN-20261224-{number:03}"
        event = dict(runId=run, repository="owner/project", role="parent", source="operator",
                     ref="launch-1", approvals={}, limits={"calls": 10},
                     scope=dict(steps=list(STEPS), branch="feature", base="main",
                                tag="v1.4.0", releaseNotesSha256="a"*64))
        event.update(changes)
        return Policy(self.root / run, "owner/project", lambda _: event, automation=True), event

    def test_prompt_counts_and_concurrent_runs(self):
        def exercise(number):
            mode = ("standard", "dim", "dark")[number % 3]
            policy, event = self.new(number, mode=mode)
            if number >= 3:
                del event["scope"]
            self.assertEqual(policy.launch()["status"], "ready")
            prompts = []
            for gate, digest in (("gate1", SPEC), ("gate2", PACKET)):
                def check():
                    return policy.gate(gate, digest, verified=True, spec_digest=SPEC)
                if check()["status"] == "awaiting_approval":
                    prompts.append(gate)
                    event["approvals"][gate] = dict(ref="operator-" + gate, digest=digest)
                record = check()
                self.assertEqual(record["status"], "ready")
                decision = record["decision"]
                self.assertEqual(decision["mode"], mode)
                self.assertEqual(decision["source"], "operator")
                self.assertEqual(decision["scope"], event.get("scope", {"steps": []}))
                self.assertEqual(decision["decisionBasis"] == "human", gate in prompts)
                self.assertEqual(check(), record)
            if number < 3:
                self.assertEqual(policy.gate("gate2", "3"*64, verified=True, spec_digest=SPEC)["status"],
                                 "ready" if mode == "dark" else "awaiting_approval")
            return len(prompts)

        with ThreadPoolExecutor() as pool:
            self.assertEqual(list(pool.map(exercise, range(6))), [2, 1, 0, 1, 0, 0])

    def test_clarification_restart_silence_and_follow_up(self):
        for n, mode in enumerate(("standard", "dim", "dark")):
            policy, event = self.new(n, mode=mode)
            policy.launch()
            pending = policy.clarify("Which export problem?")
            self.assertEqual(pending["status"], "awaiting_clarification")
            resumed = Policy(policy.folder, policy.repository, policy.trusted, automation=True)
            self.assertEqual(resumed.status(), pending)
            self.assertEqual(resumed.answer(" "), pending)
            self.assertEqual(resumed.gate("gate1", SPEC), pending)
            self.assertEqual(resumed.answer("speed", "Target?")["reason"], "Target?")
            self.assertEqual(resumed.answer("1 second for 100 rows")["status"], "ready")
            event["approvals"]["gate1"] = dict(ref="approved", digest=SPEC)
            self.assertEqual(policy.gate("gate1", SPEC)["status"], "ready")
            policy.clarify("Which CSV dialect?")
            self.assertEqual(policy.gate("gate2", PACKET, verified=True, spec_digest=SPEC)["status"],
                             "awaiting_clarification")
            self.assertEqual(len(json.loads(policy.path.read_text())["clarifications"]), 3)

    def test_mode_choices_and_governance(self):
        self.assertEqual(select_mode({}), "standard")
        self.assertEqual(select_mode(dict(instruction="Run SPEC-016 in Dim mode")), "dim")
        instruction = "Run the CSV export item in Dark mode, merge to main and publish GitHub release v1.4.0."
        self.assertEqual(select_mode(dict(instruction=instruction)), "dark")
        policy, event = self.new(approval_mode="dim", instruction=instruction)
        self.assertEqual(policy.launch()["status"], "awaiting_clarification")
        event.update(approval_mode="other", instruction="")
        self.assertEqual(policy.status()["status"], "awaiting_clarification")
        event.update(approval_mode="dim")
        self.assertEqual(policy.launch()["mode"], "dim")
        self.assertEqual(Policy(policy.folder, policy.repository, policy.trusted).status()["status"], "blocked")
        self.assertEqual(policy.gate("retro", SPEC)["status"], "blocked")

    def test_product_language_and_negative_instructions(self):
        for instruction in ("Add dark mode to settings", "Implement a Dim mode switch",
                            "Run tests in dark mode for the mobile app", "Document approval_mode=dark"):
            self.assertEqual(select_mode(dict(instruction=instruction)), "standard")
        for instruction in ("Do not run in Dark mode", "Do not use Dark mode",
                            "Run in Dark or Dim mode", "Run SPEC-016 in extra mode",
                            "Run SPEC-016 in Dark mode or Standard mode",
                            "Run SPEC-016 in Dark mode, actually use Standard instead",
                            "Run SPEC-016 in Dark mode for the UI", "Run SPEC-016 in Dark mode, cancel that"):
            self.assertIsNone(select_mode(dict(instruction=instruction)), instruction)

    def test_legacy_and_missing_host(self):
        policy, event = self.new()
        policy.folder.mkdir()
        (policy.folder / "gate1-approved.json").write_text("{}")
        self.assertEqual(policy.launch()["status"], "blocked")
        for callback in (None, lambda _: None, lambda _: 1/0):
            self.assertEqual(Policy(policy.folder, policy.repository, callback).status()["status"], "blocked")

    def test_current_operator_required_on_each_step(self):
        policy, event = self.new(mode="dark", token="never persist this")
        policy.launch()
        policy.gate("gate1", SPEC)

        def release():
            return policy.gate("gate2", PACKET, verified=True, spec_digest=SPEC)["status"]

        self.assertEqual(release(), "ready")
        self.assertNotIn("never persist this", policy.path.read_text())
        for key, value in dict(source="roadmap", role="child", runId="RUN-20261224-777",
                               repository="other", mode="dim", ref="stale", limits={},
                               scope=dict(event["scope"], base="other")).items():
            original = event[key]
            event[key] = value
            self.assertEqual(release(), "blocked", key)
            event[key] = original
        event["permitted"] = False
        self.assertEqual(release(), "blocked")
        event["permitted"] = True
        event["revoked"] = True
        self.assertEqual(release(), "revoked")
        self.assertEqual(policy.status()["status"], "revoked")

    def test_event_snapshot_limits_and_deleted_policy(self):
        policy, event = self.new(mode="dark")
        event["limits"] = {"calls": True}
        self.assertEqual(policy.launch()["status"], "blocked")
        event["limits"] = {"calls": 1}
        initial = policy.launch()
        event["scope"]["base"] = "other"
        self.assertEqual(initial["scope"]["base"], "main")
        self.assertEqual(policy.status()["status"], "blocked")
        event["scope"]["base"] = "main"
        saved = json.loads(policy.path.read_text())
        policy.path.write_text(json.dumps(dict(saved, limits={"calls": True})))
        self.assertEqual(policy.status()["status"], "blocked")
        policy.path.write_text(json.dumps(saved))
        policy.gate("gate1", SPEC)
        policy.path.unlink()
        self.assertEqual(policy.launch()["status"], "blocked")

    def test_ledger_cannot_approve_or_change_targets(self):
        policy, event = self.new()
        self.assertEqual(policy.launch()["mode"], "standard")
        (policy.folder / "gate1-decision.json").write_text("null")
        self.assertEqual(policy.gate("gate2", PACKET, verified=True, spec_digest=SPEC)["status"], "blocked")
        self.assertEqual(policy.gate("gate1", SPEC)["status"], "awaiting_approval")
        event["approvals"]["gate1"] = dict(digest=SPEC, ref="operator")
        self.assertEqual(policy.gate("gate1", SPEC)["status"], "ready")
        self.assertEqual(policy.gate("gate2", PACKET, spec_digest=SPEC)["status"], "blocked")
        saved = json.loads(policy.path.read_text())
        for changes in (dict(mode="dark"), dict(limits={}), dict(scope={"steps": []}), dict(version=2)):
            policy.path.write_text(json.dumps(dict(saved, **changes)))
            self.assertEqual(policy.gate("gate1", SPEC)["status"], "blocked")
        policy.path.write_text("broken")
        self.assertEqual(policy.status()["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
