"""Disposable native forge exercising remote reconciliation without network access."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/codex"))
import delivery

HEAD = "a" * 40
MERGE = "b" * 40
PR = "https://github.com/example/project/pull/39"
RELEASE = "https://github.com/example/project/releases/tag/v1.4.0"


class Forge:
    def __init__(self):
        self.remote = dict(repository="example/project", branch="feature", base="main",
                           branchHead=None, pr=None, tagTarget=None, release=None)
        self.calls = []
        self.watches = []
        self.supported = list(delivery.STEPS)
        self.interrupt = self.denied = self.ignore = None

    def probe(self, plan):
        return self.supported

    def inspect(self, plan, head):
        return deepcopy(self.remote)

    def watch(self, url):
        self.watches.append(url)

    def apply(self, step, plan, head, observed, key):
        if observed != self.remote:
            raise RuntimeError("Stale write")
        if step == self.denied:
            raise PermissionError("do not log credentials")
        if step == self.ignore:
            return
        self.calls.append(step)
        if step == "push":
            self.remote.update(branchHead=head)
        elif step == "pr":
            self.remote.update(pr=dict(state="open", url=PR, head=head, checks="passed",
                                       reviews="approved", mergeable=True))
        elif step == "merge":
            self.remote["pr"].update(state="merged", mergeSha=MERGE, verifiedHead=head)
        elif step == "tag":
            self.remote.update(tagTarget=MERGE)
        elif step == "release":
            self.remote.update(release=dict(target=MERGE, tag="v1.4.0", url=RELEASE,
                                            notesSha256="c" * 64, published=True))
        if step == self.interrupt:
            raise TimeoutError("do not log credentials")


class Delivery(unittest.TestCase):
    def fixture(self, count=5):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "RUN-20261224-005"
        self.folder.mkdir()
        self.forge = Forge()
        scope = dict(steps=delivery.STEPS[:count], branch="feature", base="main")
        if count >= 4:
            scope.update(tag="v1.4.0")
        if count == 5:
            scope.update(releaseNotesSha256="c" * 64)
        self.plan = dict(runId=self.folder.name, repository="example/project", scope=scope)

    def deliver(self, expected="ready", authorize=lambda step: True):
        outcome = delivery.deliver(self.folder, self.plan, HEAD, self.forge, authorize)
        self.assertEqual(outcome["status"], expected, outcome)
        self.assertNotIn("credentials", str(outcome))
        return outcome["results"]

    def test_milestones_and_uncertain_responses(self):
        for count in range(1, 6):
            for step in delivery.STEPS[:count]:
                with self.subTest(count=count, step=step):
                    self.fixture(count)
                    self.forge.interrupt = step
                    self.deliver("blocked")
                    journal = self.folder / "delivery.json"
                    self.assertTrue(json.loads(journal.read_text())["intent"].endswith("/" + step))
                    results = self.deliver()
                    self.assertEqual(self.deliver(), results)
                    self.assertIsNone(json.loads(journal.read_text())["intent"])
                    self.assertEqual(self.forge.calls, delivery.STEPS[:count])
                    self.assertEqual(list(results.values()), [HEAD, PR, MERGE, "v1.4.0", RELEASE][:count])

    def test_manual_merge_and_deleted_feature_branch(self):
        self.fixture()
        self.forge.denied = "merge"
        self.deliver("blocked")
        self.forge.remote.update(branchHead=None)
        self.forge.remote["pr"].update(state="merged", mergeSha=MERGE, verifiedHead=HEAD)
        self.assertEqual(self.deliver()["release"], RELEASE)
        self.assertEqual(self.forge.calls, ["push", "pr", "tag", "release"])

    def test_revalidate_before_each_action_and_on_resume(self):
        for step in delivery.STEPS:
            self.fixture()
            def revoked(name):
                return dict(status="revoked", reason="Operator revoked") if name == step else True
            self.deliver("revoked", revoked)
            self.deliver("blocked", lambda name: "yes")
            self.assertEqual(self.forge.calls, delivery.STEPS[:delivery.STEPS.index(step)])
        self.fixture()
        self.forge.supported = []
        self.deliver("blocked")
        self.assertEqual(self.forge.calls, [])
        self.forge.supported = delivery.STEPS
        self.forge.ignore = "pr"
        self.deliver("blocked")
        self.assertEqual(self.forge.calls, ["push"])

    def test_eligibility_and_native_watch(self):
        for field, value in [("checks", "pending"), ("reviews", "pending"), ("checks", "failed"),
                             ("reviews", "rejected"), ("mergeable", False), ("head", MERGE)]:
            self.fixture()
            self.forge.interrupt = "pr"
            self.deliver("blocked")
            self.forge.remote["pr"][field] = value
            self.deliver("blocked")
            self.assertEqual(self.forge.calls, ["push", "pr"])
            self.assertEqual(self.forge.watches, [PR] if value == "pending" else [])

    def test_untrusted_receipts_and_conflicts(self):
        for field in ("base", "branchHead", "repository", "mergeSha", "verifiedHead",
                      "tagTarget", "target", "notesSha256", "published"):
            self.fixture()
            self.deliver()
            remote = self.forge.remote
            if field in remote:
                remote[field] = "d" * 40
            elif field in remote["pr"]:
                remote["pr"][field] = "d" * 40
            else:
                remote["release"][field] = "d" * 40
            self.deliver("blocked")
            self.assertEqual(self.forge.calls, delivery.STEPS)
        self.fixture()
        self.forge.interrupt = "tag"
        self.deliver("blocked")
        self.forge.remote.update(tagTarget=HEAD)
        self.deliver("blocked")
        self.assertNotIn("release", self.forge.calls)
        self.forge.remote.update(tagTarget=MERGE)
        self.plan["scope"]["tag"] = "v2"
        self.deliver("blocked")
        self.assertNotIn("release", self.forge.calls)

    def test_guarded_write_against_concurrent_head_change(self):
        self.fixture()
        def race(step):
            if step == "merge":
                self.forge.remote["pr"]["head"] = MERGE
            return True
        self.deliver("blocked", race)
        self.assertEqual(self.forge.calls, ["push", "pr"])


if __name__ == "__main__":
    unittest.main()
