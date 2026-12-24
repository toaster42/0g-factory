"""T3 host hints are independent of manifests and optional environment probes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = (Path(__file__).resolve().parents[1] / ".agents/plugins/0g-factory"
           / "skills/factory-stack-detect/scripts")
SHELL = shutil.which("powershell") or shutil.which("pwsh")


class HostHintTests(unittest.TestCase):
    def check_detector(self, command):
        with tempfile.TemporaryDirectory() as directory:
            # Empty PATH forces the PowerShell fallback and avoids probing local SDKs.
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith("T3CODE_")}
            env["PATH"] = directory
            baseline = None
            for cli, thread, expected in [(False, None, "unknown"), (True, None, "unknown"),
                                          (False, "   ", "unknown"),
                                          (False, "private-thread-marker", "t3_code")]:
                case = env.copy()
                if cli:
                    case["T3CODE_CLI_PATH"] = "private-cli-marker"
                if thread is not None:
                    case["T3CODE_THREAD_ID"] = thread
                for snapshot in (False, True):
                    with self.subTest(cli=cli, thread=thread, snapshot=snapshot):
                        args = [*command, "-TargetPath", directory]
                        if snapshot:
                            args.append("-IncludeEnv")
                        output = subprocess.check_output(args, env=case, text=True, timeout=30)
                        self.assertNotIn("private-thread-marker", output)
                        self.assertNotIn("private-cli-marker", output)
                        result = json.loads(output)
                        self.assertEqual(result.pop("hostHint"), expected)
                        self.assertFalse(result["detected"])
                        result.pop("environmentSnapshot", None)
                        self.assertIsInstance(result["commands"], dict)
                        if baseline is None:
                            baseline = result
                        self.assertEqual(result, baseline)

    def test_python(self):
        self.check_detector([sys.executable, "-B", SCRIPTS / "detect_stack.py"])

    @unittest.skipUnless(SHELL, "PowerShell unavailable")
    def test_powershell_without_python(self):
        self.check_detector([SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass",
                             "-File", SCRIPTS / "detect_stack.ps1"])


if __name__ == "__main__":
    unittest.main()
