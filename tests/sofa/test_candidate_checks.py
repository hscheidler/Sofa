"""The check plan a loaded profile resolves: `resolve_check_plan` emits the
profile's own `project_checks` commands in file order, and the Chufu experiment
keeps the reviewed [CHECKS[0], APPLICATION, CHECKS[1]] sandwich."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.baseline import APPLICATION, CHECKS, evidence
from sofa.candidate_checks import REF, initialize, workspace
from sofa.profile import load_profile, resolve_check_plan


class CheckPlanTests(unittest.TestCase):
    def test_resolve_check_plan(self):
        p, _ = load_profile(name="sofa")
        self.assertEqual([(name, cmd) for name, cmd, _ in resolve_check_plan(p)],
                         [("lint", "python -m ruff check ."),
                          ("types", "python -m mypy src/sofa src/ottoman src/diwan"),
                          ("unit-tests",
                           "PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'")])
        p, _ = load_profile(name="mvp")
        self.assertEqual(p["project"], "chufu")
        self.assertEqual(resolve_check_plan(p), [CHECKS[0], APPLICATION, CHECKS[1]])
        self.assertEqual(len(resolve_check_plan(p)), 3)


class EvidenceParserTests(unittest.TestCase):
    """Done criteria D2/D3: unittest summaries and ruff/mypy diagnostics in
    sofa.baseline.evidence, beside the Catch2 wording it must keep."""

    @staticmethod
    def _log(directory, name, text):
        path = Path(directory) / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_unittest_summary_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok = self._log(tmp, "ok.log", "Ran 12 tests in 0.034s\n\nOK\n")
            counts, diagnostics = evidence(ok)
            self.assertEqual(counts, {"total": 12, "passed": 12})
            self.assertEqual(diagnostics, [])
            failed = self._log(tmp, "failed.log",
                               "Ran 12 tests in 0.034s\n\nFAILED (failures=1)\n")
            counts, diagnostics = evidence(failed)
            self.assertEqual(counts["total"], 12)
            self.assertEqual(counts["failed"], 1)
            self.assertEqual(diagnostics, [])
            table = self._log(tmp, "table.log",
                              "test cases: 12 | 10 passed | 1 failed as expected"
                              " | 1 skipped\n")
            counts, _ = evidence(table)
            self.assertEqual(counts, {"total": 12, "passed": 10,
                                      "failed as expected": 1, "skipped": 1})
            brief = self._log(tmp, "brief.log",
                              "All tests passed (10 assertions in 3 test cases)\n")
            counts, _ = evidence(brief)
            self.assertEqual(counts, {"total": 3, "passed": 3})
            listed = self._log(tmp, "listed.log",
                               "Passed all 12 test cases with 34 assertions.\n")
            counts, _ = evidence(listed)
            self.assertEqual(counts, {"total": 12, "passed": 12})

    def test_ruff_mypy_diagnostics_prevent_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruff = self._log(tmp, "ruff.log",
                             "sofa/x.py:3:1: F401 unused\nFound 1 error\n")
            counts, diagnostics = evidence(ruff)
            self.assertIsNone(counts)
            self.assertTrue(any("F401" in line for line in diagnostics))
            mypy = self._log(tmp, "mypy.log",
                             "sofa/x.py:3: error: Incompatible return value\n")
            counts, diagnostics = evidence(mypy)
            self.assertTrue(any("Incompatible return value" in line
                                for line in diagnostics))
            cmake = self._log(tmp, "cmake.log",
                              "CMake Error at cmake/foo.cmake:5 (target_link):\n")
            counts, diagnostics = evidence(cmake)
            self.assertEqual(
                diagnostics, ["CMake Error at cmake/foo.cmake:5 (target_link):"])
            for name, clean in (("ruff-clean.log", "All checks passed!\n"),
                                ("mypy-clean.log", "Success: no issues found\n")):
                counts, diagnostics = evidence(self._log(tmp, name, clean))
                self.assertEqual(diagnostics, [])

    def test_parser_selection_reads_formats_not_file_or_tool_names(self):
        """Promise: parser selection stays by expect/format, never by tool name.

        A log whose name names one tool carries another tool's wording, and a
        unittest summary sits in a lint-named log: the parsers must still fire.
        """
        with tempfile.TemporaryDirectory() as tmp:
            mypy_in_ruff = self._log(
                tmp, "ruff.log", "sofa/y.py:7: error: Name 'x' is not defined\n")
            counts, diagnostics = evidence(mypy_in_ruff)
            self.assertIsNone(counts)
            self.assertTrue(
                any("Name 'x' is not defined" in line for line in diagnostics))
            unittest_in_lint = self._log(
                tmp, "lint.log", "Ran 5 tests in 0.001s\n\nOK\n")
            counts, diagnostics = evidence(unittest_in_lint)
            self.assertEqual(counts, {"total": 5, "passed": 5})
            self.assertEqual(diagnostics, [])

    def test_failed_summary_counts_errors_with_failures(self):
        """D2 guard: unittest merges failures and errors in one FAILED summary.

        'FAILED (failures=2, errors=1)' and 'FAILED (errors=1)' are real
        unittest wordings; dropping the errors half must fail here, so
        failed counts failures plus errors.
        """
        with tempfile.TemporaryDirectory() as tmp:
            combined = self._log(tmp, "combined.log",
                                 "Ran 6 tests in 0.012s\n\n"
                                 "FAILED (failures=2, errors=1)\n")
            counts, _ = evidence(combined)
            self.assertEqual(counts["total"], 6)
            self.assertEqual(counts["failed"], 3)
            errors_only = self._log(
                tmp, "errors.log", "Ran 4 tests in 0.010s\n\nFAILED (errors=1)\n")
            counts, _ = evidence(errors_only)
            self.assertEqual(counts["total"], 4)
            self.assertEqual(counts["failed"], 1)

    def test_annotated_ok_and_summary_variants(self):
        """D2 guard: documented unittest wordings must not misreport the run.

        A green run with skips prints 'OK (skipped=N)'; a failed run whose
        failure is an unexpected success prints 'unexpected successes=1', and
        'expected failures=N' never counts against the run.
        """
        with tempfile.TemporaryDirectory() as tmp:
            skipped = self._log(tmp, "skipped.log",
                                "Ran 6 tests in 0.010s\n\nOK (skipped=1)\n")
            counts, diagnostics = evidence(skipped)
            self.assertEqual(counts, {"total": 6, "passed": 6})
            self.assertEqual(diagnostics, [])
            annotated = self._log(
                tmp, "annotated.log",
                "Ran 3 tests in 0.005s\n\nOK (skipped=2, expected failures=1)\n")
            counts, _ = evidence(annotated)
            self.assertEqual(counts, {"total": 3, "passed": 3})
            ran_only = self._log(tmp, "ran-only.log", "Ran 9 tests in 0.020s\n")
            counts, _ = evidence(ran_only)
            self.assertEqual(counts, {"total": 9})
            unexpected = self._log(
                tmp, "unexpected.log",
                "Ran 2 tests in 0.010s\n\nFAILED (unexpected successes=1)\n")
            counts, _ = evidence(unexpected)
            self.assertEqual(counts["total"], 2)
            self.assertEqual(counts["failed"], 1)
            expected = self._log(
                tmp, "expected.log",
                "Ran 4 tests in 0.010s\n\nFAILED (failures=1, expected failures=2)\n")
            counts, _ = evidence(expected)
            self.assertEqual(counts["total"], 4)
            self.assertEqual(counts["failed"], 1)



class RevisionFormatTests(unittest.TestCase):
    def test_initialize_and_workspace_follow_a_sha256_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src = root / "src"
            src.mkdir()
            subprocess.run(["git", "-C", str(src), "init", "-q", "--object-format=sha256"], check=True)
            subprocess.run(["git", "-C", str(src), "config", "user.email", "fixture@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(src), "config", "user.name", "Fixture"], check=True)
            (src / "README.md").write_text("fixture\n")
            subprocess.run(["git", "-C", str(src), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(src), "commit", "-q", "-m", "fixture"], check=True)
            base = subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"], text=True).strip()
            self.assertEqual(len(base), 64)
            state = root / "experiment"
            repo = initialize(state, src, base)
            self.assertEqual(repo, state / "repo.git")
            tree = workspace(state, "sofa-fixture")
            self.assertEqual((tree / "README.md").read_text(), "fixture\n")
            self.assertEqual(subprocess.check_output(
                ["git", "-C", str(tree), "rev-parse", REF], text=True).strip(), base)


if __name__ == "__main__":
    unittest.main()
