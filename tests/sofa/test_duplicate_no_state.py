"""Guards for reconcile's duplicate-claimant and adoption-refusal surfaces.

Covers sofa-ba2989c5f87297abe3e4eb7f7a483d6c: a duplicate claimant is parked
after the canonical state exists, the park problem is captured into the
report, and a no-history pair with an invalid rev or status is refused
adoption, parked for a person, and never imported or deleted.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ottoman import Tracker


class DuplicateWithoutStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.tracker = Tracker(self.root, prefix="sofa")
        self.addCleanup(self.tmp.cleanup)

    def test_the_tracker_uses_the_root_issues_and_history_layout(self):
        self.assertTrue(self.tracker.issues.is_dir())
        self.assertEqual(self.tracker.issues.parent, self.root)
        self.assertTrue(self.tracker.history_dir.is_dir())
        self.assertEqual(self.tracker.history_dir.parent, self.root)

    def _duplicate_pair(self):
        issue = self.tracker.create(title="t", type="chore")
        (self.tracker.history_dir / f"{issue['id']}.jsonl").unlink()
        duplicate = self.tracker.issues / "aaa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        return issue, duplicate

    def test_the_canonical_record_is_labelled_after_one_reconcile(self):
        issue, duplicate = self._duplicate_pair()
        problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(problem, str) for problem in problems))
        self.assertTrue(any("aaa-dupe.md" in problem for problem in problems), problems)
        parked = self.tracker.get(issue["id"])
        self.assertIn("sofa:needs-inspection", parked["labels"])
        self.assertIn("aaa-dupe.md", parked["notes"])
        self.assertTrue(duplicate.is_file())
        self.assertTrue((self.tracker.issues / f"{issue['id']}.md").is_file())

    def test_a_park_problem_joins_the_report(self):
        issue, _ = self._duplicate_pair()
        with mock.patch.object(self.tracker, "_park", return_value="park problem: sentinel"):
            problems = self.tracker.reconcile()
        self.assertIn("park problem: sentinel", problems)

    def _invalid_state_pair(self, field, value):
        issue = self.tracker.create(title="t", type="chore")
        (self.tracker.history_dir / f"{issue['id']}.jsonl").unlink()
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state[field] = value
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        duplicate = self.tracker.issues / "aaa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        return issue, state_path, duplicate

    def _refusal_asserts(self, issue, state_path, duplicate, field, was):
        problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(problem, str) for problem in problems))
        self.assertIn(
            f"cannot adopt {issue['id']}: {state_path.name} has an invalid {field}", problems)
        parked = self.tracker.get(issue["id"])
        self.assertIn("sofa:needs-inspection", parked["labels"])
        self.assertIn(f"invalid {field} (was {was})", parked["notes"])
        self.assertFalse(
            any(row["event"] == "imported" for row in self.tracker.history(issue["id"])))
        self.assertTrue(duplicate.is_file())
        self.assertTrue((self.tracker.issues / f"{issue['id']}.md").is_file())

    def test_a_state_with_a_string_rev_is_refused_and_parked(self):
        issue, state_path, duplicate = self._invalid_state_pair("rev", "x")
        self._refusal_asserts(issue, state_path, duplicate, "rev", "'x'")

    def test_a_state_with_a_boolean_rev_is_refused_and_parked(self):
        issue, state_path, duplicate = self._invalid_state_pair("rev", True)
        self._refusal_asserts(issue, state_path, duplicate, "rev", "True")

    def test_a_state_with_an_unknown_status_is_refused_and_parked(self):
        issue, state_path, duplicate = self._invalid_state_pair("status", "bogus")
        self._refusal_asserts(issue, state_path, duplicate, "status", "'bogus'")

    def test_no_disputed_file_is_ever_deleted(self):
        issue, duplicate = self._duplicate_pair()
        before = sorted(path.name for path in self.tracker.issues.iterdir())
        self.tracker.reconcile()
        after = sorted(path.name for path in self.tracker.issues.iterdir())
        self.assertEqual(after, before)
        self.assertTrue(duplicate.is_file())
        self.assertTrue((self.tracker.issues / f"{issue['id']}.md").is_file())


if __name__ == "__main__":
    unittest.main()