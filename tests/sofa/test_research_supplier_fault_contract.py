"""Criterion c1: a ledger fault behind issue_detail_suppliers.steps is reported.

The supplier docstring promises "A fault is not swallowed into a missing answer".
At the protection base, steps() catches a ledger.get fault and serves the
recorded run as {"run": ..., "step": None, "state": None}, so a transient fault
is indistinguishable from a run the ledger never held. The guard accepts the two
report forms the criterion allows: the read raises, or the answer carries the
shared {"error": ...} envelope step_log_tail already uses. It fails while the
fault is swallowed into an apparent unknown step/state, and passes once the
fault is reported, so the runner's differential proof pins the criterion.
"""

import unittest

from sofa.runner import issue_detail_suppliers


class FaultingLedger:
    """Every read faults: the backend failure the supplier seam must report."""

    def get(self, run_id):
        raise RuntimeError("ledger unavailable")


class BareStore:
    """The steps supplier needs no store surface."""


class SupplierLedgerFaultContract(unittest.TestCase):
    """A ledger fault on a recorded run is reported, never apparent absence."""

    def test_ledger_fault_on_steps_is_reported_not_served_as_unknown_state(self):
        item = {"id": "sofa-1",
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
        suppliers = issue_detail_suppliers(BareStore(), FaultingLedger(), item,
                                           "run-1")
        try:
            result = suppliers["steps"]()
        except Exception:
            return  # Raising the fault is a reported read failure.
        self.assertTrue(
            (isinstance(result, dict) and "error" in result)
            or (isinstance(result, list) and any(
                isinstance(row, dict) and "error" in row for row in result)),
            "a ledger fault was swallowed into an apparent unknown step/state "
            "instead of a reported failure: " + repr(result))
        self.assertNotEqual(
            result, [{"run": "run-1", "step": None, "state": None}],
            "the faulted run was served exactly as the swallowed unknown row")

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
