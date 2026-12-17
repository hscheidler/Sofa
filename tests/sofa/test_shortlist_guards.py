"""Regression guards for the shortlist memoization change (protect-tests step).

Each case carries one done criterion of the memoization task and fails for the
wrong change named in that criterion's guard entry. The implementing step may
not edit this file.
"""
import re
import unittest
from unittest.mock import patch

from sofa.planning import shortlist
from sofa.runner import tracker_for


def row(iid, title, description):
    return dict(id=iid, title=title, description=description)


ITEM = dict(id="new", title="Flush() should block until durable",
            description="LogManager::Flush returns before the WAL is fsynced; callers assume durability.")


class ShortlistGuards(unittest.TestCase):
    def test_shortlist_keeps_calls_independent_in_one_process(self):
        # C4 guard: vectors and norms are memoized per call. A module-level
        # cache (global dict, functools.cache, lru_cache) answers a later call
        # from the first pool's documents and leaks ids across pools.
        first = [row("a-one", "Flush WAL durability", "LogManager::Flush fsyncs before returning")]
        second = [row("b-one", "Tidy includes", "Remove unused ranges from the translation unit")]
        self.assertEqual([r["id"] for r in shortlist(ITEM, first, limit=5, cap=200)], ["a-one"])
        self.assertEqual([r["id"] for r in shortlist(ITEM, second, limit=5, cap=200)], ["b-one"])
        self.assertEqual([r["id"] for r in shortlist(ITEM, first, limit=5, cap=200)], ["a-one"])

    def test_shortlist_survives_an_item_with_no_indexable_tokens(self):
        # C1 boundary: an item with no 3+-char tokens has a zero target norm;
        # the `or 1.0` norm guard keeps the division defined and the empty
        # overlap filters every row, so the result is an empty list.
        pool = [row("a-one", "Flush WAL durability", "LogManager::Flush fsyncs before returning")]
        self.assertEqual(shortlist(row("new", "??? ?", "!!!"), pool, limit=5, cap=200), [])

    def test_shortlist_counts_each_row_once_per_call(self):
        # C3 guard: docs counts run once per pool row plus once for the item;
        # the score loop must read the precomputed docs, not recount per row.
        pool = [row("a-one", "Flush WAL durability", "LogManager::Flush fsyncs before returning"),
                row("b-one", "Tidy includes", "Remove unused ranges"),
                row("c-one", "Persist LSN", "WAL header keeps the LSN")]
        with patch("sofa.planning.re.findall", side_effect=re.findall) as findall:
            shortlist(ITEM, pool, limit=5, cap=200)
        self.assertEqual(findall.call_count, len(pool) + 1)


class TrackerSearchGuards(unittest.TestCase):
    def test_tracker_search_applies_the_pinned_limit_and_cap(self):
        # C6 guard: tracker_for's search builds shortlist(item, pool, limit=8,
        # cap=800); a changed limit or cap at the call site shifts these sizes.
        # Shape and _shown stay pinned by the existing test_dedupe_can_search
        # case in tests/sofa/test_runner.py.
        pool = [row(f"row-{i:02d}", "Flush WAL durability", "durable " * 900) for i in range(12)]
        context = {"_pool": pool, "_shown": set()}
        found = tracker_for(context)("durable")
        self.assertEqual([r["id"] for r in found], [f"row-{i:02d}" for i in range(8)])
        self.assertTrue(all(len(r["description"]) <= 800 for r in found))
        self.assertEqual(set(found[0]),
                         {"id", "title", "description", "path", "labels", "status", "closed_at",
                          "type", "links"})
        self.assertEqual(context["_shown"], {r["id"] for r in found})

    def test_tracker_search_never_exceeds_the_pinned_limit(self):
        # Boundary half of C8: the ranked search returns at most limit=8 rows
        # even against a larger pool, so a caller cannot be handed the whole
        # tracker. Wrong change guarded: dropping the shortlist limit (or the
        # cap) at the call site lets rows-08..rows-11 through.
        pool = [row(f"rows-{i:02d}", "Flush WAL durability", "durable " * 900) for i in range(12)]
        context = {"_pool": pool, "_shown": set()}
        found = tracker_for(context)("durable")
        self.assertEqual(len(found), 8)
        self.assertTrue(all(len(r["description"]) <= 800 for r in found))
        self.assertEqual(context["_shown"], {r["id"] for r in found})
