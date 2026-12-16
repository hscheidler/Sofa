"""Regression sensors for the git spawn-failure normalization (task sofa-8dcd6917).

``Worker.git`` normalizes a failed git spawn (no git binary, exhausted process table) into
``Refused``, because every caller catch in this module is ``except Refused``-only. These sensors
pin that contract at the two places a regression would first show: the stamp collector must keep
degrading to its ``''`` sentinel instead of leaking the raw ``OSError``, and no caller catch may
be widened to expect the raw ``OSError``/``SubprocessError`` classes from ``Worker.git``.
"""
import re
import unittest
from pathlib import Path
from unittest import mock

from sofa.implement import Worker


def degrading_worker():
    # The referee exception (root cause: sensor passed path=None, which only constructed while Worker.__init__
    # carried the review-flagged `Path(path or ".")` fallback). Worker.path is strict again, so the sensor
    # passes an explicit step path; every assertion and the refusal pin are unchanged.
    return Worker(".", ".", None, None, {}, {}, {}, "stamp", "x", ".")


class StampDegradesOutsideRefusalChannel(unittest.TestCase):
    """C1: an OSError from the git spawn degrades to the '' stamp sentinel, never escapes."""

    def test_oserror_from_git_spawn_degrades_to_empty_stamp(self):
        w = degrading_worker()
        with mock.patch("sofa.implement.subprocess.run",
                        side_effect=FileNotFoundError(2, "No such file or directory")):
            try:
                stamp = w.test_inventory_revision(".")
            except Exception as exc:  # a raw escape here is exactly the pre-fix defect
                self.fail("the stamp collector let %s escape instead of the '' sentinel: %s"
                          % (type(exc).__name__, exc))
        self.assertEqual(stamp, "")


class RefusedCallersStillDegrade(unittest.TestCase):
    """C6: the caller catches stay Refused-only; the one raw-class catch is Worker.git itself."""

    def test_no_caller_widens_the_git_refusal_catch_to_raw_oserror(self):
        import sofa.implement
        source = Path(sofa.implement.__file__).read_text(encoding="utf-8")
        start = source.index("def git(self, cwd, *args):")
        end = source.index("\n    def ", start + 1)
        git_body = source[start:end]
        callers = source[:start] + source[end:]
        self.assertIn("except (OSError, subprocess.SubprocessError) as exc:", git_body)
        self.assertIn("raise Refused(", git_body)
        widened = [line.strip() for line in callers.splitlines()
                   if re.match(r"\s*except\b", line) and ("OSError" in line or "SubprocessError" in line)]
        self.assertEqual(
            widened, [],
            "caller catches must stay Refused-only; raw OSError/SubprocessError catches outside "
            "Worker.git: %s" % widened)
