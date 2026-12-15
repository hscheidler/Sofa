"""Guard for _subprocess cleanup on every failure path (task sofa-141b0b574326c586eca1f053bcf362d2).

Review finding aef4943f (minor): the first implementation handled only subprocess.TimeoutExpired, so any other
BaseException escaping communicate (a KeyboardInterrupt during a check that defaults to 1800 s, a MemoryError
from a runaway check flooding the pipes, an OSError from the read loop) left the session leader and its whole
process group running detached, unreaped, holding the captured pipes — weaker than the subprocess.run it
replaced, which killed the direct child on any exception. This sensor stubs Popen so communicate raises an
exception that is not TimeoutExpired, and requires that the process group got SIGKILL, that the caller's own
exception still propagates, and that the leader was drained before the context manager reaped it.

Wrong change it was written against: `except subprocess.TimeoutExpired:` with no unconditional handler, where
the interrupt path calls no killpg at all.
"""

import signal
import subprocess
import unittest
from unittest import mock

from sofa import checks
from sofa.checks import _subprocess

GROUP = 4242


class FakePopen:
    """A Popen whose first communicate raises `error`; later calls succeed and are recorded."""

    def __init__(self, error):
        self.error = error
        self.pid = GROUP
        self.returncode = None
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def communicate(self, timeout=None):
        self.calls.append(timeout)
        if len(self.calls) == 1:
            raise self.error
        return "", ""


class SubprocessCleanupTests(unittest.TestCase):
    def run_with(self, error, killpg):
        """_subprocess against a stubbed Popen; returns the stub after the error propagates."""
        fake = FakePopen(error)
        with mock.patch.object(checks.subprocess, "Popen", lambda *a, **k: fake), \
                mock.patch.object(checks.os, "killpg", killpg):
            with self.assertRaises(type(error)):
                _subprocess(".", "sleep 100", 5)
        return fake

    def test_a_non_timeout_exception_still_kills_the_group(self):
        # An operator interrupt is the common case: the check runs under the default 1800 s timeout, so Ctrl-C
        # is what aborts it, and it must not leave the forked test runner alive.
        killpg = mock.Mock()
        fake = self.run_with(KeyboardInterrupt("operator interrupt"), killpg)
        killpg.assert_called_once_with(GROUP, signal.SIGKILL)
        self.assertEqual(fake.calls, [5, None])   # drained and reaped after the group kill

    def test_a_timeout_still_kills_the_group_and_re_raises(self):
        # run() records exit 124 from this re-raise (tests/sofa/test_checks.py: test_a_timeout_is_not_a_pass).
        killpg = mock.Mock()
        fake = self.run_with(subprocess.TimeoutExpired("sleep 100", 5), killpg)
        killpg.assert_called_once_with(GROUP, signal.SIGKILL)
        self.assertEqual(fake.calls, [5, None])

    def test_a_group_that_already_exited_is_not_an_error(self):
        # ProcessLookupError means the group went away between the failure and the signal; the caller's
        # exception must still surface unchanged instead of being replaced by the signal error.
        fake = self.run_with(KeyboardInterrupt("operator interrupt"),
                             mock.Mock(side_effect=ProcessLookupError))
        self.assertEqual(fake.calls, [5, None])


if __name__ == "__main__":
    unittest.main()
