"""Boundary guards for the decision/native-gate pair audit.

The full stale-pair repair and audit-field assertions are deferred to the implement
step. This module pins the boundaries that must stay true before and after it:
a conforming waiting human-gate pair is clean, and a disagreeing pair is still
reported with the existing audit text.
"""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from diwan import Ledger
from sofa import recovery as recovery_module
from sofa.candidate_checks import REF
from sofa.decisions import open_decision, tick
from sofa.planning import persist
from sofa.recovery import Recovery
from sofa.storage import Store

POLICY = {"owner": "operator", "gate_seconds": 3600}
REVISION = "a" * 40
DISAGREEMENT = "decision and native gate disagree"


class DecisionPairAuditBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = Store(self.root)
        self.ledger = Ledger.create(self.root / "ledger.db", 1, 2)
        with self.ledger.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS deliveries(item TEXT PRIMARY KEY,base TEXT,head TEXT UNIQUE,"
                "repo TEXT,state TEXT,evidence TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS corrections(item TEXT)")
        (self.root / "origin.json").write_text(
            json.dumps({"ref": REF, "base": REVISION}), encoding="utf-8")
        worker = SimpleNamespace(ledger=self.ledger, store=self.store, state=self.root,
                                  actor="sofa-delivery")
        self.recovery = Recovery(worker, stall_seconds=5)

    def tearDown(self):
        self.tmp.cleanup()

    def waiting_waiter(self):
        created = self.store.create(title="Gated task", issue_type="task",
                                     metadata={"sofa": {}})
        item = self.store.issue(created["id"])
        open_decision(self.store, item, "run-1", "Approve?", POLICY,
                       "internal-issues", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]
        return created["id"], gate_id

    def inspect(self):
        with patch.object(recovery_module, "git", return_value=REVISION):
            return self.recovery.inspect()

    def assert_disagreement_message(self, waiter, gate, next_step="human-gate"):
        issues = self.inspect()
        self.assertEqual(len(issues), 1, issues)
        issue_id, message = issues[0]
        self.assertEqual(issue_id, waiter)
        self.assertTrue(message.startswith(DISAGREEMENT), message)
        for expected in (
                f"waiter={waiter}",
                f"decision={gate}",
                f"gate={gate}",
                "decision.state=waiting",
                "gate.status=closed",
                f"next_step={next_step}"):
            self.assertIn(expected, message)

    def test_conforming_pair_is_clean_and_disagreement_names_all_ids(self):
        waiter, gate = self.waiting_waiter()
        self.assertEqual(self.inspect(), [], f"conforming pair for {waiter} must stay clean")
        self.store.resolve_gate(gate, "approved outside the decision protocol")
        self.assert_disagreement_message(waiter, gate)

    def test_closing_gated_waiter_unwinds_pair_and_stale_pair_names_ids(self):
        waiter, gate = self.waiting_waiter()
        self.store.close(waiter, reason="superseded: plan revised")
        closed = self.store.issue(waiter)
        self.assertNotIn("sofa:waiting", closed.get("labels", []))
        self.assertEqual(closed["metadata"]["sofa"]["decision"]["state"], "superseded")
        self.assertEqual(closed["metadata"]["sofa"]["decision"]["actor"], "sofa-close")
        self.assertEqual(self.store.issue(gate)["status"], "closed")
        stale, stale_gate = self.waiting_waiter()
        self.store.resolve_gate(stale_gate, "approved outside the decision protocol")
        self.assert_disagreement_message(stale, stale_gate)

    def test_tick_repairs_waiter_that_left_human_gate_and_stale_pair_names_ids(self):
        waiter, gate = self.waiting_waiter()
        advanced = self.store.issue(waiter)
        advanced["metadata"]["sofa"]["next_step"] = "define-done"
        persist(self.store, advanced, add=["sofa:waiting"])
        results = tick(self.store)
        self.assertEqual([r["id"] for r in results], [waiter])
        repaired = self.store.issue(waiter)
        self.assertEqual(repaired["metadata"]["sofa"]["decision"]["state"], "superseded")
        self.assertEqual(self.store.issue(gate)["status"], "closed")
        self.assertNotIn("sofa:waiting", repaired.get("labels", []))
        stale, stale_gate = self.waiting_waiter()
        self.store.resolve_gate(stale_gate, "approved outside the decision protocol")
        self.assert_disagreement_message(stale, stale_gate)

    def test_conforming_human_gate_pair_reports_no_issue(self):
        waiter, _gate = self.waiting_waiter()

        issues = self.inspect()

        self.assertEqual(issues, [], f"conforming pair for {waiter} must stay clean")

    def test_disagreeing_decision_pair_is_reported_with_existing_message(self):
        waiter, gate = self.waiting_waiter()
        self.store.resolve_gate(gate, "approved outside the decision protocol")

        issues = self.inspect()

        self.assertEqual(len(issues), 1)
        issue_id, message = issues[0]
        self.assertEqual(issue_id, waiter)
        self.assertTrue(message.startswith(DISAGREEMENT), message)
        for expected in (
                f"waiter={waiter}",
                f"decision={gate}",
                f"gate={gate}",
                "decision.state=waiting",
                "gate.status=closed",
                "next_step=human-gate"):
            self.assertIn(expected, message)
