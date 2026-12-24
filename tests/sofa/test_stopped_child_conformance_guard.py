"""Guards for the conformance stopped-child helper and the compiled fixture."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

_SOFA_TESTS_DIR = Path(__file__).resolve().parent
if str(_SOFA_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SOFA_TESTS_DIR))

from tests.sofa import delivery_conformance  # noqa: E402


class StoppedChildConformanceGuard(unittest.TestCase):
    def test_a_never_stopping_child_times_out_within_a_bounded_time_and_is_reaped(self):
        timeout = 3.0
        with tempfile.TemporaryDirectory(prefix="sofa-stopped-child-") as tmp:
            pid_file = Path(tmp) / "child.pid"

            def never_stops():
                pid_file.write_text(str(os.getpid()))
                time.sleep(300)

            started = time.monotonic()
            with patch.object(delivery_conformance, "_STOP_TIMEOUT_SECONDS", timeout):
                with self.assertRaises(TimeoutError):
                    with delivery_conformance.stopped_child(never_stops):
                        self.fail("stopped_child yielded although the child never stopped")
            elapsed = time.monotonic() - started
            self.assertGreaterEqual(
                elapsed,
                timeout - 1.0,
                "the parent must wait for its timeout instead of failing immediately",
            )
            self.assertLess(
                elapsed,
                timeout + 5.0,
                "the parent must time out instead of waiting for the child's own alarm",
            )
            pid = int(pid_file.read_text())
            with self.assertRaises(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)

    def test_the_compiled_fixture_does_not_depend_on_unconditional_proc_mountinfo(self):
        unit = delivery_conformance.PROJECT["test/unit.cpp"]
        self.assertIn(
            'if (value() == 1 && std::getenv("SOFA_UNIT_FAULT") != nullptr) ok = false;',
            unit,
            "the fixture must trigger its controlled failure only through SOFA_UNIT_FAULT",
        )
        self.assertIn("value() == 1", unit)
        self.assertNotIn("/proc/self/mountinfo", unit)
        self.assertNotIn("/merge-", unit)
