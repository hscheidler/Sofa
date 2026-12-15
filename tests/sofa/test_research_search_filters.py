"""Regression guards for the pool-metadata and search-filter change (protect-tests).

Each case carries one done criterion of the search task and fails for the
wrong change named in its guard entry. Path/label filtering and the response
envelope are not implemented yet, so these cases are red before the change
lands (documented in the criteria); the implementing step may not edit this
file.
"""
import json
import time
import unittest

from diwan import Refused
from sofa.research import SEARCH, search
from sofa.runner import tracker_for


def row(iid, title, description, *, path="src/sofa/runner.py", labels=(), status="open",
        closed_at=None, untrusted=False, duplicate_of=None):
    """A pool row carrying the metadata the change keeps on every row."""
    return {"id": iid, "title": title, "description": description, "labels": list(labels),
            "status": status, "closed_at": closed_at, "path": path,
            "metadata": {"sofa": {"source": {"path": path}, "untrusted": untrusted,
                                  "duplicate_of": duplicate_of}}}


def context(pool):
    return {"_pool": pool, "_shown": set()}


class PathFilter(unittest.TestCase):
    def test_a_matching_path_returns_every_matching_row_sorted_by_id(self):
        # C3/C7 guard: with a path the search selects pool rows by
        # metadata.sofa.source.path equality and returns every matching row
        # sorted by id -- regardless of the 8-row shortlist limit and of the
        # query wording -- and records every returned id in _shown.
        pool = [row(f"pool-{i:02d}", "Tidy includes", "remove ranges",
                    path="src/sofa/runner.py" if i % 2 else "src/sofa/planning.py")
                for i in range(12)]
        pool.append(row("zz-match", "Totally different wording", "unrelated body",
                        path="src/sofa/planning.py"))
        ctx = context(pool)
        found = tracker_for(ctx)("planning", path="src/sofa/planning.py")
        self.assertEqual([r["id"] for r in found],
                         ["pool-00", "pool-02", "pool-04", "pool-06", "pool-08", "pool-10",
                          "zz-match"])
        self.assertEqual(ctx["_shown"], {r["id"] for r in found})
        self.assertEqual(tracker_for(context(pool))("planning", path="src/ottoman/store.py"), [])


