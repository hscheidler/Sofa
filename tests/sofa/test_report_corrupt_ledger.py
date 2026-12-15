"""Corrupt-ledger guards for the read-only report readers (task sofa-xbbsuk4zkbkhew3h).

Added by protect-tests before the change; these cases belong to the protected set the
implementing step may not edit. ``report._ledger`` and ``report.recent_runs`` raise
``sqlite3.DatabaseError`` ("file is not a database") when the ledger file holds invalid
bytes, so an operator sees the corruption instead of an empty report that looks like a
fresh project. ``dashboard._ledger_data`` is the one caller that degrades on purpose:
it turns the raise into an ``{"error": ...}`` mapping so the dashboard page says
unreadable instead of crashing (src/sofa/dashboard.py). Each case below names its done
criterion (C1-C5) and the wrong change it catches.
"""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sofa import dashboard, report

# A SQLite header followed by an invalid header body (the page-size field 0xffff is
# not a power of two): the first query raises SQLITE_NOTADB, surfaced by sqlite3 as
# DatabaseError("file is not a database"). Probe-confirmed on this build — criterion
# C5 recorded dashboard._ledger_data returning {'error': 'file is not a database'}
# and criterion C3 recorded the file bytes unchanged after both failing reads.
CORRUPT_BYTES = b"SQLite format 3\x00" + b"\xff" * 84


class CorruptLedgerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.db"
        self.path.write_bytes(CORRUPT_BYTES)

    def test_ledger_raises_on_corrupt_bytes(self):
        # C1: report._ledger raises sqlite3.DatabaseError - exact type, message
        # 'file is not a database'. Wrong change caught: an except wrapper inside
        # report._ledger that swallows the error and returns {}.
        with self.assertRaises(sqlite3.DatabaseError) as raised:
            report._ledger(self.path)
        self.assertIs(type(raised.exception), sqlite3.DatabaseError)
        self.assertEqual(str(raised.exception), "file is not a database")

    def test_recent_runs_raises_on_corrupt_bytes(self):
        # C2: the same raise from report.recent_runs(path, 5); no except wrapper
        # converting it into an empty list.
        with self.assertRaises(sqlite3.DatabaseError) as raised:
            report.recent_runs(self.path, 5)
        self.assertIs(type(raised.exception), sqlite3.DatabaseError)
        self.assertEqual(str(raised.exception), "file is not a database")

    def test_corrupt_read_leaves_bytes_unchanged(self):
        # C3: the failing reads stay read-only - the corrupt bytes are identical
        # before and after both calls. Wrong change caught: corrupt-ledger handling
        # that writes, truncates or deletes the ledger during the read.
        before = self.path.read_bytes()
        with self.assertRaises(sqlite3.DatabaseError):
            report._ledger(self.path)
        with self.assertRaises(sqlite3.DatabaseError):
            report.recent_runs(self.path, 5)
        self.assertEqual(self.path.read_bytes(), before)

    def test_missing_ledger_still_yields_empty(self):
        # C4: an absent ledger is the documented empty case, never an error:
        # report._ledger(absent) == {} and report.recent_runs(absent, 5) == [].
        # Wrong change caught: dropping the is_file guard so the readers raise
        # on a missing path.
        absent = self.path.parent / "absent-ledger.db"
        self.assertEqual(report._ledger(absent), {})
        self.assertEqual(report.recent_runs(absent, 5), [])

    def test_dashboard_degrades_corrupt_ledger(self):
        # C5: dashboard._ledger_data converts the raise into a mapping with a
        # non-empty 'error', so the dashboard page says unreadable instead of
        # crashing. Wrong change caught: removing the try/except in
        # dashboard._ledger_data (src/sofa/dashboard.py).
        data = dashboard._ledger_data(self.path)
        self.assertIsInstance(data, dict)
        self.assertTrue(data.get("error"))


if __name__ == "__main__":
    unittest.main()
