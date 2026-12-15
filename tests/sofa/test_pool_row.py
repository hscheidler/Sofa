"""Regression guards for the shared pool-row vocabulary (protect-tests step).

pool_row and POOL_KEYS are the single definition of a dedupe pool row. A
renamed or dropped key in either must fail here before the planning pool
projection can silently change the shape its consumers select on.
"""
import unittest

from sofa.planning import POOL_KEYS, pool_row, step_context


def rec(**over):
    base = {
        "id": "sofa-1",
        "title": "Flush WAL durability",
        "description": "LogManager::Flush returns before the WAL is fsynced.",
        "labels": ["sofa:q-internal-defects"],
        "status": "open",
        "closed_at": None,
        "metadata": {"sofa": {"source": {"path": "src/sofa/runner.py"}}},
    }
    base.update(over)
    return base


class FakeStore:
    def __init__(self, records):
        self.records = records

    def list(self, **kwargs):
        return self.records


class PoolRowContract(unittest.TestCase):
    def test_pool_row_returns_exactly_the_pool_keys(self):
        # A renamed key changes the set: either side of this equality may
        # drift, and this assertion fails for any rename on either side.
        self.assertEqual(set(pool_row(rec())), POOL_KEYS)
        self.assertEqual(
            set(pool_row(rec())),
            {"id", "title", "description", "path", "labels", "status", "closed_at"},
        )

    def test_pool_row_reads_path_from_metadata_source_and_labels_from_the_record(self):
        row = pool_row(rec())
        self.assertEqual(row["path"], "src/sofa/runner.py")
        self.assertEqual(row["labels"], ["sofa:q-internal-defects"])

    def test_pool_row_copies_labels(self):
        source = ["sofa:q-internal-defects"]
        row = pool_row(rec(labels=source))
        row["labels"].append("sofa:other")
        self.assertEqual(source, ["sofa:q-internal-defects"])

    def test_a_row_without_labels_or_metadata_still_carries_the_seven_keys(self):
        bare = {"id": "x", "title": "t", "description": "d", "status": "open",
                "closed_at": "2099-01-01T00:00:00Z"}
        row = pool_row(bare)
        self.assertEqual(set(row), POOL_KEYS)
        self.assertIsNone(row["path"])
        self.assertEqual(row["labels"], [])

    def test_step_context_pool_is_built_from_pool_row(self):
        kept = [rec(id="keep-1"), rec(id="recent-1", status="closed",
                                      closed_at="2099-01-01T00:00:00Z")]
        ctx = step_context(FakeStore(kept),
                           {"id": "new", "title": "Flush() should block until durable",
                            "description": "LogManager::Flush returns early."},
                           {"step": "dedupe", "policy": {"recent_seconds": 86400},
                            "source_path": "src/sofa/runner.py"}, None)
        self.assertEqual(ctx["_pool"], [pool_row(r) for r in kept])
