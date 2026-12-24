"""Sensor for criterion C10: the full unfiltered suite command stays green.

The registered nested-run proxy replays three ottoman modules only, so it cannot
discriminate a slip in the closed_at write boundary: reverting the boundary leaves
those three modules green while the boundary guards in
tests/sofa/test_storage_closed_at_write_boundary.py go red. This case runs the
exact configured command (PYTHONPATH=src python -m unittest discover -s tests
-t . -p 'test_*.py'), so any slip that turns any registered case red fails here
too. The skip guard keeps the nested run from recursing.
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


class FullSuiteSensor(unittest.TestCase):
    def test_the_full_unfiltered_suite_command_stays_green(self):
        if os.environ.get("SOFA_CLOSED_AT_SUITE_NESTED"):
            self.skipTest("nested full-suite run")
        env = dict(os.environ)
        env["SOFA_CLOSED_AT_SUITE_NESTED"] = "1"
        env["PYTHONPATH"] = "src"
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests",
             "-t", ".", "-p", "test_*.py"],
            cwd=REPO_ROOT, capture_output=True, text=True, env=env, check=False)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])


if __name__ == "__main__":
    unittest.main()
