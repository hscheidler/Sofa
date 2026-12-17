"""Guards for the controller deadline alarm (C10) and its null-timeout disable (C11).

do not edit: this file encodes C10 and C11.
"""

import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from sofa import controller, runner
from sofa.controller import Controller, Worker
from sofa.delivery import DELIVERY_CONTRACTS
from sofa.operator import duration
from sofa.runner import stall_seconds


class _FakeLedger:
    """Only the ledger seams ledger_gate() and sofa_remaining() reach."""

    def __init__(self, *args, **kwargs):
        pass

    def clear_reconciled_pause(self):
        return False

    def paused_reason(self):
        return None

    def remaining(self):
        return (0.0, 100.0)


class _FakeStore:
    """A ready probe and a record scan; `fail` makes both raise as an unreadable store would."""

    def __init__(self, ready=(), records=(), fail=False):
        self._ready = list(ready)
        self._records = list(records)
        self._fail = fail

    def records(self):
        return list(self._records)

    def ready_from(self, records, labels=None, exclude=None, type=None, step=None):
        if self._fail:
            raise OSError("store unreadable")
        return list(self._ready)

    def ready(self, **kwargs):
        if self._fail:
            raise OSError("store unreadable")
        return list(self._ready)


def _raiser(exc):
    def raise_it(*args, **kwargs):
        raise exc
    return raise_it


MISSING = object()


def _bundle_settings(stall=MISSING):
    """Operator settings shaped for one delivery bundle; `stall` stays absent unless the caller supplies it."""
    settings = {"budget_classes": {"minimal": {"tokens": 1 << 20, "usd": 0.0}},
                "strata_model": "local-test", "copilot_variants": {}, "host_limits": {},
                "step_timeout": "1m", "gate_timeout": "1m", "recent_closed_window": "1m",
                "diagnostic_task_limit": 0}
    if stall is not MISSING:
        settings["stall_timeout"] = stall
    return settings


def _bundle(settings):
    """The bundle one delivery step ships, so its `stall_seconds` value is the one a worker receives."""
    step = sorted(DELIVERY_CONTRACTS)[0]
    profile = {"processes": [{"name": "implement", "in": "ready-for-implementation", "graph": step, "out": None},
                             {"name": "internal-intake", "in": "separate-defects",
                              "graph": "separate-defects -> dedupe -> classify", "out_by_class": {}}],
               "steps": {step: {"skill": "test-skill", "cost": "s"}, "verify-quality": {"checklist": []}},
               "step_defaults": {"retry": {"delays": ["1m"]}}, "review_skills": [], "common_activities": (),
               "source": {}, "classification": {"dispositions": ["assessed"], "report_ranks": {}}}
    vocab = {"bands": [{"name": "s", "budget_class": "minimal", "max_iterations": 4}], "levels": []}
    with mock.patch("sofa.profile.load_yaml", lambda text: vocab):
        return runner.bundle_for_step(settings, profile, {"Skills/test-skill/SKILL.md": "digest"},
                                      "v", lambda name: "text", "implement", step, None)


def _worker(issue, started_at):
    info = {"step": "implement", "issue": issue, "started_at": started_at, "step_log": "/tmp/" + issue + ".log",
            "model": None, "mechanism": "compute"}
    return Worker(info, time.monotonic() + 3600, [])


def _controller(settings, *, workers=(), last_progress=None):
    """A Controller with every attribute advance() reads, built without __init__ (no live profile or store)."""
    c = Controller.__new__(Controller)
    c.repo = Path("/tmp/sofa-deadline-test")
    c.env = {}
    c.steps = {}
    c.started = time.monotonic()
    c.workers = {w.info["issue"]: w for w in workers}
    c.unavailable = {}
    c.pool_models = set()
    c.daily_requests = {}
    c.max_workers = 1
    c.classifier_max = 0
    c.last_slot = None
    c.error = None
    c.draining = False
    c.idle = False
    c.ready_empty = None
    c.poll_at = 0
    c.store_at = time.monotonic() + 10**6
    c.remediate_at = None
    c.last_blocker = None
    c.awake_at = time.monotonic() + 10**6
    c.cursor_at = time.monotonic() + 10**6
    c.decisions_at = time.monotonic() + 10**6
    c.awake = []
    c.force = False
    c.lock = threading.Lock()
    c.waiters = []
    c.listener = None
    c.budget_at = time.monotonic() + 10**6
    c.budget_remaining = None
    c.budget_previous = None
    c.budget_blocked = False
    c.budget_diverged = False
    c.defer_backoff = {}
    c.deadline_alarmed = False
    c.deadline_gap_noted = False
    c.last_progress_at = time.time() if last_progress is None else last_progress
    return c


