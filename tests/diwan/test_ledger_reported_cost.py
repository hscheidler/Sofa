"""Provider-reported request cost is retained beside the ledger's reserved-rate cost."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from diwan import Ledger, Refused, units


ROUTE = {"provider": "strata", "model": "deepseek/deepseek-v4.1-flash-1017",
         "version": "deepseek/deepseek-v4.1-flash-1017", "options": {},
         "input_usd_per_token": 5e-8, "output_usd_per_token": 3e-7,
         "max_output_tokens": 32768}


class ReportedCostTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.path = Path(holder.name) / "ledger.db"
        Ledger.create(self.path, soft=1, hard=2)
        self.ledger = Ledger(self.path)
        self.addCleanup(self.ledger.close)

    def reserve(self):
        pin = {"item": "sofa-reported", "family": "dev", "step": "implement", "tokens": 100000,
               "iterations": 2, "reserve_usd": "1", "routes": [dict(ROUTE)]}
        run = self.ledger.admit([pin])
        request = self.ledger.begin_request(run, dict(ROUTE), 1000, 32768)
        return run, request

    def row(self, request):
        with self.ledger.transaction() as db:
            return db.execute("SELECT state, cost, reported_cost FROM requests WHERE id=?",
                              (request,)).fetchone()

    def test_settle_keeps_provider_reported_cost_apart_from_rate_cost(self):
        _run, request = self.reserve()
        self.ledger.settle(request, "gen-1", dict(ROUTE), 100, 10, reported_cost=0.00406478)
        row = self.row(request)
        expected_rate_cost = 100 * units(ROUTE["input_usd_per_token"]) + 10 * units(
            ROUTE["output_usd_per_token"])
        self.assertEqual(row["state"], "settled")
        self.assertEqual(row["cost"], expected_rate_cost)
        self.assertEqual(row["reported_cost"], 4064780000)
        # Replaying the same receipt and reported cost is idempotent.
        self.ledger.settle(request, "gen-1", dict(ROUTE), 100, 10, reported_cost=0.00406478)

    def test_settle_refuses_a_conflicting_reported_cost_replay(self):
        _run, request = self.reserve()
        self.ledger.settle(request, "gen-1", dict(ROUTE), 100, 10, reported_cost=0.00406478)
        with self.assertRaises(Refused) as refused:
            self.ledger.settle(request, "gen-1", dict(ROUTE), 100, 10, reported_cost=0.009)
        self.assertIn("conflicting receipt replay", str(refused.exception))

    def test_settle_refuses_invalid_reported_cost(self):
        _run, request = self.reserve()
        for bad in (-0.01, float("nan"), True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.ledger.settle(request, "gen-x", dict(ROUTE), 100, 10, reported_cost=bad)

    def test_open_migrates_an_existing_requests_table(self):
        legacy = Path(self.path.parent) / "legacy.db"
        conn = sqlite3.connect(legacy)
        try:
            conn.executescript("""
                CREATE TABLE pool(soft INTEGER,hard INTEGER,period INTEGER,paused TEXT,reset_at INTEGER);
                CREATE TABLE runs(id TEXT PRIMARY KEY, item TEXT, step TEXT, pin TEXT, state TEXT);
                CREATE TABLE requests(id TEXT PRIMARY KEY,run TEXT,route TEXT,max_input INTEGER,
                    max_output INTEGER,state TEXT,receipt TEXT UNIQUE,actual TEXT,
                    input INTEGER,output INTEGER,cost INTEGER);
            """)
            conn.execute("INSERT INTO pool VALUES(?,?,1,NULL,NULL)", (units(1), units(2)))
            conn.commit()
        finally:
            conn.close()
        ledger = Ledger(legacy)
        self.addCleanup(ledger.close)
        with ledger.transaction() as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(requests)")}
        self.assertIn("reported_cost", columns)


if __name__ == "__main__":
    unittest.main()
