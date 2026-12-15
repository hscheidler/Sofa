"""Sensor for a runs-only ledger: `_ledger` must not raise out of a report.

Carries C1 and C4 for item sofa-8c49ffacfb1d12f6deb84f2d74ecfc45:

- C1: a ledger holding only a well-formed `runs` table answers with its runs
  figures and the documented empty cost shape (``cost []``, ``requests 0``,
  ``spent_pico_usd 0``) instead of raising `sqlite3.OperationalError`.
- C4: the fixture builds `runs(id, item, step, state, timestamp, error,
  error_class)` with a committed row, so the runs query answers and the failing
  line is the `requests` read (`no such table: requests`) — not
  `no such column: state` from the runs side.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from sofa import report


RUNS_DDL = ("CREATE TABLE runs (id INTEGER PRIMARY KEY, item TEXT, step TEXT, state TEXT,"
            " timestamp TEXT, error TEXT, error_class TEXT)")
RUN_COLUMNS = "id, item, step, state, timestamp, error, error_class"


def _runs_only_ledger(directory):
    """A ledger with the documented runs columns and one committed row, no requests table."""
    path = Path(directory) / "ledger.db"
    db = sqlite3.connect(path)
    try:
        db.execute(RUNS_DDL)
        db.execute(f"INSERT INTO runs ({RUN_COLUMNS}) VALUES"
                   " (1, 'item-1', 'plan', 'done', '2026-02-01T00:00:00', '', '')")
        db.commit()
    finally:
        db.close()
    return path


class RunsOnlyLedgerTests(unittest.TestCase):
    """C1: runs figures survive a missing requests table; the cost side goes empty."""

    def test_ledger_reads_runs_and_degrades_the_cost_side(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = report._ledger(_runs_only_ledger(tmp))
        self.assertEqual(ledger.get("runs"), {"done": 1})
        self.assertEqual(ledger.get("cost"), [])
        self.assertEqual(ledger.get("requests"), 0)
        self.assertEqual(ledger.get("spent_pico_usd"), 0)


class RunsOnlyLedgerRedReasonTests(unittest.TestCase):
    """C4: the runs query answers here, so the red reason is the requests read."""

    def test_runs_query_answers_and_requests_is_the_missing_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _runs_only_ledger(tmp)
            db = sqlite3.connect(path)
            try:
                states = [row[0] for row in db.execute("SELECT state FROM runs ORDER BY id")]
                with self.assertRaises(sqlite3.OperationalError) as caught:
                    db.execute("SELECT COUNT(*) FROM requests").fetchone()
            finally:
                db.close()
        self.assertEqual(states, ["done"])
        self.assertIn("no such table: requests", str(caught.exception))
