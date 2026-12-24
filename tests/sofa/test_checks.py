"""The profile-driven check runner: output parsing and pass/fail judgement."""
import unittest

from sofa.checks import counts, diagnostics, failures, run

COMMANDS = [{"name": "lint", "cmd": "ruff check .", "expect": "exit-zero"},
            {"name": "types", "cmd": "mypy sofa", "expect": "exit-zero"},
            {"name": "unit-tests", "cmd": "python -m unittest", "expect": "full-unfiltered-suite-passed"}]


def fake(outputs):
    calls = []

    def execute(tree, command, timeout):
        calls.append(command)
        return outputs[len(calls) - 1]
    return execute, calls


class CheckTests(unittest.TestCase):
    def test_counts_reads_the_unittest_summary(self):
        self.assertEqual(counts("Ran 12 tests in 0.3s\n\nOK\n"), {"total": 12, "passed": 12})
        self.assertEqual(counts("Ran 12 tests in 0.3s\nFAILED (failures=1, errors=2)\n"),
                         {"total": 12, "passed": 9, "failed": 3})
        self.assertIsNone(counts("no summary here"))

    def test_failures_lists_the_failing_case_names(self):
        text = "FAIL: test_x (tests.test_a.Fixture)\n\nRan 3 tests\nFAILED (failures=1)\n"
        self.assertEqual(failures(text), ["test_x"])
        self.assertEqual(failures("Ran 3 tests in 0.1s\nOK\n"), [])

    def test_diagnostics_ignore_ansi_and_read_ruff_and_mypy(self):
        self.assertEqual(diagnostics("\x1b[31msofa/x.py:3:1: E501 line too long\x1b[0m"), ["sofa/x.py:3:1: E501 line too long"])
        self.assertEqual(diagnostics("sofa/y.py:9: error: incompatible type"), ["sofa/y.py:9: error: incompatible type"])

    def test_diagnostics_surface_the_assertion_not_the_traceback_header(self):
        # A unittest failure's first actionable line is the FAIL/assertion, not the bare traceback header, so a
        # correction round can act on it instead of reading "Traceback (most recent call last):".
        output = ("F.\n" + "=" * 70 + "\n"
                  "FAIL: test_help (tests.sofa.test_dashboard.DashboardCliTests)\n" + "-" * 70 + "\n"
                  "Traceback (most recent call last):\n"
                  '  File "x.py", line 1, in test_help\n'
                  '    self.assertIn("read-only", text)\n'
                  "AssertionError: 'read-only' not found in 'usage: sofa dashboard'\n" + "-" * 70 + "\n"
                  "Ran 2 tests in 0.01s\n\nFAILED (failures=1)\n")
        diags = diagnostics(output)
        self.assertEqual(diags[0], "FAIL: test_help (tests.sofa.test_dashboard.DashboardCliTests)")
        self.assertIn("AssertionError: 'read-only' not found", diags[1])
        self.assertTrue(diags[-1].startswith("Traceback"), diags)   # the bare header sorts last

    def test_diagnostics_surface_a_qualified_exception_without_an_error_suffix(self):
        # Sofa's own exceptions are not all named *Error/*Exception: the last traceback line is the cause
        # (diwan.HardLimit: budget-exhausted), and hiding it starves the correction round of the one line it
        # must act on.
        output = ("E\n" + "=" * 70 + "\n"
                  "ERROR: test_x (tests.sofa.test_a.Fixture)\n" + "-" * 70 + "\n"
                  "Traceback (most recent call last):\n"
                  '  File "x.py", line 1, in test_x\n'
                  "    first.admit([pin()])\n"
                  "diwan.HardLimit: budget-exhausted; work remains queued\n" + "-" * 70 + "\n"
                  "Ran 1 test in 0.0s\n\nFAILED (errors=1)\n")
        diags = diagnostics(output)
        self.assertEqual(diags[0], "ERROR: test_x (tests.sofa.test_a.Fixture)")
        self.assertIn("diwan.HardLimit: budget-exhausted; work remains queued", diags)
        # A lowercase `word: value` line is not an exception and must stay out.
        self.assertEqual(diagnostics("models.default: value\n"), [])

    def test_a_failed_check_with_no_named_diagnostic_keeps_the_output(self):
        execute, _ = fake([(1, "invalid-syntax: Expected `:`, found `for`\n   --> sofa/storage.py:102:40\n"
                               "    |\nFound 1 error.\n")])
        report = run(".", COMMANDS[:1], execute=execute)
        self.assertFalse(report["passed"])
        diags = report["checks"][0]["diagnostics"]
        self.assertTrue(diags)
        self.assertTrue(any("invalid-syntax" in line for line in diags))

    def test_all_commands_must_run_and_pass(self):
        execute, calls = fake([(0, ""), (0, ""), (0, "Ran 5 tests in 0.1s\nOK\n")])
        report = run(".", COMMANDS, execute=execute)
        self.assertTrue(report["passed"])
        self.assertEqual(calls, ["ruff check .", "mypy sofa", "python -m unittest"])

    def test_a_diagnostic_fails_even_though_the_exit_is_zero(self):
        execute, calls = fake([(0, "sofa/x.py:1:1: F401 unused import")])
        report = run(".", COMMANDS, execute=execute)
        self.assertFalse(report["passed"])
        self.assertEqual(len(calls), 1)                       # later checks are not run
        self.assertFalse(report["checks"][0]["passed"])

    def test_a_filtered_or_empty_suite_is_not_a_pass(self):
        for summary in ((0, "Ran 0 tests in 0.0s\nOK\n"), (0, "no summary")):
            execute, _ = fake([(0, ""), (0, ""), summary])
            self.assertFalse(run(".", COMMANDS, execute=execute)["passed"])

    def test_the_execute_seam_still_receives_tree_command_timeout(self):
        seen = []

        def execute(tree, command, timeout):
            seen.append((tree, command, timeout))
            return 0, ""

        run("/tmp/tree", COMMANDS[:1], execute=execute)
        self.assertEqual(seen, [("/tmp/tree", "ruff check .", 1800)])

    def test_a_timeout_is_not_a_pass(self):
        import subprocess

        def boom(tree, command, timeout):
            raise subprocess.TimeoutExpired(command, timeout)
        report = run(".", COMMANDS, execute=boom)
        self.assertEqual(report["checks"][0]["exit"], 124)
        self.assertFalse(report["passed"])


if __name__ == "__main__":
    unittest.main()
