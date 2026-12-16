"""Sensor for review finding F1: the close-time unwind must never take the flock itself.

``Store.close`` is reached both from inside ``writer(store)`` (planning closes a task under the
writer) and from callers holding no lock (promote, delivery, alarm, recovery). The unwind therefore
takes no flock of its own and is idempotent, so closing under the writer neither deadlocks nor
leaves a half-unwound pair: a terminal decision with the gate still open is repaired on the next
call.
"""

import tempfile
import unittest

from sofa.decisions import open_decision
from sofa.planning import persist, utcnow, writer
from sofa.storage import Store

POLICY = {"owner": "operator", "gate_seconds": 3600}


def gated_waiter(store, run):
    waiter = store.create(title="Gated task " + run, issue_type="task", metadata={"sofa": {}})
    waiter.setdefault("metadata", {}).setdefault("sofa", {})
    open_decision(store, waiter, run, "Approve the change?", POLICY, "internal-issues", "worktree")
    persist(store, waiter, add=["sofa:waiting"])
    return waiter, waiter["metadata"]["sofa"]["decision"]["id"]


class DecisionUnwindInsideWriterTest(unittest.TestCase):
    """F1 acceptance sensor: closing a gated waiter under writer(store) is safe."""

    def test_closing_under_the_writer_does_not_re_take_the_flock(self):
        with tempfile.TemporaryDirectory() as workspace:
            store = Store(workspace)
            waiter, gate_id = gated_waiter(store, "run-in-writer")
            # A deadlock here would hang the suite instead of failing it, which is the defect this pins.
            with writer(store):
                store.close(waiter["id"], reason="superseded: plan revised")
            item = store.issue(waiter["id"])
            self.assertNotIn("sofa:waiting", item.get("labels", []))
            self.assertEqual(item["metadata"]["sofa"]["decision"]["state"], "superseded")
            self.assertEqual(store.issue(gate_id)["status"], "closed")

    def test_terminal_decision_with_open_gate_is_repaired_on_close(self):
        with tempfile.TemporaryDirectory() as workspace:
            store = Store(workspace)
            waiter, gate_id = gated_waiter(store, "run-repair")
            decision = waiter["metadata"]["sofa"]["decision"]
            # Simulate a crash after the waiter write and before the gate close.
            decision.update(state="superseded", actor="sofa-close", answer="superseded: crashed",
                            at=utcnow().isoformat())
            persist(store, waiter)
            self.assertEqual(store.issue(gate_id)["status"], "open")
            store.close(waiter["id"], reason="superseded: crashed")
            item = store.issue(waiter["id"])
            self.assertEqual(store.issue(gate_id)["status"], "closed")
            self.assertNotIn("sofa:waiting", item.get("labels", []))
            self.assertEqual(len(item["metadata"]["sofa"]["decisions"]), 1)


if __name__ == "__main__":
    unittest.main()
