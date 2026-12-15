"""Caller-surface tests for a real runs-only ledger file.

A ledger that carries the ``runs`` table but no ``requests`` table is a
valid, readable ledger: ``report.build`` and ``sofa.dashboard.build``
must both read it without raising and must report zero ledger figures
(no cost entries, no requests, zero spend) instead of the
``ledger unreadable`` marker, which is reserved for a ledger that cannot
be read at all (src/sofa/dashboard.py, ``_ledger_data`` docstring).

The ledger fixture is created with plain ``sqlite3`` DDL so the tests
stay independent of the writer's internals, and every assertion pins the
caller-visible contract (the calls src/sofa/project.py:264-265 makes for
``sofa report`` and the dashboard snapshot build), not the internal
code path.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from sofa import dashboard, report


class ReportLedgerShapeSurfaceTests(unittest.TestCase):
    """C6/C7 caller-surface guards for the runs-only ledger shape."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.ledger = self.tmp / "ledger.db"
        conn = sqlite3.connect(self.ledger)
        try:
            conn.execute(
                "CREATE TABLE runs ("
                "id TEXT PRIMARY KEY, issue TEXT, state TEXT, error_class TEXT)"
            )
            conn.execute(
                "INSERT INTO runs (id, issue, state, error_class) VALUES"
                "('run-1', 'sofa-1', 'done', ''),"
                "('run-2', 'sofa-2', 'done', '')"
            )
            conn.commit()
        finally:
            conn.close()

    def test_c6_report_build_runs_only_ledger_caller_surface(self) -> None:
        """C6: the report caller surface reads a runs-only ledger without raising."""

        class _FakeStore:
            def list(self):
                return []

        data = report.build(
            _FakeStore(), self.ledger, self.tmp / "logs", "sofa"
        )
        ledger_section = data["ledger"]
        self.assertEqual(ledger_section["cost"], [])
        self.assertEqual(ledger_section["requests"], 0)
        self.assertEqual(ledger_section["spent_pico_usd"], 0)
        rendered = report.render(data)
        self.assertIn("runs: done", rendered)
        self.assertNotIn("cost", rendered)

    def test_c7_dashboard_build_runs_only_ledger_renders_zero_figures_no_unreadable_marker(
        self,
    ) -> None:
        """C7: the dashboard surface shows zero figures, not the unreadable marker."""

        class _FakeStore:
            def list(self):
                return []

        data = dashboard.build(
            _FakeStore(), self.ledger, self.tmp / "logs", "sofa"
        )
        self.assertEqual(data["ledger_error"], "")
        self.assertEqual(data["ledger"]["spend"], 0.0)
        self.assertEqual(data["ledger"]["done"], 2)
        self.assertEqual(data["ledger"]["failed"], 0)
        rendered = dashboard.render(data)
        self.assertNotIn("ledger unreadable", rendered)


if __name__ == "__main__":
    unittest.main()
