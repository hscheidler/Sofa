"""Acceptance guards for sofa.checks.run_criteria (criteria C2-C6).

Red until run_criteria exists; the implementing step makes them green and may
not edit this file. Every case pins the documented contract, not current output.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa import checks

PROSE = "Confirm by hand that the marker file exists."


class ExecutionTests(unittest.TestCase):
    def test_executable_check_runs_in_tree_and_records(self):
        criteria = [{"id": "c2", "kind": "executable",
                     "check": "printf marker-out; printf marker > artifact.txt"}]
        with tempfile.TemporaryDirectory() as tmp:
            records = checks.run_criteria(Path(tmp), criteria, timeout=60, budget=60)
            self.assertEqual(len(records), 1)
            record = records[0]
            self.assertEqual(set(record),
                             {"id", "command", "exit", "output", "truncated", "status", "reason"})
            self.assertEqual(record["id"], "c2")
            self.assertEqual(record["command"], criteria[0]["check"])
            self.assertEqual(record["status"], "executed")
            self.assertEqual(record["exit"], 0)
            self.assertIn("marker-out", record["output"])
            self.assertFalse(record["truncated"])
            self.assertEqual((Path(tmp) / "artifact.txt").read_text(), "marker")

    def test_prose_or_empty_check_is_not_run_with_reason(self):
        calls = []

        def execute(tree, command, timeout):
            calls.append(command)
            return 0, "must not run"

        criteria = [{"id": "empty", "kind": "executable", "check": ""},
                    {"id": "blank", "kind": "executable", "check": "   "},
                    {"id": "prose", "kind": "executable", "check": PROSE}]
        with tempfile.TemporaryDirectory() as tmp:
            records = checks.run_criteria(Path(tmp), criteria, timeout=10, budget=10,
                                          execute=execute)
        self.assertEqual(len(records), 3)
        for record in records:
            self.assertEqual(record["status"], "not-run")
            self.assertTrue(record["reason"])
        self.assertEqual(calls, [])

    def test_timeout_and_oserror_are_not_run(self):
        def raise_timeout(tree, command, timeout):
            raise subprocess.TimeoutExpired("slow", 0.2)

        def raise_oserror(tree, command, timeout):
            raise OSError("spawn failed")

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            slow = checks.run_criteria(
                tree, [{"id": "t", "kind": "executable", "check": "sleep 5"}],
                timeout=0.2, budget=60)[0]
            injected = checks.run_criteria(
                tree, [{"id": "it", "kind": "executable", "check": "slow"}],
                timeout=5, budget=60, execute=raise_timeout)[0]
            error = checks.run_criteria(
                tree, [{"id": "e", "kind": "executable", "check": "true"}],
                timeout=5, budget=60, execute=raise_oserror)[0]
        for record in (slow, injected):
            self.assertEqual(record["status"], "not-run")
            self.assertEqual(record["exit"], 124)
            reason = record["reason"].lower()
            self.assertTrue("timeout" in reason or "timed out" in reason)
        self.assertEqual(error["status"], "not-run")
        self.assertTrue(error["reason"])
        self.assertIn("error", error["reason"].lower())

    def test_timed_out_criterion_still_records_the_output_it_wrote(self):
        criteria = [{"id": "c9", "kind": "executable", "check": "echo wrote-evidence"}]

        def slow(tree, command, timeout):
            raise subprocess.TimeoutExpired(command, timeout, output="wrote-evidence\n")

        with tempfile.TemporaryDirectory() as tmp:
            record = checks.run_criteria(Path(tmp), criteria, timeout=5, budget=60,
                                         execute=slow)[0]
        self.assertEqual(record["status"], "not-run")
        self.assertEqual(record["exit"], 124)
        self.assertIn("wrote-evidence", record["output"])
        self.assertIn("timeout", record["reason"].lower())

    def test_output_capped_at_line_boundary(self):
        payload = ("x" * 99 + "\n") * 200  # 20000 bytes, every line complete

        def execute(tree, command, timeout):
            return 0, payload

        criteria = [{"id": "c5", "kind": "executable", "check": "true"}]
        with tempfile.TemporaryDirectory() as tmp:
            record = checks.run_criteria(Path(tmp), criteria, timeout=10, budget=10,
                                         execute=execute)[0]
        self.assertLessEqual(len(record["output"]), 16384)
        self.assertTrue(record["truncated"])
        self.assertTrue(record["output"].endswith("\n"))

    def test_budget_exhaustion_records_not_run_for_remaining(self):
        def execute(tree, command, timeout):
            return 0, "ok"

        criteria = [{"id": f"c{i}", "kind": "executable", "check": "true"} for i in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            records = checks.run_criteria(Path(tmp), criteria, timeout=5, budget=0,
                                          execute=execute)
        self.assertEqual(len(records), 3)
        for record in records:
            self.assertEqual(record["status"], "not-run")
            self.assertIn("budget", record["reason"].lower())
