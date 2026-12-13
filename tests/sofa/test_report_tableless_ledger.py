"""Guards for the present-but-table-less ledger (done criterion C4, task sofa-e80447106a89540cfeaa0e35496022fa).

A ledger file can exist without a ``runs`` table: zero bytes, or a foreign
schema holding some other table. The report must degrade to empty figures
through the same mode=ro path, never raise
``sqlite3.OperationalError: no such table: runs``. Added by protect-tests
before the probe lands: red until `_ledger` and `recent_runs`
(src/sofa/report.py) probe sqlite_master first. Protected set: the
implementing step may not edit this file.
"""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sofa import report


class TablelessLedgerTests(unittest.TestCase):
    """C4/C5: a present-but-table-less ledger yields {} / [], never an error."""

    def assert_degrades_to_empty(self, make_ledger):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            make_ledger(path)
            before = path.read_bytes()
            self.assertEqual(report._ledger(path), {})
            self.assertEqual(report.recent_runs(path, 5), [])
            self.assertEqual(path.read_bytes(), before)  # probe reads, never writes

    def test_zero_byte_ledger_file_degrades_to_empty(self):
        # C4: an existing but empty ledger file degrades, not crashes.
        self.assert_degrades_to_empty(lambda path: path.write_bytes(b""))

    def test_foreign_schema_ledger_file_degrades_to_empty(self):
        # C4: a ledger whose schema has no `runs` table is degraded, not fatal.
        def make(path):
            conn = sqlite3.connect(str(path))
            with conn:
                conn.execute("CREATE TABLE other (x INTEGER)")
            conn.close()

        self.assert_degrades_to_empty(make)


if __name__ == "__main__":
    unittest.main()
