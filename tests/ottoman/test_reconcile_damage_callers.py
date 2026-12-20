"""Executing guards for damage-hold boundaries the review findings left unpinned.

Claim and list walks must survive a damaged state half: claim by id reads the
record as unavailable and leaves its bytes alone, list keeps the record visible
held for a person with no invented rev, status or lease. The reconcile arms this
task's diff touched — a corrupt or non-object history log and the stray-master
mismatch branch — must name the damage and keep scanning.
"""

import json
import tempfile
import unittest
from pathlib import Path

from ottoman.store import PARK, Tracker


class DamageCallerSurvivalTest(unittest.TestCase):
    def test_claim_by_id_reads_a_corrupt_state_as_unavailable(self):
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
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            path = Path(root) / "issues" / f"{iid}.state.json"
            path.write_bytes(b"7")
            self.assertIsNone(tracker.claim("worker", ttl=60, attribute={"id": iid}))
            self.assertEqual(path.read_bytes(), b"7")

    def test_list_keeps_a_record_whose_state_half_is_corrupt(self):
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

    def test_a_corrupt_history_is_named_and_the_sweep_reaches_the_tombstone(self):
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

    def test_a_non_object_history_row_does_not_abort_the_duplicate_sweep(self):
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            with (Path(root) / "history" / f"{iid}.jsonl").open("a", encoding="utf-8") as stream:
                stream.write("123\n")
            duplicate = Path(root) / "issues" / "dup-copy.md"
            duplicate.write_text(f"---\nid: {iid}\ntitle: copy\n---\n\ncopy\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn(f"duplicate id {iid}: dup-copy.md claims it; kept {iid}.md", problems)
            self.assertIn(PARK, tracker.get(iid)["labels"])

    def test_a_stray_master_claiming_a_missing_id_is_reported_and_parked(self):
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
            self.assertIn(f"reconcile: {iid}.state.json has no {iid}.md; deleted nothing", state["notes"])
            self.assertTrue(stray.is_file())

    def test_claim_over_the_listing_claims_a_healthy_record_and_skips_the_held_one(self):
        """A claim with no attribute walks the listing: the held record is skipped, its bytes untouched."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            held = tracker.create(title="a")["id"]
            healthy = tracker.create(title="b")["id"]
            path = Path(root) / "issues" / f"{held}.state.json"
            path.write_bytes(b"{")
            claimed = tracker.claim("worker", ttl=60)
            self.assertIsNotNone(claimed)
            self.assertEqual(claimed["id"], healthy)
            self.assertEqual(path.read_bytes(), b"{")
            log = Path(root) / "history" / f"{held}.jsonl"
            events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
            self.assertEqual([event["event"] for event in events], ["created"])

    def test_list_keeps_a_record_whose_master_half_is_corrupt(self):
        """A damaged master must not abort the listing: the record lists held for a person."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            path = Path(root) / "issues" / f"{iid}.md"
            path.write_bytes(b"\xff\xfe\x00broken master")
            before = path.read_bytes()
            rows = tracker.list()
            self.assertEqual([row["id"] for row in rows], [iid])
            self.assertIn(PARK, rows[0]["labels"])
            for invented in ("rev", "status", "lease"):
                self.assertNotIn(invented, rows[0])
            self.assertEqual(path.read_bytes(), before)

    def test_listing_survives_every_master_damage_kind_and_skips_a_stateless_master(self):
        """Every master damage kind reconcile names survives the listing; a master with no state half is skipped."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            healthy = tracker.create(title="healthy")["id"]
            utf8 = tracker.create(title="bad utf8")["id"]
            (Path(root) / "issues" / f"{utf8}.md").write_bytes(b"\xff\xfe\x00broken master")
            nofm = tracker.create(title="no front matter")["id"]
            (Path(root) / "issues" / f"{nofm}.md").write_text("no front matter here\n", encoding="utf-8")
            badyaml = tracker.create(title="bad yaml")["id"]
            (Path(root) / "issues" / f"{badyaml}.md").write_text("---\na: [\n---\n\nbody\n", encoding="utf-8")
            stateless = tracker.create(title="stateless")["id"]
            (Path(root) / "issues" / f"{stateless}.md").write_text("---\nid: mangled\ntitle: x\n---\n\nbody\n", encoding="utf-8")
            (Path(root) / "issues" / f"{stateless}.state.json").unlink()
            rows = tracker.list()
            ids = [row["id"] for row in rows]
            self.assertIn(healthy, ids)
            self.assertIn(utf8, ids)
            self.assertIn(nofm, ids)
            self.assertIn(badyaml, ids)
            self.assertNotIn(stateless, ids)
            held = next(row for row in rows if row["id"] == utf8)
            self.assertIn(PARK, held["labels"])

    def test_a_damaged_master_without_a_state_half_is_skipped_not_listed(self):
        """An unreadable master whose state half is gone has no record to hold: skipped, never listed."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            healthy = tracker.create(title="healthy")["id"]
            damaged = tracker.create(title="damaged")["id"]
            path = Path(root) / "issues" / f"{damaged}.md"
            path.write_bytes(b"\xff\xfe\x00broken master")
            before = path.read_bytes()
            (Path(root) / "issues" / f"{damaged}.state.json").unlink()
            rows = tracker.list()
            ids = [row["id"] for row in rows]
            self.assertEqual(ids, [healthy])
            self.assertNotIn(damaged, ids)
            self.assertEqual(path.read_bytes(), before)

    def test_walks_survive_a_damaged_master_and_the_bytes_stay_put(self):
        """list, snapshot, reap and claim all survive one damaged master; nothing on disk is rewritten."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            healthy = tracker.create(title="healthy", type="chore")["id"]
            damaged = tracker.create(title="damaged")["id"]
            path = Path(root) / "issues" / f"{damaged}.md"
            path.write_bytes(b"\xff\xfe\x00broken master")
            before = path.read_bytes()
            history_before = (Path(root) / "history" / f"{damaged}.jsonl").read_bytes()
            rows = tracker.list()
            self.assertIn(healthy, [row["id"] for row in rows])
            self.assertIn(damaged, [row["id"] for row in rows])
            snap = tracker.snapshot()
            self.assertIn(str(Path(root) / "issues" / f"{damaged}.state.json"), snap)
            self.assertEqual(tracker.reap(), [])
            claimed = tracker.claim("worker", ttl=60)
            self.assertIsNotNone(claimed)
            self.assertEqual(claimed["id"], healthy)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual((Path(root) / "history" / f"{damaged}.jsonl").read_bytes(), history_before)

    def test_the_master_hold_coexists_with_the_state_half_hold_and_healthy_rows(self):
        """The listing hold for a damaged master coexists with the state-half hold and healthy rows."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            healthy = tracker.create(title="healthy")["id"]
            damaged_master = tracker.create(title="bad master")["id"]
            master_path = Path(root) / "issues" / f"{damaged_master}.md"
            master_path.write_bytes(b"\xff\xfe\x00broken master")
            damaged_state = tracker.create(title="bad state")["id"]
            state_path = Path(root) / "issues" / f"{damaged_state}.state.json"
            state_path.write_bytes(b"{")
            rows = tracker.list()
            ids = [row["id"] for row in rows]
            self.assertIn(healthy, ids)
            self.assertIn(damaged_master, ids)
            self.assertIn(damaged_state, ids)
            master_row = next(row for row in rows if row["id"] == damaged_master)
            state_row = next(row for row in rows if row["id"] == damaged_state)
            for row in (master_row, state_row):
                self.assertIn(PARK, row["labels"])
                for invented in ("rev", "status", "lease"):
                    self.assertNotIn(invented, row)
            self.assertEqual(master_path.read_bytes(), b"\xff\xfe\x00broken master")
            self.assertEqual(state_path.read_bytes(), b"{")

    def test_the_listing_hold_record_shape_is_pinned(self):
        """The held row carries exactly the hold posture: id, PARK and an empty body."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            path = Path(root) / "issues" / f"{iid}.md"
            path.write_bytes(b"\xff\xfe\x00broken master")
            row = next(r for r in tracker.list() if r["id"] == iid)
            self.assertEqual(sorted(row.keys()), ["body", "id", "labels"])
            self.assertEqual(row["labels"], [PARK])
            self.assertEqual(row["body"], "")
            self.assertEqual(row["id"], iid)

    def test_reconcile_still_names_the_master_the_listing_holds(self):
        """reconcile remains the single namer of the damaged master; the listing hold writes nothing."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            healthy = tracker.create(title="healthy")["id"]
            damaged = tracker.create(title="damaged")["id"]
            path = Path(root) / "issues" / f"{damaged}.md"
            path.write_bytes(b"\xff\xfe\x00broken master")
            before = path.read_bytes()
            rows = tracker.list()
            self.assertIn(damaged, [row["id"] for row in rows])
            problems = tracker.reconcile()
            self.assertIn(f"unreadable master: {damaged}.md", problems)
            self.assertFalse(any(healthy + ".md" in problem for problem in problems), problems)
            self.assertEqual(path.read_bytes(), before)

    def test_a_duplicate_over_a_non_object_state_is_named_and_reported(self):
        """A duplicate master over a canonical non-object state half names both problems and keeps the bytes."""
        with tempfile.TemporaryDirectory() as root:
            tracker = Tracker(root)
            iid = tracker.create(title="a")["id"]
            state_path = Path(root) / "issues" / f"{iid}.state.json"
            state_path.write_bytes(b"7")
            duplicate = Path(root) / "issues" / "dup-copy.md"
            duplicate.write_text(f"---\nid: {iid}\ntitle: copy\n---\n\ncopy\n", encoding="utf-8")
            problems = tracker.reconcile()
            self.assertIn(f"duplicate id {iid}: dup-copy.md claims it; kept {iid}.md", problems)
            self.assertIn(f"unreadable state: {iid}.state.json", problems)
            self.assertEqual(state_path.read_bytes(), b"7")


if __name__ == "__main__":
    unittest.main()
