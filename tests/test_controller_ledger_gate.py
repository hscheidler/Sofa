"""A paused or blocked ledger is a 'stop dispatching' state, not a controller fault: the scheduler must skip
claiming and recover on its own, rather than latching `error` until a relaunch (which wedged the factory)."""

import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller


class FakeLedger:
    def __init__(self, *, cleared=False, paused=None):
        self._cleared, self._paused = cleared, paused

    def clear_reconciled_pause(self):
        return self._cleared

    def paused_reason(self):
        return self._paused


def new_controller():
    c = controller.Controller.__new__(controller.Controller)   # ledger_gate only needs repo/error/last_blocker
    c.repo, c.error, c.last_blocker = Path("/repo"), None, None
    return c


def run_gate(ledger, c):
    with patch.object(controller, "Ledger", lambda path: ledger), \
            patch.object(controller, "state_dir", lambda repo: Path("/state")):
        return c.ledger_gate()


class LedgerGateTests(unittest.TestCase):
    def gate(self, **kw):
        events = []
        ledger, c = FakeLedger(**kw), new_controller()
        with patch.object(controller, "activity", lambda event, **fields: events.append(event)):
            allowed = run_gate(ledger, c)
        return allowed, events, c

    def test_an_unpaused_ledger_allows_dispatch(self):
        allowed, events, _ = self.gate()
        self.assertTrue(allowed)
        self.assertEqual(events, [])

    def test_a_reconciled_pause_is_cleared_and_dispatch_continues(self):
        allowed, events, _ = self.gate(cleared=True)
        self.assertTrue(allowed)
        self.assertIn("ledger.recovered", events)

    def test_a_paused_ledger_skips_dispatch_without_setting_error(self):
        allowed, events, c = self.gate(paused="budget-exhausted")
        self.assertFalse(allowed)                 # skip this poll...
        self.assertIsNone(c.error)                # ...but do not wedge the controller
        self.assertEqual(c.last_blocker, "budget-exhausted")
        self.assertIn("ledger.blocked", events)

    def test_the_blocker_is_logged_once_not_every_poll(self):
        events = []
        c = new_controller()
        with patch.object(controller, "activity", lambda event, **fields: events.append(event)):
            run_gate(FakeLedger(paused="unreconciled provider request"), c)
            run_gate(FakeLedger(paused="unreconciled provider request"), c)
        self.assertEqual(events.count("ledger.blocked"), 1)


if __name__ == "__main__":
    unittest.main()
