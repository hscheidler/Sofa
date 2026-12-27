"""The operator answer path: a native manual gate is a prerequisite of its waiter.

The pre-existing ``decide`` and ``recovery`` contracts, and the store's ready query, all read an item's own
``blocks`` edges as its prerequisites, so ``manual_gate`` must link the waiter to the gate. When the ottoman
rewire pointed the link the other way, nothing could answer a gate: ``decide`` refused "missing native manual
gate" and every human gate stalled forever. These tests pin the wiring and the answer path.
"""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa.decisions import decide, open_decision, tick
from sofa.planning import persist
from sofa.project import reconcile_prs
from sofa.storage import Store, StoreError


class ManualGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / ".sofa").mkdir()
        self.store = Store(self.repo)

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

    def test_tick_repairs_a_closed_waiter_without_an_operator_call(self):
        # Guard for C3. A close path that forgets to unwind (promote, delivery, alarm, recovery
        # per decisions._decision_lock's contract) leaves a closed waiter carrying a live waiting
        # decision, an open native gate and the sofa:waiting label. Store.close itself DOES unwind
        # (test_decision_unwind pins it), so the stale shape is rebuilt here by metadata surgery:
        # close first, then reinstall exactly the shape a forgetting path leaves behind. tick is
        # the boot repair and must supersede the decision, close the gate, drop the label and
        # leave no expiry notification - without asking the operator.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        self.store.close(w["id"], "duplicate of another report")
        # Rebuild the stale shape a forgetting path leaves: close's own unwind is undone, so the
        # decision reads waiting again, the gate reads open again and the label is back.
        stale = self.store.issue(w["id"])
        stale["metadata"]["sofa"]["decision"].update(state="waiting", actor=None, answer=None, at=None)
        persist(self.store, stale, add=["sofa:waiting"])
        self.store.update(gate_id, set={"status": "open"})
        stale = self.store.issue(w["id"])
        self.assertEqual(stale["status"], "closed")
        self.assertEqual(stale["metadata"]["sofa"]["decision"]["state"], "waiting")
        self.assertEqual(self.store.issue(gate_id)["status"], "open")

        results = tick(self.store)

        # The repair record names the repaired waiter, not the gate it closed (review finding 167a42d3), so one
        # sweep's results are keyed the same way for every branch: waiter id, terminal state, closed gate ids.
        self.assertEqual(results, [{"id": w["id"], "state": "superseded", "gates": [gate_id]}])
        d = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]
        self.assertEqual(d["state"], "superseded")
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        after = self.store.issue(w["id"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertNotIn("sofa:notify", after["labels"])
        self.assertNotIn("notification", after["metadata"]["sofa"])

    def test_tick_resolves_an_advanced_waiter_and_restores_readiness(self):
        # The live shape of gate sofa-b43yuuxybpohyte5: the waiter's next_step had already moved on
        # to define-done while its decision record was still waiting and its native gate open, so
        # the item stayed blocked out of its queue. tick must supersede the stale decision, close
        # the gate and let store.ready() return the waiter again.
        w = self.waiter(labels=["sofa:q-internal-issues", "sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "internal-issues", "separate-defects")
        item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        self.assertEqual(
            [r["id"] for r in self.store.ready(labels=["sofa:q-internal-issues"])], [])

        results = tick(self.store)

        # Same waiter-id record shape as every other repair branch (review finding 167a42d3).
        self.assertEqual(results, [{"id": w["id"], "state": "superseded", "gates": [gate_id]}])
        d = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]
        self.assertEqual(d["state"], "superseded")
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertNotIn("sofa:waiting", self.store.issue(w["id"])["labels"])
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-internal-issues"])],
                         [w["id"]])

    def test_tick_leaves_a_live_overdue_free_waiter_alone(self):
        # A waiter genuinely waiting at the human gate, inside its decision deadline, is the
        # operator's open question: tick must not touch it. No premature supersede, no closed gate,
        # no stripped label, and no decision recorded.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        results = tick(self.store)

        self.assertEqual(results, [])
        d = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]
        self.assertEqual(d["state"], "waiting")
        self.assertEqual(self.store.issue(gate_id)["status"], "open")
        self.assertIn("sofa:waiting", self.store.issue(w["id"])["labels"])

    def test_tick_keeps_a_live_gate_when_the_decision_record_is_damaged(self):
        # Guard for C7, and the fix for the failed C7 proof: the healthy live waiter above is
        # untouched identically by base and head (the change changes nothing there), so no case
        # built on that fixture can fail under the reverted implementation. This variant damages
        # the live waiter's record instead: base tick reads d["deadline"] straight off the
        # truncated block and crashes the whole sweep (review findings 0dc654, 64148c2, 1aebeca,
        # 0e366624), while head must leave the live waiter alone - gate open, label kept, no
        # supersede - because a record may be restored and the question answered.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        stale = self.store.issue(w["id"])
        stale["metadata"]["sofa"]["decision"] = None
        persist(self.store, stale, add=["sofa:waiting"])
        stale = self.store.issue(w["id"])
        stale["metadata"]["sofa"]["decision"] = {"state": "waiting"}
        persist(self.store, stale)
        self.assertEqual(self.store.issue(w["id"])["metadata"]["sofa"]["decision"],
                         {"state": "waiting"})

        results = tick(self.store)

        self.assertEqual(results, [])
        self.assertEqual(self.store.issue(gate_id)["status"], "open")
        self.assertIn("sofa:waiting", self.store.issue(w["id"])["labels"])
        self.assertNotIn("decisions", self.store.issue(w["id"])["metadata"]["sofa"])

    def test_tick_drops_a_stale_label_only_when_the_waiter_stopped_waiting(self):
        # Guards for review findings 2f9b0c and f408c4 (and 0dc654): a `sofa:waiting` label can
        # outlive its decision block (a partial unwind, a hand edit), and no collected case drove
        # that damaged-record branch. On a closed waiter tick must drop the stale label; on a live
        # waiter still at human-gate it must keep the label, because the question may still be
        # answered once a record exists; and the sweep must still repair a healthy waiter after
        # the damage instead of aborting on the malformed record.
        closed = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(closed["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        self.store.close(closed["id"], "duplicate of another report")
        stale = self.store.issue(closed["id"])
        stale["metadata"]["sofa"]["decision"] = None
        persist(self.store, stale, add=["sofa:waiting"])
        live = self.waiter(labels=["sofa:waiting"])
        live_item = self.store.issue(live["id"])
        open_decision(self.store, live_item, "run-2", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        live_item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, live_item, add=["sofa:waiting"])
        live_gate = self.store.issue(live["id"])["metadata"]["sofa"]["decision"]["id"]
        live_item = self.store.issue(live["id"])
        live_item["metadata"]["sofa"]["decision"] = None
        persist(self.store, live_item, add=["sofa:waiting"])
        advanced = self.waiter(labels=["sofa:waiting"])
        advanced_item = self.store.issue(advanced["id"])
        open_decision(self.store, advanced_item, "run-3", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        advanced_item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, advanced_item, add=["sofa:waiting"])

        results = tick(self.store)

        # Two repairs in one sweep: the damaged closed waiter (label dropped, reported) and the advanced
        # healthy waiter (superseded). Their order follows the scan, so compare unordered.
        self.assertEqual(sorted(r["state"] for r in results), ["superseded", "superseded"])
        after = self.store.issue(closed["id"])
        self.assertEqual(after["status"], "closed")
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertNotIn("decision", after["metadata"]["sofa"])
        still = self.store.issue(live["id"])
        self.assertIn("sofa:waiting", still["labels"])
        self.assertNotIn("decision", still["metadata"]["sofa"])
        self.assertEqual(self.store.issue(live_gate)["status"], "open")

    def test_tick_repairs_a_truncated_record_by_closing_its_gate(self):
        # Guards review findings 0dc654, 64148c2, 1aebeca and 0e366624: a decision block can survive as a dict
        # that lost the fields the sweep reads, and the direct `d["deadline"]` read raised a KeyError out of
        # tick, abandoning every other waiter. Here the record keeps only its state and next_step has moved on
        # while the native gate is still open, so the gate can only be found through the waiter's own blocks
        # edge. tick must close that gate, drop the label, report the repair, and not raise.
        broken = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(broken["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(broken["id"])["metadata"]["sofa"]["decision"]["id"]
        stale = self.store.issue(broken["id"])
        stale["metadata"]["sofa"]["decision"] = None
        persist(self.store, stale, add=["sofa:waiting"])
        stale = self.store.issue(broken["id"])
        stale["metadata"]["sofa"]["decision"] = {"state": "waiting"}
        persist(self.store, stale)
        self.assertEqual(self.store.issue(broken["id"])["metadata"]["sofa"]["decision"], {"state": "waiting"})
        self.assertEqual(self.store.issue(gate_id)["status"], "open")

        results = tick(self.store)

        self.assertNotIn("sofa:waiting", self.store.issue(broken["id"])["labels"])
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertEqual([r["id"] for r in results], [broken["id"]])
        self.assertEqual([r["state"] for r in results], ["superseded"])

    def test_tick_replays_a_terminal_decision_stuck_behind_an_open_gate(self):
        # Guard for review finding f408c4: the replay branch. A crash between the answer write and
        # the gate close strands a terminal decision behind an open native gate and the
        # `sofa:waiting` label: the waiter stays blocked out of its queue with the answer already
        # written. tick must replay the recorded answer through decide, close the gate and drop
        # the label.
        w = self.waiter(labels=["sofa:q-ready-for-implementation"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        self.store.update(gate_id, set={"status": "open"})
        stranded = self.store.issue(w["id"])
        stranded["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, stranded, add=["sofa:waiting"])
        self.assertEqual(self.store.issue(gate_id)["status"], "open")

        results = tick(self.store)

        self.assertEqual([r["state"] for r in results], ["approved"])
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertNotIn("sofa:waiting", self.store.issue(w["id"])["labels"])

    def test_tick_finishes_a_half_superseded_waiter(self):
        # Guard for review finding 0ebcf795 (the `elif state == "superseded":` ladder branch). A crash
        # between supersede_decision's state write and its unwind leaves the record reading 'superseded'
        # with the native gate still open and the `sofa:waiting` label back on the waiter: the item stays
        # blocked out of its queue. tick must finish that unwind through supersede_decision - gate closed,
        # label dropped, exactly one repair record with state 'superseded' - and it must not touch a live
        # waiter still sitting at the gate in the same sweep. Deleting the branch routes 'superseded' into
        # the decide replay, whose refusal raises out of tick and abandons the sweep: this case reddens.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        # Half-superseded: the state landed, the history entry, the gate close and the label drop did not.
        half = self.store.issue(w["id"])
        half["metadata"]["sofa"]["decision"].update(state="superseded", actor="sofa-close",
                                                    answer="waiter left human-gate",
                                                    at="2026-01-01T00:00:00+00:00")
        persist(self.store, half, add=["sofa:waiting"])
        self.store.update(gate_id, set={"status": "open"})
        self.assertNotIn("decisions", self.store.issue(w["id"])["metadata"]["sofa"])
        live = self.waiter(labels=["sofa:waiting"])
        live_item = self.store.issue(live["id"])
        open_decision(self.store, live_item, "run-2", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        live_item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, live_item, add=["sofa:waiting"])
        live_gate = self.store.issue(live["id"])["metadata"]["sofa"]["decision"]["id"]

        results = tick(self.store)

        self.assertEqual([r["id"] for r in results], [w["id"]])
        self.assertEqual([r["state"] for r in results], ["superseded"])
        self.assertEqual([r["gates"] for r in results], [[gate_id]])
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        after = self.store.issue(w["id"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual([h["state"] for h in after["metadata"]["sofa"]["decisions"]], ["superseded"])
        self.assertEqual(len(after["metadata"]["sofa"]["decisions"]), 1)
        self.assertNotIn("sofa:notify", after["labels"])
        self.assertEqual(self.store.issue(live_gate)["status"], "open")
        self.assertIn("sofa:waiting", self.store.issue(live["id"])["labels"])

    def test_tick_reconciles_a_closed_waiter_whose_decision_is_terminal(self):
        # Guard for review finding 167a42d3 (the closed branch's record shape), and the closed arm of the
        # ladder branch test_tick_finishes_a_half_superseded_waiter covers for 'superseded'. A crash after the
        # answer write but before the publish leaves a closed waiter carrying a terminal decision, the
        # `sofa:waiting` label and an open native gate: no operator can answer a closed waiter. tick must close
        # that gate, drop the label and report exactly one record keyed by the waiter id, like every other
        # branch of the sweep, not by the gate id that lives only in the decision block.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        self.store.close(w["id"], "duplicate of another report")
        # Rebuild the stale shape: the answer landed, the publish did not, and the close path's own unwind is
        # undone so the gate reads open and the label offers the closed waiter to a repair again.
        stale = self.store.issue(w["id"])
        stale["metadata"]["sofa"]["decision"].update(state="approved", actor="operator", answer="go",
                                                     at="2026-01-01T00:00:00+00:00")
        persist(self.store, stale, add=["sofa:waiting"])
        self.store.update(gate_id, set={"status": "open"})
        self.assertEqual(self.store.issue(w["id"])["status"], "closed")
        self.assertEqual(self.store.issue(gate_id)["status"], "open")

        results = tick(self.store)

        self.assertEqual(results, [{"id": w["id"], "state": "superseded", "gates": [gate_id]}])
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        after = self.store.issue(w["id"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertIn("approved", [h["state"] for h in after["metadata"]["sofa"]["decisions"]])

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

    def test_same_title_gate_reopens_after_an_earlier_answer(self):
        # A task can hit the same guard-repair no-progress question again after its earlier gate was answered.
        # Reusing the closed native gate made decide() refuse ("native gate closed outside the decision
        # protocol"); opening the same title again must reopen that gate and permit a fresh answer.
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        question = "Guard/test repair made no progress; a human must decide."
        policy = {"owner": "operator", "gate_seconds": 3600}
        open_decision(self.store, item, "run-1", question, policy, "ready-for-implementation", "protect-tests")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        first = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, w["id"], first, "approved", "operator", "try again")
        self.assertEqual(self.store.issue(first)["status"], "closed")

        again = self.store.issue(w["id"])
        open_decision(self.store, again, "run-1", question, policy,
                      "ready-for-implementation", "protect-tests")
        again["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, again, add=["sofa:waiting"])
        d = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]
        self.assertEqual(d["state"], "waiting")
        self.assertEqual(d["id"], first)
        self.assertEqual(self.store.issue(first)["status"], "open")
        out = decide(self.store, w["id"], first, "approved", "operator", "second direction")
        self.assertEqual(out["state"], "approved")
        self.assertEqual(self.store.issue(first)["status"], "closed")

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

    def test_tick_repairs_a_closed_waiter(self):
        # Criterion C3, named case: a close path that forgot to unwind (promote, delivery, alarm,
        # recovery) leaves a closed waiter carrying a waiting decision, an open native gate and the
        # sofa:waiting label. Nobody can answer a closed waiter, so the sweep itself must supersede the
        # decision, close the gate and drop the label, with no operator call and no expiry notice.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        self.store.close(w["id"], "duplicate of another report")
        # Store.close does unwind, so the stale shape a forgetting path leaves is rebuilt by metadata
        # surgery: the decision reads waiting again, the gate reads open again, the label is back.
        stale = self.store.issue(w["id"])
        stale["metadata"]["sofa"]["decision"].update(state="waiting", actor=None, answer=None, at=None)
        persist(self.store, stale, add=["sofa:waiting"])
        self.store.update(gate_id, set={"status": "open"})
        self.assertEqual(self.store.issue(w["id"])["status"], "closed")
        self.assertEqual(self.store.issue(gate_id)["status"], "open")

        results = tick(self.store)

        self.assertEqual([r["id"] for r in results], [w["id"]])
        after = self.store.issue(w["id"])
        self.assertEqual(after["metadata"]["sofa"]["decision"]["state"], "superseded")
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertNotIn("notification", after["metadata"]["sofa"])
        self.assertNotIn("sofa:notify", after["labels"])

    def test_tick_repairs_a_waiter_that_left_human_gate(self):
        # Criterion C4, named case: the waiter's next_step already moved on to define-done while its
        # decision still read waiting and its native gate stayed open, the shape that kept the item
        # behind gate sofa-b43yuuxybpohyte5 blocked out of its own queue. The sweep repairs it, so
        # store.ready() offers the waiter again without any operator action.
        w = self.waiter(labels=["sofa:q-internal-issues", "sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "internal-issues", "separate-defects")
        item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-internal-issues"])], [])

        results = tick(self.store)

        self.assertEqual([r["id"] for r in results], [w["id"]])
        after = self.store.issue(w["id"])
        self.assertEqual(after["metadata"]["sofa"]["decision"]["state"], "superseded")
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-internal-issues"])], [w["id"]])

    def test_tick_keeps_a_live_gate(self):
        # Criterion C7, named case: an item still sitting at human-gate inside its deadline is the
        # operator's open question. The sweep must not supersede it early: the decision stays waiting,
        # the native gate stays open and the sofa:waiting label stays on the waiter.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        results = tick(self.store)

        self.assertEqual(results, [])
        after = self.store.issue(w["id"])
        self.assertEqual(after["metadata"]["sofa"]["decision"]["state"], "waiting")
        self.assertEqual(self.store.issue(gate_id)["status"], "open")
        self.assertIn("sofa:waiting", after["labels"])

    def test_tick_reports_a_repaired_waiter_only_once(self):
        # C3 follow-up: the repair drops the sofa:waiting label, so the next sweep must neither rescan the
        # repaired waiter nor report it again. Without the label drop every refill cycle re-reports the same
        # repair, which is exactly the noise that teaches an operator to ignore the sweep.
        w = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        first = tick(self.store)
        second = tick(self.store)

        self.assertEqual([r["id"] for r in first], [w["id"]])
        self.assertEqual(second, [])
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertNotIn("sofa:waiting", self.store.issue(w["id"])["labels"])

    def test_a_live_gate_keeps_blocking_readiness_after_a_repair(self):
        # Criterion C6 exercised through the repair path, not through manual_gate alone: an open native gate
        # keeps its waiter out of its queue and only the gate's close releases it. The same waiter's earlier
        # stale gate is repaired by tick first, so this case is red at base -- base tick left the stale gate
        # open, the waiter blocked and returned no repair record -- and green once the sweep repairs it.
        # Mutation proof for C6 (operator-directed, test-only fast path): the optional textual mutation
        # {path: "src/sofa/decisions.py", old: "        elif past_gate:", new: "        elif False and past_gate:"}
        # disables the advanced-waiter repair tick reaches here (decisions.py:361), so this case fails under it:
        # without the repair the stale gate stays open, store.ready() still returns [] and tick reports nothing.
        # Every other mutation-proven guard in this file keeps its own declaration; only C6 is re-declared.
        w = self.waiter(labels=["sofa:q-ready-for-implementation", "sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, item, add=["sofa:waiting"])
        stale_gate = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])], [])

        self.assertEqual([r["id"] for r in tick(self.store)], [w["id"]])

        self.assertEqual(self.store.issue(stale_gate)["status"], "closed")
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])],
                         [w["id"]])

        reopened = self.store.issue(w["id"])
        open_decision(self.store, reopened, "run-2", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, reopened, add=["sofa:waiting"])
        live_gate = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        self.assertNotEqual(live_gate, stale_gate)
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])], [])

        decide(self.store, w["id"], live_gate, "approved", "operator", "go")

        self.assertEqual(self.store.issue(live_gate)["status"], "closed")
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])],
                         [w["id"]])

    def test_tick_repair_blocks_a_late_answer_to_the_stale_gate(self):
        # Pin beyond C3: after tick supersedes a decision, a late operator answer must be refused
        # instead of resurrecting the repaired waiter. At base tick left the record waiting, so this
        # decide call succeeded; head keeps the recorded outcome, so the refusal proves the sweep
        # settled the question, not the operator.
        w = self.waiter(labels=["sofa:q-ready-for-implementation", "sofa:waiting"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        self.assertEqual([r["id"] for r in tick(self.store)], [w["id"]])

        with self.assertRaises(Refused) as caught:
            decide(self.store, w["id"], gate_id, "approved", "operator", "late")
        self.assertIn("conflicting decision replay", str(caught.exception))
        d = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]
        self.assertEqual(d["state"], "superseded")
        self.assertEqual(d["actor"], "sofa-close")
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])],
                         [w["id"]])


    def test_tick_repairs_a_stalled_waiter_and_leaves_a_live_one_alone(self):
        # C3 and C7 in one sweep: the repair is scoped to the waiter that stopped waiting. An advanced
        # waiter is superseded while a live human-gate waiter keeps its decision, its native gate and its
        # label, so the boot repair cannot close a question the operator is still answering.
        stalled = self.waiter(labels=["sofa:waiting"])
        item = self.store.issue(stalled["id"])
        open_decision(self.store, item, "run-1", "Approve?", {"owner": "operator", "gate_seconds": 3600},
                      "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, item, add=["sofa:waiting"])
        stalled_gate = self.store.issue(stalled["id"])["metadata"]["sofa"]["decision"]["id"]
        live = self.waiter(labels=["sofa:waiting"])
        live_item = self.store.issue(live["id"])
        open_decision(self.store, live_item, "run-2", "Approve?", {"owner": "operator", "gate_seconds": 3600},
                      "ready-for-implementation", "worktree")
        live_item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, live_item, add=["sofa:waiting"])
        live_gate = self.store.issue(live["id"])["metadata"]["sofa"]["decision"]["id"]

        results = tick(self.store)

        self.assertEqual([r["id"] for r in results], [stalled["id"]])
        self.assertEqual(self.store.issue(stalled_gate)["status"], "closed")
        self.assertNotIn("sofa:waiting", self.store.issue(stalled["id"])["labels"])
        self.assertEqual(self.store.issue(live_gate)["status"], "open")
        self.assertEqual(self.store.issue(live["id"])["metadata"]["sofa"]["decision"]["state"], "waiting")
        self.assertIn("sofa:waiting", self.store.issue(live["id"])["labels"])


    def parked_waiter(self, pr=None):
        """Open one merge-approval gate on a fresh waiter parked at the merge."""
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        if pr is not None:
            item["metadata"]["sofa"]["pr"] = pr
        persist(self.store, item, add=["sofa:waiting"])
        return w["id"], self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

    def test_park_sets_pr_reconcile_pending_and_makes_no_forge_call(self):
        # c8: a deny or an expiry parks the waiter with pr_reconcile=pending, so the
        # reconcile-prs sweep, not decide, comments and closes the pull request later.
        # decide has no op/repo handle and must not import promote to reach the forge;
        # promote imports decisions at module level, so that import would cycle.
        waiter, gate_id = self.parked_waiter()
        # Pop the cache so a hypothetical import inside decide is a fresh, detectable
        # import; the guarded restore keeps a failed run from leaking module state.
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
            else:
                sys.modules.pop("sofa.promote", None)

        waiter, gate_id = self.parked_waiter()
        d = self.store.issue(waiter)["metadata"]["sofa"]["decision"]
        late = datetime.fromisoformat(d["deadline"]) + timedelta(seconds=1)
        saved = sys.modules.pop("sofa.promote", None)
        try:
            out = tick(self.store, now=late)
            self.assertEqual([r["state"] for r in out], ["expired"])
            self.assertNotIn("sofa.promote", sys.modules)
        finally:
            if saved is not None:
                sys.modules["sofa.promote"] = saved
            else:
                sys.modules.pop("sofa.promote", None)
        expired = self.store.issue(waiter)
        self.assertEqual(expired["metadata"]["sofa"]["next_step"], "parked")
        self.assertEqual(expired["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_approved_gate_leaves_pr_reconcile_unset(self):
        # Complement to the park case: only the deny/expiry branch writes the marker,
        # so the sweep cannot mistake an approved merge for a parked one.
        waiter, gate_id = self.parked_waiter(pr=44)
        decide(self.store, waiter, gate_id, "approved", "operator", "merge it")
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_comments_closes_and_clears_pending(self):
        # The sweep is the consumer of the marker: it comments the park reason, closes
        # the pull request through the forge, then clears the pending marker.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[0] for c in forge.calls], ["comment", "close"])
        self.assertEqual([c[1] for c in forge.calls], [42, 42])
        self.assertIn("not now", forge.calls[0][2])
        self.assertEqual(out["swept"], [{"item": waiter, "pr": 42}])
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_resumed_and_reapproved_gate_is_not_swept(self):
        # A deny parks the waiter with pr_reconcile=pending; the operator then reopens the gate on the same
        # waiter and approves it. The resume branch clears the marker and the sweep acts only on a waiter
        # still parked, so the pull request the gate just approved is neither commented on nor closed.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

        reopened = self.store.issue(waiter)
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])
        second = self.store.issue(waiter)["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, waiter, second, "approved", "operator", "merge it")

        after = self.store.issue(waiter)["metadata"]["sofa"]
        self.assertEqual(after["next_step"], "merge")
        self.assertNotIn("pr_reconcile", after)
        self.assertNotIn("park_reason", after)

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [])
        self.assertEqual(out, {"swept": [], "skipped": [], "failed": []})

    def test_reconcile_prs_keeps_the_marker_when_the_comment_fails(self):
        # A forge failure is recorded per item and the marker stays retryable, so the next run posts the park
        # reason rather than leaving the pull request open with nothing on it.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")

        class Failing:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number))
                raise OSError("gh is not on PATH")

            def close(self, number):
                self.calls.append(("close", number))

        forge = Failing()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [("comment", 42)])
        self.assertEqual([f["stage"] for f in out["failed"]], ["comment"])
        self.assertEqual([f["pr"] for f in out["failed"]], [42])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_reconcile_prs_retries_a_commented_marker_without_reposting(self):
        # The crash window the 'commented' state exists for: the comment landed, the close did not. A retry
        # closes without posting the same park reason twice, and the failed entry names the stage.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")

        class Half:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number))

            def close(self, number):
                self.calls.append(("close", number))
                raise OSError("forge 5xx")

        half = Half()
        first = reconcile_prs(self.repo, {}, forge=half)
        self.assertEqual(half.calls, [("comment", 42), ("close", 42)])
        self.assertEqual([f["stage"] for f in first["failed"]], ["close"])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")

        class Working:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number))

            def close(self, number):
                self.calls.append(("close", number))

        working = Working()
        second = reconcile_prs(self.repo, {}, forge=working)
        self.assertEqual(working.calls, [("close", 42)])
        self.assertEqual(second["swept"], [{"item": waiter, "pr": 42}])
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_skips_unreadable_and_missing_pr_numbers(self):
        # Neither marker is left dangling and neither number reaches the forge: both clear to 'skipped' with
        # the reason that refused them.
        unreadable, gate_id = self.parked_waiter(pr="abc")
        decide(self.store, unreadable, gate_id, "denied", "operator", "not now")
        missing, gate_id = self.parked_waiter()
        decide(self.store, missing, gate_id, "denied", "operator", "not now")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [])
        self.assertEqual(sorted(r["item"] for r in out["skipped"]), sorted([unreadable, missing]))
        reasons = {r["item"]: r["reason"] for r in out["skipped"]}
        self.assertIn("unreadable", reasons[unreadable])
        self.assertIn("no pull-request number", reasons[missing])
        for item in (unreadable, missing):
            self.assertEqual(self.store.issue(item)["metadata"]["sofa"]["pr_reconcile"], "skipped")

    def test_reconcile_prs_cli_prints_the_report_and_exits_nonzero_on_failure(self):
        # The new action's caller-visible contract: the sweep report reaches stdout and a nonempty failed
        # list exits 1, so an operator script sees the failure. The Git root resolution is patched out
        # because this case pins the dispatch, not Git's own check.
        from sofa import project as project_module
        report = {"swept": [], "skipped": [],
                  "failed": [{"item": "x", "pr": 7, "stage": "close", "error": "down"}]}
        with mock.patch.object(project_module, "project_root", return_value=self.repo), \
                mock.patch.object(project_module, "reconcile_prs", return_value=report) as sweep, \
                mock.patch("sys.argv", ["sofa", "reconcile-prs", str(self.repo)]), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(project_module.main(), 1)
        sweep.assert_called_once()
        self.assertEqual(json.loads(out.getvalue()), report)

    def test_reconcile_prs_rechecks_the_live_waiter_before_acting(self):
        # The batch listing is taken once, and one sweep spends a gh round-trip per item, so an operator's
        # decide can resume a later waiter while the sweep works through earlier ones. The snapshot below
        # still shows that waiter parked and pending; the live record was approved and resumed, so the sweep
        # must post nothing, close nothing and sweep nothing for it.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")
        from sofa import planning
        stale = [r for r in planning.rows(self.store, "--all") if r["id"] == waiter]
        self.assertEqual([(i["id"], (i["metadata"] or {})["sofa"]["next_step"]) for i in stale],
                         [(waiter, "parked")])

        reopened = self.store.issue(waiter)
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])
        second = self.store.issue(waiter)["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, waiter, second, "approved", "operator", "merge it")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        with mock.patch.object(planning, "rows", return_value=stale) as listing:
            out = reconcile_prs(self.repo, {}, forge=forge)
        listing.assert_called_once()
        self.assertEqual(forge.calls, [])
        self.assertEqual(out, {"swept": [], "skipped": [], "failed": []})
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_sweeps_an_earlier_waiter_and_spares_a_later_resumed_one(self):
        # Two items in one batch: the listing below still shows both parked and pending, the operator
        # resumed the later waiter before the sweep ran, and the sweep must sweep the earlier pull
        # request while leaving the resumed one untouched. Only a per-item live re-read does that.
        first, gate_id = self.parked_waiter(pr=41)
        decide(self.store, first, gate_id, "denied", "operator", "not now")
        second, gate_id = self.parked_waiter(pr=42)
        decide(self.store, second, gate_id, "denied", "operator", "not now")
        from sofa import planning
        stale = [r for r in planning.rows(self.store, "--all") if r["id"] in (first, second)]
        self.assertEqual(sorted((r["id"], r["metadata"]["sofa"]["next_step"]) for r in stale),
                         sorted([(first, "parked"), (second, "parked")]))

        reopened = self.store.issue(second)
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])
        second_gate = self.store.issue(second)["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, second, second_gate, "approved", "operator", "merge it")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        with mock.patch.object(planning, "rows", return_value=stale):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[:2] for c in forge.calls], [("comment", 41), ("close", 41)])
        self.assertEqual(out["swept"], [{"item": first, "pr": 41}])
        self.assertEqual(out["failed"], [])
        after = self.store.issue(second)["metadata"]["sofa"]
        self.assertEqual(after["next_step"], "merge")
        self.assertNotIn("pr_reconcile", after)

    def parked_pending(self, pr=None):
        """Park one waiter denied at its merge gate, so metadata.sofa.pr_reconcile reads 'pending'."""
        waiter, gate_id = self.parked_waiter(pr=pr)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")
        return waiter

    def recorder_forge(self, *, fail_comment=None, fail_close=None, already_closed=None):
        """A fake forge that records its calls; ``closed`` stays absent unless a probe is asked for."""
        class Forge:
            closed = None

            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))
                if fail_comment is not None:
                    raise fail_comment

            def close(self, number):
                self.calls.append(("close", number))
                if fail_close is not None:
                    raise fail_close

        forge = Forge()
        if already_closed is not None:
            def closed(number):
                forge.calls.append(("closed", number))
                return already_closed

            forge.closed = closed
        return forge

    def test_reconcile_prs_names_the_mark_commented_stage_when_the_marker_write_fails(self):
        # The stage is the operator's retry signal: 'mark-commented' means the reason was already posted, so a
        # retry closes without commenting twice. The comment succeeded here and only the marker write refused.
        waiter = self.parked_pending(42)
        real_update = Store.update

        def flaky(store_self, *args, **kwargs):
            marker = (kwargs.get("metadata") or {}).get("sofa") or {}
            if marker.get("pr_reconcile") == "commented":
                raise StoreError("store refused the marker write")
            return real_update(store_self, *args, **kwargs)

        forge = self.recorder_forge()
        with mock.patch.object(Store, "update", flaky):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[0] for c in forge.calls], ["comment"])
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("mark-commented", 42)])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_reconcile_prs_names_the_clear_stage_when_the_clearing_write_fails(self):
        # The pull request is already closed when the clearing write is refused: the marker must stay
        # readable as 'commented' and the failed entry must name 'clear', so a retry closes nothing twice.
        waiter = self.parked_pending(42)
        real_update = Store.update

        def flaky(store_self, *args, **kwargs):
            marker = (kwargs.get("metadata") or {}).get("sofa") or {}
            if "pr_reconcile" in marker and marker["pr_reconcile"] is None:
                raise StoreError("store refused the clearing write")
            return real_update(store_self, *args, **kwargs)

        forge = self.recorder_forge()
        with mock.patch.object(Store, "update", flaky):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[:2] for c in forge.calls], [("comment", 42), ("close", 42)])
        self.assertEqual([f["stage"] for f in out["failed"]], ["clear"])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")

    def test_reconcile_prs_names_the_skip_stage_when_the_skip_write_fails(self):
        # A marker the sweep cannot act on must not dangle: when even the 'skipped' write is refused the
        # failure is recorded under stage 'skip' and the marker is left exactly as it was.
        waiter = self.parked_pending()
        real_update = Store.update

        def flaky(store_self, *args, **kwargs):
            marker = (kwargs.get("metadata") or {}).get("sofa") or {}
            if marker.get("pr_reconcile") == "skipped":
                raise StoreError("store refused the skip write")
            return real_update(store_self, *args, **kwargs)

        forge = self.recorder_forge()
        with mock.patch.object(Store, "update", flaky):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [])
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("skip", None)])
        self.assertEqual(out["skipped"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_reconcile_prs_names_the_reread_stage_when_the_live_record_is_unreadable(self):
        # The live re-read is the guard that keeps a resumed waiter's pull request open, so its failure must be
        # contained per item and named 'reread': neither aborting the batch nor reaching the forge blind.
        waiter = self.parked_pending(42)
        from sofa import planning
        stale = [r for r in planning.rows(self.store, "--all") if r["id"] == waiter]
        real_issue = Store.issue

        def flaky(store_self, *args, **kwargs):
            if args and args[0] == waiter:
                raise StoreError("state file is unreadable")
            return real_issue(store_self, *args, **kwargs)

        forge = self.recorder_forge()
        with mock.patch.object(Store, "issue", flaky), \
                mock.patch.object(planning, "rows", return_value=stale):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [])
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("reread", None)])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_reconcile_prs_clears_when_the_forge_says_already_closed(self):
        # A sweep killed after a successful close but before the clearing write leaves 'commented' over an
        # already-closed pull request. Re-closing refuses; the forge's own answer turns that refusal into the
        # success it is, so the item clears instead of retrying stage 'close' on every run for ever.
        waiter = self.parked_pending(42)
        self.store.update(waiter, metadata={"sofa": {"pr_reconcile": "commented"}})
        forge = self.recorder_forge(fail_close=OSError("pull request is closed"), already_closed=True)
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[0] for c in forge.calls], ["close", "closed"])
        self.assertEqual(out, {"swept": [{"item": waiter, "pr": 42}], "skipped": [], "failed": []})
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_keeps_the_close_stage_when_the_forge_says_still_open(self):
        # Complement: the probe answered 'not closed', so the refusal stands. A real forge failure must never be
        # swallowed into a swept record, or the marker clears while the pull request stays open.
        waiter = self.parked_pending(42)
        self.store.update(waiter, metadata={"sofa": {"pr_reconcile": "commented"}})
        forge = self.recorder_forge(fail_close=OSError("forge 5xx"), already_closed=False)
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[0] for c in forge.calls], ["close", "closed"])
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("close", 42)])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")

    def test_reconcile_prs_cli_sweeps_through_the_real_forge_adapter(self):
        # The dispatch and the real REST adapter run here: only project_root's Git probe and the HTTP
        # transport are stubbed, so the endpoint, method, body, printed JSON report and exit code are
        # executed code.
        from sofa import project as project_module
        waiter = self.parked_pending(42)
        (self.repo / ".git").mkdir()
        seen = []

        def fake_command(repo, env, *args):
            if "--show-toplevel" in args:
                return str(self.repo.resolve())
            return f"{self.repo.resolve()}/.git\n{self.repo.resolve()}/.git"

        def fake_json(url, headers, body, timeout, **kwargs):
            seen.append((kwargs.get("method"), url, body))
            return {}, 200

        with mock.patch.object(project_module, "command", fake_command), \
                mock.patch.object(project_module, "_forge_auth",
                                  return_value=("https://api.github.com/repos/o/r", {"Authorization": "Bearer t"})), \
                mock.patch("sofa.gateway.local_json", fake_json), \
                mock.patch("sys.argv", ["sofa", "reconcile-prs", str(self.repo)]), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(project_module.main(), 0)
        self.assertIn(("POST", "https://api.github.com/repos/o/r/issues/42/comments",
                       {"body": "Sofa parked this pull request: not now"}), seen)
        self.assertIn(("PATCH", "https://api.github.com/repos/o/r/pulls/42",
                       {"state": "closed"}), seen)
        report = json.loads(out.getvalue())
        self.assertEqual(report, {"swept": [{"item": waiter, "pr": 42}], "skipped": [], "failed": []})
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_cli_reports_a_real_forge_failure_per_item(self):
        # A transport/refusal failure from the REST adapter lands in the per-item failed record
        # (stage 'comment') instead of escaping the sweep, and exit 1 tells the script.
        from sofa import project as project_module
        waiter = self.parked_pending(42)
        (self.repo / ".git").mkdir()

        def fake_command(repo, env, *args):
            if "--show-toplevel" in args:
                return str(self.repo.resolve())
            return f"{self.repo.resolve()}/.git\n{self.repo.resolve()}/.git"

        def failing_json(*args, **kwargs):
            raise OSError("forge down")

        with mock.patch.object(project_module, "command", fake_command), \
                mock.patch.object(project_module, "_forge_auth",
                                  return_value=("https://api.github.com/repos/o/r", {"Authorization": "Bearer t"})), \
                mock.patch("sofa.gateway.local_json", failing_json), \
                mock.patch("sys.argv", ["sofa", "reconcile-prs", str(self.repo)]), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(project_module.main(), 1)
        report = json.loads(out.getvalue())
        self.assertEqual([(f["item"], f["pr"], f["stage"]) for f in report["failed"]], [(waiter, 42, "comment")])
        self.assertEqual(report["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_apiforge_closed_reads_closed_and_merged_and_refuses_unreadable(self):
        # The real probe body executes here: GET /pulls/{number}, closed/merged states read true,
        # and an empty, non-object or string answer reads false so a real close refusal still stands
        # instead of silently clearing the marker.
        from sofa import project as project_module
        seen = []

        def fake_json(url, headers, body, timeout, **kwargs):
            seen.append((kwargs.get("method"), url))
            return {"state": "closed"}, {}

        with mock.patch.object(project_module, "_forge_auth",
                               return_value=("https://api.github.com/repos/o/r", {"Authorization": "Bearer t"})), \
                mock.patch("sofa.gateway.local_json", fake_json):
            self.assertTrue(project_module._ApiForge(self.repo, {}).closed(42))
        self.assertEqual(seen, [("GET", "https://api.github.com/repos/o/r/pulls/42")])

        for data, expected in (({"state": "closed"}, True), ({"merged": True}, True),
                               ({}, False), ([], False), ("CLOSED", False)):
            with mock.patch.object(project_module, "_forge_auth",
                                   return_value=("https://api.github.com/repos/o/r",
                                                 {"Authorization": "Bearer t"})), \
                    mock.patch("sofa.gateway.local_json",
                               lambda *a, _data=data, **k: (_data, {})):
                self.assertIs(project_module._ApiForge(self.repo, {}).closed(42), expected, data)

    def test_forge_closed_probe_contains_refusals(self):
        # _forge_closed wraps the adapter: a forge with no probe, or one whose probe raises a refusal
        # channel, reads false. Only the outer containment is pinned here; the adapter body is above.
        from sofa import project as project_module

        class Forge:
            def __init__(self, exc):
                self.exc = exc

            def closed(self, number):
                raise self.exc

        for exc in (OSError("down"), subprocess.CalledProcessError(1, ["git"]), Refused("no"), ValueError("bad")):
            self.assertFalse(project_module._forge_closed(Forge(exc), 42))
        self.assertFalse(project_module._forge_closed(object(), 42))

    def test_reconcile_prs_real_probe_absorbs_a_closed_refusal(self):
        # The recovery branch through the real adapter: a commented marker over an already-closed pull
        # request, the close PATCH refuses, the GET answer is closed, and the item clears and is swept.
        from sofa import project as project_module
        waiter = self.parked_pending(42)
        self.store.update(waiter, metadata={"sofa": {"pr_reconcile": "commented"}})
        seen = []

        def fake_json(url, headers, body, timeout, **kwargs):
            method = kwargs.get("method")
            seen.append((method, url, body))
            if method == "PATCH":
                raise OSError("already closed")
            if method == "GET":
                return {"state": "closed"}, {}
            return {}, {}

        with mock.patch.object(project_module, "_forge_auth",
                               return_value=("https://api.github.com/repos/o/r", {"Authorization": "Bearer t"})), \
                mock.patch("sofa.gateway.local_json", fake_json):
            out = reconcile_prs(self.repo, {}, forge=project_module._ApiForge(self.repo, {}))
        self.assertTrue(any(method == "GET" and url.endswith("/pulls/42")
                            for method, url, _body in seen))
        self.assertEqual(out, {"swept": [{"item": waiter, "pr": 42}], "skipped": [], "failed": []})
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_real_probe_keeps_the_close_failure_when_unreadable(self):
        # Complement: the probe answer is empty, so it reads false and the close refusal stands as
        # failed stage 'close' with the marker left at 'commented' for the next retry.
        from sofa import project as project_module
        waiter = self.parked_pending(42)
        self.store.update(waiter, metadata={"sofa": {"pr_reconcile": "commented"}})

        def fake_json(url, headers, body, timeout, **kwargs):
            if kwargs.get("method") == "PATCH":
                raise OSError("forge down")
            return {}, {}

        with mock.patch.object(project_module, "_forge_auth",
                               return_value=("https://api.github.com/repos/o/r", {"Authorization": "Bearer t"})), \
                mock.patch("sofa.gateway.local_json", fake_json):
            out = reconcile_prs(self.repo, {}, forge=project_module._ApiForge(self.repo, {}))
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("close", 42)])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")

    def test_reconcile_prs_clears_a_pending_marker_when_a_close_refuses_but_the_forge_is_closed(self):
        # The pending-state close-refusal arm executes: the comment landed and the marker moved to
        # 'commented', the close PATCH refuses because the pull request was merged out-of-band, and the
        # GET answer closes it so the next run does not re-comment and re-fail.
        from sofa import project as project_module
        waiter = self.parked_pending(42)
        seen = []

        def fake_json(url, headers, body, timeout, **kwargs):
            method = kwargs.get("method")
            seen.append((method, url, body))
            if method == "PATCH":
                raise OSError("already merged")
            if method == "GET":
                return {"state": "closed"}, {}
            return {}, {}

        with mock.patch.object(project_module, "_forge_auth",
                               return_value=("https://api.github.com/repos/o/r", {"Authorization": "Bearer t"})), \
                mock.patch("sofa.gateway.local_json", fake_json):
            out = reconcile_prs(self.repo, {}, forge=project_module._ApiForge(self.repo, {}))
        self.assertIn(("POST", "https://api.github.com/repos/o/r/issues/42/comments",
                       {"body": "Sofa parked this pull request: not now"}), seen)
        self.assertTrue(any(method == "GET" and url.endswith("/pulls/42")
                            for method, url, _body in seen))
        self.assertEqual(out, {"swept": [{"item": waiter, "pr": 42}], "skipped": [], "failed": []})
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_keeps_the_recovery_marker_when_a_pending_close_refuses(self):
        # A genuine close failure, not an already-closed answer: the pending path has already commented
        # and written 'commented', so the failure is named 'close' and the marker stays retryable
        # without posting the park reason a second time.
        waiter = self.parked_pending(42)
        forge = self.recorder_forge(fail_close=OSError("forge 5xx"))
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[:2] for c in forge.calls], [("comment", 42), ("close", 42)])
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("close", 42)])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")

    def test_reconcile_prs_reads_dict_shaped_pr_numbers(self):
        # _pr_number tolerates a dict shape: promote can record pr as {'number': N}, and older records
        # carry delivery.pr as the same dict. Both reach the forge as the integer number.
        direct, gate_id = self.parked_waiter(pr={"number": 42})
        decide(self.store, direct, gate_id, "denied", "operator", "not now")
        nested, gate_id = self.parked_waiter()
        decide(self.store, nested, gate_id, "denied", "operator", "not now")
        self.store.update(nested, metadata={"sofa": {"delivery": {"pr": {"number": 43}}}})

        forge = self.recorder_forge()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(sorted(r["pr"] for r in out["swept"]), [42, 43])
        self.assertEqual(sorted(c[1] for c in forge.calls if c[0] in ("comment", "close")), [42, 42, 43, 43])

    def test_reconcile_prs_skips_close_when_decide_lands_during_the_comment(self):
        # The per-item window the pre-close re-read exists for: the sweep passes its first live read,
        # posts the park reason, and while the comment is in flight the operator reopens and approves
        # the gate. The second read sees next_step='merge', clears the marker the sweep just wrote, and
        # never closes the pull request the gate approved.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")
        calls = []
        # Capture the case's store before the nested class: methods of a class body do not
        # see the test case's `self`, so self.store here raised AttributeError and the case
        # errored before its first assertion.
        store = self.store

        class Forge:
            def comment(self, number, body):
                calls.append(("comment", number))
                reopened = store.issue(waiter)
                reopened["metadata"]["sofa"]["next_step"] = "human-gate"
                open_decision(store, reopened, "run-2", "Approve the merge?",
                              {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
                persist(store, reopened, add=["sofa:waiting"])
                second = store.issue(waiter)["metadata"]["sofa"]["decision"]["id"]
                decide(store, waiter, second, "approved", "operator", "merge it")

            def close(self, number):
                calls.append(("close", number))

        out = reconcile_prs(self.repo, {}, forge=Forge())
        self.assertEqual(calls, [("comment", 42)])
        self.assertEqual(out["swept"], [])
        self.assertEqual([r["item"] for r in out["skipped"]], [waiter])
        after = self.store.issue(waiter)["metadata"]["sofa"]
        self.assertEqual(after["next_step"], "merge")
        self.assertNotIn("pr_reconcile", after)

    def test_reconcile_prs_rechecks_a_commented_waiter_before_the_retry_close(self):
        # The same pre-close guard on the commented-retry path: the first read sees 'commented', the
        # waiter is resumed before the next read, so the retry closes nothing and clears no newer marker.
        waiter = self.parked_pending(42)
        self.store.update(waiter, metadata={"sofa": {"pr_reconcile": "commented"}})
        real_issue = Store.issue
        calls = {"n": 0}

        def flaky(store_self, *args, **kwargs):
            result = real_issue(store_self, *args, **kwargs)
            if args and args[0] == waiter:
                calls["n"] += 1
                if calls["n"] == 2:
                    store_self.update(waiter, metadata={"sofa": {"next_step": "merge", "pr_reconcile": None}})
                    return real_issue(store_self, *args, **kwargs)
            return result

        forge = self.recorder_forge()
        with mock.patch.object(Store, "issue", flaky):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(forge.calls, [])
        self.assertEqual(out["swept"], [])
        self.assertEqual([r["item"] for r in out["skipped"]], [waiter])
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_names_the_reread_stage_when_the_internal_recheck_fails(self):
        # The pre-close re-read's own failure is contained and named 'reread'. The sweep's first live
        # read passed and nothing was commented or closed, so the marker stays retryable.
        waiter = self.parked_pending(42)
        self.store.update(waiter, metadata={"sofa": {"pr_reconcile": "commented"}})
        real_issue = Store.issue
        calls = {"n": 0}

        def flaky(store_self, *args, **kwargs):
            if args and args[0] == waiter:
                calls["n"] += 1
                if calls["n"] == 2:
                    raise StoreError("state file is unreadable")
            return real_issue(store_self, *args, **kwargs)

        forge = self.recorder_forge()
        with mock.patch.object(Store, "issue", flaky):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(forge.calls, [])
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("reread", 42)])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")

    def test_reconcile_prs_names_the_clear_stage_when_the_internal_clear_write_fails(self):
        # The pre-close re-read sees the waiter resumed while the comment was in flight, so the marker
        # the sweep just wrote is cleared, not the pull request closed. A refused internal clearing write
        # is named 'clear', the item is not swept, and the marker stays as the sweep wrote it.
        waiter = self.parked_pending(42)
        store = self.store
        real_update = Store.update

        def flaky(store_self, *args, **kwargs):
            marker = (kwargs.get("metadata") or {}).get("sofa") or {}
            if "pr_reconcile" in marker and marker["pr_reconcile"] is None:
                raise StoreError("store refused the clearing write")
            return real_update(store_self, *args, **kwargs)

        calls = []

        class Forge:
            def comment(self, number, body):
                calls.append(("comment", number))
                # The operator reopens and approves the gate while the comment is in flight.
                store.update(waiter, metadata={"sofa": {"next_step": "merge"}})

            def close(self, number):
                calls.append(("close", number))

        with mock.patch.object(Store, "update", flaky):
            out = reconcile_prs(self.repo, {}, forge=Forge())
        self.assertEqual(calls, [("comment", 42)])
        self.assertEqual([(f["stage"], f["pr"]) for f in out["failed"]], [("clear", 42)])
        self.assertEqual(out["skipped"], [])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")


