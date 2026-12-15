"""Sensor for criterion C1: closing a gated waiter must supersede the decision pair.

``Store.close`` on a waiter carrying a waiting decision has to leave the closed
pair explainable: the decision reads ``superseded`` with actor ``sofa-close`` and
the close reason as the answer, ``sofa:waiting`` is gone, the native gate is
closed, and the ``blocks`` edge from the waiter to the gate survives.
"""

import tempfile
import unittest

from sofa.decisions import open_decision
from sofa.planning import persist
from sofa.storage import Store

POLICY = {"owner": "operator", "gate_seconds": 3600}


class DecisionUnwindOnCloseTest(unittest.TestCase):
    """C1 acceptance sensor for the close-time unwind added to Store.close."""

    def test_closing_gated_waiter_supersedes_pair(self):
        with tempfile.TemporaryDirectory() as workspace:
            store = Store(workspace)
            waiter = store.create(title="Gated task", issue_type="task", metadata={"sofa": {}})
            waiter.setdefault("metadata", {}).setdefault("sofa", {})
            open_decision(store, waiter, "run-unwind", "Approve the change?", POLICY,
                          "internal-issues", "worktree")
            persist(store, waiter, add=["sofa:waiting"])
            decision = waiter["metadata"]["sofa"]["decision"]
            gate_id = decision["id"]
            self.assertEqual(decision["state"], "waiting")
            self.assertEqual(store.issue(gate_id)["status"], "open")

            # `reason` is the promised keyword: Store.close stays (item, reason=None)
            # and the close reason carries the terminal word.
            store.close(waiter["id"], reason="superseded: plan revised")

            item = store.issue(waiter["id"])
            self.assertNotIn("sofa:waiting", item.get("labels", []))
            final = item["metadata"]["sofa"]["decision"]
            self.assertEqual(final["state"], "superseded")
            self.assertEqual(final["actor"], "sofa-close")
            self.assertEqual(final["answer"], "superseded: plan revised")
            self.assertTrue(final["at"])
            self.assertEqual(item["metadata"]["sofa"]["decisions"][-1]["state"], "superseded")
            self.assertEqual(store.issue(gate_id)["status"], "closed")
            self.assertTrue(any(edge.get("type") == "blocks" and edge.get("target") == gate_id
                                for edge in store.links(waiter["id"])),
                            "blocks edge to the gate must survive the close")


if __name__ == "__main__":
    unittest.main()
