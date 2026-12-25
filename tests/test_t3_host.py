import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_codex_run as fixture
sys.path.insert(0, str(fixture.SCRIPTS))
import t3_host


class Host(unittest.TestCase):
    def setUp(self):
        repo = fixture.Runtime()
        repo.setUp()
        self.addCleanup(repo.doCleanups)
        self.root = repo.root.resolve()
        self.git = repo.git
        repo.git("remote", "add", "origin", "https://github.com/example/calendar.git")
        self.thread = dict(threadId="parent", parentThreadId=None, relationshipToParent=None,
                           archived=False, activeRunId="active", worktreePath=None, projectId="project")
        self.project = dict(id="project", workspaceRoot=str(self.root), archivedAt=None, deletedAt=None,
                            repositoryIdentity=dict(rootPath=str(self.root), provider="github",
                                canonicalKey="github.com/example/calendar", owner="example", name="calendar"))
        self.items = []
        self.send("Run SPEC-001 in Dark mode")

    def send(self, text):
        n = len(self.items)
        self.items.append(dict(position=n, text=text, type="user_message", status="completed",
                               createdBy="user", creationSource="mobile", visibility="local",
                               messageId=str(n), sourceThreadId="parent", runId="active",
                               updatedAt="2026-12-25T11:00:00.000Z", textTruncated=False))

    def call(self, name, args):
        if name == "orchestrator_capabilities":
            return dict(parentThreadId="parent")
        if name == "t3_project_read":
            return self.project
        self.assertEqual(name, "t3_thread_read")
        return dict(thread=self.thread, items=self.items)

    def test_operator_and_revoke(self):
        session = t3_host.T3Run(self.call, self.root)
        self.assertEqual(session.execute("launch")["mode"], "dark")
        with self.assertRaises(ValueError):
            session.execute("start", "plan.json", "factory/specs/SPEC-002-test.md")
        self.assertEqual(session.execute("start", "plan.json", "factory/specs/SPEC-001-test.md")["status"], "implementing")
        resumed = t3_host.T3Run(self.call, self.root, resume=session.run_id)
        self.assertEqual(resumed.execute("resume")["mode"], "dark")
        self.send("I revoke approval")
        self.assertEqual(resumed.execute("resume")["status"], "revoked")

    def test_reject_indirect(self):
        for key, value in dict(creationSource="mcp", visibility="inherited", senderThreadId="other",
                               textTruncated=True, createdBy="agent", subagentId="builder",
                               sourceThreadId="other", runId="old").items():
            with self.subTest(key=key), patch.dict(self.items[0], {key:value}), self.assertRaises(ValueError):
                t3_host.T3Run(self.call, self.root)
        with patch.dict(self.thread, parentThreadId="other"), self.assertRaises(ValueError):
            t3_host.T3Run(self.call, self.root)
        with patch.dict(self.project, workspaceRoot=str(self.root.parent)), self.assertRaises(ValueError):
            t3_host.T3Run(self.call, self.root)

    def test_human_gate(self):
        self.items[0]["text"] = "Run SPEC-001 in Dim mode, merge topic into main"
        session = t3_host.T3Run(self.call, self.root)
        policy = session.policy
        self.assertEqual(policy.launch()["scope"]["steps"], ["push","pr","merge"])
        self.assertEqual(policy.gate("gate1", "a"*64)["decision"]["decisionBasis"], "policy")
        def gate():
            return policy.gate("gate2", "b"*64, verified=True, spec_digest="a"*64)
        self.assertEqual(gate()["status"], "awaiting_approval")
        self.send("Approve gate2 " + session.run_id + " " + "b"*64)
        self.assertEqual(gate()["decision"]["decisionBasis"], "human")
        self.assertEqual(policy.gate("gate2", "c"*64, verified=True, spec_digest="a"*64)["status"], "awaiting_approval")
        self.project["archivedAt"] = "today"
        self.assertEqual(policy.status()["status"], "blocked")

    def test_external_delivery(self):
        self.git("remote", "set-url", "origin", "git@github.com:example/calendar.git")
        self.items[0]["text"] += ", merge topic into main"
        session = t3_host.T3Run(self.call, self.root)
        launch = session.execute("launch")
        self.assertEqual(launch["status"], "ready")
        self.assertEqual(launch["repository"], "example/calendar")
        self.git("remote", "set-url", "--push", "origin", "git@github.com:example/other.git")
        self.assertEqual(session.policy.status()["status"], "blocked")
        with self.assertRaises(ValueError):
            t3_host.T3Run(self.call, self.root, resume=session.run_id)
        self.send("Run SPEC-002 in Dim mode")
        self.assertEqual(t3_host.T3Run(self.call, self.root).execute("launch")["status"], "ready")

    def test_local_project(self):
        self.git("remote", "remove", "origin")
        self.project["repositoryIdentity"] = None
        del self.project["archivedAt"]
        session = t3_host.T3Run(self.call, self.root)
        self.assertEqual(session.execute("launch")["status"], "ready")
        self.assertEqual(session.execute("start", "plan.json", "factory/specs/SPEC-001-test.md")["status"], "implementing")
        self.items[0]["text"] += ", merge topic into main"
        with self.assertRaises(ValueError):
            t3_host.T3Run(self.call, self.root)

    def test_mcp(self):
        async def call_tool(name, args):
            return SimpleNamespace(isError=False, structuredContent=self.call(name,args))
        result = asyncio.run(t3_host.with_parent(SimpleNamespace(call_tool=call_tool), self.root,
                                                lambda session: session.execute("launch")))
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["mode"], "dark")
        self.items[0]["text"] = "Run SPEC-001 in Dark mode unless busy"
        with self.assertRaises(ValueError):
            t3_host.T3Run(self.call, self.root)

    def test_approve_reply(self):
        self.items[0]["text"] = "Run SPEC-001"
        session = t3_host.T3Run(self.call, self.root)
        session.execute("launch")
        args = ("start", "plan.json", "factory/specs/SPEC-001-test.md")
        pending = session.execute(*args)
        self.assertEqual(pending["status"], "awaiting_approval")
        self.send("Review the spec\n" + pending["promptFooter"])
        self.items[-1].update(type="assistant_message", createdBy="agent", creationSource="provider")
        self.send("Approved.")
        self.thread["activeRunId"] = self.items[-1]["runId"] = "next-turn"
        session = t3_host.T3Run(self.call, self.root, resume=session.run_id)
        with patch.dict(self.items[-2], visibility="inherited"):
            self.assertEqual(session.execute(*args)["status"], "awaiting_approval")
        self.assertEqual(session.execute(*args)["status"], "implementing")

    def test_tag_scope(self):
        self.items[0]["text"] += ", release topic into main as v1.2.3"
        with self.assertRaises(ValueError):
            t3_host.T3Run(self.call, self.root)
        self.items[0]["text"] += " notes " + "a"*64
        scope = t3_host.T3Run(self.call, self.root).execute("launch")["scope"]
        self.assertEqual(scope["steps"], ["push", "pr", "merge", "tag", "release"])
        self.assertEqual(scope["tag"], "v1.2.3")
        self.assertEqual(scope["releaseNotesSha256"], "a"*64)


if __name__ == "__main__":
    unittest.main()
