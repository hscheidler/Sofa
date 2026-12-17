"""Guards for the C4/C6 verification touchpoints (task sofa-098908e0)."""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STORE_TEST = REPO_ROOT / "tests" / "ottoman" / "test_store.py"
STRUCTURE_DOC = REPO_ROOT / "docs" / "design" / "project-structure.md"


class ReconcileGuardPinTest(unittest.TestCase):
    def test_the_reconcile_guards_at_lines_161_170_stay_intact(self):
        # C4: the reconcile guard cases must keep their contract assertions.
        # A weakened or deleted assertion here would let a production reconcile()
        # that silently skips a missing state.json (or returns non-str rows)
        # pass the C4 check while the promised invariant is gone.
        source = STORE_TEST.read_text(encoding="utf-8")
        self.assertIn(
            "def test_reconcile_reports_a_missing_state(self):", source)
        self.assertIn(
            'self.assertTrue(any(issue["id"] in problem '
            "for problem in self.tracker.reconcile()))", source)
        self.assertIn(
            "def test_reconcile_returns_a_list_of_strings(self):", source)
        self.assertIn(
            "self.assertTrue(all(isinstance(row, str) for row in report))", source)

    def test_the_design_doc_keeps_the_full_unfiltered_suite_command(self):
        # C6: the documented done-check must stay the full unfiltered discovery.
        # A narrowed -s/-p in the doc lets a later verification claim the
        # full-suite contract while running a partial suite.
        doc = STRUCTURE_DOC.read_text(encoding="utf-8")
        self.assertIn("`python -m unittest discover -s tests`", doc)


if __name__ == "__main__":
    unittest.main()
