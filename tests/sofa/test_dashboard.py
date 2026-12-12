"""Guards for the dashboard helpers: queue grouping, recent step-runs and the build() contract.

Red-first: report.queue_groups and report.recent_runs do not exist yet (task
sofa-b22abe8d1ad4b68500bf9a1d268425f6); the two cases that call them fail until the
implementation lands. test_build_key_set_is_unchanged is green now and pins the
promise that build()'s caller-visible key set does not change.
"""
import inspect
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import report


class DashboardTests(unittest.TestCase):
    def test_queue_groups_by_label(self):
        # Done criterion C3: sofa:q-* labels group under that queue; an issue without a
        # sofa:q-* label lands in the default bucket; the grouping is stable, so members
        # are ordered independently of the caller's input order.
        issues = [
            {"id": "sofa-a", "labels": ["sofa:q-ready-for-implementation"]},
            {"id": "sofa-b", "labels": ["sofa:waiting"]},
            {"id": "sofa-c", "labels": []},
            {"id": "sofa-d", "labels": ["sofa:q-failed-work", "sofa:q-ready-for-implementation"]},
        ]
        groups = report.queue_groups(issues)
        self.assertEqual(groups["sofa:q-ready-for-implementation"], ["sofa-a", "sofa-d"])
        self.assertEqual(groups["sofa:q-failed-work"], ["sofa-d"])
        self.assertEqual(groups["default"], ["sofa-b", "sofa-c"])
        self.assertEqual(groups, report.queue_groups(list(reversed(issues))))

    def test_recent_runs_reads_ledger_read_only(self):
        # Done criterion C4: newest-first rows carrying id, item, step, state, timestamp,
        # error and error_class; the ledger is opened mode=ro; no table changes.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            conn = sqlite3.connect(str(path))
            with conn:
                conn.execute("CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT,"
                             " timestamp TEXT, error TEXT, error_class TEXT)")
                conn.execute("INSERT INTO runs VALUES"
                             " ('r1','sofa-1','plan','done','2026-12-09T01:00:00','','')")
                conn.execute("INSERT INTO runs VALUES ('r2','sofa-2','implement','failed',"
                             " '2026-12-09T02:00:00','Refused: claim changed','fatal')")
                conn.execute("INSERT INTO runs VALUES"
                             " ('r3','sofa-3','plan','done','2026-12-09T03:00:00','','')")
            conn.close()
            real_connect = sqlite3.connect
            opens = []

            def spy(*args, **kwargs):
                opens.append(args)
                return real_connect(*args, **kwargs)

            with mock.patch("sofa.report.sqlite3.connect", side_effect=spy):
                rows = report.recent_runs(path, 2)
            self.assertTrue(opens, "recent_runs must open the ledger through sqlite3")
            self.assertIn("mode=ro", str(opens[0][0]))   # read-only, never a read-write handle
            # The open recent_runs performs is the ledger's own read-only URI, so the
            # mutation that proves this pin is dropping mode=ro from _read_only's connect
            # (src/sofa/report.py), the one connect both _ledger and recent_runs use.
            self.assertIn(Path(path).as_uri(), str(opens[0][0]))
            self.assertEqual([r["id"] for r in rows], ["r3", "r2"])   # newest first, limit honored
            self.assertEqual(set(rows[0]), {"id", "item", "step", "state",
                                            "timestamp", "error", "error_class"})
            self.assertEqual(rows[0]["error"], "")   # a done run carries no error
            self.assertEqual(rows[1]["error"], "Refused: claim changed")
            self.assertEqual(rows[1]["error_class"], "fatal")
            with sqlite3.connect(str(path)) as check:    # the ledger is unchanged
                self.assertEqual(check.execute("SELECT COUNT(*) FROM runs").fetchone()[0], 3)
        # The report module keeps the read-only opener idiom (src/sofa/report.py:101);
        # dropping mode=ro anywhere in it is a caller-visible write risk.
        self.assertGreaterEqual(inspect.getsource(report).count("?mode=ro"), 1)

    def test_recent_runs_never_exceeds_the_requested_limit(self):
        # SQLite reads a negative LIMIT as "no upper bound"; recent_runs clamps it, so a
        # caller that asks for no rows gets an empty slice, never the whole history.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            conn = sqlite3.connect(str(path))
            with conn:
                conn.execute("CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT,"
                             " timestamp TEXT, error TEXT, error_class TEXT)")
                conn.execute("INSERT INTO runs VALUES"
                             " ('r1','sofa-1','plan','done','2026-12-09T01:00:00','','')")
            conn.close()
            self.assertEqual(report.recent_runs(path, 0), [])
            self.assertEqual(report.recent_runs(path, -1), [])

    def test_build_key_set_is_unchanged(self):
        # Done criterion C2: build()'s caller-visible key set stays exactly as it is; the
        # new dashboard helpers must not be wired into (nor remove keys from) this dict.
        class Store:
            def list(self, **kw):
                return []

            def ready(self, **kw):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            data = report.build(Store(), Path(tmp) / "absent-ledger.db", tmp, "sofa")
        self.assertEqual(set(data), {"project", "date", "issues", "incoming", "backlog",
                                     "completed", "tasks", "tasks_completed", "input_queues",
                                     "internal", "parked", "outputs", "failed", "ledger",
                                     "budget"})


if __name__ == "__main__":
    unittest.main()
