"""Executing guards for every guarded repair-write arm in reconcile().

A repair write that faults must be named for its pair and must not cost the sweep
the problems it already collected. Each case faults exactly one write: the state
rewrite through ``_atomic_write``, or the history append by patching
``Path.open`` for ``.jsonl`` only, so the two arms stay independent. Every case
seeds a dangling memory note, which the sweep reaches only after the issue loop,
so its presence proves the fault did not abort the report.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ottoman.store import PARK, Tracker

DANGLING = "memory/dangling.md links missing target missing"


def _fault_log_open():
    """Patch Path.open so only a history-log open or append raises OSError."""
    real = Path.open

    def opened(self, *args, **kwargs):
        if self.name.endswith(".jsonl"):
            raise OSError("log unwritable")
        return real(self, *args, **kwargs)

    return mock.patch.object(Path, "open", opened)


class ReconcileWriteFaultTest(unittest.TestCase):
    def _seeded(self, root):
        tracker = Tracker(root)
        iid = tracker.create(title="a")["id"]
        (tracker.memory_dir / "dangling.md").write_text(
            "---\nkey: dangling\nlinks:\n  - missing\n---\n\nbody\n", encoding="utf-8")
        return tracker, iid

    def _edited_master(self, root, iid):
        master = Path(root) / "issues" / f"{iid}.md"
        master.write_text(master.read_text(encoding="utf-8") + "\nextra\n", encoding="utf-8")
        return master

    def test_adopt_read_fault_is_named_and_the_report_survives(self):
        """A master unreadable between the sweep's listing and the adoption is named for its pair."""
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            real_read_bytes = Path.read_bytes

            def unreadable_master(path):
                if path.name.endswith(".md"):
                    raise OSError("master unreadable")
                return real_read_bytes(path)

            with mock.patch.object(Path, "read_bytes", unreadable_master):
                problems = tracker.reconcile()
            self.assertIn(f"could not read {iid}: master unreadable", problems)
            self.assertIn(DANGLING, problems)

    def test_adopt_state_write_fault_is_named_and_the_report_survives(self):
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            self._edited_master(root, iid)
            with mock.patch("ottoman.store._atomic_write", side_effect=OSError("no write")):
                problems = tracker.reconcile()
            self.assertIn(f"could not write {iid}.state.json: no write", problems)
            self.assertIn(DANGLING, problems)

    def test_adopt_history_append_fault_is_named_and_the_report_survives(self):
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            self._edited_master(root, iid)
            with _fault_log_open():
                problems = tracker.reconcile()
            self.assertIn(f"could not write {iid}.jsonl: log unwritable", problems)
            self.assertIn(DANGLING, problems)
            state = json.loads((Path(root) / "issues" / f"{iid}.state.json").read_text(encoding="utf-8"))
            self.assertEqual(len(state["master_sha256"]), 64)

    def test_park_update_fault_is_named_and_the_duplicate_problem_survives(self):
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            duplicate = Path(root) / "issues" / "dup-copy.md"
            duplicate.write_text(f"---\nid: {iid}\ntitle: copy\n---\n\ncopy\n", encoding="utf-8")
            with mock.patch("ottoman.store._atomic_write", side_effect=OSError("no write")):
                problems = tracker.reconcile()
            self.assertIn(f"duplicate id {iid}: dup-copy.md claims it; kept {iid}.md", problems)
            self.assertIn(f"could not write {iid}.state.json: no write", problems)
            self.assertIn(DANGLING, problems)

    def test_park_state_write_fault_is_named_and_the_report_survives(self):
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            (Path(root) / "issues" / f"{iid}.md").unlink()
            with mock.patch("ottoman.store._atomic_write", side_effect=OSError("no write")):
                problems = tracker.reconcile()
            self.assertIn(f"state without a master: {iid}.state.json", problems)
            self.assertIn(f"could not write {iid}.state.json: no write", problems)
            self.assertIn(DANGLING, problems)

    def test_park_state_history_append_fault_is_named_and_the_label_lands(self):
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            (Path(root) / "issues" / f"{iid}.md").unlink()
            with _fault_log_open():
                problems = tracker.reconcile()
            self.assertIn(f"state without a master: {iid}.state.json", problems)
            self.assertIn(f"could not write {iid}.jsonl: log unwritable", problems)
            self.assertIn(DANGLING, problems)
            state = json.loads((Path(root) / "issues" / f"{iid}.state.json").read_text(encoding="utf-8"))
            self.assertIn(PARK, state["labels"])

    def test_refusal_park_write_fault_is_named_and_no_imported_line_lands(self):
        """A faulted park inside the invalid-status refusal arm reaches the returned report."""
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            state_path = Path(root) / "issues" / f"{iid}.state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["status"] = "draft"
            state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            with mock.patch("ottoman.store._atomic_write", side_effect=OSError("no write")):
                problems = tracker.reconcile()
            self.assertIn(f"cannot adopt {iid}: could not write {iid}.state.json: no write", problems)
            self.assertIn(DANGLING, problems)
            self.assertFalse((Path(root) / "history" / f"{iid}.jsonl").exists())

    def test_rev_fix_write_fault_is_named_and_the_report_survives(self):
        """A faulted rev-normalisation write inside the invalid-rev refusal arm reaches the report."""
        with tempfile.TemporaryDirectory() as root:
            tracker, iid = self._seeded(root)
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            state_path = Path(root) / "issues" / f"{iid}.state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["rev"] = "not-a-number"
            state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            with mock.patch("ottoman.store._atomic_write", side_effect=OSError("no write")):
                problems = tracker.reconcile()
            self.assertIn(f"could not write {iid}.state.json: no write", problems)
            self.assertIn(DANGLING, problems)
            self.assertFalse((Path(root) / "history" / f"{iid}.jsonl").exists())
            on_disk = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(on_disk["rev"], "not-a-number")


if __name__ == "__main__":
    unittest.main()
