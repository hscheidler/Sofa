"""Acceptance guards for the no-history adopt gate in ottoman.store.

C1: a pair with no history whose state rev is not a positive int is parked
with the sofa:needs-inspection label, reported by name, and never imported.
C2: the same contract for a status outside open/in_progress/closed.
C3: a valid pair still gains exactly one imported event carrying its rev,
with no inspection label.
"""

import json
import tempfile
import unittest
from pathlib import Path

from ottoman.store import Tracker

PARK_LABEL = "sofa:needs-inspection"


def _write_pair(root, iid, rev, status):
    issues = Path(root) / "issues"
    (issues / f"{iid}.md").write_text(
        "---\n"
        f"id: {iid}\n"
        "title: adopted pair\n"
        "type: chore\n"
        "---\n"
        "\n"
        "body text\n",
        encoding="utf-8",
    )
    (issues / f"{iid}.state.json").write_text(
        json.dumps(
            {"schema": 1, "id": iid, "rev": rev, "status": status,
             "labels": [], "notes": ""},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _imported_events(tracker, iid):
    return [event for event in tracker.history(iid) if event.get("event") == "imported"]


def _state(root, iid):
    return json.loads(
        (Path(root) / "issues" / f"{iid}.state.json").read_text(encoding="utf-8")
    )


class AdoptInvalidTests(unittest.TestCase):
    def test_rev_null_pair_is_parked_not_imported(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            _write_pair(root, "sofa-adopt-null-rev", None, "open")
            problems = tracker.reconcile()
            joined = "\n".join(problems)
            self.assertIn("sofa-adopt-null-rev", joined)
            self.assertIn("rev", joined)
            self.assertEqual(_imported_events(tracker, "sofa-adopt-null-rev"), [])
            self.assertIn(PARK_LABEL, _state(root, "sofa-adopt-null-rev").get("labels") or [])
            self.assertTrue((Path(root) / "issues" / "sofa-adopt-null-rev.md").is_file())
            self.assertTrue(
                (Path(root) / "issues" / "sofa-adopt-null-rev.state.json").is_file()
            )

    def test_bad_status_pair_is_parked_not_imported(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            _write_pair(root, "sofa-adopt-bad-status", 1, "draft")
            problems = tracker.reconcile()
            joined = "\n".join(problems)
            self.assertIn("sofa-adopt-bad-status", joined)
            self.assertIn("status", joined)
            self.assertEqual(_imported_events(tracker, "sofa-adopt-bad-status"), [])
            self.assertIn(PARK_LABEL, _state(root, "sofa-adopt-bad-status").get("labels") or [])
            self.assertTrue((Path(root) / "issues" / "sofa-adopt-bad-status.md").is_file())
            self.assertTrue(
                (Path(root) / "issues" / "sofa-adopt-bad-status.state.json").is_file()
            )


class AdoptValidTests(unittest.TestCase):
    def test_valid_pair_adopts_once_with_positive_rev(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            _write_pair(root, "sofa-adopt-valid", 1, "open")
            problems = tracker.reconcile()
            self.assertEqual(problems, [])
            imported = _imported_events(tracker, "sofa-adopt-valid")
            self.assertEqual(len(imported), 1)
            self.assertEqual(imported[0].get("rev"), 1)
            self.assertNotIn(
                PARK_LABEL, _state(root, "sofa-adopt-valid").get("labels") or []
            )
