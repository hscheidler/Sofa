"""Acceptance guards for the one-action inbox answer delegating to decide.

The answer path resolves a gate id to its waiter and delegates to decide
(`decide` in src/sofa/decisions.py) byte-unchanged: owner, actor, answer, at and the
metadata.sofa.decisions history are written exactly as a direct decide call,
and decide keeps the only authorization rule. The answer path samples the clock
once and passes that instant to decide, so its own pre-check and decide's expiry
comparison cannot disagree.
"""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from diwan import Refused
from sofa.decisions import answer, decide, open_decision, tick
from sofa.storage import Store

OWNER = "operator"
POLICY = {"owner": OWNER, "gate_seconds": 3600}


class InboxAnswerTests(unittest.TestCase):
    """Criteria C2 and C3 of task sofa-ef18a0fb01660909b7d97c903fa1aa70."""

    def _store(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Store(Path(tmp.name))

    def _waiting(self, store, *, gate_seconds=3600):
        policy = dict(POLICY, gate_seconds=gate_seconds)
        item = store.create(title="Gated task", issue_type="task",
                            metadata={"sofa": {}})
        open_decision(store, item, "run-1", "Approve the change?", policy,
                      "ready-for-implementation", "worktree")
        store.update(item["id"], metadata={"sofa": dict(item["metadata"]["sofa"])},
                     add=["sofa:waiting"])
        waiter = store.issue(item["id"])
        return waiter["id"], waiter["metadata"]["sofa"]["decision"]["id"]

    def test_inbox_answer_records_actor_and_time(self):
        store = self._store()
        waiter, gate = self._waiting(store)
        record = answer(store, gate, "approved", OWNER, "Approved: proceed")
        self.assertEqual(record["state"], "approved")
        self.assertEqual(record["actor"], OWNER)
        self.assertEqual(record["answer"], "Approved: proceed")
        datetime.fromisoformat(record["at"])
        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["decision"], record)
        self.assertEqual(after["metadata"]["sofa"]["decisions"], [record])
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "worktree")
        self.assertEqual(after["metadata"]["sofa"]["operator_answer"],
                         "Approved: proceed")
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(store.issue(gate)["status"], "closed")
        self.assertEqual(store.issue(gate)["close_reason"], "Approved: proceed")
        other, other_gate = self._waiting(store)
        decide(store, other, other_gate, "approved", OWNER, "Approved: proceed")
        direct = store.issue(other)["metadata"]["sofa"]["decision"]
        skip = ("id", "deadline", "at")
        self.assertEqual({k: v for k, v in record.items() if k not in skip},
                         {k: v for k, v in direct.items() if k not in skip})
        self.assertEqual(store.issue(other)["metadata"]["sofa"]["decisions"],
                         [direct])
        self.assertEqual(store.issue(other_gate)["status"], "closed")

    def test_inbox_keeps_owner_and_expiry_rules(self):
        store = self._store()
        waiter, gate = self._waiting(store)
        with self.assertRaises(Refused):
            answer(store, gate, "approved", "intruder", "Trying the gate")
        self._unchanged(store, waiter, gate)
        late, late_gate = self._waiting(store, gate_seconds=0)
        with self.assertRaises(Refused):
            answer(store, late_gate, "approved", OWNER, "Approved: too late")
        self._unchanged(store, late, late_gate)

    def test_inbox_refuses_a_gate_it_cannot_resolve(self):
        store = self._store()
        plain = store.create(title="Not a gate", issue_type="task",
                             metadata={"sofa": {}})
        with self.assertRaises(Refused):
            answer(store, plain["id"], "approved", OWNER, "Approved: wrong item")
        waiter, gate = self._waiting(store)
        bare = store.manual_gate(waiter, "Bare gate")
        with self.assertRaises(Refused):
            answer(store, bare["id"], "approved", OWNER, "Approved: no waiter")
        other, other_gate = self._waiting(store)
        held = store.issue(gate)["metadata"]["sofa"]
        store.update(gate, metadata={"sofa": dict(held, waiter=other)})
        with self.assertRaises(Refused):
            answer(store, gate, "approved", OWNER, "Approved: wrong waiter")
        self._unchanged(store, other, other_gate)

    def test_inbox_refuses_a_malformed_decision_record(self):
        store = self._store()
        cases = (
            ({"deadline": "2999-01-01T00:00:00+00:00"},
             "decision record has no state"),
            ({"state": "waiting", "deadline": "not-a-timestamp"},
             "decision deadline is not a timestamp"),
            ({"state": "waiting"}, "waiting decision has no deadline"),
            ({"state": "waiting", "deadline": "2999-01-01T00:00:00"},
             "decision deadline is not a timezone-aware timestamp"),
        )
        for record, reason in cases:
            waiter = store.create(title="Malformed decision", issue_type="task",
                                  metadata={"sofa": {}})
            gate = store.manual_gate(waiter["id"], "Malformed gate: " + reason)
            store.update(gate["id"], metadata={"sofa": {"waiter": waiter["id"]}})
            store.update(waiter["id"],
                         metadata={"sofa": {"decision": dict(record, id=gate["id"])}})
            with self.assertRaisesRegex(Refused, reason):
                answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
            self.assertNotIn("decisions", store.issue(waiter["id"])["metadata"]["sofa"])
            self.assertEqual(store.issue(gate["id"])["status"], "open")
        # A truthy non-mapping under metadata.sofa.decision survives the `or {}` fallbacks; it must
        # still be a named refusal, not an AttributeError out of the lookup.
        waiter = store.create(title="Malformed decision", issue_type="task",
                              metadata={"sofa": {}})
        gate = store.manual_gate(waiter["id"], "Malformed gate: wrong decision type")
        store.update(gate["id"], metadata={"sofa": {"waiter": waiter["id"]}})
        store.update(waiter["id"], metadata={"sofa": {"decision": "not-a-record"}})
        with self.assertRaisesRegex(Refused, "decision record is not a mapping"):
            answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
        self.assertNotIn("decisions", store.issue(waiter["id"])["metadata"]["sofa"])
        self.assertEqual(store.issue(gate["id"])["status"], "open")
        # The same rule covers every hop of the lookup, not just the decision value: a truthy
        # non-mapping under the gate's or the waiter's metadata.sofa is a named refusal too.
        waiter = store.create(title="Malformed decision", issue_type="task",
                              metadata={"sofa": {}})
        gate = store.manual_gate(waiter["id"], "Malformed gate: gate sofa")
        store.update(gate["id"], metadata={"sofa": "not-a-mapping"})
        with self.assertRaisesRegex(Refused, "gate metadata.sofa is not a mapping"):
            answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
        self.assertEqual(store.issue(gate["id"])["status"], "open")
        waiter = store.create(title="Malformed decision", issue_type="task",
                              metadata={"sofa": {}})
        gate = store.manual_gate(waiter["id"], "Malformed gate: waiter sofa")
        store.update(gate["id"], metadata={"sofa": {"waiter": waiter["id"]}})
        store.update(waiter["id"], metadata={"sofa": "not-a-mapping"})
        with self.assertRaisesRegex(Refused, "waiter metadata.sofa is not a mapping"):
            answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
        self.assertEqual(store.issue(waiter["id"])["metadata"]["sofa"], "not-a-mapping")
        self.assertEqual(store.issue(gate["id"])["status"], "open")

    def test_reminder_and_escalation_are_additive(self):
        """Criterion C4: additive, once-only, legacy-preserving gate fields.

        The test does not choose reminder count or escalation timing: it pins
        that absent fields keep the computed deadline, that a due reminder is
        recorded once at metadata.sofa.reminder without expiring before the
        deadline, and that escalation reassigns the owner only once the
        configured point has passed, recording who and when.
        """
        store = self._store()
        # Legacy leg: a gate opened without remind_at/escalate_to expires and
        # parks exactly as today, including the notification record.
        waiter, gate = self._waiting(store)
        record = store.issue(waiter)["metadata"]["sofa"]["decision"]
        deadline = datetime.fromisoformat(record["deadline"])
        created = datetime.fromisoformat(store.issue(waiter)["created_at"])
        self.assertEqual(
            deadline,
            created + timedelta(seconds=POLICY["gate_seconds"]),
            "absent fields must keep the computed deadline",
        )
        self.assertIsNone(record.get("remind_at"))
        self.assertIsNone(record.get("escalate_to"))
        self.assertIsNone(record.get("escalated_at"))
        results = tick(store, now=deadline + timedelta(hours=1))
        self.assertEqual(len(results), 1)
        parked = store.issue(waiter)["metadata"]["sofa"]["decision"]
        self.assertEqual(parked["state"], "expired")
        self.assertEqual(parked["actor"], "sofa-deadline")
        self.assertEqual(parked["answer"], "Decision deadline elapsed")
        notification = store.issue(waiter)["metadata"]["sofa"]["notification"]
        self.assertEqual(notification["recipient"], OWNER)
        self.assertEqual(notification["gate"], gate)
        self.assertEqual(notification["reason"], "Decision deadline elapsed")
        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "parked")
        self.assertIn("sofa:q-failed-work", after["labels"])
        self.assertIn("sofa:notify", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(store.issue(gate)["status"], "closed")
        self.assertNotIn("reminder", after["metadata"]["sofa"])
        # Reminder leg: a gate carrying remind_at before the deadline records
        # the reminder once and does not expire before the deadline.
        reminded, reminded_gate = self._waiting(store)
        rrecord = store.issue(reminded)["metadata"]["sofa"]["decision"]
        rdeadline = datetime.fromisoformat(rrecord["deadline"])
        remind_at = (rdeadline - timedelta(minutes=30)).isoformat()
        record_sofa = store.issue(reminded)["metadata"]["sofa"]
        store.update(reminded, metadata={"sofa": dict(
            record_sofa,
            decision=dict(rrecord, remind_at=remind_at, escalate_to="reviewer"),
        )})
        early = (rdeadline - timedelta(hours=1)).astimezone(timezone.utc)
        self.assertEqual(tick(store, now=early), [])
        early_sofa = store.issue(reminded)["metadata"]["sofa"]
        self.assertNotIn("reminder", early_sofa)
        self.assertEqual(early_sofa["decision"]["state"], "waiting")
        self.assertEqual(early_sofa["decision"]["owner"], OWNER)
        self.assertIsNone(early_sofa["decision"].get("escalated_at"))
        self.assertIn("sofa:waiting", store.issue(reminded)["labels"])
        middle = (rdeadline - timedelta(minutes=15)).astimezone(timezone.utc)
        self.assertEqual(tick(store, now=middle), [])
        mid_sofa = store.issue(reminded)["metadata"]["sofa"]
        self.assertIn("reminder", mid_sofa)
        self.assertEqual(mid_sofa["decision"]["state"], "waiting")
        self.assertEqual(mid_sofa["decision"]["deadline"], rrecord["deadline"])
        self.assertIn("sofa:waiting", store.issue(reminded)["labels"])
        self.assertEqual(store.issue(reminded_gate)["status"], "open")
        # Once-only: a second due pass must not duplicate the reminder.
        tick(store, now=(rdeadline - timedelta(minutes=5)).astimezone(timezone.utc))
        again = store.issue(reminded)["metadata"]["sofa"]
        self.assertEqual(again["reminder"], mid_sofa["reminder"])
        self.assertEqual(again["decision"]["state"], "waiting")
        # Escalation leg: past the configured point the owner is reassigned to
        # the named operator and the record carries who and when.
        tick(store, now=rdeadline + timedelta(hours=1))
        escalated = store.issue(reminded)["metadata"]["sofa"]["decision"]
        self.assertEqual(escalated["owner"], "reviewer")
        escalated_at = datetime.fromisoformat(escalated["escalated_at"])
        self.assertIsNotNone(escalated_at.utcoffset())
        self.assertIn("reminder", store.issue(reminded)["metadata"]["sofa"])

    def _unchanged(self, store, waiter, gate):
        held = store.issue(waiter)
        self.assertEqual(held["metadata"]["sofa"]["decision"]["state"], "waiting")
        self.assertNotIn("decisions", held["metadata"]["sofa"])
        self.assertIn("sofa:waiting", held["labels"])
        self.assertEqual(store.issue(gate)["status"], "open")
