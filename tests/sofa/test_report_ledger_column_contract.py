"""Column-shape contracts for `_ledger`: each table is read only when its columns allow it.

Carried criteria (item sofa-8c49ffacfb1d12f6deb84f2d74ecfc45):

- C1: a ledger holding only a well-formed `runs` table keeps its runs figures
  and answers the cost side in the documented empty shape — ``cost []``,
  ``requests 0``, ``spent_pico_usd 0`` — without raising. A wrong change that
  swallows the failed requests read must not also discard the runs figures.
- C4: on such a ledger the `runs` query itself must answer, so any failure
  points at the `requests` read and the reported red reason is the requests
  symptom, not ``no such column: state`` from the runs side.

The runs fixture carries the documented columns
(id, item, step, state, timestamp, error, error_class) with committed rows, so
the runs query succeeds here the same way the repaired sensor fixture needs it
to.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from sofa import report


RUNS_DDL = ("CREATE TABLE runs (id INTEGER, item TEXT, step TEXT, state TEXT,"
            " timestamp TEXT, error TEXT, error_class TEXT)")
RUNS_COLUMNS = "id, item, step, state, timestamp, error, error_class"


def _ledger_file(directory, name, statements):
    path = Path(directory) / name
    db = sqlite3.connect(path)
    try:
        for statement in statements:
            db.execute(statement)
        db.commit()
    finally:
        db.close()
    return path


def _runs_only_ledger(path):
    """A ledger with the documented runs columns and committed rows, no requests table."""
    return _ledger_file(path, "ledger.db", [
        RUNS_DDL,
        f"INSERT INTO runs ({RUNS_COLUMNS})"
        " VALUES (1, 'item-1', 'plan', 'done', '2026-02-01T00:00:00', '', '')",
        f"INSERT INTO runs ({RUNS_COLUMNS})"
        " VALUES (2, 'item-1', 'plan', 'failed', '2026-02-01T00:00:01', 'boom', 'fatal')",
    ])


def _well_formed_ledger(path):
    """A ledger whose runs and requests tables both carry the read columns."""
    return _ledger_file(path, "ledger.db", [
        RUNS_DDL,
        f"INSERT INTO runs ({RUNS_COLUMNS})"
        " VALUES (1, 'item-1', 'implement', 'done', '2026-02-01T00:00:00', '', '')",
        "CREATE TABLE requests (route TEXT, input INTEGER, output INTEGER, cost REAL)",
        "INSERT INTO requests (route, input, output, cost)"
        " VALUES ('{\"provider\": \"openrouter\", \"model\": \"m\"}', 10, 20, 3.0)",
    ])


class RunsOnlyLedgerTests(unittest.TestCase):
    """C1: the runs figures survive a missing requests table, the cost side goes empty."""

    def test_runs_figures_survive_a_missing_requests_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _runs_only_ledger(tmp)
            ledger = report._ledger(path)
        self.assertEqual(ledger.get("runs"), {"done": 1, "failed": 1})
        self.assertEqual(ledger.get("cost"), [])
        self.assertEqual(ledger.get("requests"), 0)
        self.assertEqual(ledger.get("spent_pico_usd"), 0)


class RunsOnlyLedgerSchemaTests(unittest.TestCase):
    """C4 companion: the runs read answers, so the failing line is the requests read."""

    def test_runs_query_is_not_the_failing_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _runs_only_ledger(tmp)
            db = sqlite3.connect(path)
            try:
                states = [row[0] for row in
                          db.execute("SELECT state FROM runs ORDER BY id")]
            finally:
                db.close()
            runs = report._ledger(path)["runs"]
        self.assertEqual(states, ["done", "failed"])
        self.assertEqual(runs, {"done": 1, "failed": 1})


class WellFormedLedgerTests(unittest.TestCase):
    """Promise: the column guards leave a fully-formed ledger's output unchanged."""

    def test_well_formed_ledger_output_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _well_formed_ledger(tmp)
            ledger = report._ledger(path)
        self.assertEqual(ledger.get("runs"), {"done": 1})
        self.assertEqual(ledger.get("cost"), [
            {"provider": "openrouter", "model": "m", "requests": 1,
             "tokens": 30, "pico_usd": 3.0}])
        self.assertEqual(ledger.get("requests"), 1)
        self.assertEqual(ledger.get("spent_pico_usd"), 3.0)
