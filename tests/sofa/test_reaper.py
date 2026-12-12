"""The namespace reaper: it preserves the worker's exit status and reaps orphaned grandchildren."""
import subprocess
import sys
import unittest
from pathlib import Path

REAPER = Path(__file__).resolve().parents[2] / "src" / "sofa" / "reaper.py"


@unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "POSIX fork only")
class ReaperTests(unittest.TestCase):
    def run_reaper(self, *command):
        return subprocess.run([sys.executable, "-I", str(REAPER), "--", *command],
                              capture_output=True, text=True, timeout=30)

    def test_the_child_status_is_preserved(self):
        self.assertEqual(self.run_reaper(sys.executable, "-c", "raise SystemExit(3)").returncode, 3)

    def test_a_missing_command_is_a_usage_error(self):
        result = subprocess.run([sys.executable, "-I", str(REAPER), "--"], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2)

    def test_an_orphaned_grandchild_is_waited_out(self):
        script = ("import subprocess, sys\n"
                  "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(0.2)'], start_new_session=True)\n"
                  "raise SystemExit(7)\n")
        self.assertEqual(self.run_reaper(sys.executable, "-c", script).returncode, 7)
