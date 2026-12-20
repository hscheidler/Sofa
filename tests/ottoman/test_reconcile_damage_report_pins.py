"""Executing pins for two reconcile damage arms the review left unexecuted.

Task sofa-1e213293e390433cc166df3070a46ab6. A master read fault inside
_adopt() is named per pair and the sweep keeps the problems it finds after it,
and a duplicate master over a damaged canonical state half names that one file
once instead of once per path that reports it.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ottoman.store import Tracker

DANGLING = "memory/dangling.md links missing target missing"


class AdoptReadFaultTest(unittest.TestCase):
    def test_a_master_read_fault_in_adopt_is_named_and_the_report_survives(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            (tracker.memory_dir / "dangling.md").write_text(
                "---\nkey: dangling\nlinks:\n  - missing\n---\n\nbody\n", encoding="utf-8")
            real_read_bytes = Path.read_bytes

            def unreadable_master(path):
                if path.name.endswith(".md"):
                    raise OSError("master unreadable")
                return real_read_bytes(path)

            with mock.patch.object(Path, "read_bytes", unreadable_master):
                problems = tracker.reconcile()
            self.assertIn(f"could not read {iid}: master unreadable", problems)
            self.assertIn(DANGLING, problems)


class DuplicateArmNamingTest(unittest.TestCase):
    def _duplicate(self, root, iid):
        path = Path(root) / "issues" / "dup-copy.md"
        path.write_text(f"---\nid: {iid}\ntitle: copy\n---\n\ncopy\n", encoding="utf-8")

    def test_a_corrupt_canonical_state_is_named_once(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            state_path = Path(root) / "issues" / f"{iid}.state.json"
            state_path.write_bytes(b"{")
            self._duplicate(root, iid)
            problems = tracker.reconcile()
            self.assertEqual(problems.count(f"unreadable state: {iid}.state.json"), 1, problems)
            self.assertIn(f"duplicate id {iid}: dup-copy.md claims it; kept {iid}.md", problems)
            self.assertEqual(len(problems), 2, problems)
            self.assertEqual(state_path.read_bytes(), b"{")

    def test_a_missing_canonical_state_is_named_once(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.state.json").unlink()
            self._duplicate(root, iid)
            problems = tracker.reconcile()
            self.assertEqual(problems.count(f"unreadable state: {iid}.state.json"), 1, problems)
            self.assertIn(f"missing state for {iid}", problems)
            self.assertFalse((Path(root) / "issues" / f"{iid}.state.json").exists())


if __name__ == "__main__":
    unittest.main()
