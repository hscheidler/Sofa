"""Reproduction oracle: reconcile() names unreadable state and keeps scanning.

Task sofa-1e213293e390433cc166df3070a46ab6, done criteria C1 and C2. A corrupt
``issues/<id>.state.json`` must not abort the reconcile scan: reconcile()
returns one entry per corrupt pair, each naming 'unreadable state:' and its
own issue id, and the corrupt files stay byte-identical.
"""

import tempfile
import unittest
from pathlib import Path

from ottoman.store import Tracker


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
