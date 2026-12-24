"""Reproduction sensor: a memory note with a non-string expires must not abort memory_search.

memory_search must skip the damaged note and keep every note sorted behind it
reachable, with no TypeError from the clock compare; the return shape stays
list[dict]. Naming the damaged note is asserted via reconcile in the follow-up task.
"""

import tempfile
import unittest
from pathlib import Path

from ottoman import Tracker


class TestMemorySearchBadExpires(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tracker = Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")
        self.addCleanup(self.tmp.cleanup)

    def test_bad_expires_is_named_and_scan_continues(self):
        self.tracker.memory_put("aaa-bad-expiry", "Damaged front matter.", expires=1700000000)
        self.tracker.memory_put("zzz-good-note", "Healthy note sorted behind the bad one.")
        self.assertEqual([m["key"] for m in self.tracker.memory_search()], ["zzz-good-note"])


if __name__ == "__main__":
    unittest.main()