class GateMetadataTests(unittest.TestCase):
    def test_question_kind_and_cited_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)

            cited_item = store.create(title="cited", description="w", issue_type="chore",
                                      metadata={"sofa": {}})
            cited_record = store.issue(cited_item["id"])
            open_decision(store, cited_record, "run-1",
                          "Read src/sofa/decisions.py:27 and src/sofa/report.py:285-290",
                          {"owner": "operator", "gate_seconds": 3600},
                          "ready-for-implementation", "worktree")
            cited = cited_record["metadata"]["sofa"]["decision"]
            self.assertEqual(cited.get("question_kind"), "source-inspection")
            self.assertEqual(cited.get("cited"),
                             ["src/sofa/decisions.py", "src/sofa/report.py"])

            scope_item = store.create(title="scope", description="w", issue_type="chore",
                                      metadata={"sofa": {}})
            scope_record = store.issue(scope_item["id"])
            open_decision(store, scope_record, "run-2", "Is this change in scope?",
                          {"owner": "operator", "gate_seconds": 3600},
                          "ready-for-implementation", "worktree")
            scope = scope_record["metadata"]["sofa"]["decision"]
            self.assertEqual(scope.get("question_kind"), "scope")
            self.assertEqual(scope.get("cited"), [])


if __name__ == "__main__":
    unittest.main()

    unittest.main()
