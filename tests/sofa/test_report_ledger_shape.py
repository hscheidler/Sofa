"""Pin the two halves of ``_ledger`` degrading independently (C2, C3).

A half-created ledger must not raise out of a report and must not lose the
half it can still read: a ledger whose ``requests`` table is complete but
which has no ``runs`` table still reports the cost half with ``runs`` empty,
and a ``runs`` table without a ``state`` column (or a ``requests`` table
without route and cost) reports that half as empty. Assertions pin the
returned keys and values, not just the absence of a raise.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from sofa import report


def _seed(path, statements):
    db = sqlite3.connect(path)
    try:
        for sql, params in statements:
            db.execute(sql, params)
        db.commit()
    finally:
        db.close()


class LedgerShapeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'ledger.sqlite3'

    def test_requests_only_ledger_keeps_the_cost_half(self):
        # C2: no runs table at all; the requests table is complete.
        _seed(self.path, [
            ('CREATE TABLE requests'
             ' (route TEXT, input INTEGER, output INTEGER, cost REAL)', ()),
            ('INSERT INTO requests VALUES (?, ?, ?, ?)',
             ('{"provider":"p","model":"m"}', 10, 20, 1500.0)),
        ])
        out = report._ledger(self.path)
        self.assertEqual(sorted(out),
                         ['cost', 'requests', 'runs', 'spent_pico_usd'])
        self.assertEqual(out['runs'], {})
        self.assertEqual(out['cost'], [
            {'provider': 'p', 'model': 'm',
             'requests': 1, 'tokens': 30, 'pico_usd': 1500.0}])
        self.assertEqual(out['requests'], 1)
        self.assertEqual(out['spent_pico_usd'], 1500.0)

    def test_missing_columns_degrade_each_half_to_empty_without_raising(self):
        # C3: a runs table without a state column, a requests table
        # without route and cost.
        _seed(self.path, [
            ('CREATE TABLE runs (id INTEGER)', ()),
            ('CREATE TABLE requests (input INTEGER, output INTEGER)', ()),
        ])
        out = report._ledger(self.path)
        self.assertEqual(sorted(out),
                         ['cost', 'requests', 'runs', 'spent_pico_usd'])
        self.assertEqual(out['runs'], {})
        self.assertEqual(out['cost'], [])
        self.assertEqual(out['requests'], 0)
        self.assertEqual(out['spent_pico_usd'], 0)
