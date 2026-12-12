"""Regression sensor for the planning deferral cap in sofa.controller.recover_planning_attempt.

The test drives MAX_DEFERRALS transient refusals for one task and asserts that the last
one holds the task for inspection instead of charging a retry; it pins the label strings,
the notes wording and that no sofa:step: attempt label is written."""

import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from sofa.controller import recover_planning_attempt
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


if __name__ == '__main__':
    unittest.main()
