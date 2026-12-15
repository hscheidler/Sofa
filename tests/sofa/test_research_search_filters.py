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
        self.assertTrue(all(set(m) == {"id", "title", "description"} for m in response["matches"]))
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

    def test_closed_exclude_is_accepted_and_forwarded_whole(self):
        # C1 guard: closed="exclude" is a documented value (SEARCH enum), and
        # search() must accept it and forward it to the tracker verbatim -
        # never rewritten to "only" and never dropped.
        calls = []
        _, then_answer = _call(_tracker(calls), query="q", closed="exclude",
                               then_answer=True)
        self.assertTrue(then_answer)
        self.assertEqual(calls, [("q", {"path": None, "labels": None,
                                        "closed": "exclude",
                                        "closed_within_seconds": None})])

    def test_a_zero_closed_window_alone_dispatches_the_base_query(self):
        # C2 guard, first dispatch path: closed_within_seconds=0 is a valid
        # non-negative integer, and alone it selects no recency filter, so the
        # base query is dispatched with no window at all
        # (src/sofa/research.py:135-136).
        calls = []
        _call(_tracker(calls), query="q", closed_within_seconds=0, then_answer=True)
        self.assertEqual(calls, [("q", {})])

    def test_a_zero_closed_window_is_forwarded_under_closed_only(self):
        # C2 guard, second dispatch path: with closed="only" the closed branch
        # forwards the zero window verbatim (src/sofa/research.py:140-142).
        calls = []
        _call(_tracker(calls), query="q", closed="only", closed_within_seconds=0,
              then_answer=True)
        self.assertEqual(calls, [("q", {"path": None, "labels": None, "closed": "only",
                                        "closed_within_seconds": 0})])

    def test_a_2000_character_query_is_accepted_in_full(self):
        # C3 guard: the documented query limit is 2000 characters, so a query
        # of exactly 2000 is accepted and reaches the tracker uncut; only
        # lengths over 2000 are refused (the refusal list already pins that
        # side and stays untouched).
        calls = []
        query = "x" * 2000
        _call(_tracker(calls), query=query, then_answer=True)
        self.assertEqual(calls, [(query, {})])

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


class StoreFake:
    """The slice of the Store the dedupe projection reads: rows(store, '--all')
    calls list(labels=..., label_any=..., status=..., assignee=...)."""

    def __init__(self, records):
        self._records = records

    def list(self, labels=(), label_any=(), status=None, assignee=None):
        return list(self._records)


class PoolSeam(unittest.TestCase):
    def test_pool_rows_from_step_context_carry_exactly_the_pool_keys_and_select_like_hand_built_rows(self):
        # C1/C5 guard: the tracker filters must select the rows the dedupe
        # projection actually produces (step_context -> pool_row), not only
        # hand-built dicts. With the same filters the planning-built pool
        # yields the same ids as the hand-built case in PathFilter, every
        # projected row carries exactly the POOL_KEYS keys with labels as a
        # list, and pool_row projects a record onto POOL_KEYS - so a renamed,
        # dropped or retyped pool key fails here instead of drifting between
        # planning and the tracker search.
        from datetime import datetime, timezone

        from sofa.planning import POOL_KEYS, pool_row, step_context

        def record(iid, title, description, *, path, labels=(), status="open",
                   closed_at=None):
            return {"id": iid, "title": title, "description": description,
                    "labels": list(labels), "status": status,
                    "closed_at": closed_at,
                    "metadata": {"sofa": {"source": {"path": path}}}}

        self.assertEqual(
            set(pool_row(record("rec-1", "t", "d", path="src/sofa/runner.py",
                                labels=["a"], status="closed",
                                closed_at="2024-01-01T00:00:00+00:00"))),
            set(POOL_KEYS))

        item = {"id": "item-self", "title": "Tidy includes",
                "description": "remove ranges"}
        pin = {"step": "dedupe", "policy": {"recent_seconds": 86400},
               "source_path": "src/sofa/planning.py"}

        # Mirror of the hand-built pool in PathFilter, plus the item itself
        # (which the projection must drop) and a labelled row.
        mirrored = [record(f"pool-{i:02d}", "Tidy includes", "remove ranges",
                           path="src/sofa/runner.py" if i % 2
                           else "src/sofa/planning.py")
                    for i in range(12)]
        mirrored.append(record("zz-match", "Totally different wording",
                               "unrelated body", path="src/sofa/planning.py",
                               labels=["sofa:needs-inspection"]))
        mirrored.append(record("item-self", "Tidy includes",
                               "the item itself", path="src/sofa/planning.py"))
        ctx = step_context(StoreFake(mirrored), item, pin, None)
        self.assertNotIn("item-self", [r["id"] for r in ctx["_pool"]])
        for projected in ctx["_pool"]:
            self.assertEqual(set(projected), set(POOL_KEYS))
            self.assertIsInstance(projected["labels"], list)
        found = tracker_for(ctx)("planning", path="src/sofa/planning.py")
        self.assertEqual([r["id"] for r in found],
                         ["pool-00", "pool-02", "pool-04", "pool-06", "pool-08",
                          "pool-10", "zz-match"])
        self.assertEqual(ctx["_shown"], {r["id"] for r in found})
        labelled = tracker_for({"_pool": ctx["_pool"], "_shown": set()})(
            "inspections", labels=["sofa:needs-inspection"])
        self.assertEqual([r["id"] for r in labelled], ["zz-match"])

        # A closed row with a fresh stamp survives the projection window, so
        # closed=only/exclude select it from the planning-built pool too.
        windowed = mirrored + [record("cl-recent", "Recent closed", "body",
                                      path="src/sofa/planning.py",
                                      status="closed",
                                      closed_at=datetime.now(
                                          timezone.utc).isoformat())]
        ctx2 = step_context(StoreFake(windowed), item, pin, None)
        for projected in ctx2["_pool"]:
            self.assertEqual(set(projected), set(POOL_KEYS))
        only = tracker_for(ctx2)("closed", closed="only")
        self.assertEqual([r["id"] for r in only], ["cl-recent"])
        exclude = tracker_for({"_pool": ctx2["_pool"], "_shown": set()})(
            "closed", closed="exclude")
        self.assertEqual([r["id"] for r in exclude],
                         ["pool-00", "pool-02", "pool-04", "pool-06",
                          "pool-08", "pool-10", "zz-match"])
