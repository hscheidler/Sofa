"""A raised fault in one advance must not wedge the controller until a relaunch.

A transient OSError (ENODATA) once latched the controller unhealthy: it kept supervising its workers but
never dispatched again. The next tick retries, and the first advance that succeeds clears the error, so
the factory self-heals while a persistent fault still names what is wrong.
"""

import time
import unittest
from unittest import mock

from sofa import controller
from sofa.storage import Refused


def bare():
    c = controller.Controller.__new__(controller.Controller)   # tick only needs error and an advance
    c.error = None
    return c


class _FakeStoreCommit:
    """Stand-in for the cadence module every store_tick call path may reach."""

    def __init__(self, due=True, interval=60):
        self.calls = []
        self.due = due
        self.interval = interval

    def settings(self, repo):
        self.calls.append(("settings", repo))
        return {"interval": self.interval}

    def check(self, repo, now):
        self.calls.append(("due", repo, now))
        return self.due

    def save(self, repo):
        self.calls.append(("save", repo))

    def sync(self, repo):
        self.calls.append(("sync", repo))


class _FakeStore:
    def __init__(self, recording):
        self._recording = recording

    def save(self):
        self._recording.calls.append(("store.save",))

    def sync(self):
        self._recording.calls.append(("store.sync",))


def cadence_patches(c, fake):
    """Intercept every binding the cadence tick can plausibly use, create=True
    covers names the controller module has not bound yet."""
    fake_module = mock.MagicMock()
    fake_module.settings.side_effect = fake.settings
    fake_module.due.side_effect = fake.check
    fake_module.save.side_effect = fake.save
    fake_module.sync.side_effect = fake.sync
    return (
        mock.patch.object(controller, "store_commit", fake_module, create=True),
        mock.patch.object(controller, "settings", fake.settings, create=True),
        mock.patch.object(controller, "due", fake.check, create=True),
        mock.patch.object(controller, "save", fake.save, create=True),
        mock.patch.object(controller, "sync", fake.sync, create=True),
        mock.patch.object(controller, "_store", lambda repo: _FakeStore(fake)),
    )


class FirstTickTests(unittest.TestCase):
    """The cadence save is scheduled from self.store_at, and a restart (store_at 0)
    always evaluates: the first tick must not wait a full interval."""

    def test_store_tick_runs_when_store_at_is_stale(self):
        c = bare()
        c.store_at = 0
        fake = _FakeStoreCommit(due=False)
        patches = cadence_patches(c, fake)
        for p in patches:
            p.start()
        try:
            called = []
            original = getattr(controller.Controller, "store_tick", None)
            c.store_tick = lambda *a, **k: called.append(1) or (original(c) if original else None)
            try:
                c.advance()
            except AttributeError:
                # advance with no cadence wiring: drive the gate seam directly
                self.fail("advance does not call store_tick on the first tick")
            self.assertEqual(called, [1])
            self.assertGreaterEqual(c.store_at, 0)
        finally:
            for p in patches:
                p.stop()

    def test_store_tick_is_skipped_inside_the_60_s_window(self):
        c = bare()
        c.store_at = time.monotonic() + 60
        fake = _FakeStoreCommit(due=True)
        patches = cadence_patches(c, fake)
        for p in patches:
            p.start()
        try:
            c.store_tick = mock.MagicMock()
            try:
                c.advance()
            except AttributeError:
                self.fail("advance does not honour the 60 s cadence window")
            c.store_tick.assert_not_called()
            fake.calls.clear()
            c.store_tick()
            self.assertEqual(fake.calls, [], "store_tick re-evaluated inside the 60 s window")
        finally:
            for p in patches:
                p.stop()


class DueTests(unittest.TestCase):
    def test_a_not_due_cadence_saves_nothing(self):
        c = bare()
        c.store_at = 0
        fake = _FakeStoreCommit(due=False)
        patches = cadence_patches(c, fake)
        for p in patches:
            p.start()
        try:
            c.store_tick()
            self.assertNotIn(("store.save",), fake.calls)
            self.assertNotIn(("store.sync",), fake.calls)
            self.assertNotIn(("save", c.repo if hasattr(c, "repo") else mock.ANY),
                             [call for call in fake.calls if call[0] == "save"])
        finally:
            for p in patches:
                p.stop()


class PushFailureTests(unittest.TestCase):
    def test_a_retryable_push_refusal_emits_store_push_deferred_and_latches_no_error(self):
        c = bare()
        c.store_at = 0
        fake = _FakeStoreCommit(due=True)
        events = []
        patches = cadence_patches(c, fake)
        patches = patches + (mock.patch.object(controller, "activity",
                                               lambda event, **kw: events.append(event), create=True),)
        for p in patches:
            p.start()
        try:
            def refusing_save(*a, **k):
                raise Refused("429: backing off")
            fake.save = refusing_save
            if "store_commit" in vars(controller) and hasattr(controller.store_commit, "save"):
                controller.store_commit.save.side_effect = refusing_save
            c.store_tick()
            self.assertIn("store.push_deferred", events)
            self.assertIsNone(c.error)
            try:
                c.advance()
            except Exception as exc:  # the refusal must never escape advance
                self.fail(f"store push failure raised out of advance: {exc}")
            self.assertIsNone(c.error)
        finally:
            for p in patches:
                p.stop()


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
