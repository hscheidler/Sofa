"""Guard for the reader side of the closed_at boundary (protect-tests step).

planning._fresh_closed is deliberately tolerant: a recorded corruption (an unparseable
or naive closed_at on an already-closed row) is kept out of the dedupe pool instead of
failing the step for every item, because replay must continue. The write boundary in
Store.update refuses a malformed stamp up front; this case pins the promised tolerant
reader so a later change cannot make one bad stored row crash the projection.
"""
import unittest

from sofa.planning import _fresh_closed, step_context


def row(iid, title, description, *, path="src/sofa/runner.py", status="open", closed_at=None):
    return {"id": iid, "title": title, "description": description, "labels": [],
            "status": status, "closed_at": closed_at, "path": path,
            "metadata": {"sofa": {"source": {"path": path}}}}


class FreshClosedTests(unittest.TestCase):
    def test_a_malformed_or_naive_stamp_is_never_fresh(self):
        for bad in ("not-a-timestamp", "", "2026-12-15T00:00:00", None, 12345):
            with self.subTest(value=bad):
                self.assertFalse(_fresh_closed(bad, __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc) - __import__("datetime").timedelta(seconds=60)))


class ClosedAtTolerance(unittest.TestCase):
    def test_pool_projection_survives_a_malformed_closed_at_on_a_closed_row(self):
        # A recorded corruption must be dropped from the pool (fail closed: stale),
        # never crash the dedupe step.
        pool_input = [
            row("bad-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                status="closed", closed_at="not-a-timestamp"),
            row("recent-1", "Flush WAL durability", "LogManager::Flush fsync WAL",
                status="closed", closed_at="2099-01-01T00:00:00Z"),
        ]

        class FakeStore:
            def __init__(self, records):
                self.records = records

            def list(self, **kwargs):
                return self.records

        ctx = step_context(FakeStore(pool_input),
                           {"id": "new", "title": "Flush() should block until durable",
                            "description": "LogManager::Flush returns before the WAL is fsynced."},
                           {"step": "dedupe", "policy": {"recent_seconds": 86400},
                            "source_path": "src/sofa/runner.py"}, None)
        self.assertEqual([r["id"] for r in ctx["_pool"]], ["recent-1"])


if __name__ == "__main__":
    unittest.main()

