"""Regression sensor for the planning deferral cap in sofa.controller.recover_planning_attempt.

The test drives MAX_DEFERRALS transient refusals for one task and asserts that the last
one holds the task for inspection instead of charging a retry; it pins the label strings,
the notes wording and that no sofa:step: attempt label is written."""

import tempfile
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sofa.controller import recover_planning_attempt, request_in_flight
from diwan import Ledger, MODEL_UNAVAILABLE, PROJECT_ACTOR

PROCESS = 'fixture'
STEP = 'plan'
NAME = PROCESS + '.' + STEP
ITEM = 'issue-1'
ROUTE = {
    'provider': 'strata',
    'model': 'fixture-local',
    'version': 'test',
    'options': {},
    'input_usd_per_token': 0,
    'output_usd_per_token': 0,
    'max_output_tokens': 100,
}


def _pin():
    return {
        'item': ITEM,
        'family': 'fixture',
        'step': STEP,
        'routes': [ROUTE],
        'reserve_usd': 0,
        'tokens': 100,
        'iterations': 1,
        'claim_actor': PROJECT_ACTOR,
        'process': PROCESS,
    }


class FakeStore:
    def __init__(self):
        self.row = {
            'id': ITEM,
            'status': 'in_progress',
            'assignee': PROJECT_ACTOR,
            'labels': [],
            'notes': '',
        }

    def issue(self, iid):
        assert iid == ITEM
        return dict(self.row)

    def update(self, iid, *, add=(), remove=(), guard=None, set=None, metadata=None, priority=None):
        assert iid == ITEM
        for value in add:
            if value not in self.row['labels']:
                self.row['labels'].append(value)
        for value in remove:
            if value in self.row['labels']:
                self.row['labels'].remove(value)
        for key, value in (set or {}).items():
            self.row[key] = value
        return dict(self.row)


class DeferralCapTests(unittest.TestCase):
    def test_deferrals_do_not_hold_before_the_cap_and_replace_their_label(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        ledger = Ledger.create(repo / 'ledger.db', 1, 1)
        fake = FakeStore()
        steps = {NAME: {'queue': 'fixture'}}
        with ExitStack() as stack:
            stack.enter_context(patch('sofa.controller.state_dir', return_value=repo))
            stack.enter_context(patch('sofa.controller.ledger_path', return_value=repo / 'ledger.db'))
            stack.enter_context(patch('sofa.controller.activity'))
            stack.enter_context(patch('sofa.controller._store', lambda r: fake))
            for k in range(1, 7):
                with self.subTest(pass_number=k):
                    fake.row.update(status='in_progress', assignee=PROJECT_ACTOR)
                    run = ledger.admit([_pin()])
                    ledger.defer_local_attempt(run, '429 token-per-minute')
                    outcome, reason = recover_planning_attempt(
                        repo, {}, steps, active=(ITEM, NAME))
                    self.assertEqual(outcome, 'step.deferred')
                    self.assertTrue(reason.startswith(MODEL_UNAVAILABLE))
                    prefix = f'sofa:deferred:{NAME}:'
                    labels = [l for l in fake.row['labels'] if l.startswith(prefix)]
                    # At MAX_DEFERRALS the cap branch adds sofa:needs-inspection instead of another
                    # sofa:deferred label, and no attempt label (sofa:step:) is written.
                    if k < 6:
                        self.assertEqual(labels, [prefix + str(k)])
                        self.assertNotIn('sofa:needs-inspection', fake.row['labels'])
                        self.assertTrue(fake.row['notes'].endswith(
                            f'deferred {k}/6; no retry charged'))
                    else:
                        self.assertEqual(labels, [])
                        self.assertIn('sofa:needs-inspection', fake.row['labels'])
                        self.assertTrue(fake.row['notes'].endswith(
                            'held after 6 deferrals; no retry charged'))
                    self.assertFalse(
                        any(l.startswith('sofa:step:') for l in fake.row['labels']))


class RequestInFlightTests(unittest.TestCase):
    """A begun-but-unresolved request means the step abandoned it and the gateway may still be running it."""

    def _repo_ledger(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        return repo, Ledger.create(repo / "ledger.db", 1, 1)

    def test_a_pending_request_marks_only_its_own_item_in_flight(self):
        repo, ledger = self._repo_ledger()
        run = ledger.admit([_pin()])
        with patch("sofa.controller.ledger_path", return_value=repo / "ledger.db"):
            self.assertFalse(request_in_flight(repo, ITEM))
            request = ledger.begin_request(run, ROUTE, 60, 30)
            self.assertTrue(request_in_flight(repo, ITEM))            # begun, not settled: still running
            self.assertFalse(request_in_flight(repo, "issue-other"))  # a different item is unaffected
            ledger.not_sent(request)                                   # a clean refusal (429) finished it
            self.assertFalse(request_in_flight(repo, ITEM))

    def test_a_settled_request_is_not_in_flight(self):
        repo, ledger = self._repo_ledger()
        run = ledger.admit([_pin()])
        with patch("sofa.controller.ledger_path", return_value=repo / "ledger.db"):
            request = ledger.begin_request(run, ROUTE, 60, 30)
            ledger.settle(request, "receipt-x", ROUTE, 1, 1)          # settled: the request finished
            self.assertFalse(request_in_flight(repo, ITEM))


class FinishHoldsOnInFlightTests(unittest.TestCase):
    """finish() holds a single-slot model when the step abandoned a request, so the retry cannot collide."""

    def _controller(self, held):
        from sofa import controller as ctl
        controller = ctl.Controller.__new__(ctl.Controller)
        controller.repo = Path("/tmp/unused")
        controller.env = {}
        controller.steps = {NAME: {"queue": "fixture", "model": "strata"}}
        controller.workers = {ITEM: object()}
        controller.lock = threading.Lock()
        controller.error = None
        controller.unavailable = {}
        controller.defer_model = lambda model, reason, *, hold=False: held.update(model=model, hold=hold)
        return ctl, controller

    def _run(self, in_flight):
        held = {}
        ctl, controller = self._controller(held)
        with ExitStack() as stack:
            stack.enter_context(patch.object(ctl, "recover_planning_attempt", return_value=None))
            stack.enter_context(patch.object(ctl, "request_in_flight", return_value=in_flight))
            stack.enter_context(patch.object(ctl, "record"))
            stack.enter_context(patch.object(ctl, "activity"))
            worker = SimpleNamespace(info={"step": NAME, "issue": ITEM, "model": "strata",
                                           "step_log": "/tmp/log"})
            controller.finish(worker, f"Sofa step {NAME} exited 1")
        return held

    def test_an_abandoned_request_holds_the_model_through_the_route_timeout(self):
        self.assertTrue(self._run(in_flight=True).get("hold"))

    def test_a_clean_failure_does_not_hold(self):
        self.assertFalse(self._run(in_flight=False).get("hold"))


if __name__ == '__main__':
    unittest.main()
