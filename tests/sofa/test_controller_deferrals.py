"""Regression sensor for the planning deferral path in sofa.controller.recover_planning_attempt.

A deferral is the provider/gateway being unavailable, never the item's fault: the item keeps its place in the
queue, its deferral counter advances by one, and it is never held for inspection. The test drives several
transient refusals for one task and pins the label string, the notes wording, and that no sofa:step: attempt
label is written."""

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
    def test_a_deferral_never_holds_and_replaces_its_label(self):
        # A deferral is the provider/gateway being unavailable, never the item's fault, so it must not hold the
        # item for inspection however many times it recurs; the item keeps its place in the queue (paced by the
        # model backoff) and only its deferral counter advances. A rate-limit on the shared key is provider-side
        # too, so it is no exception.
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
            for k in range(1, 9):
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
                    self.assertEqual(labels, [prefix + str(k)])
                    self.assertNotIn('sofa:needs-inspection', fake.row['labels'])
                    self.assertTrue(fake.row['notes'].endswith(
                        f'deferred {k}; no retry charged'))
                    self.assertFalse(
                        any(l.startswith('sofa:step:') for l in fake.row['labels']))

    def test_a_provider_outage_does_not_hold_the_item(self):
        # A routing 404 / upstream 5xx is the provider being unavailable, not the item: however long it lasts
        # it must keep deferring (paced by the model backoff) instead of holding the item for inspection.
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
                # A 404 is a provider configuration fault: fail fast at the controller with an alarm,
                # release the item without charging a retry.
                self.assertEqual(outcome, 'step.provider_fault')
                self.assertTrue(reason.startswith(MODEL_UNAVAILABLE))
        self.assertNotIn('sofa:needs-inspection', fake.row['labels'])
        self.assertEqual([l for l in fake.row['labels'] if l.startswith('sofa:deferred:')],
                         [f'sofa:deferred:{NAME}:8'])
        self.assertTrue(fake.row['notes'].endswith('deferred 8; no retry charged'))

    def test_a_reserved_run_refused_by_a_paused_pool_defers_on_transcript_evidence(self):
        # A step that reserved its run and settled its earlier requests, then hit a pool paused under it by
        # another run's unreconciled request, must defer: its final worker error is a pre-inference refusal and
        # it has no request pending, so nothing is unaccounted and the item is not at fault. Before this the
        # `run is None` guard skipped the transcript for a run-backed step, so it charged a retry.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        ledger = Ledger.create(repo / 'ledger.db', 1, 1)
        ledger.admit([_pin()])  # the run is reserved; its earlier requests have settled (none pending)
        ledger.pause('unreconciled provider request')
        fake = FakeStore()
        steps = {NAME: {'queue': 'fixture'}}
        log = repo / 'step.jsonl'
        log.write_text(json.dumps({'event': 'worker.error',
                                   'error': 'Refused: run not admitted or project paused'}) + "\n",
                       encoding='utf-8')
        with ExitStack() as stack:
            stack.enter_context(patch('sofa.controller.state_dir', return_value=repo))
            stack.enter_context(patch('sofa.controller.ledger_path', return_value=repo / 'ledger.db'))
            stack.enter_context(patch('sofa.controller.activity'))
            stack.enter_context(patch('sofa.controller._store', lambda r: fake))
            outcome, reason = recover_planning_attempt(repo, {}, steps, active=(ITEM, NAME), step_log=str(log))
        self.assertEqual(outcome, 'step.deferred')
        self.assertIn('run not admitted or project paused', reason)
        self.assertEqual([l for l in fake.row['labels'] if l.startswith('sofa:deferred:')],
                         [f'sofa:deferred:{NAME}:1'])
        self.assertNotIn('sofa:needs-inspection', fake.row['labels'])
        self.assertNotIn('attempt 1/', fake.row['notes'])

    def test_a_timeout_with_a_pending_request_defers_instead_of_charging_a_retry(self):
        # A provider call that times out leaves its request pending and the pool paused as unreconciled. The
        # worker's transcript says TimeoutError: timed out - a provider-side transient. It must defer without
        # charging the item a retry, while the pending request is retired as interrupted and the pause clears.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        ledger = Ledger.create(repo / 'ledger.db', 1, 1)
        run = ledger.admit([_pin()])
        ledger.begin_request(run, ROUTE, 10, 10)
        ledger.pause('unreconciled provider request')
        fake = FakeStore()
        steps = {NAME: {'queue': 'fixture'}}
        log = repo / 'step.jsonl'
        log.write_text(json.dumps({'event': 'worker.error', 'error': 'TimeoutError: timed out'}) + "\n",
                       encoding='utf-8')
        with ExitStack() as stack:
            stack.enter_context(patch('sofa.controller.state_dir', return_value=repo))
            stack.enter_context(patch('sofa.controller.ledger_path', return_value=repo / 'ledger.db'))
            stack.enter_context(patch('sofa.controller.activity'))
            stack.enter_context(patch('sofa.controller._store', lambda r: fake))
            outcome, reason = recover_planning_attempt(repo, {}, steps, active=(ITEM, NAME), step_log=str(log))
        self.assertEqual(outcome, 'step.deferred')
        self.assertIn('timed out', reason)
        self.assertEqual([l for l in fake.row['labels'] if l.startswith('sofa:deferred:')],
                         [f'sofa:deferred:{NAME}:1'])
        self.assertFalse(any(l.startswith('sofa:retry:') for l in fake.row['labels']))
        self.assertNotIn('attempt 1/', fake.row['notes'])
        self.assertIn('no retry charged', fake.row['notes'])
        self.assertEqual(ledger.get(run)['state'], 'failed')
        self.assertEqual(ledger.usage(run)[0]['state'], 'interrupted')
        self.assertIsNone(ledger.paused_reason())


