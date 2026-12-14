"""Regression sensors for the check runner's timeout process-group change.

Carried criteria (task sofa-141b0b574326c586eca1f053bcf362d2):
- c1-timeout-grandchildren-dead: at a 1s timeout a command that forks a
  grandchild must leave no marker process alive: the group kill removes the
  whole session right after the timeout, so a /proc scan finds no survivor and
  run() returns promptly (~1s). A direct-child-only kill, a missing session
  (killpg finds no group) or a group signal the sleeper survives leaves it
  alive for the whole 30s sleep (recorded survivors [406904, 406905] at
  reproduce).
- c8-no-session-leak-on-success: a fast compound command still returns its
  exit code and merged output; start_new_session must not change it.
- c9-signature-compat: run()'s signature stays the contract of its callers
  (src/sofa/implement.py:681,713).
"""

import inspect
import os
import pathlib
import shlex
import sys
import time
import unittest
import uuid

from sofa.checks import _subprocess, run


def marked_processes(marker):
    """Pids whose /proc cmdline carries `marker`."""
    needle = marker.encode()
    found = []
    for entry in pathlib.Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if needle in cmdline:
            found.append(entry.name)
    return found


def kill_marked(marker):
    for pid in marked_processes(marker):
        try:
            os.kill(int(pid), 9)
        except (OSError, ValueError):
            pass


class CheckTimeoutGrandchildLeakTest(unittest.TestCase):
    """c1: a process-group kill on timeout, not a direct-child kill."""

    def test_timeout_kills_forked_grandchildren(self):
        marker = "sofa-grandchild-" + uuid.uuid4().hex[:12]
        self.addCleanup(lambda: kill_marked(marker))
        # The shell waits on a backgrounded sleeper: the sleeper is the grandchild a direct-child kill leaves
        # behind and a process-group kill removes. The marker rides as an argv element, so /proc cmdline carries
        # it, and the sleeper ignores SIGTERM, so only a SIGKILL to the whole group removes it. Its output goes to
        # /dev/null: an orphan then frees the captured pipes instead of holding them, so the /proc scan below runs
        # while the survivor is still alive and the guard measures the kill instead of a blocked drain.
        command = ("{} -c 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)'"
                   " {} >/dev/null 2>&1 & wait").format(shlex.quote(sys.executable), marker)
        started = time.monotonic()
        report = run(".", [{"name": "probe", "cmd": command}], timeout=1)
        elapsed = time.monotonic() - started
        self.assertEqual(report["checks"][0]["exit"], 124)
        self.assertFalse(report["checks"][0]["passed"])
        # A direct-child-only kill (os.kill on the shell), a missing start_new_session (killpg then finds no group)
        # and a group signal the sleeper survives all leave the marker process alive; only the group SIGKILL
        # removes it. The sleeper lives 30s, so a survivor is still visible here; poll briefly for a slow reap,
        # then require it gone.
        survivors = marked_processes(marker)
        for _ in range(50):
            if not survivors:
                break
            time.sleep(0.1)
            survivors = marked_processes(marker)
        self.assertEqual(survivors, [], "marker processes survived the timeout: %s" % survivors)
        self.assertLess(elapsed, 15.0, "run() blocked %.1fs on a leaked grandchild's pipes" % elapsed)


class CheckCompoundSuccessPathTest(unittest.TestCase):
    """c8: start_new_session must not change the success path."""

    def test_compound_command_success_path_unchanged(self):
        exit_code, output = _subprocess(".", "printf out1 && printf err1 1>&2", 10)
        self.assertEqual(exit_code, 0)
        self.assertIn("out1", output)
        self.assertIn("err1", output)
        report = run(".", [{"name": "probe", "cmd": "printf out2; exit 3"}], timeout=10)
        self.assertEqual(report["checks"][0]["exit"], 3)
        self.assertFalse(report["passed"])


class RunSignatureCompatTests(unittest.TestCase):
    """c9: run()'s keyword-only signature and default stay caller-compatible."""

    def test_run_signature_stays_compatible(self):
        params = list(inspect.signature(run).parameters.values())
        self.assertEqual([p.name for p in params],
                         ["tree", "commands", "timeout", "execute"])
        for param in params[2:]:
            self.assertIs(param.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertEqual(params[2].default, 1800)


if __name__ == "__main__":
    unittest.main()
