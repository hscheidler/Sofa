"""Regression guards for timed-out checks: keep the output written before the hang."""

import shutil
import subprocess
import sys
import tempfile
import unittest

from sofa.checks import _subprocess, run, run_criteria

PROBE = "probe-wrote-before-hang"


def _expired(payload=None):
    return subprocess.TimeoutExpired("probe", 2, output=payload)


class KeepPartialOutput(unittest.TestCase):
    """A timed-out criterion is not-run and keeps what the child wrote."""

    def test_not_run_record_keeps_output_written_before_timeout(self):
        def hang(tree, command, limit):
            raise _expired(PROBE + "\n")

        check = {"id": "probe", "kind": "executable", "check": "python probe.py"}
        records = run_criteria("/tmp/probe-tree", [check], execute=hang)
        self.assertEqual(records[0]["status"], "not-run")
        self.assertEqual(records[0]["exit"], 124)
        self.assertIn(PROBE, records[0]["output"])


class PayloadlessTimeout(unittest.TestCase):
    """A payload-less timeout keeps the old record: exit 124, reason, not passed."""

    def test_payloadless_timeout_keeps_the_timed_out_record(self):
        def hang(tree, command, limit):
            raise subprocess.TimeoutExpired("python -m unittest", 2)

        commands = [{"name": "unit", "cmd": "python -m unittest"}]
        report = run("/tmp/probe-tree", commands, timeout=2, execute=hang)
        check = report["checks"][0]
        self.assertEqual(check["exit"], 124)
        self.assertFalse(check["passed"])
        self.assertEqual(check["diagnostics"], ["timed out"])
        self.assertEqual(check["output"], "timed out")


class RecordShape(unittest.TestCase):
    """Only timeout records grow the output key; others keep the old keys."""

    def test_only_timeout_records_gain_output(self):
        def stub(tree, command, limit):
            if command == "hang":
                raise _expired(PROBE + "\n")
            return 0, "all good\n"

        commands = [{"name": "quick", "cmd": "quick"}, {"name": "hang", "cmd": "hang"}]
        report = run("/tmp/probe-tree", commands, timeout=2, execute=stub)
        self.assertEqual(set(report["checks"][0]),
                         {"name", "command", "exit", "diagnostics",
                          "counts", "failures", "passed"})
        self.assertEqual(report["checks"][0]["exit"], 0)
        self.assertEqual(report["checks"][1]["exit"], 124)
        self.assertIn(PROBE, report["checks"][1]["output"])


class SubprocessBoundary(unittest.TestCase):
    """_subprocess keeps its signature and returns (exit, combined output)."""

    def test_subprocess_returns_exit_and_combined_output(self):
        tree = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tree, True)
        probe = f'"{sys.executable}" -c "print(42)"'
        exit_code, output = _subprocess(tree, probe, 60)
        self.assertEqual(exit_code, 0)
        self.assertIn("42", output)
        slow = f'"{sys.executable}" -c "import time; time.sleep(30)"'
        with self.assertRaises(subprocess.TimeoutExpired):
            _subprocess(tree, slow, 1)


if __name__ == "__main__":
    unittest.main()
