"""Guards run_criteria owes beyond the bound acceptance cases (review findings).

A criterion that reached an exit is `executed` even when that exit is non-zero; prose never reaches the shell,
whatever punctuation or case it carries; one criterion that raises unexpectedly does not void the records of
the criteria around it. Added beside the bound acceptance file, which stays untouched.
"""

import tempfile
import unittest
from pathlib import Path

from sofa import checks


class ExecutedNonzeroTests(unittest.TestCase):
    def test_nonzero_exit_is_recorded_as_executed(self):
        def execute(tree, command, timeout):
            return 2, "boom"

        criteria = [{"id": "c7", "kind": "executable", "check": "true"}]
        with tempfile.TemporaryDirectory() as tmp:
            record = checks.run_criteria(Path(tmp), criteria, timeout=5, budget=5,
                                         execute=execute)[0]
        self.assertEqual(record["status"], "executed")
        self.assertEqual(record["exit"], 2)
        self.assertEqual(record["output"], "boom")
        self.assertFalse(record["truncated"])
        self.assertEqual(record["reason"], "")


class ProseShapeTests(unittest.TestCase):
    def test_parenthesised_and_lowercase_prose_is_not_run(self):
        calls = []

        def execute(tree, command, timeout):
            calls.append(command)
            return 0, "must not run"

        criteria = [
            {"id": "paren", "kind": "executable",
             "check": "Check the report (docs/report.md) matches the template."},
            {"id": "lower", "kind": "executable",
             "check": "confirm by hand that the marker file exists."},
            {"id": "bare-lower", "kind": "executable",
             "check": "confirm by hand that the marker file exists"},
            {"id": "backtick-prose", "kind": "executable",
             "check": "`inspect.getsource` on `Worker.context` asserts each calls `render_diff`"},
            {"id": "slash-prose", "kind": "executable",
             "check": "ast/grep: column of `if question:` and `open_decision(` inside `_project_dispatch`"},
            {"id": "command-word-prose", "kind": "executable",
             "check": "grep signature + import of `project` at existing call sites"},
            {"id": "semicolon-prose", "kind": "executable",
             "check": "same suite; conformance patches still resolve"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            records = checks.run_criteria(Path(tmp), criteria, timeout=5, budget=5,
                                          execute=execute)
        self.assertEqual(len(records), 7)
        for record in records:
            self.assertEqual(record["status"], "not-run")
            self.assertTrue(record["reason"])
        self.assertEqual(calls, [])

    def test_a_real_command_with_backtick_substitution_still_runs(self):
        calls = []

        def execute(tree, command, timeout):
            calls.append(command)
            return 0, "ok"

        with tempfile.TemporaryDirectory() as tmp:
            record = checks.run_criteria(
                Path(tmp), [{"id": "c", "kind": "executable", "check": "printf `printf x`"}],
                timeout=5, budget=5, execute=execute)[0]
        self.assertEqual(record["status"], "executed")
        self.assertEqual(calls, ["printf `printf x`"])

    def test_a_command_ending_with_a_dot_path_argument_still_runs(self):
        calls = []

        def execute(tree, command, timeout):
            calls.append(command)
            return 0, "ok"

        with tempfile.TemporaryDirectory() as tmp:
            record = checks.run_criteria(
                Path(tmp), [{"id": "c", "kind": "executable", "check": "python -m ruff check ."}],
                timeout=5, budget=5, execute=execute)[0]
        self.assertEqual(record["status"], "executed")
        self.assertEqual(calls, ["python -m ruff check ."])


class FailureContainmentTests(unittest.TestCase):
    def test_unexpected_error_leaves_earlier_and_later_records(self):
        calls = []

        def execute(tree, command, timeout):
            calls.append(command)
            if len(calls) == 2:
                raise ValueError("cannot decode output")
            return 0, "ok"

        criteria = [{"id": f"c{i}", "kind": "executable", "check": "true"} for i in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            records = checks.run_criteria(Path(tmp), criteria, timeout=5, budget=5,
                                          execute=execute)
        self.assertEqual([r["id"] for r in records], ["c0", "c1", "c2"])
        self.assertEqual([r["status"] for r in records], ["executed", "not-run", "executed"])
        self.assertIsNone(records[1]["exit"])
        self.assertIn("ValueError", records[1]["reason"])
