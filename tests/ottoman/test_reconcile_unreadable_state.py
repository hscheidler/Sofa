"""Reproduction oracle: reconcile() names unreadable state and keeps scanning.

Task sofa-1e213293e390433cc166df3070a46ab6, done criteria C1 and C2. A corrupt
``issues/<id>.state.json`` must not abort the reconcile scan: reconcile()
returns one entry per corrupt pair, each naming 'unreadable state:' and its
own issue id, and the corrupt files stay byte-identical.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ottoman.store import PARK, Tracker  # store exposes Tracker, not Store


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

    # --- read-side caller survival: claim and list on a damaged state half -------------------

    def test_claim_by_id_reads_a_corrupt_state_as_unavailable(self):
        """A damaged state half makes the claim skip the record, not crash the claim step."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            first = tracker.create(title="a")
            second = tracker.create(title="b")
            path = Path(root) / "issues" / f"{first['id']}.state.json"
            path.write_bytes(b"{")
            self.assertIsNone(tracker.claim("worker", ttl=60, attribute={"id": first["id"]}))
            self.assertEqual(path.read_bytes(), b"{")
            self.assertIsNotNone(tracker.claim("worker", ttl=60, attribute={"id": second["id"]}))
            log = Path(root) / "history" / f"{first['id']}.jsonl"
            events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
            self.assertEqual([event["event"] for event in events], ["created"])

    def test_claim_by_id_reads_a_non_object_state_as_unavailable(self):
        """Valid JSON that is not an object skips the claim too, and the bytes stay put."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            path = Path(root) / "issues" / f"{iid}.state.json"
            path.write_bytes(b"7")
            self.assertIsNone(tracker.claim("worker", ttl=60, attribute={"id": iid}))
            self.assertEqual(path.read_bytes(), b"7")

    def test_list_keeps_a_record_whose_state_half_is_corrupt(self):
        """A listing still shows the damaged record held for a person, inventing no state fields."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            path = Path(root) / "issues" / f"{iid}.state.json"
            path.write_bytes(b"{")
            rows = tracker.list()
            self.assertEqual([row["id"] for row in rows], [iid])
            self.assertIn(PARK, rows[0]["labels"])
            for invented in ("rev", "status", "lease"):
                self.assertNotIn(invented, rows[0])
            self.assertEqual(path.read_bytes(), b"{")

    # --- reconcile arms left unexecuted by the guard files ----------------------------------

    def test_a_corrupt_history_is_named_and_the_sweep_reaches_the_tombstone(self):
        """The missing-pair arm names an undecodable log and the scan goes on to a later id."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            broken = tracker.create(title="a")["id"]
            whole = tracker.create(title="b")["id"]
            for iid in (broken, whole):
                (Path(root) / "issues" / f"{iid}.md").unlink()
                (Path(root) / "issues" / f"{iid}.state.json").unlink()
            (Path(root) / "history" / f"{broken}.jsonl").write_bytes(b"\xff")
            with (Path(root) / "history" / f"{whole}.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps({"at": "2024-01-01T00:00:00Z", "rev": 2, "event": "deleted"}) + "\n")
            problems = tracker.reconcile()
            self.assertIn(f"unreadable history for {broken}: {broken}.jsonl", problems)
            self.assertIn(f"tombstoned {whole}: history records a deleted event and no files remain", problems)

    def test_a_non_object_history_row_is_named_not_raised(self):
        """A log line that parses to a non-object is named, not an AttributeError out of the sweep."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.md").unlink()
            (Path(root) / "issues" / f"{iid}.state.json").unlink()
            log = Path(root) / "history" / f"{iid}.jsonl"
            row = {"at": "2024-01-01T00:00:00Z", "rev": 1, "event": "created"}
            log.write_text(json.dumps(row) + "\n123\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn(f"unreadable history for {iid}: {iid}.jsonl", problems)

    def test_a_stray_master_claiming_a_missing_id_is_reported_and_parked(self):
        """A foreign master claiming an id with no canonical master parks the state and keeps every file."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.md").unlink()
            stray = Path(root) / "issues" / f"{iid}-stray.md"
            stray.write_text(f"---\nid: {iid}\ntitle: stray\n---\n\nstray\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn(f"master id mismatch: {iid}-stray.md claims {iid}", problems)
            self.assertIn(f"state without a master: {iid}.state.json", problems)
            state = json.loads((Path(root) / "issues" / f"{iid}.state.json").read_text(encoding="utf-8"))
            self.assertIn(PARK, state["labels"])
            self.assertTrue(stray.is_file())

    def test_a_failed_repair_write_is_named_and_the_sweep_continues(self):
        """A write fault inside a repair is named per pair; the report keeps the problems behind it."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.state.json").unlink()
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            (tracker.memory_dir / "dangling.md").write_text(
                "---\nkey: dangling\nlinks:\n  - missing\n---\n\nbody\n", encoding="utf-8")
            with mock.patch("ottoman.store.os.fsync", side_effect=OSError("no fsync")):
                problems = tracker.reconcile()
            self.assertTrue(any(p.startswith(f"could not repair {iid}:") for p in problems), problems)
            self.assertIn("memory/dangling.md links missing target missing", problems)
            self.assertFalse((Path(root) / "issues" / f"{iid}.state.json").exists())
