"""Sensors for reconcile's loop-head master read.

The contract under guard: a master file the store cannot parse — invalid UTF-8,
no front matter, malformed YAML — is reported as a problem row naming the file,
and the sweep continues, so rows for the pairs it already scanned survive and
reconcile() returns its list instead of raising. Written before the guard
exists; every case here is red until the try/except at the read lands.
"""

import tempfile
import unittest
from pathlib import Path

from ottoman.store import Tracker


class ReconcileUnreadableMasterTests(unittest.TestCase):
    """Each case builds its tracker in a throwaway root; no other state is touched."""

    def tracker(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Tracker(Path(tmp.name) / ".sofa")

    def test_c1_invalid_utf8_master_is_reported_and_good_pair_survives(self):
        tracker = self.tracker()
        good = tracker.create(title="good pair")
        (tracker.issues / "unreadable.md").write_bytes(b"\xff\xfe\x00broken master")

        problems = tracker.reconcile()

        rows = [p for p in problems if "unreadable master" in p and "unreadable.md" in p]
        self.assertEqual(len(rows), 1, problems)
        self.assertEqual(tracker.get(good["id"])["id"], good["id"])

    def test_c2_missing_front_matter_and_malformed_yaml_masters_are_reported(self):
        tracker = self.tracker()
        (tracker.issues / "nofm.md").write_bytes(b"no front matter\n")
        (tracker.issues / "badyaml.md").write_bytes(b"---\na: [\n---\n")

        problems = tracker.reconcile()

        rows = [p for p in problems if "unreadable master" in p]
        self.assertEqual(len(rows), 2, problems)
        self.assertTrue(any("nofm.md" in p for p in rows), problems)
        self.assertTrue(any("badyaml.md" in p for p in rows), problems)

    def test_c3_missing_state_row_survives_an_unreadable_master(self):
        tracker = self.tracker()
        issue = tracker.create(title="state goes missing")
        (tracker.issues / f"{issue['id']}.state.json").unlink()
        (tracker.issues / "unreadable.md").write_bytes(b"\xff\xfe\x00broken master")

        problems = tracker.reconcile()

        self.assertTrue(
            any(f"missing state for {issue['id']}" in p for p in problems), problems
        )
        self.assertTrue(
            any("unreadable master" in p and "unreadable.md" in p for p in problems),
            problems,
        )
