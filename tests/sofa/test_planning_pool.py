"""Regression guards for the dedupe pool metadata change (protect-tests step).

Red before the change lands: _pool rows carry id, title and description only
(src/sofa/planning.py:218-231); the change keeps path, labels, status and
closed_at on every pool row so the filtered tracker search can select on
them. The implementing step may not edit this file.
"""
import unittest

from sofa.planning import step_context


def row(iid, title, description, *, path="src/sofa/runner.py", labels=(), status="open",
        closed_at=None, untrusted=False, duplicate_of=None):
    return {"id": iid, "title": title, "description": description, "labels": list(labels),
            "status": status, "closed_at": closed_at, "path": path,
            "metadata": {"sofa": {"source": {"path": path}, "untrusted": untrusted,
                                  "duplicate_of": duplicate_of}}}


class FakeStore:
    """Just the list() rows() needs for the dedupe pool projection."""

    def __init__(self, records):
        self.records = records

    def list(self, **kwargs):
        return self.records


class PlanningPoolGuards(unittest.TestCase):
    def test_pool_excludes_other_paths_untrusted_duplicates_and_stale_closed(self):
        # C8 guard: the dedupe pool keeps path, labels, status and closed_at
        # on every row (the filtered tracker search selects on them), still
        # excludes rows from another source path, untrusted rows, rows already
        # marked duplicate_of and rows closed before the policy window, and
        # stays under _pool so it never reaches the prompt.
        pool_input = [
            row("keep-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                labels=["sofa:q-internal-defects"]),
            row("other-path", "Flush WAL durability", "LogManager::Flush fsync WAL",
                path="src/ottoman/store.py"),
            row("untrusted-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                untrusted=True),
            row("duplicate-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                duplicate_of="sofa-original"),
            row("stale-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                status="closed", closed_at="2000-01-01T00:00:00Z"),
            row("recent-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                status="closed", closed_at="2099-01-01T00:00:00Z"),
        ]
        ctx = step_context(FakeStore(pool_input),
                           {"id": "new", "title": "Flush() should block until durable",
                            "description": "LogManager::Flush returns before the WAL is fsynced."},
                           {"step": "dedupe", "policy": {"recent_seconds": 86400},
                            "source_path": "src/sofa/runner.py"}, None)
        self.assertEqual([r["id"] for r in ctx["_pool"]], ["keep-1", "recent-1"])
        self.assertEqual(set(ctx["_shown"]), {"keep-1", "recent-1"})
        for pool_row in ctx["_pool"]:
            self.assertEqual(set(pool_row),
                             {"id", "title", "description", "path", "labels", "status",
                              "closed_at"})
        self.assertEqual(ctx["_pool"][0]["path"], "src/sofa/runner.py")
        self.assertEqual(ctx["_pool"][0]["labels"], ["sofa:q-internal-defects"])
        self.assertEqual((ctx["_pool"][0]["status"], ctx["_pool"][0]["closed_at"]),
                         ("open", None))
        self.assertEqual((ctx["_pool"][1]["status"], ctx["_pool"][1]["closed_at"]),
                         ("closed", "2099-01-01T00:00:00Z"))
        # Visible context (what the prompt gets) never carries the pool: every
        # visible list of rows keeps the projected {id, title, description}.
        for key, value in ctx.items():
            if key.startswith("_") or not isinstance(value, list):
                continue
            self.assertTrue(all(set(entry) == {"id", "title", "description"}
                                for entry in value if isinstance(entry, dict)))
