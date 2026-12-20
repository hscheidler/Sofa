"""Gate sensor for the foreign-ledger report contract (sofa-1c9342d).

A read-only report pointed at a half-created ledger (a ``runs`` table without a
``requests`` table) must degrade to empty cost figures. The operator decision
on sofa-1c9342d makes a crash an unacceptable report contract.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import report


class _Store:
    def list(self, **kwargs):
        return []

    def ready(self, **kwargs):
        return []


class ForeignLedgerTests(unittest.TestCase):
    def test_runs_table_without_requests_degrades_to_empty_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ledger.db"
            conn = sqlite3.connect(str(ledger))
            with conn:
                conn.execute(
                    "CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT,"
                    " timestamp TEXT, error TEXT, error_class TEXT)"
                )
                conn.execute(
                    "INSERT INTO runs VALUES"
                    " ('r1','sofa-1','plan','done','2026-12-09T01:00:00','','')"
                )
            conn.close()
            with mock.patch("sofa.controller.request", return_value=None):
                data = report.build(_Store(), ledger, tmp, "sofa")
        self.assertIn("ledger", data)
        figures = data["ledger"]
        self.assertIsInstance(figures, dict)
        self.assertEqual(figures.get("cost", []), [])
        self.assertEqual(figures.get("requests", 0), 0)
        self.assertEqual(figures.get("spent_pico_usd", 0), 0)


if __name__ == "__main__":
    unittest.main()
