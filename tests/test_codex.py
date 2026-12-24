import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/codex"))
import install


class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Factory setup ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.shared = self.root / "profile/.agents/skills"
        self.skills = self.root / ".agents/skills"
        self.hooks = self.root / ".codex/hooks.json"
        self.profile = patch.object(install, "SHARED", self.shared)
        self.profile.start()
        self.addCleanup(self.profile.stop)
        cli = patch("shutil.which", return_value="fixture-codex")
        cli.start()
        self.addCleanup(cli.stop)

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell hook launch")
    def test_powershell_hook_command(self):
        command = install.hooks(self.root)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        for cmd, blocked in [("git status", False), ("git push origin main", True)]:
            event = dict(hook_event_name="PreToolUse", cwd=str(self.root), session_id="fixture",
                         tool_name="Bash", tool_input=dict(command=cmd))
            result = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                                    cwd=self.root, input=json.dumps(event), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            if blocked:
                self.assertEqual(response["hookSpecificOutput"]["permissionDecision"], "deny")
            else:
                self.assertEqual(response, {})

    def test_reversible(self):
        with patch("shutil.which", return_value=None):
            self.assertIn("missing-cli", install.check(self.root)["issues"])
        self.assertEqual(list(self.root.iterdir()), [])
        install.setup(self.root, True)
        before = self.hooks.read_bytes()
        install.setup(self.root, True)
        self.assertEqual(before, self.hooks.read_bytes())
        self.assertEqual(len(install.check(self.root)["skills"]), 8)
        self.assertIn("trust-unverified", install.check(self.root)["issues"])
        self.assertEqual(len(json.loads(before)["hooks"]), 4)
        self.hooks.write_text("changed")
        install.remove(self.root)
        self.assertEqual(self.hooks.read_text(), "changed")
        self.assertEqual(list(self.skills.iterdir()), [])

    def test_shared_and_conflict(self):
        self.shared.mkdir(parents=True)
        original = self.shared / "factory-intake"
        install.link(original, install.PLUGIN / "skills/factory-intake")
        self.addCleanup(install.unlink, original)
        self.hooks.parent.mkdir()
        self.hooks.write_text("{}")
        with self.assertRaises(ValueError):
            install.setup(self.root, True)
        self.assertFalse(self.skills.exists())
        install.setup(self.root, False)
        self.assertFalse((self.skills / original.name).exists())
        foreign = self.skills / original.name
        foreign.mkdir()
        self.assertIn("conflict:factory-intake", install.check(self.root)["issues"])
        with self.assertRaises(ValueError):
            install.setup(self.root, False)
        install.remove(self.root)
        self.assertTrue(original.exists() and foreign.exists())

    def test_rollback(self):
        real = install.link
        def fail_second(path, source):
            if list(self.skills.iterdir()):
                raise OSError("simulated failure")
            real(path, source)
        with patch.object(install, "link", fail_second), self.assertRaises(OSError):
            install.setup(self.root, False)
        self.assertEqual(list(self.skills.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
