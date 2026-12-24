"""Controller launch reconcile for stale decision/native-gate pairs."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller
from sofa.decisions import open_decision
from sofa.planning import persist
from sofa.storage import Store

POLICY = {"owner": "operator", "gate_seconds": 3600}


class LaunchDecisionReconcileTest(unittest.TestCase):
    def test_stale_waiting_waiter_is_superseded_and_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            created = store.create(title="Gated task", issue_type="task", metadata={"sofa": {}})
            item = store.issue(created["id"])
            open_decision(store, item, "run-1", "Approve?", POLICY, "internal-issues", "worktree")
            item["metadata"]["sofa"]["next_step"] = "define-done"
            persist(store, item, add=["sofa:waiting"])
            gate = store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]
            events = []
            with patch("sofa.activity.activity", lambda *a, **k: None), \
                    patch.object(controller, "_store", lambda repo: store), \
                    patch.object(controller, "activity",
                                 lambda event, **fields: events.append(dict(event=event, **fields))):
                self.assertEqual(controller.reconcile_decisions(Path(tmp)), 1)
                self.assertEqual(controller.reconcile_decisions(Path(tmp)), 0)
            after = store.issue(created["id"])
            self.assertEqual(after["metadata"]["sofa"]["decision"]["state"], "superseded")
            self.assertEqual(store.issue(gate)["status"], "closed")
            self.assertNotIn("sofa:waiting", after["labels"])
            self.assertEqual(len(events), 1)
            self.assertEqual((events[0]["waiter"], events[0]["gate"]), (created["id"], gate))

    def test_conforming_human_gate_pair_is_left_waiting(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            created = store.create(title="Gated task", issue_type="task", metadata={"sofa": {}})
            item = store.issue(created["id"])
            open_decision(store, item, "run-1", "Approve?", POLICY, "internal-issues", "worktree")
            item["metadata"]["sofa"]["next_step"] = "human-gate"
            persist(store, item, add=["sofa:waiting"])
            gate = store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]
            with patch.object(controller, "_store", lambda repo: store):
                self.assertEqual(controller.reconcile_decisions(Path(tmp)), 0)
            self.assertEqual(store.issue(gate)["status"], "open")
            self.assertEqual(store.issue(created["id"])["metadata"]["sofa"]["decision"]["state"],
                             "waiting")


if __name__ == "__main__":
    unittest.main()
