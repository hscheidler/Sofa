"""Regression sensor: a parseable but offset-less stored decision deadline is refused by name.

Original reproduction for the ``decide`` crash: a waiting decision whose stored
deadline parses with ``datetime.fromisoformat`` but carries no UTC offset made
the overdue comparison raise a bare TypeError instead of a named Refused
(src/sofa/decisions.py:69). RED before the ``_deadline`` guard lands, GREEN after.
"""
import tempfile
import unittest
from pathlib import Path

from diwan import Refused
from sofa.decisions import decide, open_decision
from sofa.planning import persist
from sofa.storage import Store

NAIVE_DEADLINE = "2024-01-01T00:00:00"


class DecideNaiveDeadlineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        repo = Path(self.tmp.name)
        (repo / ".sofa").mkdir()
        self.store = Store(repo)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parseable_naive_deadline_is_refused_by_name(self):
        w = self.store.create(title="waiter", description="w", issue_type="chore",
                              labels=["sofa:step-pending"], metadata={"sofa": {}})
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600},
                      "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        # Overwrite the stored waiter decision deadline with a parseable but naive stamp.
        stored = self.store.issue(w["id"])
        stored["metadata"]["sofa"]["decision"]["deadline"] = NAIVE_DEADLINE
        persist(self.store, stored)

        with self.assertRaises(Refused) as caught:
            decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        self.assertIn(NAIVE_DEADLINE, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
