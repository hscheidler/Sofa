"""Criterion c1: supplier backend faults raise, never read as absence.

The read, gates, links and steps suppliers let a store or ledger fault
propagate, so research.read_issue answers its documented read-failure text
instead of reporting an unknown step and state or an absent issue. At the
protection base, steps() caught a ledger.get fault and served the recorded run
as {"run": ..., "step": None, "state": None}, so a transient fault was
indistinguishable from a run the ledger never held. A run the ledger no longer
holds is still reported with unknown step and state. The existing
tests/sofa/test_research_issue_detail.py pins read_issue's answer for these
faults; these tests pin the supplier seam.
"""

import json
import tempfile
import unittest

from sofa.research import read_issue as read_issue_reader
from sofa.runner import issue_detail_suppliers


class FaultingLedger:
    """Every read faults: the backend failure the supplier seam must report."""

    def get(self, run_id):
        raise RuntimeError("ledger unavailable")


class BareStore:
    """The steps supplier needs no store surface."""


class SupplierLedgerFaultContract(unittest.TestCase):
    """A ledger fault on a recorded run is reported, never apparent absence."""

    def test_ledger_fault_on_steps_raises_not_unknown_state(self):
        item = {"id": "sofa-1",
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
        suppliers = issue_detail_suppliers(BareStore(), FaultingLedger(), item,
                                           "run-1")
        with self.assertRaisesRegex(RuntimeError, "ledger unavailable"):
            suppliers["steps"]()

    def test_ledger_fault_on_steps_is_reported_as_issue_read_failed(self):
        class Store:
            def issue(self, issue_id):
                return {"id": issue_id, "title": "t", "status": "open",
                        "labels": [], "type": "task", "links": []}

            def gates_for(self, issue_id):
                return []

        item = {"id": "sofa-1",
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
        suppliers = issue_detail_suppliers(Store(), FaultingLedger(), item,
                                           "run-1")
        answer, then_answer = read_issue_reader(
            suppliers, {"name": "read_issue",
                         "arguments": json.dumps({"id": "sofa-1",
                                                   "then_answer": True})})
        self.assertEqual(answer, {"error": "issue read failed"})
        self.assertTrue(then_answer)

    def test_healthy_ledger_still_serves_recorded_run_with_step_and_state(self):
        class Ledger:
            def get(self, run_id):
                return {"state": "done", "pin": '{"step": "implement"}'}

        item = {"id": "sofa-1",
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
        suppliers = issue_detail_suppliers(BareStore(), Ledger(), item, "run-1")
        self.assertEqual(
            suppliers["steps"](),
            [{"run": "run-1", "step": "implement", "state": "done"}])

    def test_ledger_fault_on_owned_step_log_reports_unavailable_envelope(self):
        item = {"id": "sofa-1",
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
        suppliers = issue_detail_suppliers(BareStore(), FaultingLedger(), item,
                                           "run-1", step_log="/tmp/run-1.log")
        self.assertEqual(suppliers["step_log"]("run-1"),
                         {"error": "log unavailable"})

    def test_store_fault_on_issue_read_raises(self):
        class FaultingStore:
            def issue(self, issue_id):
                raise RuntimeError("store unavailable")

        item = {"id": "sofa-1", "metadata": {"sofa": {}}}
        suppliers = issue_detail_suppliers(FaultingStore(), FaultingLedger(), item,
                                           "run-1")
        with self.assertRaisesRegex(RuntimeError, "store unavailable"):
            suppliers["issue"]("sofa-1")

    def test_store_fault_on_gates_raises(self):
        class FaultingGatesStore:
            def gates_for(self, issue_id):
                raise RuntimeError("gates unavailable")

        item = {"id": "sofa-1", "metadata": {"sofa": {}}}
        suppliers = issue_detail_suppliers(FaultingGatesStore(), FaultingLedger(), item,
                                           "run-1")
        with self.assertRaisesRegex(RuntimeError, "gates unavailable"):
            suppliers["gates"]("sofa-1")

    def test_store_fault_on_links_raises(self):
        class FaultingStore:
            def issue(self, issue_id):
                raise RuntimeError("store unavailable")

        item = {"id": "sofa-1", "metadata": {"sofa": {}}}
        suppliers = issue_detail_suppliers(FaultingStore(), FaultingLedger(), item,
                                           "run-1")
        with self.assertRaisesRegex(RuntimeError, "store unavailable"):
            suppliers["links"]("sofa-1")

    def test_step_log_file_fault_other_than_absent_propagates(self):
        class Ledger:
            def get(self, run_id):
                return {"state": "done", "pin": '{"step": "implement"}'}

        item = {"id": "sofa-1",
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
        with tempfile.TemporaryDirectory() as directory:
            suppliers = issue_detail_suppliers(BareStore(), Ledger(), item,
                                               "run-1", step_log=directory)
            with self.assertRaises(IsADirectoryError):
                suppliers["step_log"]("run-1")
