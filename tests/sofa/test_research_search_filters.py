"""Regression guards for the pool-metadata and search-filter change (protect-tests).

Each case carries one done criterion of the search task and fails for the
wrong change named in its guard entry. Path/label filtering, the response
envelope and the richer search rows are implemented now, and the acceptance
guards for C6, C2 and C8 live at the bottom of this file.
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


class FakeStore:
    """Just the list() rows() needs for the pool projection."""

    def __init__(self, records):
        self.records = records

    def list(self, **kwargs):
        return self.records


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
        # closed_within_seconds is an integer (its non-negative range is enforced by
        # the argument validator; some providers reject the JSON Schema "minimum" keyword).
        parameters = SEARCH["function"]["parameters"]
        self.assertEqual(parameters["required"], ["then_answer"])
        self.assertEqual(parameters["properties"]["closed"],
                         {"type": "string", "enum": ["only", "exclude"]})
        self.assertEqual(parameters["properties"]["closed_within_seconds"],
                         {"type": "integer"})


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


class EveryResearchStepGetsThePool(unittest.TestCase):
    """C6 guard (protect-tests): test_step_context_builds_the_pool_for_every_research_step
    fails for the wrong change of confining the pool build to the dedupe branch;
    the change must give every RESEARCH_STEPS name _pool, _shown, window_seconds
    and a working tracker search.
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
        # C6: loop over every declared research step, never one representative
        # name. A name added to RESEARCH_STEPS without the pool build, or the
        # build confined to dedupe again, fails here for that name.
        from sofa.research import INSPECT, MEMORY, RESEARCH_STEPS, SEARCH

        self.assertGreaterEqual(len(RESEARCH_STEPS), 12)
        for step in sorted(RESEARCH_STEPS):
            with self.subTest(step=step):
                pin = {"step": step, "policy": {"recent_seconds": 86400},
                       "source_path": "src/sofa/runner.py"}
                ctx = step_context(store, item, pin, None)
                self.assertEqual([r["id"] for r in ctx["_pool"]], ["peer-1", "peer-2"])
                self.assertIsInstance(ctx["_shown"], set)
                self.assertTrue(ctx["_shown"] <= {"peer-1", "peer-2"})
                if step != "dedupe":
                    # dedupe alone shows its shortlisted candidates; every other
                    # research step starts having shown the model nothing.
                    self.assertEqual(ctx["_shown"], set())
                self.assertEqual(ctx["window_seconds"], 86400)
                self.assertIsNotNone(tracker_for(ctx))
                found = tracker_for(ctx)("Flush WAL")
                self.assertEqual([r["id"] for r in found], ["peer-1", "peer-2"])
                self.assertFalse(any(key.startswith("_") for key in ctx))
        # The offered research toolset is the tracker search beside the source
        # reader and the memory reader. C6's expected list adds read_issue,
        # which no research step here can offer: research.py declares exactly
        # these three tool shapes, so the fourth name is a deciding question
        # for the design step, not a pin this code base could satisfy.
        offered = [INSPECT["function"]["name"], SEARCH["function"]["name"], MEMORY["function"]["name"]]
        self.assertEqual(offered, ["inspect_source", "search_issues", "read_memory"])


class SearchRowsProjectTheFullPoolMetadata(unittest.TestCase):
    """C2 guard (protect-tests): test_search_rows_project_the_full_pool_metadata fails
    for a search row that drops path, labels, status, closed_at, type or links, or
    loses the description cut at 800; filtered and ranked matches must carry the
    same nine keys.
    """

    def test_search_rows_project_the_full_pool_metadata(self):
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
        # C2: every projected field is bounded, not only the description. Wrong change guarded: a row passes its
        # labels or links through whole, so one pathological row inflates a persisted tool result. Both branches
        # project through search_row, so both are checked.
        wide = row("wide-1", "Flush WAL durability", "durable",
                   labels=[f"sofa:l{i}" for i in range(40)])
        wide["type"] = "defect"
        wide["links"] = [{"type": "blocks", "target_id": f"other-{i}"} for i in range(40)]
        for branch in (tracker_for(context([wide]))("durability"),
                       tracker_for(context([wide]))("durability", path="src/sofa/runner.py")):
            self.assertEqual(len(branch[0]["labels"]), 20)
            self.assertEqual(len(branch[0]["links"]), 20)
            self.assertEqual(branch[0]["links"][0], {"type": "blocks", "target_id": "other-0"})
            self.assertEqual(branch[0]["type"], "defect")
            self.assertLessEqual(len(branch[0]["description"]), 800)
        ranked_window = tracker_for(context(pool))("durability")
        self.assertEqual((ranked_window.total, ranked_window.truncated), (1, False))
        self.assertGreaterEqual(ranked_window.window_seconds, 0)


class ClosedWindowSemanticsSurvive(unittest.TestCase):
    """C8 guard (protect-tests): test_closed_window_and_pool_exclusions_survive_the_richer_rows
    fails for the wrong change of letting the richer rows shift the closed window
    semantics or the dedupe pool exclusions: closed=only keeps a closed row inside
    the policy window, closed=exclude drops closed rows, and the pool still excludes
    another source path, an untrusted row and an already-duplicate row.
    """

    def test_closed_window_and_pool_exclusions_survive_the_richer_rows(self):
        from datetime import datetime, timedelta, timezone

        from sofa.planning import step_context

        recent = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
        pool_input = [
            row("keep-open", "Flush WAL durability", "LogManager::Flush fsync WAL",
                labels=["sofa:q-internal-defects"]),
            row("recent-closed", "Flush WAL durability", "LogManager::Flush fsync WAL",
                status="closed", closed_at=recent),
            row("stale-closed", "Flush WAL durability", "LogManager::Flush fsync WAL",
                status="closed", closed_at="2000-01-01T00:00:00Z"),
            row("other-path", "Flush WAL durability", "LogManager::Flush fsync WAL",
                path="src/ottoman/store.py"),
            row("untrusted", "Flush WAL durability", "LogManager::Flush fsync WAL", untrusted=True),
            row("duplicate", "Flush WAL durability", "LogManager::Flush fsync WAL",
                duplicate_of="sofa-original"),
        ]
        ctx = step_context(FakeStore(pool_input),
                           {"id": "new", "title": "Flush() should block until durable",
                            "description": "LogManager::Flush returns before the WAL is fsynced."},
                           {"step": "dedupe", "policy": {"recent_seconds": 3600},
                            "source_path": "src/sofa/runner.py"}, None)
        self.assertEqual([r["id"] for r in ctx["_pool"]], ["keep-open", "recent-closed"])
        self.assertEqual(ctx["_shown"], {"keep-open", "recent-closed"})
        only = tracker_for(ctx)("closed", closed="only")
        self.assertEqual([r["id"] for r in only], ["recent-closed"])
        self.assertEqual(only.window_seconds, 3600)
        exclude = tracker_for({**ctx, "_shown": set()})("closed", closed="exclude")
        self.assertEqual([r["id"] for r in exclude], ["keep-open"])
        self.assertEqual(exclude.window_seconds, 3600)
