"""Reproduction oracle: reconcile() names unreadable state and keeps scanning.

Task sofa-1e213293e390433cc166df3070a46ab6, done criteria C1 and C2. A corrupt
``issues/<id>.state.json`` must not abort the reconcile scan: reconcile()
returns one entry per corrupt pair, each naming 'unreadable state:' and its
own issue id, and the corrupt files stay byte-identical.
"""

import tempfile
import unittest
from pathlib import Path

from ottoman.store import Tracker  # store exposes Tracker, not Store


class ReconcileUnreadableStateTest(unittest.TestCase):
    """C1 runs this case green after the fix; C2 is the two-entry assertion."""

    def test_reconcile_names_unreadable_state_and_continues(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            first = tracker.create(title="a")
            second = tracker.create(title="b")
            ids = sorted([first["id"], second["id"]])
            state_paths = {
                iid: Path(root) / "issues" / f"{iid}.state.json" for iid in ids
            }
            for path in state_paths.values():
                path.write_bytes(b"{")
            problems = tracker.reconcile()
            self.assertIsInstance(problems, list)
            self.assertEqual(len(problems), 2)
            for iid, path in state_paths.items():
                self.assertIn(f"unreadable state: {iid}.state.json", problems)
                self.assertEqual(path.read_bytes(), b"{")

    def test_reconcile_names_invalid_utf8_state(self):
        """Invalid UTF-8 in a state file is reported, not raised.

        ``read_text`` raises UnicodeDecodeError before json.loads runs, so a
        partial write ending mid-multibyte character aborts the whole scan
        unless reconcile names that file too and keeps going.
        """
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            issue = tracker.create(title="a")
            iid = issue["id"]
            path = Path(root) / "issues" / f"{iid}.state.json"
            path.write_bytes(b"\xff{")
            problems = tracker.reconcile()
            self.assertIn(f"unreadable state: {iid}.state.json", problems)
            self.assertEqual(path.read_bytes(), b"\xff{")

    def test_reconcile_names_unreadable_state_under_duplicate_id(self):
        """A corrupt canonical state is named, not raised, on the duplicate-id path.

        The duplicate branch adopts or parks the canonical pair, and adopting parses
        the state file; without the same guard the scan aborts with a JSON error
        instead of reporting both the duplicate id and the unreadable state.
        """
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            duplicate = Path(root) / "issues" / "dup-copy.md"
            duplicate.write_text(f"---\nid: {iid}\ntitle: copy\n---\n\ncopy\n", encoding="utf-8")
            state_path = Path(root) / "issues" / f"{iid}.state.json"
            state_path.write_bytes(b"{")
            problems = tracker.reconcile()
            self.assertIn(f"duplicate id {iid}: dup-copy.md claims it; kept {iid}.md", problems)
            self.assertIn(f"unreadable state: {iid}.state.json", problems)
            self.assertEqual(state_path.read_bytes(), b"{")

    def test_reconcile_names_non_object_state(self):
        """A state file holding valid JSON that is not an object is named too.

        json.loads succeeds on ``7``, so only the isinstance guard raises; the
        entry must still be appended and the scan must still continue.
        """
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            first = tracker.create(title="a")
            second = tracker.create(title="b")
            ids = sorted([first["id"], second["id"]])
            for iid in ids:
                (Path(root) / "issues" / f"{iid}.state.json").write_bytes(b"7")
            problems = tracker.reconcile()
            self.assertEqual(len(problems), 2)
            for iid in ids:
                self.assertIn(f"unreadable state: {iid}.state.json", problems)

    def test_reconcile_continues_past_a_corrupt_state_to_a_later_problem(self):
        """One damaged state must not hide a problem the sweep finds afterwards.

        The memory-note sweep runs after the issue sweep, so a named dangling
        link in the same scan is proof that the corrupt state did not abort it.
        """
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.state.json").write_bytes(b"{")
            (tracker.memory_dir / "dangling.md").write_text(
                "---\nkey: dangling\nlinks:\n  - missing\n---\n\nbody\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn(f"unreadable state: {iid}.state.json", problems)
            self.assertIn("memory/dangling.md links missing target missing", problems)
