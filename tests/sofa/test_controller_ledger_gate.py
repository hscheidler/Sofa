"""A paused or blocked ledger is a 'stop dispatching' state, not a controller fault: the scheduler must skip
claiming and recover on its own, rather than latching `error` until a relaunch (which wedged the factory)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Ledger, PROJECT_ACTOR
from sofa import controller


class FakeLedger:
    def __init__(self, *, cleared=False, paused=None, unsettled=(), retire_fails=()):
        self._cleared, self._paused = cleared, paused
        self._unsettled = list(unsettled)
        self._retire_fails = set(retire_fails)
        self.retired = []

    def clear_reconciled_pause(self):
        return self._cleared

    def paused_reason(self):
        return self._paused

    def unsettled_reservations(self):
        return self._unsettled

    def retire_local_attempt(self, run, reason):
        if run in self._retire_fails:
            raise controller.Refused("cannot retire this attempt")
        self.retired.append(run)


def new_controller(workers=None):
    # ledger_gate only needs repo/error/last_blocker/workers.
    c = controller.Controller.__new__(controller.Controller)
    c.repo, c.error, c.last_blocker, c.workers = Path("/repo"), None, None, workers or {}
    return c


class ReleaseProbeStore:
    """The store seam ledger_gate's release path reads after a retirement.

    A fake ledger has no store behind it and the check sandbox gives the fixture
    /repo no writable one, so the seam is probed here: a row that is not
    in_progress under this controller's actor is a clean no-op release, and the
    ledger assertions above stay the only sensors.
    """

    def issue(self, item):
        return {"status": "open"}


def run_gate(ledger, c):
    with patch.object(controller, "Ledger", lambda path: ledger), \
            patch.object(controller, "state_dir", lambda repo: Path("/state")), \
            patch.object(controller, "_store", lambda repo: ReleaseProbeStore()):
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

    def test_a_workerless_unsettled_reservation_is_retired(self):
        # A step that died between begin_request and settle leaves a pending request on a reserved run; with no
        # live worker it can never settle, so the controller retires it instead of letting the pause wedge.
        events = []
        ledger = FakeLedger(paused="unreconciled provider request",
                            unsettled=[{"id": "run-1", "item": "sofa-1"}])
        with patch.object(controller, "activity", lambda event, **fields: events.append(event)):
            run_gate(ledger, new_controller())
        self.assertEqual(ledger.retired, ["run-1"])
        self.assertIn("step.reservation_reconciled", events)

    def test_a_reservation_with_a_live_worker_is_left_alone(self):
        ledger = FakeLedger(paused="unreconciled provider request",
                            unsettled=[{"id": "run-1", "item": "sofa-1"}])
        with patch.object(controller, "activity", lambda event, **fields: None):
            run_gate(ledger, new_controller(workers={"sofa-1": object()}))
        self.assertEqual(ledger.retired, [])

    def test_a_retirement_that_the_ledger_refuses_is_skipped(self):
        ledger = FakeLedger(paused="unreconciled provider request",
                            unsettled=[{"id": "run-1", "item": "sofa-1"}, {"id": "run-2", "item": "sofa-2"}],
                            retire_fails={"run-1"})
        with patch.object(controller, "activity", lambda event, **fields: None):
            run_gate(ledger, new_controller())
        self.assertEqual(ledger.retired, ["run-2"])


class RealLedgerGateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'ledger.sqlite'
        self.ledger = Ledger.create(self.path, 2, 2)
        self.addCleanup(self.ledger.close)

    def reserve(self, item, route, ceiling=0):
        pin = {'item': item, 'family': item, 'step': 'implement', 'routes': [route],
               'reserve_usd': ceiling, 'tokens': 2500, 'iterations': 2,
               'claim_actor': PROJECT_ACTOR, 'process': 'implement', 'version': 'fixture'}
        run = self.ledger.admit([pin])
        self.ledger.begin_request(run, route, 4, 4)
        return run

    def gate(self, workers):
        c = controller.Controller.__new__(controller.Controller)
        c.repo, c.error, c.last_blocker, c.workers = self.root, None, None, workers
        events = []
        with (
            patch.object(controller, 'ledger_path', return_value=self.path),
            patch.object(controller, '_store', lambda repo: ReleaseProbeStore()),
            patch.object(controller, 'provider_for', lambda *args, **kwargs: 'fixture'),
            patch.object(controller, 'activity', lambda event, **fields: events.append((event, fields))),
        ):
            allowed = c.ledger_gate()
        return allowed, events

    def entry(self, events, run):
        for event, fields in events:
            if event in ('ledger.blocked', 'ledger.supervision'):
                for entry in fields.get('runs', []):
                    if entry.get('run') == run:
                        self.assertEqual(set(entry), {'run', 'item', 'step', 'worker', 'pending_age_s'})
                        return entry
        self.fail('no liveness runs entry for ' + run)

    def test_reserved_run_reports_worker_gone_or_live_with_pending_age(self):
        route = {'provider': 'strata', 'model': 'local', 'version': 'fixture', 'options': {},
                 'input_usd_per_token': 0, 'output_usd_per_token': 0, 'max_output_tokens': 100}
        gone = self.reserve('sofa-gone', route)
        self.ledger.pause('unreconciled provider request')
        _allowed, events = self.gate({})
        entry = self.entry(events, gone)
        self.assertEqual((entry['item'], entry['step'], entry['worker']),
                         ('sofa-gone', 'implement', 'gone'))
        self.assertGreaterEqual(entry['pending_age_s'], 0)

        live = self.reserve('sofa-live', route)
        self.ledger.pause('unreconciled provider request')
        allowed, events = self.gate({'sofa-live': object()})
        self.assertFalse(allowed)
        entry = self.entry(events, live)
        self.assertEqual((entry['item'], entry['step'], entry['worker']),
                         ('sofa-live', 'implement', 'live'))
        self.assertGreaterEqual(entry['pending_age_s'], 0)
        self.assertEqual(self.ledger.get(live)['state'], 'reserved')
        self.assertEqual(self.ledger.usage(live)[0]['state'], 'pending')


class SupervisionGateTests(unittest.TestCase):
    def test_supervision_emits_once_per_distinct_worker_gone_set(self):
        first = {'id': 'run-1', 'item': 'sofa-1',
                 'pin': json.dumps({'item': 'sofa-1', 'family': 'f', 'step': 'implement'})}
        second = {'id': 'run-2', 'item': 'sofa-2',
                  'pin': json.dumps({'item': 'sofa-2', 'family': 'f', 'step': 'implement'})}
        ledger = FakeLedger(paused='unreconciled provider request', unsettled=[first],
                            retire_fails={'run-1', 'run-2'})
        c = new_controller()
        events = []
        with patch.object(controller, 'activity', lambda event, **fields: events.append((event, fields))):
            run_gate(ledger, c)
            run_gate(ledger, c)
            ledger._unsettled.append(second)
            run_gate(ledger, c)
        reports = [fields for event, fields in events if event == 'ledger.supervision']
        self.assertEqual(len(reports), 2)
        self.assertEqual({row['run'] for row in reports[0]['runs']}, {'run-1'})
        self.assertEqual({row['run'] for row in reports[1]['runs']}, {'run-1', 'run-2'})
        for fields in reports:
            for row in fields['runs']:
                self.assertEqual(row['worker'], 'gone')


if __name__ == "__main__":
    unittest.main()
