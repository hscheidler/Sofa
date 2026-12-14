"""`sofa status` must not report a self-clearing ledger pause as a planner fault.

The live `planner` health read `ok: false` with "inspect planning ledger: unreconciled provider request" every
time a request timed out. That pause is what `ledger_gate` clears on its own (it retires every worker-less
reservation, then clears the pause once nothing is pending), so while the controller runs it is a wait, not a
fault. `planner_blocker` is the single decision of whether there is anything wrong to name.
"""

import unittest

from sofa.controller import RECONCILED_PAUSE, planner_blocker


def blocker(**kw):
    kw.setdefault("paused", None)
    kw.setdefault("hold", None)
    kw.setdefault("reservation", [])
    kw.setdefault("current", {"active_steps": []})
    kw.setdefault("pending", [])
    return planner_blocker(**kw)


class PlannerBlockerTests(unittest.TestCase):
    def test_a_quiet_ledger_names_no_fault(self):
        self.assertFalse(blocker())

    def test_a_self_clearing_pause_with_live_requests_is_not_a_fault(self):
        # The reconciling pause, every pending request owned by an active step: the controller will clear it,
        # so the planner health stays ok and only annotates the pause.
        self.assertFalse(blocker(
            paused=RECONCILED_PAUSE,
            current={"active_steps": [{"issue": "sofa-1"}, {"issue": "sofa-2"}]},
            pending=["sofa-1", "sofa-2"]))

    def test_a_pending_request_on_an_inactive_step_is_still_a_fault(self):
        # A pending request whose item is not one of the controller's active steps is a reservation the
        # reconciler has not cleared: the spend is unknown and the pause is a genuine wedge.
        self.assertEqual(
            blocker(paused=RECONCILED_PAUSE,
                    current={"active_steps": [{"issue": "sofa-1"}]},
                    pending=["sofa-1", "sofa-orphan"]),
            RECONCILED_PAUSE)

    def test_the_pause_is_a_fault_when_no_controller_runs(self):
        # A stopped controller cannot reconcile anything by itself.
        self.assertEqual(blocker(paused=RECONCILED_PAUSE, current=None, pending=["sofa-1"]), RECONCILED_PAUSE)

    def test_a_pause_the_controller_does_not_reconcile_is_always_named(self):
        # budget-exhausted and the identity-quarantine pause are not self-clearing: they must surface whatever
        # the pending requests are.
        self.assertEqual(
            blocker(paused="budget-exhausted",
                    current={"active_steps": [{"issue": "sofa-1"}]},
                    pending=["sofa-1"]),
            "budget-exhausted")

    def test_an_operator_hold_is_named(self):
        self.assertEqual(blocker(hold="hold-key", current={"active_steps": []}), "hold-key")

    def test_an_orphaned_reservation_names_a_fault_for_a_stopped_controller(self):
        self.assertTrue(blocker(reservation=["sofa-1"], current=None))


if __name__ == "__main__":
    unittest.main()
