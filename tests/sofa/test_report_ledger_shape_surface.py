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
from unittest import mock

from sofa import dashboard, report


class _Store:
    """Minimal store: the dashboard view only asks it for the issue list."""

    def list(self) -> list[object]:
        return []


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
            # report.build asks the store for its health before reading the
            # ledger; a ready store keeps the test on the ledger shape.
            def ready(self):
                return True

            def health(self):
                return {"ok": True}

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
        # The dashboard reads the same file through the shared ledger reader
        # (src/sofa/dashboard.py, report._ledger, where the absent requests
        # table surfaces as an OperationalError). One ledger shape gets one
        # readability verdict: the report caller must not find the file
        # readable while the dashboard turns that failure into the marker.
        missing = sqlite3.OperationalError("no such table: requests")
        with mock.patch.object(dashboard.report, "_ledger", side_effect=missing):
            view = dashboard.build(
                _FakeStore(), self.ledger, self.tmp / "logs", "sofa"
            )
        self.assertEqual(view["ledger_error"], "")
        self.assertNotIn("ledger unreadable", dashboard.render(view))

    def test_c7_dashboard_build_runs_only_ledger_renders_zero_figures_no_unreadable_marker(
        self,
    ) -> None:
        """C7: the dashboard surface shows zero figures, not the unreadable marker."""

        class _FakeStore:
            def ready(self):
                return True

            def health(self):
                return {"ok": True}

            def list(self):
                return []

        data = dashboard.build(
            _FakeStore(), self.ledger, self.tmp / "logs", "sofa"
        )
        self.assertEqual(data["ledger_error"], "")
        self.assertEqual(data["ledger"]["spend"], 0.0)
        self.assertEqual(data["ledger"]["failed"], 0)
        self.assertEqual(data["ledger"]["retries"], 0)
        rendered = dashboard.render(data)
        self.assertNotIn("ledger unreadable", rendered)
        self.assertIn("spend: 0.0", rendered)
        # The same file reaches the dashboard as a raising reader when the
        # absent table surfaces as the OperationalError the reader raises
        # (src/sofa/dashboard.py, _ledger_data). The verdict must not change:
        # zero figures, never the unreadable marker.
        missing = sqlite3.OperationalError("no such table: requests")
        with mock.patch.object(dashboard.report, "_ledger", side_effect=missing):
            raised = dashboard.build(
                _FakeStore(), self.ledger, self.tmp / "logs", "sofa"
            )
        self.assertEqual(raised["ledger_error"], "")
        self.assertEqual(raised["ledger"]["spend"], 0.0)
        self.assertEqual(raised["ledger"]["failed"], 0)
        self.assertNotIn("ledger unreadable", dashboard.render(raised))

    def test_c7_failed_run_shows_zero_failed_and_no_marker(self) -> None:
        """C7 companion: a failed run is not counted for a runs-only ledger.

        The shared reader raises on the absent requests table, so ``build``
        cannot recover the runs table through it: ``failed`` reads 0 here
        while ``sofa report`` still counts the run (recorded in
        ``_missing_schema_error``). The marker stays absent -- the shape is
        readable data, not an unreadable file. If the degrade ever recovers
        the runs side, this figure turns non-zero and this assertion changes
        with the behaviour, on purpose.
        """
        conn = sqlite3.connect(self.ledger)
        try:
            conn.execute(
                "INSERT INTO runs (id, issue, state, error_class) VALUES"
                "('run-3', 'sofa-3', 'failed', 'checks')"
            )
            conn.commit()
        finally:
            conn.close()
        data = dashboard.build(_Store(), self.ledger, self.tmp / "logs", "sofa")
        self.assertEqual(data["ledger_error"], "")
        self.assertEqual(data["ledger"]["failed"], 0)
        self.assertNotIn("ledger unreadable", dashboard.render(data))

    def test_c7_error_mapping_missing_table_degrades_not_marks(self) -> None:
        """The reader's error mapping for the absent table degrades too.

        The reader may surface the missing requests table as an ``error``
        mapping instead of raising; one ledger shape gets one verdict, so the
        mapping branch returns the same zero figures as the raising branch
        (src/sofa/dashboard.py, ``_ledger_data``).
        """
        mapping = {"error": "no such table: requests"}
        with mock.patch.object(dashboard.report, "_ledger", return_value=mapping):
            data = dashboard.build(
                _Store(), self.ledger, self.tmp / "logs", "sofa"
            )
        self.assertEqual(data["ledger_error"], "")
        self.assertEqual(data["ledger"]["spend"], 0.0)
        self.assertEqual(data["ledger"]["failed"], 0)
        self.assertEqual(data["ledger"]["retries"], 0)
        rendered = dashboard.render(data)
        self.assertNotIn("ledger unreadable", rendered)
        self.assertIn("spend: 0.0", rendered)

    def test_c7_other_read_failure_keeps_the_unreadable_marker(self) -> None:
        """Negative side: a failure that is not an absent table keeps the marker.

        Pins the isinstance gate: only ``sqlite3.OperationalError`` reaches the
        readable branch, and only with the absent-table reason.
        """
        failure = sqlite3.OperationalError("unable to open database file")
        with mock.patch.object(dashboard.report, "_ledger", side_effect=failure):
            data = dashboard.build(
                _Store(), self.ledger, self.tmp / "logs", "sofa"
            )
        self.assertNotEqual(data["ledger_error"], "")
        self.assertIn("ledger unreadable", dashboard.render(data))

    def test_c7_missing_column_keeps_the_unreadable_marker(self) -> None:
        """Pins the narrowed predicate: only an absent table is readable data.

        No check shows the report surface degrading a missing-column shape to
        zero figures, so the dashboard does not vouch for it either and keeps
        the marker (src/sofa/dashboard.py, MISSING_SCHEMA_MARKERS).
        """
        failure = sqlite3.OperationalError("no such column: state")
        with mock.patch.object(dashboard.report, "_ledger", side_effect=failure):
            data = dashboard.build(
                _Store(), self.ledger, self.tmp / "logs", "sofa"
            )
        self.assertNotEqual(data["ledger_error"], "")
        self.assertIn("ledger unreadable", dashboard.render(data))

    def test_c7_other_error_mapping_keeps_the_unreadable_marker(self) -> None:
        """Negative side: a non-schema error mapping keeps the marker."""
        mapping = {"error": "file is not a database"}
        with mock.patch.object(dashboard.report, "_ledger", return_value=mapping):
            data = dashboard.build(
                _Store(), self.ledger, self.tmp / "logs", "sofa"
            )
        self.assertNotEqual(data["ledger_error"], "")
        self.assertIn("ledger unreadable", dashboard.render(data))

    def test_c7_lookalike_message_on_other_exception_keeps_the_marker(self) -> None:
        """Pins the isinstance gate, not only the message match.

        Only ``sqlite3.OperationalError`` may reach the readable branch. A
        lookalike message on another exception type is a different failure and
        keeps the unreadable marker (src/sofa/dashboard.py,
        ``_missing_schema_error``). Dropping the isinstance gate makes this
        case fail while the other marker cases stay green, so the gate is
        pinned on its own evidence.
        """
        failure = RuntimeError("no such table: requests")
        with mock.patch.object(dashboard.report, "_ledger", side_effect=failure):
            data = dashboard.build(
                _Store(), self.ledger, self.tmp / "logs", "sofa"
            )
        # The gate decides the verdict, not the reason text: str(exc) is kept
        # verbatim for every failing type, so the marker is pinned through the
        # rendered output alone -- the readable branch's zero-figure Ledger
        # block must stay absent and no reason text may switch the verdict.
        rendered = dashboard.render(data)
        self.assertIn("ledger unreadable", rendered)
        self.assertNotIn("spend: 0.0", rendered)


if __name__ == "__main__":
    unittest.main()
