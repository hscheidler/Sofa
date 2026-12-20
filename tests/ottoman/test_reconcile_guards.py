"""Guards for the reconcile repair paths added with the unreadable-state fix.

Task sofa-1e213293e390433cc166df3070a46ab6. The reconcile scan is a health
report: one damaged master, state, history log or memory note must never abort
it, and each repair path (adoption, refusal, parking, drift, tombstone, the
claim fast path) is pinned here.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ottoman.store import PARK, Tracker


def _read_state(root, iid):
    path = Path(root) / "issues" / f"{iid}.state.json"
    return path, json.loads(path.read_text(encoding="utf-8"))


def _write_state(root, iid, state):
    path = Path(root) / "issues" / f"{iid}.state.json"
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


class ReconcileGuardTest(unittest.TestCase):
    def test_memory_note_with_malformed_yaml_is_named_and_sweep_continues(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            (tracker.memory_dir / "broken.md").write_text(
                "---\nlinks: [unterminated\ntitle: x\n---\n\nbody\n", encoding="utf-8")
            (tracker.memory_dir / "other.md").write_text(
                "---\nkey: other\nlinks:\n  - missing\n---\n\nbody\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn("memory/broken.md has unreadable or malformed front matter", problems)
            self.assertIn("memory/other.md links missing target missing", problems)

    def test_corrupt_history_is_named_and_scan_continues(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            first = tracker.create(title="a")
            second = tracker.create(title="b")
            (Path(root) / "history" / f"{first['id']}.jsonl").write_bytes(b"\xff")
            (Path(root) / "issues" / f"{second['id']}.state.json").write_bytes(b"{")
            problems = tracker.reconcile()
            self.assertIn(f"unreadable history for {first['id']}: {first['id']}.jsonl", problems)
            self.assertIn(f"unreadable state: {second['id']}.state.json", problems)

    def test_adoption_of_no_history_pair_writes_imported_line(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            history = Path(root) / "history" / f"{iid}.jsonl"
            history.unlink()
            problems = tracker.reconcile()
            self.assertEqual(problems, [])
            events = [json.loads(line) for line in history.read_text(encoding="utf-8").splitlines() if line]
            self.assertEqual([event["event"] for event in events], ["imported"])
            self.assertEqual(events[0]["rev"], 1)

    def test_adoption_refuses_invalid_rev_and_parks_the_record(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            _, state = _read_state(root, iid)
            state["rev"] = "not-a-number"
            _write_state(root, iid, state)
            problems = tracker.reconcile()
            self.assertEqual(len(problems), 1)
            self.assertIn("cannot adopt", problems[0])
            self.assertIn("invalid rev", problems[0])
            row = tracker.get(iid)
            self.assertIn(PARK, row["labels"])
            self.assertIn("invalid rev", row["notes"])

    def test_disk_only_master_gains_state_and_imported_line(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.state.json").unlink()
            (Path(root) / "history" / f"{iid}.jsonl").unlink()
            problems = tracker.reconcile()
            self.assertEqual(problems, [])
            _, state = _read_state(root, iid)
            self.assertEqual(state["status"], "open")
            self.assertEqual(state["rev"], 1)
            self.assertEqual(len(state["master_sha256"]), 64)

    def test_duplicate_id_is_parked_once_across_runs(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / "dup-copy.md").write_text(
                f"---\nid: {iid}\ntitle: copy\n---\n\ncopy\n", encoding="utf-8")
            tracker.reconcile()
            first = tracker.get(iid)["notes"]
            tracker.reconcile()
            second = tracker.get(iid)["notes"]
            self.assertEqual(first, second)
            self.assertEqual(first.count("dup-copy.md"), 1)
            self.assertIn(PARK, tracker.get(iid)["labels"])

    def test_duplicate_without_state_half_reports_missing_state(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.state.json").unlink()
            (Path(root) / "issues" / "dup-copy.md").write_text(
                f"---\nid: {iid}\ntitle: copy\n---\n\ncopy\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn(f"duplicate id {iid}: dup-copy.md claims it; kept {iid}.md", problems)
            self.assertIn(f"unreadable state: {iid}.state.json", problems)

    def test_drift_reports_hash_mismatch_and_rev_ahead_as_conflict(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            master = Path(root) / "issues" / f"{iid}.md"
            master.write_text(master.read_text(encoding="utf-8") + "\nextra\n", encoding="utf-8")
            _, state = _read_state(root, iid)
            state["rev"] = 5
            _write_state(root, iid, state)
            problems = tracker.reconcile()
            self.assertEqual(len(problems), 1)
            self.assertTrue(problems[0].startswith(f"reconcile conflict for {iid}: "))
            self.assertIn("state rev 5", problems[0])

    def test_missing_pair_is_named_then_tombstoned(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.md").unlink()
            (Path(root) / "issues" / f"{iid}.state.json").unlink()
            first = tracker.reconcile()
            self.assertIn(f"missing master and state for {iid}: history records it, nothing was recreated", first)
            with (Path(root) / "history" / f"{iid}.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps({"at": "2024-01-01T00:00:00Z", "rev": 2, "event": "deleted"}) + "\n")
            second = tracker.reconcile()
            self.assertIn(f"tombstoned {iid}: history records a deleted event and no files remain", second)

    def test_state_without_master_is_named_and_parked(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.md").unlink()
            problems = tracker.reconcile()
            self.assertIn(f"state without a master: {iid}.state.json", problems)
            _, state = _read_state(root, iid)
            self.assertIn(PARK, state["labels"])

    def test_claim_by_id_uses_the_fast_path(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            claimed = tracker.claim("worker", ttl=60, attribute={"id": iid})
            self.assertEqual(claimed["assignee"], "worker")
            self.assertEqual(claimed["status"], "in_progress")
            self.assertIsNone(tracker.claim("other", ttl=60, attribute={"id": iid}))
            self.assertIsNone(tracker.claim("worker", ttl=60, attribute={"id": "sofa-missing"}))
            lines = (Path(root) / "history" / f"{iid}.jsonl").read_text(encoding="utf-8").splitlines()
            events = [json.loads(line) for line in lines if line]
            self.assertEqual(events[-1]["event"], "claimed")

    def test_memory_links_defects_are_named(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            (tracker.memory_dir / "scalar.md").write_text(
                "---\nkey: scalar\nlinks: nope\n---\n\nbody\n", encoding="utf-8")
            (tracker.memory_dir / "number.md").write_text(
                "---\nkey: number\nlinks:\n  - 1\n---\n\nbody\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn("memory/scalar.md has a non-list links value", problems)
            self.assertIn("memory/number.md has non-string links target 1", problems)

    def test_write_that_cannot_be_made_durable_raises(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            with mock.patch("ottoman.store.os.fsync", side_effect=OSError("no fsync")):
                with self.assertRaises(OSError):
                    tracker.create(title="a")

    def test_parked_bump_records_a_parked_history_event(self):
        """A parked pair's rev bump lands in the log, so the next sweep reads no drift."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            (Path(root) / "issues" / f"{iid}.md").unlink()
            tracker.reconcile()
            _, state = _read_state(root, iid)
            log = Path(root) / "history" / f"{iid}.jsonl"
            events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
            self.assertEqual(events[-1]["event"], "parked")
            self.assertEqual(events[-1]["rev"], state["rev"])
            second = tracker.reconcile()
            self.assertTrue(all(not p.startswith("reconcile conflict for") for p in second), second)
            again = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
            self.assertEqual([e["event"] for e in again], ["created", "parked"])
