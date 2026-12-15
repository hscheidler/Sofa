"""Ottoman: the git-plain-files tracker."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from ottoman import IssueError, Tracker, merge_metadata


class MergeTests(unittest.TestCase):
    def test_arrays_replace_and_scalars_overwrite(self):
        old = {"sofa": {"step_runs": ["a", "b"], "next_step": "classify"}}
        patch = {"sofa": {"step_runs": ["b"], "next_step": "plan"}}
        merged = merge_metadata(old, patch)
        self.assertEqual(merged["sofa"]["step_runs"], ["b"])   # a shrinking array must take effect
        self.assertEqual(merged["sofa"]["next_step"], "plan")

    def test_a_writer_appends_by_handing_back_the_whole_array(self):
        old = {"sofa": {"step_runs": ["a"]}}
        merged = merge_metadata(old, {"sofa": {"step_runs": [*old["sofa"]["step_runs"], "b"]}})
        self.assertEqual(merged["sofa"]["step_runs"], ["a", "b"])

    def test_null_removes_a_key(self):
        self.assertEqual(merge_metadata({"a": 1, "b": 2}, {"a": None}), {"b": 2})


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tracker = Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")
        self.addCleanup(self.tmp.cleanup)

    def test_create_and_get_round_trip(self):
        issue = self.tracker.create(title="Fix the thing", body="Details.", type="defect",
                                    labels=["sofa:q-internal-issues"], priority=3)
        self.assertTrue(issue["id"].startswith("sofa-"))
        self.assertEqual(issue["status"], "open")
        self.assertEqual(issue["rev"], 1)
        self.assertEqual(issue["body"], "Details.")
        self.assertEqual(self.tracker.get(issue["id"])["title"], "Fix the thing")

    def test_ids_are_unique_and_opaque(self):
        ids = {self.tracker.create(title=f"t{i}")["id"] for i in range(20)}
        self.assertEqual(len(ids), 20)
        self.assertNotIn("1", ids.pop().split("-", 1)[1][:1] or "x")  # opaque suffix, not a counter

    def test_master_and_state_split(self):
        issue = self.tracker.create(title="t", type="chore")
        updated = self.tracker.update(issue["id"], set={"priority": 1, "work_class": "defect"})
        self.assertEqual(updated["rev"], 2)
        master = (self.tracker.issues / f"{issue['id']}.md").read_text(encoding="utf-8")
        state = json.loads((self.tracker.issues / f"{issue['id']}.state.json").read_text(encoding="utf-8"))
        self.assertIn("type: chore", master)
        self.assertNotIn("work_class", master)
        self.assertEqual(state["work_class"], "defect")

    def test_metadata_replaces_arrays_and_merges_objects(self):
        issue = self.tracker.create(title="t", metadata={"sofa": {"step_runs": ["a"]}})
        self.tracker.update(issue["id"], metadata={"sofa": {"step_runs": ["b"], "next": "plan"}})
        meta = self.tracker.get(issue["id"])["metadata"]["sofa"]
        self.assertEqual(meta["step_runs"], ["b"])   # arrays replace, so a deduped list can shrink
        self.assertEqual(meta["next"], "plan")

    def test_guard_refuses_a_stale_write(self):
        issue = self.tracker.create(title="t")
        self.tracker.claim("worker", ttl=60, type="chore")
        with self.assertRaises(IssueError):
            self.tracker.update(issue["id"], set={"priority": 4}, guard={"assignee": None})

    def test_labels_add_and_remove(self):
        issue = self.tracker.create(title="t", labels=["a"])
        updated = self.tracker.update(issue["id"], add_labels=["b"], remove_labels=["a"])
        self.assertEqual(sorted(updated["labels"]), ["b"])

    def test_links(self):
        parent = self.tracker.create(title="parent")
        child = self.tracker.create(title="child")
        self.tracker.link(child["id"], parent["id"], "depends-on")
        self.assertEqual(self.tracker.links(child["id"]), [{"type": "depends-on", "target": parent["id"]}])
        self.tracker.unlink(child["id"], parent["id"], "depends-on")
        self.assertEqual(self.tracker.links(child["id"]), [])

    def test_close_and_reopen(self):
        issue = self.tracker.create(title="t")
        self.assertEqual(self.tracker.close(issue["id"], "done")["status"], "closed")
        self.assertEqual(self.tracker.reopen(issue["id"])["status"], "open")

    @unittest.skipIf(os.name == "nt", "Windows cannot replace a file another process has open")
    def test_a_reader_never_sees_a_partial_issue_file(self):
        import threading
        issue = self.tracker.create(title="T", body="x" * 20000)
        errors, stop = [], threading.Event()

        def rewrite():
            while not stop.is_set():
                self.tracker.update(issue["id"], set={"body": "y" * 20000})

        worker = threading.Thread(target=rewrite, daemon=True)
        worker.start()
        try:
            for _ in range(3000):
                try:
                    self.tracker.get(issue["id"])
                except IssueError as exc:
                    errors.append(str(exc))
        finally:
            stop.set()
            worker.join()
        self.assertEqual(errors, [])

    def test_writes_leave_no_temporary_file(self):
        issue = self.tracker.create(title="t", body="b")
        self.tracker.update(issue["id"], set={"body": "c"})
        self.assertEqual(list(self.tracker.issues.glob("*.tmp")), [])

    def test_list_filters(self):
        self.tracker.create(title="a", type="defect", labels=["q1"])
        self.tracker.create(title="b", type="chore", labels=["q1", "q2"])
        self.assertEqual({r["title"] for r in self.tracker.list(labels=["q1"])}, {"a", "b"})
        self.assertEqual({r["title"] for r in self.tracker.list(labels=["q2"])}, {"b"})
        self.assertEqual({r["title"] for r in self.tracker.list(label_any=["q2"], type="chore")}, {"b"})
        self.assertEqual(self.tracker.count(type="defect"), 1)

    def test_claim_is_a_lease_and_expires(self):
        issue = self.tracker.create(title="t", type="chore")
        claimed = self.tracker.claim("worker", ttl=100, type="chore")
        self.assertEqual(claimed["id"], issue["id"])
        self.assertEqual(claimed["assignee"], "worker")
        self.assertEqual(claimed["status"], "in_progress")
        self.assertEqual(self.tracker.claim("other", ttl=100, type="chore"), None)  # none left
        self.assertEqual(self.tracker.reap(now=claimed["lease"]["expires"] + 1), [issue["id"]])
        self.assertIsNone(self.tracker.get(issue["id"])["lease"])
        self.assertEqual(self.tracker.get(issue["id"])["status"], "open")

    def test_claim_by_direct_id_only_claims_that_open_unassigned_record(self):
        first = self.tracker.create(title="first", type="chore", labels=["q"])
        second = self.tracker.create(title="second", type="chore", labels=["q"])
        claimed = self.tracker.claim("worker", ttl=100, attribute={"id": second["id"]})
        self.assertEqual(claimed["id"], second["id"])
        self.assertEqual(self.tracker.claim("other", ttl=100, attribute={"id": second["id"]}), None)
        self.assertEqual(self.tracker.claim("other", ttl=100, attribute={"id": "sofa-missing"}), None)
        self.assertIsNone(self.tracker.get(first["id"])["assignee"])
        self.assertEqual(self.tracker.claim("other", ttl=100, attribute={"id": first["id"]})["id"], first["id"])

    def test_release_requires_the_token(self):
        self.tracker.create(title="t", type="chore")
        token = self.tracker.claim("worker", ttl=100, type="chore")["lease"]["token"]
        with self.assertRaises(IssueError):
            self.tracker.release("bogus")
        self.assertIsNone(self.tracker.release(token)["lease"])

    def test_memory(self):
        self.tracker.memory_put("ledger-theory", "The ledger is append-only.", source=["sofa-1"])
        self.assertEqual(self.tracker.memory_get("ledger-theory")["text"], "The ledger is append-only.")
        self.assertEqual([m["key"] for m in self.tracker.memory_search()], ["ledger-theory"])

    def test_attachments_are_content_addressed(self):
        handle = self.tracker.attach(b"crash", "crash.log")
        self.assertEqual(self.tracker.attachment(handle["sha256"]), b"crash")
        self.assertEqual(self.tracker.attach(b"crash", "crash.log")["sha256"], handle["sha256"])

    def test_history_records_events(self):
        issue = self.tracker.create(title="t")
        self.tracker.update(issue["id"], set={"priority": 1})
        events = [row["event"] for row in self.tracker.history(issue["id"])]
        self.assertEqual(events, ["created", "updated"])

    def test_reconcile_reports_a_missing_state(self):
        issue = self.tracker.create(title="t")
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        self.assertTrue(any(issue["id"] in problem for problem in self.tracker.reconcile()))

    def test_reconcile_returns_a_list_of_strings(self):
        self.tracker.create(title="t")
        report = self.tracker.reconcile()
        self.assertIsInstance(report, list)
        self.assertTrue(all(isinstance(row, str) for row in report))

    def test_writes_record_content_hashes(self):
        issue = self.tracker.create(title="t", body="b")
        self.tracker.update(issue["id"], set={"priority": 1})
        master = (self.tracker.issues / f"{issue['id']}.md").read_bytes()
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state_bytes = state_path.read_bytes()
        updated = self.tracker.history(issue["id"])[-1]
        self.assertEqual(updated["master_sha256"],
                         hashlib.sha256(master).hexdigest())
        self.assertEqual(updated["state_sha256"],
                         hashlib.sha256(state_bytes).hexdigest())
        self.assertEqual(json.loads(state_bytes)["master_sha256"],
                         hashlib.sha256(master).hexdigest())

    def test_an_event_key_cannot_overwrite_the_recorded_hashes(self):
        issue = self.tracker.create(title="t", body="b")
        front, state, body = self.tracker._read(issue["id"])
        state["rev"] = int(state.get("rev", 1)) + 1
        self.tracker._write(issue["id"], front, state, body,
                            event={"event": "updated", "master_sha256": "bogus",
                                   "state_sha256": "bogus"})
        master = (self.tracker.issues / f"{issue['id']}.md").read_bytes()
        state_bytes = (self.tracker.issues / f"{issue['id']}.state.json").read_bytes()
        line = self.tracker.history(issue["id"])[-1]
        self.assertEqual(line["master_sha256"], hashlib.sha256(master).hexdigest())
        self.assertEqual(line["state_sha256"], hashlib.sha256(state_bytes).hexdigest())

    def test_a_state_without_hashes_still_reads(self):
        issue = self.tracker.create(title="t")
        path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state.pop("master_sha256", None)
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        self.assertEqual(self.tracker.get(issue["id"])["title"], "t")


    def test_reconcile_imports_a_master_and_state_on_disk_only(self):
        issue = self.tracker.create(title="t", type="chore")
        (self.tracker.history_dir / f"{issue['id']}.jsonl").unlink()
        self.assertEqual(self.tracker.reconcile(), [])
        self.assertEqual(self.tracker.get(issue["id"])["title"], "t")
        imported = [row for row in self.tracker.history(issue["id"]) if row["event"] == "imported"]
        self.assertEqual(len(imported), 1)
        master = (self.tracker.issues / f"{issue['id']}.md").read_bytes()
        self.assertEqual(imported[0]["master_sha256"], hashlib.sha256(master).hexdigest())

    def test_reconcile_parks_a_duplicate_id(self):
        issue = self.tracker.create(title="t")
        duplicate = self.tracker.issues / "sofa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        (self.tracker.issues / "sofa-dupe.state.json").write_text(
            json.dumps({"schema": 1, "id": issue["id"], "rev": 1, "status": "open"}, indent=2) + "\n",
            encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(any("sofa-dupe.md" in problem for problem in problems))
        parked = self.tracker.get(issue["id"])
        self.assertIn("sofa:needs-inspection", parked["labels"])
        self.assertIn("sofa-dupe.md", parked["notes"])
        self.assertTrue(duplicate.is_file())
        self.assertTrue((self.tracker.issues / f"{issue['id']}.md").is_file())

    def test_reconcile_imports_a_master_alone(self):
        issue = self.tracker.create(title="t", type="chore")
        master = self.tracker.issues / f"{issue['id']}.md"
        before = master.read_bytes()
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        (self.tracker.history_dir / f"{issue['id']}.jsonl").unlink()
        self.assertEqual(self.tracker.reconcile(), [])
        state = json.loads((self.tracker.issues / f"{issue['id']}.state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["rev"], 1)
        self.assertEqual(state["status"], "open")
        self.assertEqual(master.read_bytes(), before)
        imported = [row for row in self.tracker.history(issue["id"]) if row["event"] == "imported"]
        self.assertEqual(len(imported), 1)

    def test_reconcile_parks_a_state_id_mismatch(self):
        issue = self.tracker.create(title="t")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["id"] = "sofa-other"
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(any("state id mismatch" in problem for problem in problems))
        parked = self.tracker.get(issue["id"])
        self.assertIn("sofa:needs-inspection", parked["labels"])
        self.assertIn(state_path.name, parked["notes"])
        self.assertTrue(state_path.is_file())

    def test_reconcile_parks_an_orphan_state(self):
        issue = self.tracker.create(title="t")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        (self.tracker.issues / f"{issue['id']}.md").unlink()
        problems = self.tracker.reconcile()
        self.assertTrue(any("state without a master" in problem for problem in problems))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertIn("sofa:needs-inspection", state["labels"])
        self.assertIn(state_path.name, state["notes"])
        self.assertTrue(state_path.is_file())

    def test_reconcile_reports_an_unreadable_orphan_state(self):
        issue = self.tracker.create(title="t")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        (self.tracker.issues / f"{issue['id']}.md").unlink()
        state_path.write_text("{not json", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(any("unreadable state" in problem for problem in problems))
        self.assertEqual(state_path.read_text(encoding="utf-8"), "{not json")

    def test_reconcile_reports_a_master_without_a_usable_id(self):
        issue = self.tracker.create(title="t")
        text = (self.tracker.issues / f"{issue['id']}.md").read_text(encoding="utf-8")
        text = text.replace(f"id: {issue['id']}", "id: ../escape", 1)
        (self.tracker.issues / "sofa-escape.md").write_text(text, encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(any("master without a usable id" in problem for problem in problems))
        self.assertFalse((self.tracker.root.parent / "escape.state.json").exists())

    def test_reconcile_adopt_refreshes_a_stale_state_hash(self):
        issue = self.tracker.create(title="t")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["master_sha256"] = "stale"
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        (self.tracker.history_dir / f"{issue['id']}.jsonl").unlink()
        self.assertEqual(self.tracker.reconcile(), [])
        master = (self.tracker.issues / f"{issue['id']}.md").read_bytes()
        state_bytes = state_path.read_bytes()
        self.assertEqual(json.loads(state_bytes)["master_sha256"], hashlib.sha256(master).hexdigest())
        imported = [row for row in self.tracker.history(issue["id"]) if row["event"] == "imported"]
        self.assertEqual(len(imported), 1)
        self.assertEqual(imported[0]["master_sha256"], hashlib.sha256(master).hexdigest())
        self.assertEqual(imported[0]["state_sha256"], hashlib.sha256(state_bytes).hexdigest())

    def test_reconcile_park_is_idempotent(self):
        issue = self.tracker.create(title="t")
        duplicate = self.tracker.issues / "sofa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        (self.tracker.issues / "sofa-dupe.state.json").write_text(
            json.dumps({"schema": 1, "id": issue["id"], "rev": 1, "status": "open"}, indent=2) + "\n",
            encoding="utf-8")
        self.tracker.reconcile()
        self.tracker.reconcile()
        parked = self.tracker.get(issue["id"])
        self.assertEqual(parked["notes"].count("sofa-dupe.md"), 1)
        self.assertEqual(parked["labels"].count("sofa:needs-inspection"), 1)

    def test_reconcile_imports_before_parking_a_duplicate(self):
        issue = self.tracker.create(title="t")
        (self.tracker.history_dir / f"{issue['id']}.jsonl").unlink()
        duplicate = self.tracker.issues / "aaa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        self.tracker.reconcile()
        imported = [row for row in self.tracker.history(issue["id"]) if row["event"] == "imported"]
        self.assertEqual(len(imported), 1)
        self.assertIn("sofa:needs-inspection", self.tracker.get(issue["id"])["labels"])

    def test_reconcile_reports_a_foreign_master_edit(self):
        issue = self.tracker.create(title="t", body="b")
        master = self.tracker.issues / f"{issue['id']}.md"
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        recorded = json.loads(state_path.read_text(encoding="utf-8"))["master_sha256"]
        history_before = self.tracker.history(issue["id"])
        tampered = master.read_text(encoding="utf-8") + "foreign edit\n"
        master.write_text(tampered, encoding="utf-8")
        problems = self.tracker.reconcile()
        # C2: a hand-edited master is reported once, naming the file and the hash disagreement.
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(master.name, problems[0])
        self.assertTrue(any(token in problems[0] for token in ("hash", "sha")), problems[0])
        # Reported, never adopted or overwritten: recorded hash, history and bytes stay.
        self.assertEqual(
            json.loads(state_path.read_text(encoding="utf-8"))["master_sha256"], recorded)
        self.assertEqual(self.tracker.history(issue["id"]), history_before)
        self.assertEqual(master.read_text(encoding="utf-8"), tampered)
        self.assertEqual(self.tracker.get(issue["id"])["title"], "t")

    def test_reconcile_reports_state_ahead_of_history(self):
        issue = self.tracker.create(title="t")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["rev"] = int(state["rev"]) + 1
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        # C3: a rev bumped without a history event is named with id and rev disagreement.
        self.assertTrue(
            any(issue["id"] in problem and "rev" in problem for problem in problems), problems)
        # Reported, not merged: the hand-set rev stays on disk.
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["rev"], 2)

    def test_reconcile_reports_conflict_when_master_and_state_both_moved(self):
        issue = self.tracker.create(title="t", body="b")
        master = self.tracker.issues / f"{issue['id']}.md"
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        recorded = json.loads(state_path.read_text(encoding="utf-8"))["master_sha256"]
        history_before = self.tracker.history(issue["id"])
        tampered = master.read_text(encoding="utf-8") + "foreign edit\n"
        master.write_text(tampered, encoding="utf-8")
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["rev"] = int(state["rev"]) + 1
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        # Both signals moved at once: one combined conflict line, never two reports and never a merge.
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("conflict", problems[0])
        self.assertIn(issue["id"], problems[0])
        self.assertIn(master.name, problems[0])
        self.assertIn("sha256", problems[0])
        self.assertIn("state rev 2", problems[0])
        self.assertIn("history rev 1", problems[0])
        # Reported, never repaired: recorded hash, on-disk bytes, rev and history all stay.
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["master_sha256"], recorded)
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["rev"], 2)
        self.assertEqual(self.tracker.history(issue["id"]), history_before)
        self.assertEqual(master.read_text(encoding="utf-8"), tampered)
        self.assertEqual(self.tracker.get(issue["id"])["title"], "t")

    def test_reconcile_reports_a_dangling_memory_link(self):
        self.tracker.memory_put("dangling-source", "text", links=["missing-key"])
        self.tracker.memory_put("kept-key", "text")
        problems = self.tracker.reconcile()
        # C5: a links target absent from memory/ is reported, naming the note
        # file and the missing target; a resolvable target is not reported.
        self.assertTrue(
            any("memory/dangling-source.md" in problem and "missing-key" in problem
                for problem in problems), problems)
        self.assertFalse(any("kept-key" in problem for problem in problems), problems)

    def test_reconcile_never_resurrects_an_unrecorded_deletion(self):
        # C6: an id history still records whose files are gone is reported,
        # never imported or recreated; with a 'deleted' event it is reported as
        # tombstoned and the files stay absent.
        # No 'deleted' event, state file removed: reported, not recreated.
        stripped = self.tracker.create(title="stripped")
        (self.tracker.issues / f"{stripped['id']}.state.json").unlink()
        # No 'deleted' event, both files removed: still reported, not recreated.
        vanished = self.tracker.create(title="vanished")
        (self.tracker.issues / f"{vanished['id']}.md").unlink()
        (self.tracker.issues / f"{vanished['id']}.state.json").unlink()
        # A recorded deletion: reported as tombstoned, files stay absent.
        tombstoned = self.tracker.create(title="tombstoned")
        (self.tracker.issues / f"{tombstoned['id']}.md").unlink()
        (self.tracker.issues / f"{tombstoned['id']}.state.json").unlink()
        with (self.tracker.history_dir / f"{tombstoned['id']}.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps({"at": "1970-01-01T00:00:00Z", "rev": 2, "event": "deleted"}) + "\n")
        problems = self.tracker.reconcile()
        self.assertTrue(any(stripped["id"] in problem for problem in problems), problems)
        self.assertFalse((self.tracker.issues / f"{stripped['id']}.state.json").exists())
        self.assertTrue(any(vanished["id"] in problem for problem in problems), problems)
        self.assertFalse((self.tracker.issues / f"{vanished['id']}.md").exists())
        self.assertFalse((self.tracker.issues / f"{vanished['id']}.state.json").exists())
        self.assertEqual(
            [row for row in self.tracker.history(vanished["id"]) if row["event"] == "imported"], [])
        self.assertTrue(
            any(tombstoned["id"] in problem and "tombstoned" in problem for problem in problems), problems)
        self.assertFalse((self.tracker.issues / f"{tombstoned['id']}.md").exists())
        self.assertFalse((self.tracker.issues / f"{tombstoned['id']}.state.json").exists())

    def test_reconcile_reports_a_corrupt_history_and_keeps_the_rest_of_the_report(self):
        # _missing_pair promises a corrupt log is reported instead of raised: a health sweep that stops at the
        # first damaged file hides every problem behind it. An unparseable line and a line that parses to a
        # non-object are both damage, and neither may cost the operator the rest of the report.
        unparseable = self.tracker.create(title="unparseable")
        (self.tracker.issues / f"{unparseable['id']}.md").unlink()
        (self.tracker.issues / f"{unparseable['id']}.state.json").unlink()
        (self.tracker.history_dir / f"{unparseable['id']}.jsonl").write_text(
            json.dumps({"at": "1970-01-01T00:00:00Z", "rev": 1, "event": "created"}) + "\nnot json at all\n",
            encoding="utf-8")
        non_object = self.tracker.create(title="non-object")
        (self.tracker.issues / f"{non_object['id']}.md").unlink()
        (self.tracker.issues / f"{non_object['id']}.state.json").unlink()
        (self.tracker.history_dir / f"{non_object['id']}.jsonl").write_text(
            json.dumps({"at": "1970-01-01T00:00:00Z", "rev": 1, "event": "created"}) + "\n123\n",
            encoding="utf-8")
        # A second, unrelated problem proves the sweep did not stop at the first damaged file.
        self.tracker.memory_put("dangling-source", "text", links=["missing-key"])
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and unparseable["id"] in problem for problem in problems),
            problems)
        self.assertTrue(
            any("unreadable history" in problem and non_object["id"] in problem for problem in problems),
            problems)
        self.assertTrue(
            any("memory/dangling-source.md" in problem and "missing-key" in problem
                for problem in problems), problems)
        # Reported, never repaired: the damaged bytes stay on disk and nothing is recreated from them.
        self.assertIn("not json at all",
                      (self.tracker.history_dir / f"{unparseable['id']}.jsonl").read_text(encoding="utf-8"))
        self.assertIn("123",
                      (self.tracker.history_dir / f"{non_object['id']}.jsonl").read_text(encoding="utf-8"))
        self.assertFalse((self.tracker.issues / f"{unparseable['id']}.md").exists())
        self.assertFalse((self.tracker.issues / f"{non_object['id']}.md").exists())

    def test_reconcile_is_idempotent(self):
        # C7: on a clean fixture a second reconcile() returns [] and touches
        # nothing - no re-adoption, no re-parking, no rewritten bytes.
        first = self.tracker.create(title="first", body="b1", type="chore")
        second = self.tracker.create(title="second", type="defect", labels=["q"])
        self.tracker.update(first["id"], set={"priority": 1})
        self.assertEqual(self.tracker.reconcile(), [])
        before = {}
        for path in sorted(self.tracker.root.rglob("*")):
            if path.is_file():
                before[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(self.tracker.reconcile(), [])
        after = {}
        for path in sorted(self.tracker.root.rglob("*")):
            if path.is_file():
                after[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(after, before)
        self.assertEqual(self.tracker.get(first["id"])["title"], "first")
        self.assertEqual(self.tracker.get(second["id"])["title"], "second")

    def test_reconcile_corrupt_duplicate_history_is_reported_and_never_adopted(self):
        # C5: the duplicate-id branch must not adopt over an unreadable history. The wrong change is
        # treating the corrupt log as empty and appending an 'imported' line into damaged bytes; the
        # branch skips the adopt, names the unreadable history, parks and deletes nothing.
        issue = self.tracker.create(title="t")
        duplicate = self.tracker.issues / "sofa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        (self.tracker.issues / "sofa-dupe.state.json").write_text(
            json.dumps({"schema": 1, "id": issue["id"], "rev": 1, "status": "open"}, indent=2) + "\n",
            encoding="utf-8")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        before = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        imported = [row for row in self.tracker.history(issue["id"]) if row.get("event") == "imported"]
        self.assertEqual(imported, [])
        self.assertEqual(history_path.read_bytes(), before)
        self.assertTrue(duplicate.is_file())

    def test_reconcile_corrupt_history_with_missing_state_is_reported_and_creates_nothing(self):
        # C5: a missing state half with an unreadable history is reported, and no state is created and
        # nothing adopted — the corrupt log is the only evidence and must stay the only evidence.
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

    def test_reconcile_corrupt_history_at_adopt_when_empty_is_reported_and_never_adopted(self):
        # C5: the adopt-when-empty branch must not treat an unreadable history as an empty one: the pair
        # is reported as unreadable history, nothing is adopted, no bytes are written.
        issue = self.tracker.create(title="t", body="b")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text("{not json\n", encoding="utf-8")
        before_master = (self.tracker.issues / f"{issue['id']}.md").read_bytes()
        before_state = state_path.read_bytes()
        before_history = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertTrue(
            any("unreadable history" in problem and issue["id"] in problem for problem in problems),
            problems)
        self.assertEqual((self.tracker.issues / f"{issue['id']}.md").read_bytes(), before_master)
        self.assertEqual(state_path.read_bytes(), before_state)
        self.assertEqual(history_path.read_bytes(), before_history)

    def test_history_itself_keeps_raising_on_a_corrupt_log(self):
        # C6: the guard lives in reconcile, not in history(): a direct history() call on a damaged log
        # still raises, so planning.py and storage.py keep their current failure mode.
        issue = self.tracker.create(title="t")
        (self.tracker.history_dir / f"{issue['id']}.jsonl").write_text("{not json\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.tracker.history(issue["id"])

    def test_reconcile_reports_a_damaged_memory_note_and_keeps_the_rest_of_the_report(self):
        # A note memory_put cannot write (hand-edited, truncated, foreign writer) must not turn the health
        # report into a crash: the note is named and the other problems are still returned.
        self.tracker.memory_put("dangling-source", "text", links=["missing-key"])
        (self.tracker.memory_dir / "broken-note.md").write_text("no front matter here\n", encoding="utf-8")
        (self.tracker.memory_dir / "scalar-links.md").write_text(
            "---\nschema: 1\nkey: scalar-links\nlinks: not-a-list\n---\n\ntext\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(any("memory/broken-note.md" in problem for problem in problems), problems)
        self.assertTrue(any("memory/scalar-links.md" in problem for problem in problems), problems)
        self.assertTrue(
            any("memory/dangling-source.md" in problem and "missing-key" in problem
                for problem in problems), problems)


if __name__ == "__main__":
    unittest.main()
