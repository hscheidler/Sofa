"""The operator answer path: a native manual gate is a prerequisite of its waiter.

The pre-existing ``decide`` and ``recovery`` contracts, and the store's ready query, all read an item's own
``blocks`` edges as its prerequisites, so ``manual_gate`` must link the waiter to the gate. When the ottoman
rewire pointed the link the other way, nothing could answer a gate: ``decide`` refused "missing native manual
gate" and every human gate stalled forever. These tests pin the wiring and the answer path.
"""
import tempfile
import unittest
from pathlib import Path

from diwan import Refused
from sofa.decisions import decide, open_decision
from sofa.planning import persist
from sofa.storage import Store


class ManualGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        repo = Path(self.tmp.name)
        (repo / ".sofa").mkdir()
        self.store = Store(repo)

    def tearDown(self):
        self.tmp.cleanup()

    def waiter(self, **extra):
        return self.store.create(title="waiter", description="w", issue_type="chore",
                                 metadata={"sofa": {}}, **extra)

    def test_manual_gate_is_a_prerequisite_of_its_waiter(self):
        w = self.waiter()
        gate = self.store.manual_gate(w["id"], "Approve?")
        # The waiter owns the blocks link; the gate carries no link back, yet gates_for still finds it.
        self.assertIn({"target": gate["id"], "type": "blocks"}, self.store.links(w["id"]))
        self.assertEqual(self.store.links(gate["id"]), [])
        self.assertEqual([g["id"] for g in self.store.gates_for(w["id"])], [gate["id"]])

    def test_open_gate_blocks_readiness_until_it_closes(self):
        w = self.waiter(labels=["sofa:q-ready-for-implementation"])
        gate = self.store.manual_gate(w["id"], "Approve?")
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])], [])
        self.store.resolve_gate(gate["id"], "approved")
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])],
                         [w["id"]])

    def test_decide_answers_a_manual_gate_and_resumes_the_waiter(self):
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        out = decide(self.store, w["id"], gate_id, "approved", "operator", "go")

        self.assertEqual(out["state"], "approved")
        after = self.store.issue(w["id"])
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "worktree")
        self.assertIn("sofa:q-ready-for-implementation", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")

    def test_decide_refuses_a_gate_that_is_not_wired_to_the_waiter(self):
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        # Break the prerequisite edge: a gate the waiter no longer waits on cannot be answered.
        self.store.unlink(w["id"], gate_id, "blocks")
        with self.assertRaises(Refused) as caught:
            decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        self.assertIn("native manual gate", str(caught.exception))

    def test_a_reopened_gate_does_not_inherit_the_previous_answer(self):
        # A second gate on the same item must not read as already answered. metadata JSON-merges recursively
        # (RFC 7386), so a fresh decision record that omits `answer` would keep the earlier gate's answer and
        # `at`; a waiting escalation gate then looked answered (observed on a review escalation that carried a
        # prior high-risk approval's answer).
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve high risk?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        first = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, w["id"], first, "approved", "operator", "go")

        reopened = self.store.issue(w["id"])
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Review: keep reworking or merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])

        d = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]
        self.assertEqual(d["state"], "waiting")
        self.assertEqual(d["question"], "Review: keep reworking or merge?")
        self.assertNotIn("answer", d)
        self.assertNotIn("actor", d)
        self.assertNotIn("at", d)

    def test_tick_replays_a_decision_a_crash_left_unresolved(self):
        # Accepted crash residue: the decision is already terminal but the native
        # gate is still open and sofa:waiting is retained - the phase-1 decide
        # persist landed and the crash stopped before the gate persist (:99),
        # resolve_gate (:100) and the waiting removal (:101-102). The open-gate
        # window is bounded by the tick cadence (60 s since 48d52c4) or gate_seconds.
        from datetime import datetime, timezone
        from sofa.decisions import tick
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        # Hand-apply decide phase 1 only (decisions.py:85-94): stop before the gate
        # persist, resolve_gate and the sofa:waiting removal.
        now = datetime.now(timezone.utc)
        record = self.store.issue(w["id"])
        d = record["metadata"]["sofa"]["decision"]
        d.update(state="approved", actor="operator", answer="go", at=now.isoformat())
        record["metadata"]["sofa"]["decisions"] = [dict(d)]
        record["metadata"]["sofa"]["next_step"] = "worktree"
        persist(self.store, record, add=["sofa:q-ready-for-implementation"])
        self.assertEqual(self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["state"], "approved")
        self.assertEqual(self.store.issue(gate_id)["status"], "open")
        self.assertIn("sofa:waiting", self.store.issue(w["id"])["labels"])
        resolved = tick(self.store)
        self.assertEqual(len(resolved), 1)
        self.assertEqual(resolved[0]["state"], "approved")
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        after = self.store.issue(w["id"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "worktree")
        self.assertIn("sofa:q-ready-for-implementation", after["labels"])
        self.assertEqual(len(after["metadata"]["sofa"]["decisions"]), 1)
        self.assertNotIn("sofa:notify", after["labels"])

    def test_tick_is_a_noop_after_the_replay(self):
        # Same accepted residue: the gate is open only between the crash and the
        # next tick (60 s tick cadence or gate_seconds). One replay closes it;
        # any further tick is a noop.
        from datetime import datetime, timezone
        from sofa.decisions import tick
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        now = datetime.now(timezone.utc)
        record = self.store.issue(w["id"])
        d = record["metadata"]["sofa"]["decision"]
        d.update(state="approved", actor="operator", answer="go", at=now.isoformat())
        record["metadata"]["sofa"]["decisions"] = [dict(d)]
        record["metadata"]["sofa"]["next_step"] = "worktree"
        persist(self.store, record, add=["sofa:q-ready-for-implementation"])
        self.assertEqual(tick(self.store)[0]["state"], "approved")
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertFalse(tick(self.store))
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertEqual(len(self.store.issue(w["id"])["metadata"]["sofa"]["decisions"]), 1)


if __name__ == "__main__":
    unittest.main()
