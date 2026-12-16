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
from datetime import datetime
from pathlib import Path

from diwan import Refused
from sofa.decisions import answer, decide, open_decision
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

    def _unchanged(self, store, waiter, gate):
        held = store.issue(waiter)
        self.assertEqual(held["metadata"]["sofa"]["decision"]["state"], "waiting")
        self.assertNotIn("decisions", held["metadata"]["sofa"])
        self.assertIn("sofa:waiting", held["labels"])
        self.assertEqual(store.issue(gate)["status"], "open")
