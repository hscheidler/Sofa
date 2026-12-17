"""The operator answer path: a native manual gate is a prerequisite of its waiter.

The pre-existing ``decide`` and ``recovery`` contracts, and the store's ready query, all read an item's own
``blocks`` edges as its prerequisites, so ``manual_gate`` must link the waiter to the gate. When the ottoman
rewire pointed the link the other way, nothing could answer a gate: ``decide`` refused "missing native manual
gate" and every human gate stalled forever. These tests pin the wiring and the answer path.
"""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from diwan import Refused
from sofa.decisions import decide, open_decision, tick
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

    def test_decide_accepts_an_identical_replay_and_stays_unchanged(self):
        # decide is re-entered in normal use: tick replays a decision whose outcome a
        # crash already recorded (decisions.py:118), and an operator repeating the same
        # answer must not append a second history entry or move the recorded instant.
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        first = decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        labels = list(self.store.issue(w["id"])["labels"])
        second = decide(self.store, w["id"], gate_id, "approved", "operator", "go")

        self.assertEqual(second, first)
        self.assertEqual(second["state"], "approved")
        self.assertEqual(second["actor"], "operator")
        self.assertEqual(second["answer"], "go")
        self.assertEqual(second["at"], first["at"])
        after = self.store.issue(w["id"])
        self.assertEqual(len(after["metadata"]["sofa"]["decisions"]), 1)
        self.assertEqual(after["metadata"]["sofa"]["decisions"][0]["at"], first["at"])
        self.assertEqual(sorted(after["labels"]), sorted(labels))
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")

    def test_decide_refuses_a_conflicting_replay(self):
        # A second, different answer to the same gate is a caller error, not a rewrite:
        # the recorded outcome must survive so tick and recovery can replay it.
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        first = decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        with self.assertRaises(Refused) as caught:
            decide(self.store, w["id"], gate_id, "approved", "operator", "no")
        self.assertIn("conflicting decision replay", str(caught.exception))
        after = self.store.issue(w["id"])
        self.assertEqual(after["metadata"]["sofa"]["decision"]["answer"], first["answer"])
        self.assertEqual(len(after["metadata"]["sofa"]["decisions"]), 1)
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")


    def parked_waiter(self):
        """Open one merge-approval gate on a fresh waiter parked at the merge."""
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        return w["id"], self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

    def test_park_sets_pr_reconcile_pending_and_makes_no_forge_call(self):
        # c8: a deny or an expiry parks the waiter with pr_reconcile=pending, so the
        # reconcile-prs sweep, not decide, comments and closes the pull request later.
        # decide has no op/repo handle and must not import promote to reach the forge
        # (that import would cycle back through decisions, promote.py:17).
        waiter, gate_id = self.parked_waiter()
        saved = sys.modules.pop("sofa.promote", None)
        try:
            decide(self.store, waiter, gate_id, "denied", "operator", "not now")
            denied = self.store.issue(waiter)
            self.assertEqual(denied["metadata"]["sofa"]["next_step"], "parked")
            self.assertEqual(denied["metadata"]["sofa"]["pr_reconcile"], "pending")
            self.assertNotIn("sofa.promote", sys.modules)
        finally:
            if saved is not None:
                sys.modules["sofa.promote"] = saved

        waiter, gate_id = self.parked_waiter()
        d = self.store.issue(waiter)["metadata"]["sofa"]["decision"]
        late = datetime.fromisoformat(d["deadline"]) + timedelta(seconds=1)
        out = tick(self.store, now=late)
        self.assertEqual([r["state"] for r in out], ["expired"])
        expired = self.store.issue(waiter)
        self.assertEqual(expired["metadata"]["sofa"]["next_step"], "parked")
        self.assertEqual(expired["metadata"]["sofa"]["pr_reconcile"], "pending")


if __name__ == "__main__":
    unittest.main()
