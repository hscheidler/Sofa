"""Guards for the bounded post-kill drain in sofa.checks._subprocess (criteria c1, c8).

Before the bound, a check that survived the group kill - a forked child that called setsid and kept the
inherited stdout pipe open - made the second communicate() wait for that pipe to close, so run() outlived its
timeout by the escapee's whole lifetime. The sensor below spawns such an escapee. The assertions
(elapsed >= 1.0, elapsed < 5.0, exit 124) are the protected acceptance criterion and may not be weakened.
"""

import os
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

from sofa import checks

# The escapee: the probe sleeps far past the check timeout; a child it spawns leaves the check's session
# (start_new_session) and keeps the inherited stdout pipe open for 12s, well past DRAIN_GRACE. Spawning the
# child through subprocess keeps the probe alive whatever the child does, so a broken escapee cannot turn the
# timeout into a quick exit and pass itself off as a drain bug.
SENSOR = textwrap.dedent(
    """
    import subprocess
    import sys
    import time

    # Evidence the drain must keep after the kill: written before the escapee sleeps past DRAIN_GRACE.
    subprocess.Popen([sys.executable, "-c",
                      "import os, time; os.write(1, b'escapee-alive'); time.sleep(12)"],
                     start_new_session=True)
    time.sleep(60)
    """
)

# A probe whose escapee writes `early-token` immediately (pre-timeout), then `late-drain-token` 1.1s later,
# after the 1.0s check timeout but inside DRAIN_GRACE: the first token can come from communicate()'s pre-timeout
# buffer, while the second can only come from the bounded post-kill read. The pipe stays open past the grace, so
# the drain must end with DRAIN_ABANDONED.
LATE_SENSOR = textwrap.dedent(
    """
    import subprocess
    import sys
    import time

    subprocess.Popen([sys.executable, "-c",
                      "import time; print('early-token', flush=True); time.sleep(1.1); "
                      "print('late-drain-token', flush=True); time.sleep(12)"],
                     start_new_session=True)
    time.sleep(60)
    """
)


class PostKillDrainTests(unittest.TestCase):
    def test_run_returns_bounded_past_timeout_and_records_124(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "escapee.py").write_text(SENSOR)
            started = time.monotonic()
            # `exec` hands the shell's process over to the probe, so the group `checks` kills is the probe's
            # own session: a probe that faults still ends by timing out, never by exiting early.
            report = checks.run(tree, [{"name": "escapee",
                                        "cmd": "exec %s escapee.py" % sys.executable,
                                        "expect": "exit-zero"}], timeout=1.0)
            elapsed = time.monotonic() - started
        record = report["checks"][0]
        # The failure messages carry the record: a mismatch then shows what the check observed (a pre-timeout
        # exit reads as `exit: 1` with the probe's text, not as an unexplained drain bug).
        shown = "record: %r" % (record,)
        self.assertEqual(record["exit"], 124, shown)
        self.assertFalse(report["passed"], shown)
        self.assertGreaterEqual(elapsed, 1.0, shown)
        self.assertLess(elapsed, 5.0, shown)
        # c8: the timed-out record keeps what the killed group wrote, so the bound came from the drain
        # deadline, not from losing the output.
        self.assertIn("escapee-alive", record["output"], shown)

    def test_pre_timeout_output_is_reported_once_with_post_timeout_drain_and_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "late.py").write_text(LATE_SENSOR)
            started = time.monotonic()
            report = checks.run(tree, [{"name": "late",
                                        "cmd": "exec %s late.py" % sys.executable,
                                        "expect": "exit-zero"}], timeout=1.0)
            elapsed = time.monotonic() - started
        record = report["checks"][0]
        shown = "record: %r" % (record,)
        self.assertEqual(record["exit"], 124, shown)
        self.assertFalse(report["passed"], shown)
        self.assertGreaterEqual(elapsed, 1.0, shown)
        self.assertLess(elapsed, 5.0, shown)
        # Exact text: the pre-timeout line appears once (not doubled by the buffered fallback), then the chunk
        # read after the timeout but inside DRAIN_GRACE, then the abandonment marker, then run()'s reason.
        self.assertEqual(record["output"],
                         "early-token\nlate-drain-token\n" + checks.DRAIN_ABANDONED + "timed out", shown)


class DrainReadBoundTests(unittest.TestCase):
    def test_read_bounded_appends_the_abandonment_marker_when_the_pipe_stays_open(self):
        read_fd, write_fd = os.pipe()
        reader = os.fdopen(read_fd, "rb", buffering=0)
        try:
            os.write(write_fd, b"written-before-deadline\n")
            text = checks._read_bounded(reader, 0.2)
        finally:
            reader.close()
            os.close(write_fd)
        self.assertEqual(text, "written-before-deadline\n" + checks.DRAIN_ABANDONED)


class PostKillDrainDocstringGuard(unittest.TestCase):
    def test_docstring_states_the_bounded_drain_and_its_residual_limit(self):
        self.assertEqual(checks.DRAIN_GRACE, 2.0)
        source = Path(checks.__file__).read_text(encoding="utf-8")
        self.assertIn("DRAIN_GRACE", source)
        self.assertIn("residual limit", source)
        self.assertIn("outlive", source)


if __name__ == "__main__":
    unittest.main()
