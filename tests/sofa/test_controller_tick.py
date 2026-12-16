"""A raised fault in one advance must not wedge the controller until a relaunch.

A transient OSError (ENODATA) once latched the controller unhealthy: it kept supervising its workers but
never dispatched again. The next tick retries, and the first advance that succeeds clears the error, so
the factory self-heals while a persistent fault still names what is wrong.
"""

import time
import unittest
from unittest import mock

from diwan import Refused
from sofa import controller


def bare():
    c = controller.Controller.__new__(controller.Controller)
    c.error = None
    c.repo = "/repo"
    c.steps = {}
    c.workers = {}
    c.draining = False
    c.poll_at = 0
    c.pool_models = set()
    c.store_at = 0
    c.decisions_at = time.monotonic() + 60
    c.ledger_gate = lambda: False
    return c


_DEFAULT = object()


class _FakeStoreCommit:
    """Stand-in for the cadence module, recording each call.

    ``raw`` replaces the whole settings mapping so the missing and malformed-interval fallbacks can be
    exercised; the default returns ``{"interval": interval}``.
    """

    def __init__(self, due=True, interval=60, save_error=None, raw=_DEFAULT):
        self.calls = []
        self.due_result = due
        self.interval = interval
        self.save_error = save_error
        self.raw = raw

    def settings(self, repo):
        self.calls.append(("settings", repo))
        return {"interval": self.interval} if self.raw is _DEFAULT else self.raw

    def due(self, repo, now, **kwargs):
        self.calls.append(("due", repo, now))
        return self.due_result

    def save(self, repo):
        self.calls.append(("save", repo))
        if self.save_error is not None:
            raise self.save_error

    def sync(self, repo):
        self.calls.append(("sync", repo))


class _FakeStore:
    def __init__(self, recording):
        self._recording = recording

    def records(self):
        return []

    def save(self):
        self._recording.calls.append(("store.save",))

    def sync(self):
        self._recording.calls.append(("store.sync",))


def cadence_patches(fake):
    """Patch the cadence module and the Store seam.

    The _store patch is load-bearing for every case that runs advance(): below store_tick, advance()
    opens a Store and scans its records. store_tick itself never touches the seam, so a direct store_tick
    case records nothing from _FakeStore.
    """
    fake_module = mock.MagicMock()
    fake_module.settings.side_effect = fake.settings
    fake_module.due.side_effect = fake.due
    fake_module.save.side_effect = fake.save
    fake_module.sync.side_effect = fake.sync
    return (
        mock.patch.object(controller, "store_commit", fake_module, create=True),
        mock.patch.object(controller, "_store", lambda repo: _FakeStore(fake)),
    )


class FirstTickTests(unittest.TestCase):
    """The first tick always evaluates: __init__ starts the cadence at 0."""

    def test_init_sets_store_at_to_zero_so_a_restart_evaluates(self):
        with mock.patch.object(controller, "concurrency_limits", return_value=(1, 1)):
            c = controller.Controller("/repo", {"SOFA_MAX_WORKERS": "1"}, {})
        self.assertEqual(c.store_at, 0)

    def test_advance_calls_store_tick_on_the_first_tick(self):
        c = bare()
        fake = _FakeStoreCommit(due=False)
        patches = cadence_patches(fake)
        for p in patches:
            p.start()
        try:
            c.advance()
        finally:
            for p in patches:
                p.stop()
        self.assertIn(("settings", "/repo"), fake.calls)
        self.assertTrue(any(call[0] == "due" for call in fake.calls))

    def test_advance_skips_store_tick_inside_the_60_s_window(self):
        c = bare()
        c.store_at = time.monotonic() + 60
        fake = _FakeStoreCommit(due=True)
        patches = cadence_patches(fake)
        called = []
        real = c.store_tick
        c.store_tick = lambda: called.append(1) or real()
        for p in patches:
            p.start()
        try:
            c.advance()
            self.assertEqual(called, [])
            c.store_tick()
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(fake.calls, [], "store_tick re-evaluated inside the 60 s window")

    def test_a_second_advance_inside_the_window_does_not_re_evaluate_the_cadence(self):
        c = bare()
        fake = _FakeStoreCommit(due=False)
        patches = cadence_patches(fake)
        for p in patches:
            p.start()
        try:
            c.advance()
            c.poll_at = 0
            c.advance()
        finally:
            for p in patches:
                p.stop()
        settings_calls = [call for call in fake.calls if call[0] == "settings"]
        self.assertEqual(len(settings_calls), 1, "the reschedule write was dropped: cadence re-evaluated")

    def test_store_tick_pushes_the_next_evaluation_a_full_interval_ahead(self):
        c = bare()
        fake = _FakeStoreCommit(due=False)
        patches = cadence_patches(fake)
        for p in patches:
            p.start()
        try:
            start = time.monotonic()
            c.store_tick()
        finally:
            for p in patches:
                p.stop()
        self.assertGreaterEqual(c.store_at, start + controller.STORE_TICK_SECONDS)