@contextmanager
def _seams(settings, store, events):
    with mock.patch.object(controller, "load_workflow", lambda *a, **k: (settings, {}, True)), \
            mock.patch.object(controller, "_store", lambda *a, **k: store), \
            mock.patch.object(controller, "activity", lambda *a, **k: events.append((a, k))), \
            mock.patch.object(controller, "Ledger", _FakeLedger), \
            mock.patch.object(controller, "ledger_path", lambda *a, **k: Path("/tmp/sofa-deadline-test.sqlite")):
        yield


class DeadlineAlarmTest(unittest.TestCase):
    def _raised(self, events, kind="deadline"):
        return [fields for args, fields in events
                if args and args[0] == "alarm.raised" and fields.get("kind") == kind]

    def test_missed_deadline_alarm_uses_stall_timeout(self):
        settings = {"stall_timeout": "90s"}
        stale = time.time() - 3600
        worker = _worker("sofa-1", stale)
        c = _controller(settings, workers=[worker], last_progress=stale)
        events = []
        with _seams(settings, _FakeStore(ready=[{"id": "sofa-2"}]), events):
            c.advance()
            self.assertEqual(len(self._raised(events)), 1)
            # Second window: a fresh start inside the window must re-arm the latch, so the next stall alarms.
            c.poll_at = 0
            worker.info["started_at"] = time.time()
            c.last_progress_at = worker.info["started_at"]
            c.advance()
            self.assertEqual(len(self._raised(events)), 1)
            c.poll_at = 0
            worker.info["started_at"] = stale
            c.last_progress_at = stale
            c.advance()
        raised = self._raised(events)
        self.assertEqual(len(raised), 2)
        self.assertEqual(raised[0]["stall_seconds"], duration("90s"))
        self.assertEqual(raised[1]["stall_seconds"], duration("90s"))

        # No runnable work waiting: the same stale clock must stay quiet.
        quiet = _controller(settings, workers=[_worker("sofa-3", stale)], last_progress=stale)
        quiet_events = []
        with _seams(settings, _FakeStore(ready=[]), quiet_events):
            quiet.advance()
        self.assertEqual(self._raised(quiet_events), [])

    def test_absent_stall_timeout_disables_stall_and_deadline_alarms(self):
        stale = time.time() - 3600
        for settings in ({"stall_timeout": None}, {}):
            c = _controller(settings, last_progress=stale)
            events = []
            with _seams(settings, _FakeStore(ready=[{"id": "sofa-2"}]), events):
                c.advance()
            self.assertEqual(self._raised(events), [])
            disabled = [fields for args, fields in events if args and args[0] == "alarm.disabled"]
            self.assertEqual(len(disabled), 1)
            self.assertIn("stall_timeout", disabled[0]["reason"])
            idle = [fields for args, fields in events if args and args[0] == "queue.idle"]
            self.assertEqual(idle, [{"reason": "no eligible issue"}])

    def test_stall_seconds_ships_none_for_absent_or_null_timeout(self):
        self.assertIsNone(stall_seconds({"stall_timeout": None}))
        self.assertIsNone(stall_seconds({}))
        self.assertEqual(stall_seconds({"stall_timeout": "90s"}), duration("90s"))

    def test_bundle_ships_no_stall_window_for_null_or_absent_timeout(self):
        absent = _bundle_settings()
        self.assertNotIn("stall_timeout", absent)
        self.assertIsNone(_bundle(absent)["stall_seconds"])
        self.assertIsNone(_bundle(_bundle_settings(None))["stall_seconds"])
        self.assertEqual(_bundle(_bundle_settings("90s"))["stall_seconds"], duration("90s"))

    def test_unreadable_workflow_raises_no_alarm_and_no_gap_note(self):
        stale = time.time() - 3600
        c = _controller({"stall_timeout": "90s"}, workers=[_worker("sofa-1", stale)], last_progress=stale)
        events = []
        with mock.patch.object(controller, "activity", lambda *a, **k: events.append((a, k))), \
                mock.patch.object(controller, "load_workflow", _raiser(OSError("unreadable workflow"))), \
                mock.patch.object(controller, "_store", lambda *a, **k: _FakeStore(ready=[{"id": "sofa-2"}])), \
                mock.patch.object(controller, "Ledger", _FakeLedger), \
                mock.patch.object(controller, "ledger_path", lambda *a, **k: Path("/tmp/sofa-deadline-test.sqlite")):
            c.advance()
        self.assertEqual(self._raised(events), [])
        self.assertEqual([fields for args, fields in events if args and args[0] == "alarm.disabled"], [])

    def test_unreadable_ready_probe_does_not_raise(self):
        stale = time.time() - 3600
        c = _controller({"stall_timeout": "90s"}, workers=[_worker("sofa-1", stale)], last_progress=stale)
        events = []
        with _seams({"stall_timeout": "90s"}, _FakeStore(ready=[{"id": "sofa-2"}], fail=True), events):
            c.advance()
        self.assertEqual(self._raised(events), [])
