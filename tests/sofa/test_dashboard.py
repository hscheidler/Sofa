"""Dashboard guards: the read-only report helpers and the dashboard core.

The branch task sofa-b22abe8d ("Add read-only report helpers") guards report.queue_groups, report.recent_runs
and the build() key set. The dashboard core (sofa-0647d04d) guards the sofa.dashboard module's contract. Both
sides added a file named tests/sofa/test_dashboard.py, so the two test sets are merged here (add/add conflict).
"""
import inspect
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import report

_DASHBOARD = Path(__file__).resolve().parents[2] / "src" / "sofa" / "dashboard.py"

_NETWORK = re.compile(r"socket|http\.server|bind\(|urlopen|requests\.")
_WRITES = re.compile(
    r"store\.(create|update|close)"
    r"|sqlite3\.connect\((?![^)]*mode=ro)"
    r"|\.write_text\(|\.write_bytes\("
)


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


class _Issue:
    """Issue protocol build consumes: a labels list and a metadata dict."""

    def __init__(self, labels, metadata):
        self.labels = labels
        self.metadata = metadata


class _FakeStore:
    """Fake store: replays the given issues and counts list() calls."""

    def __init__(self, issues):
        self._issues = issues
        self.list_calls = 0

    def list(self):
        self.list_calls += 1
        return list(self._issues)


def _build(store):
    # Imported here, not at module scope: with ``sofa.dashboard`` absent each
    # guard fails on its own case (C-backlog-grouping red-before proof) instead
    # of the loader reporting a single import failure for the module.
    from sofa.dashboard import build

    return build(store, Path("ledger.jsonl"), Path("logs"), {"name": "chufu"})


class BacklogTests(unittest.TestCase):
    """Guards for the dashboard core; each comment names its criterion."""

    def test_queue_count_comes_from_the_sofa_q_label(self):
        # C-backlog-grouping: queue counted from the sofa:q- label.
        store = _FakeStore(
            [
                _Issue(["sofa:q-backlog", "sofa:next-implement"], {}),
                _Issue(["sofa:q-backlog"], {}),
                _Issue(["sofa:q-ops"], {}),
            ]
        )
        data = _build(store)
        self.assertEqual(data["queues"], {"backlog": 2, "ops": 1})

    def test_step_count_comes_from_the_sofa_next_label(self):
        # C-backlog-grouping: step counted from the sofa:next- label.
        store = _FakeStore(
            [
                _Issue(["sofa:q-backlog", "sofa:next-implement"], {}),
                _Issue(["sofa:q-backlog", "sofa:next-review"], {}),
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"implement": 1, "review": 1})

    def test_step_pending_label_and_metadata_fallback_count_once(self):
        # C-backlog-grouping: step-pending label wins and the metadata
        # fallback must not count the same issue a second time.
        store = _FakeStore(
            [
                _Issue(
                    ["sofa:q-backlog", "sofa:step-pending"],
                    {"sofa.next_step": "verify"},
                )
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"step-pending": 1})

    def test_metadata_next_step_is_the_fallback_without_step_labels(self):
        # C-backlog-grouping: metadata sofa.next_step is the last fallback.
        store = _FakeStore(
            [_Issue(["sofa:q-backlog"], {"sofa.next_step": "verify"})]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"verify": 1})

    def test_issues_are_read_once_via_store_list(self):
        # C-backlog-grouping / C-readonly-diff: read issues exactly once.
        store = _FakeStore([_Issue(["sofa:q-backlog"], {})])
        _build(store)
        self.assertEqual(store.list_calls, 1)

    def test_dashboard_module_has_no_network_code(self):
        # C-no-network: no socket, http.server, bind(, urlopen, requests.
        source = _DASHBOARD.read_text(encoding="utf-8")
        match = _NETWORK.search(source)
        self.assertIsNone(match, "dashboard.py must not touch the network")

    def test_dashboard_module_never_writes(self):
        # C-readonly-diff: no store.create/update/close, no sqlite open
        # without mode=ro, no Path.write_text/write_bytes.
        source = _DASHBOARD.read_text(encoding="utf-8")
        match = _WRITES.search(source)
        self.assertIsNone(match, "dashboard.py must stay read-only")

    def test_next_step_label_wins_over_step_pending_and_metadata(self):
        # Finding 9101ff48: sofa:next- beats sofa:step-pending and the
        # metadata fallback; the issue is counted once, under the next- step.
        store = _FakeStore(
            [
                _Issue(
                    ["sofa:q-backlog", "sofa:next-implement", "sofa:step-pending"],
                    {"sofa.next_step": "verify"},
                )
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"implement": 1})
        self.assertEqual(data["issues"], 1)

    def test_render_prints_populated_tables(self):
        # Finding 7535a87a: render() text output for a populated mapping.
        from sofa.dashboard import render

        data = {
            "project": "chufu",
            "queues": {"backlog": 2},
            "steps": {"implement": 1},
        }
        text = render(data)
        self.assertEqual(text.splitlines()[0], "Sofa dashboard: chufu")
        self.assertIn("backlog", text)
        self.assertIn("implement", text)
        self.assertTrue(text.endswith("\n"), "render ends with a newline")
        self.assertFalse(text.endswith("\n\n"), "render has no trailing blank line")
        self.assertEqual(text, text.rstrip("\n") + "\n")

    def test_render_reports_empty_counts_and_unknown_project(self):
        # Finding 7535a87a: empty queues/steps branch and project fallback.
        from sofa.dashboard import render

        text = render({"project": None, "queues": {}, "steps": {}})
        self.assertIn("Sofa dashboard: unknown", text)
        self.assertIn("No queue counts.", text)
        self.assertIn("No step counts.", text)
        self.assertTrue(text.endswith("\n"))
        self.assertFalse(text.endswith("\n\n"))


if __name__ == "__main__":
    unittest.main()
