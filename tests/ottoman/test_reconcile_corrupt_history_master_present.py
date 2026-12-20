"""Guards: the issues-loop history reads in Tracker.reconcile() survive a damaged log.

A corrupt history .jsonl is damage the health sweep must survive: the three history reads in the
issues loop must treat an unreadable log as a reported problem, never as an empty log to import
over, and nothing may be written to the damaged bytes. history() itself keeps raising, so the
guard lives in reconcile only (criterion C6).
"""

import tempfile
import unittest
from pathlib import Path

from ottoman.store import Tracker


class ReconcileCorruptHistoryMasterPresent(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tracker = Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")
        self.addCleanup(self.tmp.cleanup)

    def test_reconcile_survives_a_corrupt_history_and_reports_the_id(self):
        # C1: reconcile() must return and name the damaged id. The wrong change is the
        # adopt-when-empty read letting JSONDecodeError abort the whole health sweep.
        issue = self.tracker.create(title="t")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        before = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        self.assertEqual(history_path.read_bytes(), before)

    def test_a_damaged_log_is_never_adopted_or_extended_and_no_state_is_created(self):
        # The missing-state read must not treat an unreadable log as an empty one: reconcile
        # reports the unreadable history and creates no state half; no bytes are written.
        issue = self.tracker.create(title="t")
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        before = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        self.assertFalse((self.tracker.issues / f"{issue['id']}.state.json").exists())
        self.assertEqual(history_path.read_bytes(), before)

    def test_a_corrupt_history_at_a_duplicate_id_is_reported_and_not_adopted(self):
        # The duplicate-id read must not treat an unreadable log as an empty one and adopt
        # over it: reconcile survives, names the unreadable history, writes no imported line.
        issue = self.tracker.create(title="t")
        duplicate = self.tracker.issues / "sofa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        state = '{"schema": 1, "id": "%s", "rev": 1, "status": "open"}\n' % issue["id"]
        (self.tracker.issues / "sofa-dupe.state.json").write_text(state, encoding="utf-8")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        self.assertNotIn('"event": "imported"', history_path.read_text(encoding="utf-8"))

    def test_history_itself_keeps_raising_on_a_corrupt_log(self):
        # C6: the guard lives in reconcile, not in history(): reconcile() must first survive
        # the damaged log and name it, and then a direct history() call on that same damaged
        # log must still raise, so planning.py and storage.py keep their failure mode. If the
        # try/except moves inside history(), the direct call stops raising and this fails.
        issue = self.tracker.create(title="t")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        before = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        with self.assertRaises(ValueError):
            self.tracker.history(issue["id"])
        self.assertEqual(history_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
