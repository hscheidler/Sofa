"""Regression sensor: a parseable but offset-less stored decision deadline is refused by name.

Original reproduction for the ``decide`` crash: a waiting decision whose stored
deadline parses with ``datetime.fromisoformat`` but carries no UTC offset made
the overdue comparison raise a bare TypeError instead of a named Refused
(src/sofa/decisions.py:69). RED before the ``_deadline`` guard lands, GREEN after.
"""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from diwan import Refused
from sofa.decisions import decide, open_decision, tick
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

    def test_tick_does_not_abort_on_a_naive_stored_deadline(self):
        # A parseable but offset-less stored deadline is damage like a missing one: the sweep must take the
        # repair path for that waiter and keep processing the rest, never abort every other waiter. The named
        # refusal still guards the operator's answer, so decide() on the corrupt waiter names the stored stamp.
        w = self.store.create(title="waiter", description="w", issue_type="chore",
                              labels=["sofa:step-pending"], metadata={"sofa": {}})
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600},
                      "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        stored = self.store.issue(w["id"])
        stored["metadata"]["sofa"]["decision"]["deadline"] = NAIVE_DEADLINE
        persist(self.store, stored)
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        healthy = self.store.create(title="healthy", description="h", issue_type="chore",
                                    labels=["sofa:step-pending"], metadata={"sofa": {}})
        h_item = self.store.issue(healthy["id"])
        open_decision(self.store, h_item, "run-2", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600},
                      "ready-for-implementation", "worktree")
        h_item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, h_item, add=["sofa:waiting"])
        healthy_gate = self.store.issue(healthy["id"])["metadata"]["sofa"]["decision"]["id"]

        results = tick(self.store)

        self.assertEqual([r["id"] for r in results], [healthy["id"]])
        self.assertEqual(self.store.issue(healthy_gate)["status"], "closed")
        self.assertNotIn("sofa:waiting", self.store.issue(healthy["id"])["labels"])
        self.assertEqual(self.store.issue(gate_id)["status"], "open")
        self.assertIn("sofa:waiting", self.store.issue(w["id"])["labels"])

        with self.assertRaises(Refused) as caught:
            decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        self.assertIn(NAIVE_DEADLINE, str(caught.exception))

    def test_open_decision_stamps_an_aware_parseable_deadline(self):
        # Criterion C7: the writer that stamps the deadline is unchanged by the fix.
        # It must keep replacing the trailing Z so the stored stamp parses aware;
        # a naive stored stamp is exactly what _deadline refuses by name.
        w = self.store.create(title="waiter", description="w", issue_type="chore",
                              labels=["sofa:step-pending"], metadata={"sofa": {}})
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600},
                      "ready-for-implementation", "worktree")
        # open_decision writes the decision into the waiter's metadata and persists only the gate, so the
        # waiter record must be stored before it can be read back; without this persist the stamp lookup
        # raised KeyError: 'decision' instead of asserting the writer's shape.
        persist(self.store, item)
        stamp = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["deadline"]
        self.assertIsNotNone(datetime.fromisoformat(stamp).utcoffset())


if __name__ == "__main__":
    unittest.main()