class LabelFilter(unittest.TestCase):
    def test_labels_all_of_returns_rows_holding_every_requested_label(self):
        # C4 guard: the labels filter is all-of, matching Store.list labels
        # semantics (src/sofa/storage.py list): a row missing one requested
        # label is excluded even when it holds the others; an unknown label
        # matches nothing.
        pool = [row("all-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                    labels=["sofa:q-internal-defects", "sofa:needs-inspection"]),
                row("one-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                    labels=["sofa:q-internal-defects"]),
                row("none-1", "Flush WAL durability", "LogManager::Flush fsync WAL")]
        ctx = context(pool)
        found = tracker_for(ctx)("durability",
                                 labels=["sofa:q-internal-defects",
                                         "sofa:needs-inspection"])
        self.assertEqual([r["id"] for r in found], ["all-1"])
        self.assertEqual(ctx["_shown"], {"all-1"})
        self.assertEqual(tracker_for(context(pool))("durability", labels=["sofa:absent"]), [])


class Envelope(unittest.TestCase):
    def test_search_response_carries_total_truncated_and_window(self):
        # C6 guard: search_issues returns {matches, total, truncated,
        # window_seconds}; total counts every filtered row before the 100 cap,
        # truncated is true exactly when total > 100, and matches keep the
        # {id, title, description} shape with descriptions cut at 800.
        pool = [row(f"match-{i:03d}", "Flush WAL durability", "durable " * 900)
                for i in range(101)]

        def call(**args):
            return search(tracker_for(context(pool)),
                          {"name": "search_issues", "arguments": json.dumps(args)})

        response, last = call(query="durability", path="src/sofa/runner.py", then_answer=True)
        self.assertTrue(last)
        for key in ("matches", "total", "truncated", "window_seconds"):
            self.assertIn(key, response)
        self.assertEqual(response["total"], 101)
        self.assertTrue(response["truncated"])
        self.assertEqual(len(response["matches"]), 100)
        self.assertTrue(all(set(m) == {"id", "title", "description", "path", "labels", "status",
                                       "closed_at", "type", "links"} for m in response["matches"]))
        self.assertTrue(all(len(m["description"]) <= 800 for m in response["matches"]))
        hundred = [row(f"hundred-{i:03d}", "t", "d") for i in range(100)]
        response, _ = search(tracker_for(context(hundred)),
                             {"name": "search_issues", "arguments": json.dumps(
                                 {"query": "t", "path": "src/sofa/runner.py",
                                  "then_answer": False})})
        self.assertEqual((response["total"], response["truncated"]), (100, False))
        self.assertEqual(len(response["matches"]), 100)
        response, last = call(query="durability", path="src/sofa/planning.py", then_answer=False)
        self.assertFalse(last)
        self.assertEqual((response["total"], response["truncated"], response["matches"]),
                         (0, False, []))


def _tracker(calls):
    def tracker(query, **kwargs):
        calls.append((query, kwargs))
        return []
    return tracker


def _call(tracker, **args):
    return search(tracker, {"name": "search_issues", "arguments": json.dumps(args)})


class ArgumentGuards(unittest.TestCase):
    def test_the_documented_arguments_are_accepted_and_the_rest_refused(self):
        # C2 guard: the contract is the documented search_issues tool, never
        # the behaviour today's code happens to produce. {query, then_answer}
        # is accepted; query may be omitted when one of path, labels, closed
        # or closed_within_seconds is present. Unknown arguments, an empty
        # query without any filter, a non-list labels value, more than 8
        # labels, labels outside [A-Za-z0-9_.:-]+ or longer than 128, closed
        # outside {"only", "exclude"}, a negative or non-integer
        # closed_within_seconds, and a NUL or overlong query or path are
        # refused with Refused("invalid search_issues arguments") before the
        # tracker is ever called. A recording fake tracker stands in for
        # tracker_for so this guard judges research.search's own validation.
        calls = []
        result, then_answer = _call(_tracker(calls), query="rank", then_answer=True)
        self.assertTrue(then_answer)
        self.assertEqual(set(result), {"matches", "total", "truncated", "window_seconds"})
        self.assertEqual(calls, [("rank", {})])
        for args in ({"path": "src/sofa/runner.py", "then_answer": True},
                     {"labels": ["sofa:a"], "then_answer": True},
                     {"closed": "only", "then_answer": True},
                     {"closed_within_seconds": 5, "then_answer": True}):
            calls.clear()
            _call(_tracker(calls), **args)
            self.assertEqual(len(calls), 1, args)
        refusals = [
            {"query": "x", "then_answer": True, "unknown": 1},
            {"query": "   ", "then_answer": True},
            {"query": "x\0", "then_answer": True},
            {"query": "x" * 2001, "then_answer": True},
            {"query": "x", "then_answer": True, "labels": "a"},
            {"query": "x", "then_answer": True, "labels": ["ok", "bad label!"]},
            {"query": "x", "then_answer": True, "labels": ["n" * 129]},
            {"query": "x", "then_answer": True, "labels": [f"l{i}" for i in range(9)]},
            {"query": "x", "then_answer": True, "closed": "both"},
            {"query": "x", "then_answer": True, "closed_within_seconds": -1},
            {"query": "x", "then_answer": True, "closed_within_seconds": 1.5},
            {"path": "a\0b", "then_answer": True},
            {"path": "p" * 4097, "then_answer": True},
        ]
        for args in refusals:
            with self.assertRaises(Refused, msg=args):
                _call(_tracker([]), **args)

    def test_the_search_schema_declares_the_closed_arguments(self):
        # C2 guard: SEARCH documents the closed contract to the model: query
        # is optional, closed is the {"only", "exclude"} enum and
        # closed_within_seconds is a non-negative integer.
        parameters = SEARCH["function"]["parameters"]
        self.assertEqual(parameters["required"], ["then_answer"])
        self.assertEqual(parameters["properties"]["closed"],
                         {"type": "string", "enum": ["only", "exclude"]})
        self.assertEqual(parameters["properties"]["closed_within_seconds"],
                         {"type": "integer", "minimum": 0})


class ClosedWindow(unittest.TestCase):
    def test_closed_filters_narrow_the_windowed_pool_and_report_the_effective_window(self):
        # C5 guard: closed=only keeps closed rows inside the effective window,
        # closed=exclude drops them by pool status, closed_within_seconds may
        # shrink the policy window but never widen it, and window_seconds
        # reports the window actually used. A closed row with no usable stamp
        # is inside no window.
        pool = [row("w-open", "Open row", "body"),
                row("w-nostamp", "Closed without stamp", "body", status="closed"),
                row("w-recent", "Recent closed", "body", status="closed",
                    closed_at=time.time() - 30),
                row("w-mid", "Mid closed", "body", status="closed",
                    closed_at=time.time() - 120),
                row("w-old", "Old closed", "body", status="closed",
                    closed_at=time.time() - 7200)]
        ctx = {**context(pool), "window_seconds": 3600}
        only = tracker_for(ctx)("closed", closed="only")
        self.assertEqual([r["id"] for r in only], ["w-mid", "w-recent"])
        self.assertEqual(only.window_seconds, 3600)
        narrowed = tracker_for({**ctx, "_shown": set()})(
            "closed", closed="only", closed_within_seconds=60)
        self.assertEqual([r["id"] for r in narrowed], ["w-recent"])
        self.assertEqual(narrowed.window_seconds, 60)
        clamped = tracker_for({**ctx, "_shown": set()})(
            "closed", closed="only", closed_within_seconds=86400)
        self.assertEqual([r["id"] for r in clamped], ["w-mid", "w-recent"])
        self.assertEqual(clamped.window_seconds, 3600)
        exclude = tracker_for({**ctx, "_shown": set()})("closed", closed="exclude")
        self.assertEqual([r["id"] for r in exclude], ["w-open"])
        self.assertEqual(exclude.window_seconds, 3600)
        fresh = tracker_for(context(pool))("closed", closed="only",
                                           closed_within_seconds=60)
        self.assertEqual([r["id"] for r in fresh], ["w-recent"])
        self.assertEqual(fresh.window_seconds, 60)
        self.assertEqual(ctx["_shown"], {"w-mid", "w-recent"})


class PoolBuildForEveryResearchStep(unittest.TestCase):
    """Acceptance guards for C6 and C2 (protect-tests):

    test_step_context_builds_the_pool_for_every_research_step fails for the
    wrong change of confining the pool build to the dedupe branch; the
    change must give every RESEARCH_STEPS name _pool, _shown,
    window_seconds and a working tracker search.
    test_search_row_projects_the_full_pool_metadata fails for a search row
    that drops path, labels, status, closed_at, type or links, or loses the
    description cut at 800; filtered and ranked matches must carry the same
    nine keys.
    """

    def test_step_context_builds_the_pool_for_every_research_step(self):
        # C6: step_context pins the pool build to no single step: every name in
        # RESEARCH_STEPS gets _pool, _shown and window_seconds, and
        # tracker_for(ctx) is not None so search_issues is offered. The visible
        # prompt keys still never carry the pool. Wrong change guarded: the
        # pool build stays scoped to dedupe only, leaving every other research
        # step with no _pool/_shown and tracker_for(ctx) None.
        from sofa.planning import step_context

        pool_input = [
            {"id": "peer-1", "title": "Flush WAL durability", "description": "LogManager::Flush fsync WAL",
             "labels": [], "status": "open", "closed_at": None, "type": "defect", "links": [],
             "path": "src/sofa/runner.py",
             "metadata": {"sofa": {"source": {"path": "src/sofa/runner.py"}}}},
            {"id": "peer-2", "title": "Persist LSN", "description": "WAL header keeps the LSN",
             "labels": [], "status": "open", "closed_at": None, "type": "defect", "links": [],
             "path": "src/sofa/runner.py",
             "metadata": {"sofa": {"source": {"path": "src/sofa/runner.py"}}}},
        ]
        store = FakeStore(pool_input)
        item = {"id": "new", "title": "Flush() should block until durable",
                "description": "LogManager::Flush returns before the WAL is fsynced."}
        pin = {"step": "classify", "policy": {"recent_seconds": 86400},
               "source_path": "src/sofa/runner.py"}
        ctx = step_context(store, item, pin, None)
        self.assertEqual([r["id"] for r in ctx["_pool"]], ["peer-1", "peer-2"])
        self.assertEqual(ctx["_shown"], set())
        self.assertEqual(ctx["window_seconds"], 86400)
        self.assertIsNotNone(tracker_for(ctx))
        self.assertEqual([r["id"] for r in tracker_for(ctx)("Flush WAL")], ["peer-1", "peer-2"])
        self.assertFalse(any(key.startswith("_") for key in ctx))

    def test_search_row_projects_the_full_pool_metadata(self):
        # C2: both search branches return the same row shape. Wrong change
        # guarded: a row drops path, labels, status, closed_at, type or links
        # (or loses the description[:800] cut).
        pool = [row("full-1", "Flush WAL durability", "durable " * 900,
                    labels=["sofa:q-internal-defects"], status="closed",
                    closed_at="2099-01-01T00:00:00Z")]
        pool[0]["type"] = "defect"
        pool[0]["links"] = [{"type": "blocks", "target_id": "other-1"}]
        ranked = tracker_for(context(pool))("durability")
        self.assertEqual([r["id"] for r in ranked], ["full-1"])
        filtered = tracker_for(context(pool))("durability", path="src/sofa/runner.py")
        for found in (ranked, filtered):
            self.assertEqual(set(found[0]),
                             {"id", "title", "description", "path", "labels", "status",
                              "closed_at", "type", "links"})
            self.assertEqual(found[0]["type"], "defect")
            self.assertEqual(found[0]["links"], [{"type": "blocks", "target_id": "other-1"}])
            self.assertEqual(found[0]["path"], "src/sofa/runner.py")
            self.assertEqual(found[0]["labels"], ["sofa:q-internal-defects"])
            self.assertEqual((found[0]["status"], found[0]["closed_at"]),
                             ("closed", "2099-01-01T00:00:00Z"))
            self.assertLessEqual(len(found[0]["description"]), 800)
        ranked_window = tracker_for(context(pool))("durability")
        self.assertEqual((ranked_window.total, ranked_window.truncated), (1, False))
        self.assertGreaterEqual(ranked_window.window_seconds, 0)


class FakeStore:
    """Just the list() rows() needs for the pool projection."""

    def __init__(self, records):
        self.records = records

    def list(self, **kwargs):
        return self.records