class DeferralReasonLabelTests(unittest.TestCase):
    """The stored deferral reason names its model, exactly once, and status renders it unchanged.

    The ledger re-read at :869 feeds an already-labelled reason back through defer_model, so labelling must be
    idempotent: a second deferral of the same refusal must not grow a second 'strata: ' prefix. The status
    render site stays untouched: it keeps '%s (retry in %ds)' and drops expired entries.
    """

    def _controller(self):
        from sofa import controller as ctl
        controller = ctl.Controller.__new__(ctl.Controller)
        controller.repo = Path("/tmp/unused")
        controller.env = {"SOFA_CONTROLLER_LOG": "/tmp/controller.log",
                          "SOFA_STEP_LOG_DIR": "/tmp/steps"}
        controller.started = time.monotonic()
        controller.steps = {}
        controller.workers = {}
        controller.lock = threading.Lock()
        controller.draining = False
        controller.error = None
        controller.unavailable = {}
        controller.defer_backoff = {}
        return ctl, controller

    def test_a_deferred_reason_is_labelled_once_and_status_names_the_model(self):
        ctl, controller = self._controller()
        reason = "gateway rate-limited the request (HTTP 429); no inference"
        with ExitStack() as stack:
            stack.enter_context(patch.object(
                ctl, "Ledger", lambda path: SimpleNamespace(exhaust_model=lambda *a: None)))
            stack.enter_context(patch.object(ctl, "ledger_path", return_value="/tmp/x"))
            stack.enter_context(patch.object(ctl, "activity"))
            controller.defer_model("strata", reason)
            stored = controller.unavailable["strata"][1]
            self.assertTrue(stored.startswith("strata: "), stored)
            self.assertEqual(stored.count("strata: "), 1, stored)
            # An already-labelled reason (the ledger re-read path) must not grow a second prefix.
            controller.defer_model("strata", stored)
            stored = controller.unavailable["strata"][1]
            self.assertEqual(stored.count("strata: "), 1, stored)
            with patch.object(ctl, "activity"):
                rendered = controller.status()["unavailable_models"]
        self.assertRegex(
            rendered["strata"],
            r"^strata: gateway rate-limited the request \(HTTP 429\); no inference \(retry in \d+s\)$")


class DeferralReasonHelperTests(unittest.TestCase):
    """The pure helper is the one place the model label is added, so it must add it exactly once."""

    def test_the_helper_labels_once_and_keeps_a_model_less_reason_unchanged(self):
        from sofa.controller import deferral_reason
        reason = "gateway rate-limited the request (HTTP 429); no inference"
        self.assertEqual(deferral_reason("strata", reason), "strata: " + reason)
        # The ledger re-read feeds a labelled reason back in; a second prefix would render 'strata: strata:'.
        self.assertEqual(deferral_reason("strata", "strata: " + reason), "strata: " + reason)
        self.assertEqual(deferral_reason(None, reason), reason)
        self.assertEqual(deferral_reason("", reason), reason)


