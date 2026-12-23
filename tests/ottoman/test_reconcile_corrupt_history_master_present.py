"""Guards: the issues-loop history reads in Tracker.reconcile() survive a damaged log.

A corrupt history .jsonl is damage the health sweep must survive: the three history reads in the
issues loop must treat an unreadable log as a reported problem, never as an empty log to import
over, and nothing may be written to the damaged bytes. history() itself keeps raising, so the
guard lives in reconcile only (criterion C6).
"""

import json
import subprocess
import sys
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
        # The missing-state branch must also name the damaged log rather than treating it as an
        # empty one: base behaviour reports only the missing half, so this pins the new report.
        orphan = self.tracker.create(title="orphan")
        (self.tracker.issues / f"{orphan['id']}.state.json").unlink()
        orphan_history = self.tracker.history_dir / f"{orphan['id']}.jsonl"
        orphan_history.write_text("{not json\n", encoding="utf-8")
        orphan_before = orphan_history.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and orphan["id"] in problem for problem in problems),
            problems)
        self.assertEqual(orphan_history.read_bytes(), orphan_before)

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
        # Missing-state damage must also be named as unreadable, not only as a missing state.
        extra = self.tracker.create(title="extra")
        (self.tracker.issues / f"{extra['id']}.state.json").unlink()
        extra_history = self.tracker.history_dir / f"{extra['id']}.jsonl"
        extra_history.write_text("{not json\n", encoding="utf-8")
        extra_before = extra_history.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and extra["id"] in problem for problem in problems),
            problems)
        self.assertEqual(extra_history.read_bytes(), extra_before)

    def test_history_itself_keeps_raising_on_a_corrupt_log(self):
        # C6: the guard lives in reconcile, not in history(): reconcile() must first survive
        # the damaged log and name it, and then a direct history() call on that same damaged
        # log must still raise, so planning.py and storage.py keep their failure mode. If the
        # try/except moves inside history(), the direct call stops raising and this fails.
        issue = self.tracker.create(title="t")
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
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

    def test_existing_reconcile_contracts_stay_green_after_the_history_guard(self):
        # C5: adding the unreadable-history guard must not change reconcile()'s existing
        # contract: it returns list[str], adopts a pair with no history, parks duplicates,
        # state-id mismatches and orphan state, and keeps the master-hash drift wording.
        damaged = self.tracker.create(title="damaged")
        (self.tracker.issues / f"{damaged['id']}.state.json").unlink()
        damaged_history = self.tracker.history_dir / f"{damaged['id']}.jsonl"
        damaged_history.write_text("{not json\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(problem, str) for problem in problems), problems)
        self.assertTrue(
            any("unreadable history" in problem and damaged["id"] in problem for problem in problems),
            problems)

        ready = self.tracker.create(title="ready")
        (self.tracker.history_dir / f"{ready['id']}.jsonl").unlink()
        self.tracker.reconcile()
        self.assertIn("imported", [row["event"] for row in self.tracker.history(ready["id"])])

        duplicate = self.tracker.create(title="duplicate")
        duplicate_master = self.tracker.issues / "sofa-c5-duplicate.md"
        duplicate_master.write_bytes((self.tracker.issues / f"{duplicate['id']}.md").read_bytes())
        (self.tracker.issues / "sofa-c5-duplicate.state.json").write_text(
            json.dumps({"schema": 1, "id": duplicate["id"], "rev": 1, "status": "open"}) + "\n",
            encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(any("sofa-c5-duplicate.md" in problem for problem in problems), problems)
        self.assertIn("sofa:needs-inspection", self.tracker.get(duplicate["id"])["labels"])

        mismatch = self.tracker.create(title="mismatch")
        mismatch_state = self.tracker.issues / f"{mismatch['id']}.state.json"
        state = json.loads(mismatch_state.read_text(encoding="utf-8"))
        state["id"] = "sofa-other"
        mismatch_state.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(any("state id mismatch" in problem for problem in problems), problems)
        self.assertIn("sofa:needs-inspection", self.tracker.get(mismatch["id"])["labels"])

        orphan = self.tracker.create(title="orphan")
        (self.tracker.issues / f"{orphan['id']}.md").unlink()
        problems = self.tracker.reconcile()
        self.assertTrue(any("state without a master" in problem for problem in problems), problems)

        tampered = self.tracker.create(title="tampered", body="b")
        master = self.tracker.issues / f"{tampered['id']}.md"
        master.write_text(master.read_text(encoding="utf-8") + "foreign edit\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertIn(
            f"master hash mismatch for {tampered['id']}: {master.name} sha256 differs from the "
            "recorded master_sha256",
            problems)

    def test_the_touched_files_stay_lint_and_type_clean(self):
        # C7: the configured lint and types checks must still exit 0 on the candidate. The
        # promise is judged only after the change's own contract holds, so a reverted
        # implementation fails this case before the build-clean check is reached.
        issue = self.tracker.create(title="t")
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        before = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        self.assertEqual(history_path.read_bytes(), before)
        repo_root = Path(__file__).resolve().parents[2]
        touched = ["src/ottoman/store.py",
                   "tests/ottoman/test_reconcile_corrupt_history_master_present.py"]
        result = subprocess.run([sys.executable, "-m", "ruff", "check", *touched],
                                cwd=repo_root, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = subprocess.run([sys.executable, "-m", "mypy", "src/ottoman"],
                                cwd=repo_root, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_protected_acceptance_file_keeps_its_reconcile_pins(self):
        # C8: no edit may delete or weaken a protected pin in tests/ottoman/test_store.py to
        # make a broken reconcile() pass. The promise is judged only after the change's own
        # contract holds, so a reverted implementation fails before the pin check is reached.
        issue = self.tracker.create(title="t")
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        before = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        self.assertEqual(history_path.read_bytes(), before)
        protected = (Path(__file__).parent / "test_store.py").read_text(encoding="utf-8")
        self.assertIn("def test_reconcile_reports_a_foreign_master_edit(self):", protected)
        self.assertIn("def test_reconcile_never_resurrects_an_unrecorded_deletion(self):", protected)
        self.assertIn('self.assertEqual(self.tracker.history(issue["id"]), history_before)', protected)


if __name__ == "__main__":
    unittest.main()
