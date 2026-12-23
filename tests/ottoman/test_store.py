"""Ottoman: the git-plain-files tracker."""

import errno
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ottoman.store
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

    def test_a_write_that_fails_before_replace_leaves_no_temporary_file(self):
        with mock.patch("ottoman.store.new_id", return_value="sofa-failed-write"):
            with mock.patch("ottoman.store.os.replace",
                            side_effect=OSError(errno.ENOSPC, "no space")):
                with self.assertRaises(OSError):
                    self.tracker.create(title="t", body="b")
        self.assertEqual(list(self.tracker.issues.glob("*.tmp")), [])
        self.assertEqual(list(self.tracker.issues.glob("*.state.json")), [])
        self.assertEqual(self.tracker.list(), [])
        self.assertRaises(IssueError, self.tracker.get, "sofa-failed-write")

    def test_a_fsync_failure_after_the_rename_names_the_target_and_keeps_the_bytes(self):
        # 02ab: os.replace lands before the directory fsync, so a raise there must not read as a write that never
        # applied. The caller is told which path holds the new bytes and that durability is unverified, and the
        # pre-rename cleanup path is untouched: a bare errno would make a retry duplicate side effects.
        from ottoman.store import _atomic_write_bytes
        target = self.tracker.issues / "sofa-durable.md"
        with mock.patch("ottoman.store._fsync_dir", side_effect=OSError(errno.EIO, "io error")):
            with self.assertRaises(OSError) as caught:
                _atomic_write_bytes(target, b"new bytes")
        message = str(caught.exception)
        self.assertIn("applied but not verified durable", message)
        self.assertIn(str(target), message)
        self.assertEqual(target.read_bytes(), b"new bytes")
        self.assertEqual(list(self.tracker.issues.glob("*.tmp")), [])

    def test_a_fsync_failure_after_the_rename_keeps_the_exception_class(self):
        # The post-rename wrap names the applied-but-unverified write without flattening the failure: a
        # PermissionError stays a PermissionError and its strerror survives, so a handler that catches a
        # subclass or matches strerror still classifies it; an unset strerror reads as unknown, not "None".
        from ottoman.store import _atomic_write_bytes
        target = self.tracker.issues / "sofa-permission.md"
        with mock.patch("ottoman.store._fsync_dir",
                        side_effect=PermissionError(errno.EACCES, "permission denied")):
            with self.assertRaises(PermissionError) as caught:
                _atomic_write_bytes(target, b"new bytes")
        self.assertIn("applied but not verified durable", str(caught.exception))
        self.assertIn("permission denied", str(caught.exception))
        self.assertEqual(target.read_bytes(), b"new bytes")
        with mock.patch("ottoman.store._fsync_dir", side_effect=OSError(errno.EIO)):
            with self.assertRaises(OSError) as caught_bare:
                _atomic_write_bytes(target, b"later bytes")
        self.assertIn("unknown error", str(caught_bare.exception))

    def test_a_fsync_failure_before_the_rename_reports_no_applied_write(self):
        # 02ab's other half: an fsync that fails on the temp file never reaches os.replace, so the target keeps
        # its previous bytes and the raised error must not read as an applied-but-unverified write. Pinning both
        # modes keeps the post-rename wrap from swallowing the pre-rename cleanup path under one message.
        from ottoman.store import _atomic_write_bytes
        target = self.tracker.issues / "sofa-unapplied.md"
        _atomic_write_bytes(target, b"old bytes")
        with mock.patch("ottoman.store.os.fsync", side_effect=OSError(errno.EIO, "io error")):
            with self.assertRaises(OSError) as caught:
                _atomic_write_bytes(target, b"new bytes")
        self.assertNotIn("applied but not verified durable", str(caught.exception))
        self.assertEqual(target.read_bytes(), b"old bytes")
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
        # C4: the documented expiry contract still excludes string-dated notes
        # by default and reaches them with include_expired=True.
        self.tracker.memory_put("old-note", "Expired.", expires="2000-01-01T00:00:00Z")
        self.assertEqual([m["key"] for m in self.tracker.memory_search()], ["ledger-theory"])
        self.assertEqual([m["key"] for m in self.tracker.memory_search(include_expired=True)],
                         ["ledger-theory", "old-note"])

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

    def test_the_written_state_dict_and_get_expose_the_master_hash(self):
        # The pointer the state file carries, the dict the writer held, and get() must all name the same bytes.
        # A copy-form dump would leave the caller's dict without the hash while every file stayed correct, so
        # the dict is built the way create() builds one - no hash of its own - and the body changes, leaving a
        # stale hash from an earlier write unable to pass for the one _write just computed.
        issue = self.tracker.create(title="t", body="b")
        front, state, _ = self.tracker._read(issue["id"])
        state.pop("master_sha256", None)
        state["rev"] = int(state.get("rev", 1)) + 1
        self.tracker._write(issue["id"], front, state, "a different body", event={"event": "updated"})
        expected = hashlib.sha256((self.tracker.issues / f"{issue['id']}.md").read_bytes()).hexdigest()
        self.assertIn("master_sha256", state)   # only the in-place assignment can put it there
        self.assertEqual(state["master_sha256"], expected)
        self.assertEqual(self.tracker.get(issue["id"])["master_sha256"], expected)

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

    def test_an_unknown_state_key_still_reads(self):
        # c3: get() gaining a new top-level state key (master_sha256 today, anything tomorrow)
        # must not strand records: a consumer that whitelists state keys would reject every
        # record written by a newer writer, here already at create()'s own read-back.
        issue = self.tracker.create(title="t")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["future_key"] = "added by a newer writer"
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        self.assertEqual(self.tracker.get(issue["id"])["title"], "t")
        self.assertEqual(self.tracker.get(issue["id"])["future_key"], "added by a newer writer")
        from sofa.storage import _shape
        shaped = _shape({"id": issue["id"], "body": "body",
                         "created": "2026-01-01T00:00:00Z",
                         "future_key": "added by a newer writer"})
        self.assertEqual(shaped["future_key"], "added by a newer writer")

    def test_a_state_without_hashes_still_reads(self):
        issue = self.tracker.create(title="t")
        path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state.pop("master_sha256", None)
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        self.assertEqual(self.tracker.get(issue["id"])["title"], "t")

    def test_reconcile_names_a_non_object_state_per_file(self):
        # C3: a state half that parses to a non-object (valid JSON: [] or null) must
        # not reach state.get("id"), which needs a mapping: the sweep names each file
        # unreadable, one entry per file, and keeps the rest of the report.
        first = self.tracker.create(title="first")
        second = self.tracker.create(title="second")
        (self.tracker.issues / f"{first['id']}.state.json").write_bytes(b"[]")
        (self.tracker.issues / f"{second['id']}.state.json").write_bytes(b"null")
        problems = self.tracker.reconcile()
        self.assertEqual(len(problems), 2, problems)
        self.assertIn(f"unreadable state: {first['id']}.state.json", problems)
        self.assertIn(f"unreadable state: {second['id']}.state.json", problems)

    def test_reconcile_leaves_a_corrupt_state_half_byte_for_byte(self):
        # C4: the fix writes nothing to a state half it cannot read: the corrupt
        # bytes stay on disk as the evidence a person repairs, and the half is named.
        issue = self.tracker.create(title="t")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state_path.write_bytes(b"{not json")
        before = state_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertEqual(state_path.read_bytes(), before)
        self.assertIn(f"unreadable state: {state_path.name}", problems)

    def test_reconcile_reports_no_drift_for_a_healthy_pair(self):
        # C7: a readable canonical pair invents no drift: the unreadable-state
        # branch must not be entered on valid files.
        self.tracker.create(title="healthy")
        self.assertEqual(self.tracker.reconcile(), [])


    def test_reconcile_is_clean_after_a_write(self):
        # c6: the hash checks reconcile() is gaining must not manufacture a problem
        # for a record the store itself wrote; create + update stays clean.
        issue = self.tracker.create(title="t", body="b")
        self.tracker.update(issue["id"], set={"priority": 1})
        self.assertEqual(self.tracker.reconcile(), [])

    def test_reconcile_reports_a_tampered_master_once_naming_the_iid(self):
        # c8: hand-rewritten master bytes are reported exactly once, naming the
        # iid, and a healthy neighbour record stays out of the report.
        healthy = self.tracker.create(title="healthy")
        issue = self.tracker.create(title="t", body="b")
        master = self.tracker.issues / f"{issue['id']}.md"
        master.write_text(master.read_text(encoding="utf-8") + "foreign edit\n",
                          encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(issue["id"], problems[0])
        self.assertIn("master hash mismatch", problems[0])
        self.assertFalse(any(healthy["id"] in problem for problem in problems), problems)

    def test_reconcile_reports_a_state_edit_via_the_recorded_state_hash(self):
        # c9: an in-place state edit keeps the recorded keys, so only the newest
        # history line's state_sha256 can expose it; the problem names the iid.
        issue = self.tracker.create(title="t", body="b")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["labels"] = ["sneaky-edit"]
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertTrue(
            any(issue["id"] in problem and "state hash mismatch" in problem
                for problem in problems), problems)

    def test_reconcile_exempts_a_legacy_record_without_recorded_hashes(self):
        # c10: a record written before the hashes existed is exempt: reported as
        # clean, never rewritten and never migrated by a reconcile() sweep.
        issue = self.tracker.create(title="t", body="b")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state.pop("master_sha256", None)
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        rows = [json.loads(line) for line in history_path.read_text(encoding="utf-8").splitlines() if line]
        for row in rows:
            row.pop("master_sha256", None)
            row.pop("state_sha256", None)
        history_path.write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        before = (state_path.read_bytes(), history_path.read_bytes())
        self.assertEqual(self.tracker.reconcile(), [])
        self.assertEqual((state_path.read_bytes(), history_path.read_bytes()), before)

    def test_reconcile_tolerates_a_deleted_history_and_a_non_json_tail(self):
        # c11: a deleted history is repaired and the sweep comes back clean; a log that cannot be parsed is
        # named, never raised. The naming is not this task's choice: the protected guard
        # tests/ottoman/test_reconcile_guards.py test_corrupt_history_is_named_and_scan_continues pins the
        # 'unreadable history for <iid>: <iid>.jsonl' wording for a paired record, so the damaged-log half of
        # this case asserts the naming and a list of strings rather than [].
        issue = self.tracker.create(title="t")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.unlink()
        self.assertEqual(self.tracker.reconcile(), [])
        history_path.write_text(
            json.dumps({"at": "1970-01-01T00:00:00Z", "rev": 1, "event": "created"}) + "\n"
            "not json at all\n", encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(problem, str) for problem in problems))
        self.assertIn(f"unreadable history for {issue['id']}: {issue['id']}.jsonl", problems)

    def test_reconcile_reports_a_deleted_state_before_any_hash_check(self):
        # c12: the missing-state branch keeps its precedence over the hash branch:
        # a deleted state is named as missing, never as a hash mismatch.
        issue = self.tracker.create(title="t")
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        problems = self.tracker.reconcile()
        self.assertIn(f"missing state for {issue['id']}", problems)
        self.assertFalse(
            any(issue["id"] in problem and "hash mismatch" in problem for problem in problems),
            problems)

    def test_reconcile_survives_a_state_that_becomes_unreadable_mid_sweep(self):
        # The state is read once to pair the record and again to compare the recorded hash. A foreign
        # writer that removes or locks it between the two reads must not abort the sweep and hide every
        # other problem (finding b20f418b): the record is named unreadable, no hash is compared and the
        # report still comes back as a list of strings.
        issue = self.tracker.create(title="t", body="b")
        state_path = self.tracker.issues / f"{issue['id']}.state.json"
        real_read_bytes = Path.read_bytes

        def flaky_read_bytes(path):
            if path == state_path:
                raise FileNotFoundError(errno.ENOENT, "vanished mid-sweep", str(path))
            return real_read_bytes(path)

        with mock.patch.object(Path, "read_bytes", flaky_read_bytes):
            problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(problem, str) for problem in problems))
        self.assertTrue(
            any(problem.startswith(f"unreadable state for {issue['id']}") for problem in problems),
            problems)
        self.assertFalse(
            any(issue["id"] in problem and "hash mismatch" in problem for problem in problems),
            problems)

    def test_reconcile_survives_a_master_that_becomes_unreadable_mid_sweep(self):
        # Finding b20f418b covers both reads _drift makes, not only the state one: the master is read at the
        # top of the sweep and again for its hash. A foreign writer that removes it between the two reads must
        # be named, not raised, so one record's mid-sweep change cannot hide every other problem.
        issue = self.tracker.create(title="t", body="b")
        master_path = self.tracker.issues / f"{issue['id']}.md"
        real_read_bytes = Path.read_bytes

        def flaky_read_bytes(path):
            if path == master_path:
                raise FileNotFoundError(errno.ENOENT, "vanished mid-sweep", str(path))
            return real_read_bytes(path)

        with mock.patch.object(Path, "read_bytes", flaky_read_bytes):
            problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(problem, str) for problem in problems))
        self.assertTrue(
            any(problem.startswith(f"unreadable master for {issue['id']}") for problem in problems),
            problems)
        self.assertFalse(
            any(issue["id"] in problem and "hash mismatch" in problem for problem in problems),
            problems)

    def test_reconcile_tolerates_a_damaged_history_behind_a_duplicate_id(self):
        # A damaged log at the duplicate branch must not raise and must not be adopted: the
        # sweep names the duplicate, keeps both masters, and appends no imported event to
        # the damaged file (finding 6680c396).
        issue = self.tracker.create(title="t")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text(history_path.read_text(encoding="utf-8") + "not json at all\n",
                                encoding="utf-8")
        duplicate = self.tracker.issues / "sofa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        (self.tracker.issues / "sofa-dupe.state.json").write_text(
            json.dumps({"schema": 1, "id": issue["id"], "rev": 1, "status": "open"}, indent=2) + "\n",
            encoding="utf-8")
        problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(any("sofa-dupe.md" in problem for problem in problems), problems)
        self.assertNotIn('"imported"', history_path.read_text(encoding="utf-8"))
        self.assertTrue(duplicate.is_file())
        self.assertTrue((self.tracker.issues / f"{issue['id']}.md").is_file())

    def test_reconcile_tolerates_a_damaged_history_behind_a_missing_state(self):
        # The missing-state branch meets a log it cannot read: the pair is named as missing
        # its state, no state file is invented and nothing is appended to the damaged log
        # (findings 6680c396, d0823ef5).
        issue = self.tracker.create(title="t")
        history_path = self.tracker.history_dir / f"{issue['id']}.jsonl"
        history_path.write_text(history_path.read_text(encoding="utf-8") + "not json at all\n",
                                encoding="utf-8")
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        before = history_path.read_bytes()
        problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertIn(f"missing state for {issue['id']}", problems)
        self.assertEqual(history_path.read_bytes(), before)
        self.assertFalse((self.tracker.issues / f"{issue['id']}.state.json").exists())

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

    def test_reconcile_names_an_unreadable_master_and_keeps_the_rest_of_the_report(self):
        # e294679e: one damaged master must not abort the sweep and hide every problem behind it.
        healthy = self.tracker.create(title="healthy")
        (self.tracker.issues / f"{healthy['id']}.state.json").unlink()
        broken = self.tracker.issues / "aaa-broken.md"
        broken.write_bytes(b"\xff\xfe not utf-8")
        problems = self.tracker.reconcile()
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(problem, str) for problem in problems))
        self.assertIn("unreadable master: aaa-broken.md", problems)
        self.assertTrue(any(healthy["id"] in problem for problem in problems), problems)
        self.assertTrue(broken.is_file())

    def test_reconcile_names_a_history_only_id_without_recreating_it(self):
        # c9e4b393/1240b820: a history-only id is named with the missing-pair wording and nothing is recreated.
        vanished = self.tracker.create(title="vanished")
        (self.tracker.issues / f"{vanished['id']}.md").unlink()
        (self.tracker.issues / f"{vanished['id']}.state.json").unlink()
        problems = self.tracker.reconcile()
        self.assertIn(
            f"missing master and state for {vanished['id']}: history records it, nothing was recreated",
            problems)
        self.assertFalse((self.tracker.issues / f"{vanished['id']}.md").exists())
        self.assertFalse((self.tracker.issues / f"{vanished['id']}.state.json").exists())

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

    def test_reconcile_parks_a_duplicate_over_an_unreadable_state(self):
        # A duplicate master whose surviving state half cannot be read must not abort the health sweep.
        # Static trace of Tracker.reconcile: the duplicate branch discards _park's return value, so
        # "unreadable state" is never appended for this composition; the pin is the _park catch, which
        # keeps the sweep alive, names the duplicate and lets the missing-state line be reported too.
        issue = self.tracker.create(title="t")
        duplicate = self.tracker.issues / "sofa-dupe.md"
        master = self.tracker.issues / f"{issue['id']}.md"
        duplicate.write_bytes(master.read_bytes())
        (self.tracker.issues / f"{issue['id']}.state.json").unlink()
        problems = self.tracker.reconcile()
        self.assertTrue(any("sofa-dupe.md" in problem for problem in problems), problems)
        self.assertTrue(any(issue["id"] in problem and "missing state" in problem for problem in problems),
                        problems)
        self.assertEqual(duplicate.read_bytes(), master.read_bytes())
        self.assertFalse((self.tracker.issues / f"{issue['id']}.state.json").exists())
        self.assertFalse((self.tracker.issues / "sofa-dupe.state.json").exists())

    def test_reconcile_second_pass_keeps_problems_and_state_keys_stable(self):
        # C5: with the duplicate's state file present, the second reconcile must
        # not restack the park note or label, must return the same problem lines
        # as the first pass (stable, not empty: the drift is still reported), and
        # must leave the state keys _read hands back exactly as before.
        issue = self.tracker.create(title="t")
        duplicate = self.tracker.issues / "sofa-dupe.md"
        duplicate.write_bytes((self.tracker.issues / f"{issue['id']}.md").read_bytes())
        (self.tracker.issues / "sofa-dupe.state.json").write_text(
            json.dumps({"schema": 1, "id": issue["id"], "rev": 1, "status": "open"}, indent=2) + "\n",
            encoding="utf-8")
        duplicate_state = self.tracker.issues / "sofa-dupe.state.json"
        duplicate_state_before = duplicate_state.read_bytes()
        self.tracker.reconcile()
        first_problems = self.tracker.reconcile()
        _, state, _ = self.tracker._read(issue["id"])
        keys_before = sorted(state)
        history_before = self.tracker.history(issue["id"])
        second_problems = self.tracker.reconcile()
        self.assertEqual(second_problems, first_problems)
        _, state_after, _ = self.tracker._read(issue["id"])
        self.assertEqual(sorted(state_after), keys_before)
        self.assertEqual((state_after.get("labels") or []).count("sofa:needs-inspection"), 1)
        self.assertEqual((state_after.get("notes") or "").count("sofa-dupe.md"), 1)
        # The park lands on the surviving record only: the disputed state half and the
        # history stay the evidence a person reads, so neither may be rewritten.
        self.assertEqual(duplicate_state.read_bytes(), duplicate_state_before)
        self.assertEqual(self.tracker.history(issue["id"]), history_before)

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

    def test_reconcile_reports_an_unreadable_master_and_keeps_the_rest_of_the_report(self):
        # The loop head of reconcile() is the only reader that guards its own parse: a truncated master raises
        # yaml.YAMLError, which is not a ValueError, so the sweep must name it and keep the problems behind it.
        broken = self.tracker.issues / "sofa-broken.md"
        broken_text = "---\nid: sofa-broken\ntitle: [unclosed\n---\n\nbody\n"
        broken.write_text(broken_text, encoding="utf-8")
        missing = self.tracker.create(title="missing-state")
        (self.tracker.issues / f"{missing['id']}.state.json").unlink()
        problems = self.tracker.reconcile()
        self.assertTrue(all(isinstance(row, str) for row in problems), problems)
        self.assertTrue(any("unreadable master: sofa-broken.md" in problem for problem in problems), problems)
        self.assertTrue(any(missing["id"] in problem for problem in problems), problems)
        self.assertEqual(broken.read_text(encoding="utf-8"), broken_text)

    def test_reconcile_reports_a_master_whose_front_matter_is_not_a_mapping(self):
        # front.get below assumes a mapping: a YAML flow sequence that is valid YAML parses successfully and
        # binds a list, a bare scalar binds an int, and neither is the AttributeError-abort this guard exists
        # to prevent. '---\n---\n' is no use here: _split_master's `or {}` already turns empty front matter
        # into {}, so the list and the scalar are the two shapes that actually reach the isinstance branch.
        listed = self.tracker.issues / "sofa-listed.md"
        listed_text = "---\n- a\n- b\n---\n\nbody\n"
        listed.write_text(listed_text, encoding="utf-8")
        scalar = self.tracker.issues / "sofa-scalar.md"
        scalar_text = "---\n42\n---\n\nbody\n"
        scalar.write_text(scalar_text, encoding="utf-8")
        missing = self.tracker.create(title="missing-state")
        (self.tracker.issues / f"{missing['id']}.state.json").unlink()
        problems = self.tracker.reconcile()
        self.assertTrue(all(isinstance(row, str) for row in problems), problems)
        self.assertTrue(any("unreadable master: sofa-listed.md" in problem for problem in problems), problems)
        self.assertTrue(any("unreadable master: sofa-scalar.md" in problem for problem in problems), problems)
        self.assertTrue(any(missing["id"] in problem for problem in problems), problems)
        self.assertEqual(listed.read_text(encoding="utf-8"), listed_text)
        self.assertEqual(scalar.read_text(encoding="utf-8"), scalar_text)

    def test_reconcile_scope_leaves_the_other_state_readers_untouched(self):
        # C6: the unreadable-master guard is confined to the reconcile loop head. The other
        # readers of the state half - the _read reader, the _records reader and reconcile's
        # own state parse - are owned by other items, so a loop-head edit that leaks the guard
        # onto them is a wrong change. Each pinned line is matched as a full line, indentation
        # through trailing newline, so an appended guard argument cannot hide inside a superset.
        source = Path(ottoman.store.__file__).read_text(encoding="utf-8")
        readers = (
            # _read: the whole-record reader every get/update/claim path depends on.
            '        state = json.loads(state_path.read_text(encoding="utf-8"))\n'
            '        return front, state, body\n',
            # _records: the listing scan.
            '            state = json.loads(self._state_path(front["id"]).read_text(encoding="utf-8"))\n',
            # reconcile's own state parse sits in _state_or_problem, after the loop-head guard: pin
            # that reader's own path binding, since reconcile no longer holds the parse inline.
            '        path = self._state_path(iid)\n'
            '        try:\n'
            '            state = json.loads(path.read_text(encoding="utf-8"))\n',
        )
        for reader in readers:
            self.assertIn(reader, source, reader)

    def test_a_copied_in_pair_with_an_invalid_rev_or_status_is_refused_and_parked(self):
        # Refusal surface demanded by findings 263fe533/7d286fd6/629943dd: a copied-in pair whose
        # state carries a rev that is not a positive int or a status the store does not know is
        # refused adoption, parked with a note naming the original value, and never given an
        # 'imported' history line; both files stay and the report stays a list of strings.
        for field, value, was in (("rev", "x", "'x'"), ("rev", True, "True"),
                                  ("rev", 0, "0"), ("status", "bogus", "'bogus'")):
            with self.subTest(field=field, value=value):
                root = Path(self.tmp.name) / f"refused-{field}-{value}"
                tracker = Tracker(root, prefix="sofa")
                issue = tracker.create(title="t", type="chore")
                (tracker.history_dir / f"{issue['id']}.jsonl").unlink()
                state_path = tracker.issues / f"{issue['id']}.state.json"
                state = json.loads(state_path.read_text(encoding="utf-8"))
                state[field] = value
                state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
                duplicate = tracker.issues / "aaa-dupe.md"
                duplicate.write_bytes((tracker.issues / f"{issue['id']}.md").read_bytes())
                problems = tracker.reconcile()
                self.assertIsInstance(problems, list)
                self.assertTrue(all(isinstance(problem, str) for problem in problems))
                self.assertIn(
                    f"cannot adopt {issue['id']}: {state_path.name} has an invalid {field}",
                    problems)
                parked = tracker.get(issue["id"])
                self.assertIn("sofa:needs-inspection", parked["labels"])
                self.assertIn(f"invalid {field} (was {was})", parked["notes"])
                self.assertFalse(
                    any(row["event"] == "imported" for row in tracker.history(issue["id"])))
                self.assertTrue(duplicate.is_file())
                self.assertTrue((tracker.issues / f"{issue['id']}.md").is_file())
                # The refusal is on disk, not only in the returned record: a person opening the pair sees the
                # park label on the surviving state half and a rev _park_state can add one to, so the state
                # stays readable after the rev normalisation the refusal may have performed.
                on_disk = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertIn("sofa:needs-inspection", on_disk["labels"])
                self.assertIsInstance(on_disk["rev"], int)
                self.assertGreater(on_disk["rev"], 0)
                # A second sweep neither re-imports the refused pair nor stacks a second copy of its note.
                again = tracker.reconcile()
                self.assertIsInstance(again, list)
                self.assertLessEqual(
                    len([row for row in tracker.history(issue["id"])
                         if row["event"] == "imported"]), 1)
                self.assertEqual(tracker.get(issue["id"])["notes"].count(f"invalid {field}"), 1)

    def test_the_store_module_declares_no_new_dependency(self):
        # c1: hashlib at store.py:13 is stdlib, so the hash comparison the change
        # adds needs no dependency: every module the store imports stays stdlib or
        # the declared pyyaml, and the declared dependency set gains no entry. The
        # imports are read from the parsed tree, not line by line, so an import nested
        # inside a function body cannot slip past the check (finding e4bc7ea3).
        import ast
        import ottoman.store

        declared = {"hashlib", "json", "logging", "os", "pathlib", "tempfile",
                    "threading", "time", "yaml"}
        tree = ast.parse(Path(ottoman.store.__file__).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
        self.assertEqual(sorted(imported - declared), [])


class MemoryExpiresTests(unittest.TestCase):
    """Damaged or string-dated expires: a scan must continue and the contract must hold."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tracker = Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")
        self.addCleanup(self.tmp.cleanup)

    def _snapshot(self):
        return {str(p): p.read_bytes() for p in sorted(self.tracker.root.rglob("*")) if p.is_file()}

    def test_non_string_expires_does_not_abort_scan(self):
        # C1: the bad note is skipped and every note sorted behind it stays reachable.
        self.tracker.memory_put("aaa-bad-expiry", "Damaged front matter.", expires=1700000000)
        self.tracker.memory_put("note-a", "First healthy note.")
        self.tracker.memory_put("note-z", "Last healthy note.")
        self.assertEqual([m["key"] for m in self.tracker.memory_search()], ["note-a", "note-z"])

    def test_memory_get_refuses_a_non_string_expires(self):
        # memory_get was asked for that one note, so it keeps raising: the helper is wired there too.
        self.tracker.memory_put("bad-by-key", "Damaged front matter.", expires=1700000000)
        with self.assertRaises(IssueError):
            self.tracker.memory_get("bad-by-key")

    def test_memory_search_writes_nothing(self):
        # C7: search reads front matter only; no memory/ or issues/ byte may move.
        self.tracker.memory_put("ledger-theory", "The ledger is append-only.")
        self.tracker.memory_put("old-note", "Expired.", expires="2000-01-01T00:00:00Z")
        before = self._snapshot()
        self.tracker.memory_search()
        self.tracker.memory_search(include_expired=True)
        self.assertEqual(self._snapshot(), before)


if __name__ == "__main__":
    unittest.main()
