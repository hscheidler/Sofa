"""Guards for the bounded post-kill drain in sofa.checks._subprocess (criteria c1, c8).

Before the bound, a check that survived the group kill - a forked child that called setsid and kept the
inherited stdout pipe open - made the second communicate() wait for that pipe to close, so run() outlived its
timeout by the escapee's whole lifetime. The sensor below forks such an escapee. The assertions
(elapsed >= 1.0, elapsed < 5.0, exit 124) are the protected acceptance criterion and may not be weakened.
"""

import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

from sofa import checks

# The escapee: the direct child sleeps far past the check timeout, its forked child leaves the session
# (setsid) and keeps the inherited stdout/stderr pipe open for 12s, well past DRAIN_GRACE.
SENSOR = textwrap.dedent(
    """
    import os
    import time

    if os.fork() == 0:
        os.setsid()
        time.sleep(12)
        os._exit(0)
    time.sleep(60)
    """
)


class PostKillDrainTests(unittest.TestCase):
    def test_run_returns_bounded_past_timeout_and_records_124(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "escapee.py").write_text(SENSOR)
            started = time.monotonic()
            report = checks.run(tree, [{"name": "escapee",
                                        "cmd": "%s %s" % (sys.executable, "escapee.py"),
                                        "expect": "exit-zero"}], commands=None, timeout=1.0)
            elapsed = time.monotonic() - started
        self.assertEqual(report["checks"][0]["exit"], 124)
        self.assertFalse(report["passed"])
        self.assertGreaterEqual(elapsed, 1.0)
        self.assertLess(elapsed, 5.0)


class PostKillDrainDocstringGuard(unittest.TestCase):
    def test_docstring_states_the_bounded_drain_and_its_residual_limit(self):
        self.assertEqual(checks.DRAIN_GRACE, 2.0)
        source = Path(checks.__file__).read_text(encoding="utf-8")
        self.assertIn("DRAIN_GRACE", source)
        self.assertIn("residual limit", source)
        self.assertIn("outlive", source)


if __name__ == "__main__":
    unittest.main()
