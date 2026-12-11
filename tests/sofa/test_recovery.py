import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from tests.sofa.planning_conformance import StepResults
from sofa.candidate_checks import file_hash
from sofa.delivery import Delivery
from sofa.gateway import BudgetExceeded, CredentialsExpired, LiteLLM
from diwan import Ledger, Refused, report
from sofa.recovery import Operation, Recovery, audit_check, current_operation
from test_runner import FREE, PRIMARY, answer, pin


class RecoveryEvidence(unittest.TestCase):
    def test_gateway_forbidden_budget_is_not_a_credential_repair(self):
        gateway = LiteLLM("http://127.0.0.1:8080", "fixture", None, {"local": ("alias", FREE)}, 1)
        for code, body, refusal in ((403, b'{"error":{"type":"budget_exceeded"}}', BudgetExceeded),
                                    (401, b"Access denied", CredentialsExpired)):
            error = HTTPError(gateway.origin, code, "refused", {}, io.BytesIO(body))
            with self.subTest(code=code), patch("sofa.gateway.local_json", side_effect=error), self.assertRaises(refusal):
                gateway.infer("request", FREE, [], 1)

    def test_settled_turn_without_usable_output_cannot_be_dispatched_again(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = Ledger.create(Path(tmp)/"ledger.db", 1, 2)
            gateway = StepResults()
            gateway.output = {"incomplete": True}
            bundle = dict(routes=[FREE], tokens=4096, iterations=1, skill_version="fixture", prompt="fixture", timeout=5)
            worker = Delivery(tmp, ledger, Mock(), {"implement": bundle}, gateway=gateway, traces=gateway,
                              transport=gateway.transport, select_route=lambda *_: FREE)
            ctl = Recovery(worker, stall_seconds=5)
            op = current_operation.set(Operation(ctl, "lost-output"))
            task = {"id": "task", "metadata": {"sofa": {"parent": "plan", "delivery": {
                "base": "a"*40, "head": "a"*40, "round": 0}}}}
            try:
                with self.assertRaisesRegex(Refused, "lacks a durable result"):
                    worker.model("implement", task, {})
                with self.assertRaisesRegex(Refused, "already has an active run"):
                    worker.model("implement", task, {})
            finally:
                current_operation.reset(op)
            with ledger.transaction() as db:
                self.assertEqual([tuple(r) for r in db.execute(
                    "SELECT r.state,q.state FROM runs r JOIN requests q ON r.id=q.run")], [("reserved", "settled")])

    def test_coordinator_replay_fences_other_admission(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = Ledger.create(Path(tmp)/"ledger.db", 1, 2)
            store = Mock()
            store.issue.return_value = {"assignee": "worker", "status": "in_progress", "metadata": {"sofa": {"next_step": "check-build",
                "delivery": {"head": "a"*40, "round": 0, "version": "v"}}}}
            control = Recovery(SimpleNamespace(ledger=ledger, store=store, actor="worker"), stall_seconds=1)
            store.issue.return_value["assignee"] = "other"
            with self.assertRaisesRegex(Refused, "owned claim"):
                control.submit("task", "ack")
            store.issue.return_value["assignee"] = "worker"
            control.submit("task", "ack")
            self.assertEqual(control.submit("task", "ack"), "ack")
            with self.assertRaisesRegex(Refused, "conflicting"):
                control.submit("different", "ack")
            with self.assertRaisesRegex(Refused, "owns Chufu slot"):
                ledger.admit([pin("dedupe", item="elsewhere")])
            with ledger.transaction() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0], 0)

    def test_recovery_holds_fence_both_new_and_existing_authority(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / "ledger.db"
            ledger = Ledger.create(path, .12, .21)
            run = ledger.admit([pin()])
            req = ledger.begin_request(run, PRIMARY, 60, 30)
            ledger.settle(req, req, PRIMARY, 60, 30)
            ledger.hold("restore", {"point": "p0"})
            ledger.hold("capacity", {"resource": "disk"})
            reopened = Ledger(path)
            with self.assertRaisesRegex(Refused, "recovery hold"):
                reopened.begin_request(run, PRIMARY, 1, 1)
            reopened.complete(run, answer())
            reopened.published(run)
            reopened.unhold("capacity", "owner")
            with self.assertRaisesRegex(Refused, "restore"):
                reopened.admit([pin(ceiling=.01)])
            before = report(path)["pool"]
            reopened.unhold("restore", "owner")
            self.assertEqual(report(path)["pool"], before)
            with self.assertRaisesRegex(Refused, "budget-exhausted"):
                reopened.admit([pin(ceiling=.1)])

    def test_reject_check_with_changed_or_missing_raw_evidence(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            log = Path(tmp) / "configure.log"
            log.write_bytes(b"failed\n")
            check = dict(phase="merge", directory=tmp, revision="a"*40, complete=True, passed=False,
                         checks=[dict(name="configure", exit=1)], files_sha256={log.name: file_hash(log)})
            audit_check(check, "a"*40, "merge")
            with self.assertRaisesRegex(Refused, "revision"):
                audit_check(check, "b"*40, "merge")
            log.write_bytes(b"replacement\n")
            with self.assertRaisesRegex(Refused, "evidence changed"):
                audit_check(check, "a"*40, "merge")
            log.unlink()
            with self.assertRaisesRegex(Refused, "evidence changed"):
                audit_check(check, "a"*40, "merge")
