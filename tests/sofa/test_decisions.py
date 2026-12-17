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


if __name__ == "__main__":
    unittest.main()
