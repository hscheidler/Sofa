"""Regression sensor for the planning deferral cap in sofa.controller.recover_planning_attempt.

The test drives MAX_DEFERRALS transient refusals for one task and asserts that the last
one holds the task for inspection instead of charging a retry; it pins the label strings,
the notes wording and that no sofa:step: attempt label is written."""

import json
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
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

    def test_a_provider_outage_does_not_hold_the_item(self):
        # A routing 404 / upstream 5xx is the provider being unavailable, not the item: however long it lasts
        # it must keep deferring (paced by the model backoff) instead of holding healthy items for inspection
        # and accumulating a deferral count. Only a rate-limit refusal is bounded.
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
            for _ in range(8):
                fake.row.update(status='in_progress', assignee=PROJECT_ACTOR)
                run = ledger.admit([_pin()])
                ledger.defer_local_attempt(run, 'gateway refused the request before inference: HTTP 404')
                outcome, reason = recover_planning_attempt(repo, {}, steps, active=(ITEM, NAME))
                self.assertEqual(outcome, 'step.deferred')
                self.assertTrue(reason.startswith(MODEL_UNAVAILABLE))
        self.assertNotIn('sofa:needs-inspection', fake.row['labels'])
        self.assertFalse(any(l.startswith('sofa:deferred:') for l in fake.row['labels']))
        self.assertTrue(fake.row['notes'].endswith(
            'deferred (provider unavailable; not counted against the item); no retry charged'))


class DeferBackoffTests(unittest.TestCase):
    """A refused (429) request grows its wait so a lingering request's single slot is not hammered."""

    def _controller(self):
        from sofa import controller as ctl
        controller = ctl.Controller.__new__(ctl.Controller)
        controller.repo = Path("/tmp/unused")
        controller.lock = threading.Lock()
        controller.unavailable = {}
        controller.defer_backoff = {}
        return ctl, controller

    def test_the_wait_doubles_from_a_minute_and_caps(self):
        ctl, controller = self._controller()
        seen = []
        with ExitStack() as stack:
            stack.enter_context(patch.object(
                ctl, "Ledger", lambda path: SimpleNamespace(exhaust_model=lambda *a: None)))
            stack.enter_context(patch.object(ctl, "ledger_path", return_value="/tmp/x"))
            stack.enter_context(patch.object(ctl, "activity"))
            for _ in range(6):
                controller.defer_model("strata", "gateway rate-limited the request (HTTP 429); no inference")
                seen.append(int(controller.unavailable["strata"][0] - time.monotonic()) + 1)
        self.assertEqual(seen, [60, 120, 240, 300, 300, 300])   # doubles to the cap and stays there


class FinishProbeTests(unittest.TestCase):
    """finish() does not pre-hold the model: the gateway's own 429 is the busy probe."""

    def _controller(self, deferred):
        from sofa import controller as ctl
        controller = ctl.Controller.__new__(ctl.Controller)
        controller.repo = Path("/tmp/unused")
        controller.env = {}
        controller.steps = {NAME: {"queue": "fixture", "model": "strata"}}
        controller.workers = {ITEM: object()}
        controller.lock = threading.Lock()
        controller.error = None
        controller.unavailable = {}
        controller.defer_backoff = {"strata": 240}
        controller.defer_model = lambda model, reason: deferred.append(model)
        return ctl, controller

    def _finish(self, controller, ctl, failure):
        with ExitStack() as stack:
            stack.enter_context(patch.object(ctl, "recover_planning_attempt",
                                             return_value=None if failure is None else ("step.failed", failure)))
            stack.enter_context(patch.object(ctl, "record"))
            stack.enter_context(patch.object(ctl, "activity"))
            controller.finish(SimpleNamespace(info={"step": NAME, "issue": ITEM, "model": "strata",
                                                    "step_log": "/tmp/log"}), failure)

    def test_a_failed_step_is_probed_not_pre_held(self):
        deferred = []
        ctl, controller = self._controller(deferred)
        self._finish(controller, ctl, f"Sofa step {NAME} exited 1")
        self.assertEqual(deferred, [])                       # no guessed hold; the retry takes the gateway's 429
        self.assertEqual(controller.defer_backoff, {"strata": 240})  # a refusal keeps the growing wait

    def test_a_completed_step_resets_the_backoff(self):
        deferred = []
        ctl, controller = self._controller(deferred)
        self._finish(controller, ctl, None)
        self.assertEqual(controller.defer_backoff, {})


class RememberResearchCarryTests(unittest.TestCase):
    """A killed or failed research attempt's evidence is carried from its step log onto the item."""

    def _log(self, *lines):
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        handle.write("\n".join(lines) + "\n")
        handle.close()
        return handle.name

    @staticmethod
    def _tool_log():
        call = {"id": "a", "type": "function",
                "function": {"name": "inspect_source", "arguments": json.dumps({"command": "git log"})}}
        response = {"event": "provider.response",
                    "body": {"choices": [{"message": {"tool_calls": [call]}}]}}
        result = {"event": "tool.result", "tool_call_id": "a", "body": {"output": "HEAD"}}
        return [json.dumps(response), json.dumps(result)]

    def _call(self, item, run, log):
        from sofa import controller as ctl
        updates = []

        def update(iid, **kwargs):
            updates.append((iid, kwargs))

        with patch.object(ctl, "_store", lambda repo: SimpleNamespace(update=update)):
            ctl.remember_research(Path("/tmp/unused"), item, run)
        return updates

    def test_it_persists_the_step_log_digest_for_an_owned_item(self):
        item = {"id": ITEM, "status": "in_progress", "metadata": {"sofa": {}}}
        run = {"pin": json.dumps({"step_log": self._log(*self._tool_log())})}
        updates = self._call(item, run, None)
        self.assertEqual(updates[0][0], ITEM)
        self.assertIn("`git log` -> HEAD", updates[0][1]["metadata"]["sofa"]["research_carry"])

    def test_a_released_item_is_left_alone(self):
        item = {"id": ITEM, "status": "open", "metadata": {"sofa": {}}}
        run = {"pin": json.dumps({"step_log": self._log(*self._tool_log())})}
        self.assertEqual(self._call(item, run, None), [])

    def test_a_step_with_no_tool_results_is_a_noop(self):
        item = {"id": ITEM, "status": "in_progress", "metadata": {"sofa": {}}}
        run = {"pin": json.dumps({"step_log": self._log(json.dumps({"event": "provider.request"}))})}
        self.assertEqual(self._call(item, run, None), [])


if __name__ == '__main__':
    unittest.main()
