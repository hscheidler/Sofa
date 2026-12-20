"""C6 guard: a relative caller path still reaches the shared read-only opener.

recent_runs("ledger.db", 5) must yield rows. With the routing reverted, the
relative path reaches Path.as_uri() unresolved and raises ValueError, so this
case is the sensor for the resolved-opener routing (task sofa-c5e2043a).
"""
import os
import shutil
import sqlite3
import tempfile
import unittest

from sofa import report


class RelativeLedgerPathTest(unittest.TestCase):
    """C6: recent_runs('ledger.db', 5) yields rows, never ValueError."""

    def setUp(self):
        self._previous = os.getcwd()
        self._home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self._home, True)
        self.addCleanup(os.chdir, self._previous)
        os.chdir(self._home)
        db = sqlite3.connect("ledger.db")
        try:
            db.execute(
                "CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT,"
                " timestamp TEXT, error TEXT, error_class TEXT)"
            )
            db.execute(
                "INSERT INTO runs VALUES"
                " ('r1', 'item-1', 'protect', 'done',"
                " '2026-01-01T00:00:00', '', '')"
            )
            db.commit()
        finally:
            db.close()

    def test_recent_runs_yields_rows_for_a_relative_ledger_path(self):
        # C6: the relative caller path reaches the shared opener resolved.
        rows = report.recent_runs("ledger.db", 5)
        self.assertEqual([row["id"] for row in rows], ["r1"])


if __name__ == "__main__":
    unittest.main()
