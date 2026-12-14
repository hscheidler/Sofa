"""Regression guards for the pool-metadata and search-filter change (protect-tests).

Each case carries one done criterion of the search task and fails for the
wrong change named in its guard entry. Path/label filtering and the response
envelope are not implemented yet, so these cases are red before the change
lands (documented in the criteria); the implementing step may not edit this
file.
"""
import json
import unittest

from sofa.research import search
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