class DueTests(unittest.TestCase):
    def test_a_not_due_cadence_saves_nothing(self):
        c = bare()
        fake = _FakeStoreCommit(due=False)
        patches = cadence_patches(fake)
        for p in patches:
            p.start()
        try:
            c.store_tick()
        finally:
            for p in patches:
                p.stop()
        self.assertIn(("settings", "/repo"), fake.calls)
        self.assertNotIn(("save", "/repo"), fake.calls)
        self.assertNotIn(("sync", "/repo"), fake.calls)

    def test_a_due_cadence_saves_syncs_and_emits_committed(self):
        c = bare()
        fake = _FakeStoreCommit(due=True)
        events = []
        patches = cadence_patches(fake) + (
            mock.patch.object(controller, "activity", lambda event, **kw: events.append(event)),)
        for p in patches:
            p.start()
        try:
            c.store_tick()
        finally:
            for p in patches:
                p.stop()
        self.assertIn(("save", "/repo"), fake.calls)
        self.assertIn(("sync", "/repo"), fake.calls)
        self.assertIn("store.committed", events)


class IntervalTests(unittest.TestCase):
    """A missing or malformed setting lands on the 60 s fallback, never on a repeating tick fault."""

    def _run(self, fake):
        c = bare()
        events = []
        patches = cadence_patches(fake) + (
            mock.patch.object(controller, "activity", lambda event, **kw: events.append(event)),)
        for p in patches:
            p.start()
        try:
            start = time.monotonic()
            c.store_tick()
        finally:
            for p in patches:
                p.stop()
        return c, events, start

    def test_missing_settings_fall_back_to_the_60_s_default(self):
        c, events, start = self._run(_FakeStoreCommit(due=False, raw=None))
        self.assertIsNone(c.error)
        self.assertNotIn("store.settings_failed", events)
        self.assertGreaterEqual(c.store_at, start + controller.STORE_TICK_SECONDS)

    def test_a_non_numeric_interval_falls_back_to_the_60_s_default(self):
        c, events, start = self._run(_FakeStoreCommit(due=False, raw={"interval": "abc"}))
        self.assertIsNone(c.error)
        self.assertIn("store.settings_failed", events)
        self.assertGreaterEqual(c.store_at, start + controller.STORE_TICK_SECONDS)

    def test_a_non_finite_interval_falls_back_to_the_60_s_default(self):
        c, events, start = self._run(_FakeStoreCommit(due=False, raw={"interval": float("inf")}))
        self.assertIsNone(c.error)
        self.assertIn("store.settings_failed", events)
        self.assertGreaterEqual(c.store_at, start + controller.STORE_TICK_SECONDS)

    def test_an_interval_below_60_is_clamped_to_the_floor(self):
        c, events, start = self._run(_FakeStoreCommit(due=False, raw={"interval": 10}))
        self.assertIsNone(c.error)
        self.assertFalse(events)
        self.assertGreaterEqual(c.store_at, start + controller.STORE_TICK_SECONDS)


class PushFailureTests(unittest.TestCase):
    def test_a_retryable_push_refusal_emits_store_push_deferred_and_latches_no_error(self):
        c = bare()
        fake = _FakeStoreCommit(due=True, save_error=Refused("429: backing off"))
        events = []
        patches = cadence_patches(fake) + (
            mock.patch.object(controller, "activity", lambda event, **kw: events.append(event)),)
        for p in patches:
            p.start()
        try:
            c.store_tick()
            self.assertIn("store.push_deferred", events)
            self.assertIsNone(c.error)
            c.store_at = 0
            c.advance()
        except Exception as exc:  # the refusal must never escape advance
            self.fail(f"store push failure raised out of advance: {exc}")
        finally:
            for p in patches:
                p.stop()
        self.assertIsNone(c.error)
        self.assertIn("store.push_deferred", events)

    def test_a_conflict_refusal_emits_store_conflict(self):
        c = bare()
        fake = _FakeStoreCommit(due=True, save_error=Refused("rebase conflict"))
        events = []
        patches = cadence_patches(fake) + (
            mock.patch.object(controller, "activity", lambda event, **kw: events.append(event)),)
        for p in patches:
            p.start()
        try:
            c.store_tick()
        finally:
            for p in patches:
                p.stop()
        self.assertIn("store.conflict", events)
        self.assertNotIn("store.push_deferred", events)

    def test_advance_swallows_a_store_tick_fault(self):
        c = bare()
        fake = _FakeStoreCommit()
        patches = (
            mock.patch.object(controller, "_store", lambda repo: _FakeStore(fake)),
            mock.patch.object(controller, "activity", lambda event, **kw: None),
        )
        for p in patches:
            p.start()
        try:
            def boom():
                raise OSError("store down")
            c.store_tick = boom
            c.advance()
        finally:
            for p in patches:
                p.stop()
        self.assertIsNone(c.error)


class ControllerTickTests(unittest.TestCase):
    def test_a_raised_fault_latches_then_recovers_on_the_next_success(self):
        c = bare()
        calls = []

        def advance(force):
            calls.append(force)
            if len(calls) == 1:
                raise OSError(61, "No data available")
        c.advance = advance
        self.assertEqual(c.tick(), ("controller.paused", "OSError: [Errno 61] No data available"))
        self.assertEqual(c.error, "OSError: [Errno 61] No data available")
        self.assertEqual(c.tick(), ("controller.recovered", "OSError: [Errno 61] No data available"))
        self.assertIsNone(c.error)
        self.assertIsNone(c.tick())                # a healthy tick reports no transition

    def test_the_same_fault_is_reported_once_not_every_tick(self):
        c = bare()

        def advance(force):
            raise ValueError("same fault")
        c.advance = advance
        self.assertEqual(c.tick(), ("controller.paused", "ValueError: same fault"))
        self.assertIsNone(c.tick())                # unchanged fault: no duplicate transition
        self.assertEqual(c.error, "ValueError: same fault")   # ...and it stays unhealthy
