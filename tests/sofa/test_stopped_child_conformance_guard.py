"""Guards for the conformance stopped-child helper and the compiled fixture."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

_SOFA_TESTS_DIR = Path(__file__).resolve().parent
if str(_SOFA_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SOFA_TESTS_DIR))

from tests.sofa import delivery_conformance  # noqa: E402


class StoppedChildConformanceGuard(unittest.TestCase):
    def test_a_never_stopping_child_times_out_within_a_bounded_time_and_is_reaped(self):
        with tempfile.TemporaryDirectory(prefix="sofa-stopped-child-") as tmp:
            pid_file = Path(tmp) / "child.pid"

            def never_stops():
                pid_file.write_text(str(os.getpid()))
                time.sleep(300)

            started = time.monotonic()
            with self.assertRaises(Exception) as raised:
                with delivery_conformance.stopped_child(never_stops):
                    self.fail("stopped_child yielded although the child never stopped")
            elapsed = time.monotonic() - started
            self.assertNotIsInstance(raised.exception, AssertionError)
            self.assertLess(
                elapsed,
                75.0,
                "the parent must time out instead of waiting for the child's own alarm",
            )
            pid = int(pid_file.read_text())
            with self.assertRaises(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)

    def test_the_compiled_fixture_does_not_depend_on_unconditional_proc_mountinfo(self):
        unit = delivery_conformance.PROJECT["test/unit.cpp"]
        if "/proc/self/mountinfo" in unit or "/merge-" in unit:
            self.assertIn(
                "getenv",
                unit,
                "host /proc/self/mountinfo detection must be replaced or gated by an explicit flag",
            )