class StatusRenderTests(unittest.TestCase):
    """The status render contract for deferred models.

    Each value keeps the '%s (retry in %ds)' shape and names its model; an expired deferral is dropped from
    unavailable_models, and the key itself is absent when nothing is deferred. The live entry is produced by
    defer_model itself, so a deferral that stops naming its model fails here and not only in a hand-seeded map.
    """

    def _controller(self, unavailable):
        from sofa import controller as ctl
        controller = ctl.Controller.__new__(ctl.Controller)
        controller.repo = Path("/tmp/unused")
        controller.env = {"SOFA_CONTROLLER_LOG": "/tmp/controller.log",
                          "SOFA_STEP_LOG_DIR": "/tmp/steps"}
        controller.started = time.monotonic()
        controller.steps = {}
        controller.workers = {}
        controller.lock = threading.Lock()
        controller.draining = False
        controller.error = None
        controller.unavailable = dict(unavailable)
        # defer_model reads the per-model backoff map, so the render tests need it too.
        controller.defer_backoff = {}
        return ctl, controller

    def _defer(self, ctl, controller, reason="gateway rate-limited the request (HTTP 429); no inference"):
        # Drive the real defer_model: the rendered value must come from the same labelling the ledger stores.
        with ExitStack() as stack:
            stack.enter_context(patch.object(
                ctl, "Ledger", lambda path: SimpleNamespace(exhaust_model=lambda *a: None)))
            stack.enter_context(patch.object(ctl, "ledger_path", return_value="/tmp/x"))
            stack.enter_context(patch.object(ctl, "activity"))
            controller.defer_model("strata", reason)

    def test_the_unavailable_models_render_contract_is_unchanged(self):
        # Sensor for criterion C2: the value names its model, keeps the '(retry in Ns)' suffix, and an expired
        # deferral disappears while a live one stays.
        ctl, controller = self._controller({})
        self._defer(ctl, controller)
        controller.unavailable["stale"] = (time.monotonic() - 1, "stale: an expired refusal")
        with patch.object(ctl, "activity"):
            rendered = controller.status()["unavailable_models"]
        self.assertEqual(set(rendered), {"strata"})
        self.assertNotIn("stale", rendered)
        self.assertRegex(rendered["strata"],
                         r"^strata: gateway rate-limited the request \(HTTP 429\); "
                         r"no inference \(retry in \d+s\)$")

    def test_an_expired_deferral_is_dropped_and_an_empty_map_omits_the_key(self):
        # No deferral at all means no unavailable_models key: an idle controller must not render an empty map
        # as if a model were blocked, and a deferral whose wait elapsed must leave the map too.
        ctl, controller = self._controller({})
        with patch.object(ctl, "activity"):
            self.assertNotIn("unavailable_models", controller.status())
        self._defer(ctl, controller)
        reason = controller.unavailable["strata"][1]
        controller.unavailable["strata"] = (time.monotonic() - 1, reason)
        with patch.object(ctl, "activity"):
            self.assertNotIn("unavailable_models", controller.status())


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
        # Sensor for criterion C5: the ladder itself is a promised boundary of the deferral change.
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

    def test_a_model_less_deferral_does_not_pause_the_controller(self):
        # A compute step (the forge merge) deferred by a transient refusal has no model to defer; it must retry
        # on the next claim without latching the controller unhealthy (which stalled dispatch for minutes).
        deferred = []
        ctl, controller = self._controller(deferred)
        with ExitStack() as stack:
            stack.enter_context(patch.object(ctl, "recover_planning_attempt",
                                             return_value=("step.deferred",
                                                           "Refused: forge merge is temporarily unavailable")))
            stack.enter_context(patch.object(ctl, "record"))
            stack.enter_context(patch.object(ctl, "activity"))
            controller.finish(SimpleNamespace(info={"step": NAME, "issue": ITEM, "model": None,
                                                    "step_log": "/tmp/log"}),
                              "Sofa step validate-and-merge.merge exited 1")
        self.assertEqual(deferred, [])
        self.assertIsNone(controller.error)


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

    def test_a_non_dict_response_body_does_not_crash_the_carry(self):
        # A transcript can carry a string (not a dict) on a provider.response; research_carry must not raise, or
        # it crashes `sofa launch`'s recovery, which reads every in-flight step log.
        item = {"id": ITEM, "status": "in_progress", "metadata": {"sofa": {}}}
        run = {"pin": json.dumps({"step_log": self._log(
            json.dumps({"event": "provider.response", "body": "not-a-dict"}))})}
        self.assertEqual(self._call(item, run, None), [])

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
