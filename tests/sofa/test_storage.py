"""The sofa->tracker seam presents the record shape the workflow reads.

ottoman stores an issue body as ``body``; the workflow reads ``description``, so the adapter must
normalize every record it hands out (issue, list, create, update).
"""
import tempfile
import unittest
from pathlib import Path

from sofa.storage import Store


class ShapeTests(unittest.TestCase):
    def test_records_present_description_from_the_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            made = store.create(title="Fix it", description="the body text", issue_type="chore")
            self.assertEqual(made["description"], "the body text")
            self.assertEqual(store.issue(made["id"])["description"], "the body text")
            rows = {r["id"]: r for r in store.list()}
            self.assertEqual(rows[made["id"]]["description"], "the body text")
            self.assertEqual(store.update(made["id"], set={"status": "open"})["description"], "the body text")

    def test_ready_from_matches_ready_for_one_scan_counting(self):
        # `health` counts every step's ready set from ONE store read (`records` + `ready_from`) instead of one
        # full scan per step (`ready`), which made `sofa status` take minutes. The in-memory filter must agree
        # with `ready`, blocks included.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            labels = ["sofa:q-ready-for-implementation"]
            a = store.create(title="A", description="a", issue_type="task", labels=list(labels))
            b = store.create(title="B", description="b", issue_type="task", labels=list(labels))
            c = store.create(title="C", description="c", issue_type="task", labels=list(labels))
            store.link(b["id"], c["id"], "blocks")          # b waits on open c
            one = sorted(r["id"] for r in store.ready(type="task", labels=labels))
            many = sorted(r["id"] for r in store.ready_from(store.records(), labels=labels, type="task"))
            self.assertEqual(one, many)
            self.assertIn(a["id"], many)                    # a has no prerequisite
            self.assertNotIn(b["id"], many)
            store.close(c["id"])
            after = sorted(r["id"] for r in store.ready_from(store.records(), labels=labels, type="task"))
            self.assertEqual(after, sorted(r["id"] for r in store.ready(type="task", labels=labels)))
            self.assertIn(b["id"], after)                   # a closed prerequisite no longer blocks

    def test_links_returns_typed_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            a = store.create(title="A", description="a")
            b = store.create(title="B", description="b")
            store.link(a["id"], b["id"], "blocks")
            self.assertIn({"target": b["id"], "type": "blocks"}, store.links(a["id"]))

    def test_a_closed_record_exposes_a_flat_closed_at(self):
        # ottoman keeps the close time under `closed.at`; the dedupe pool projection reads a flat `closed_at`
        # and raised KeyError once any issue closed, failing the step before the model ran.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            made = store.create(title="Done", description="d", issue_type="chore")
            self.assertIsNone(store.issue(made["id"])["closed_at"])
            closed = store.close(made["id"], "done")
            self.assertTrue(closed["closed_at"])
            self.assertEqual(store.issue(made["id"])["closed_at"], closed["closed_at"])
            self.assertEqual({r["id"]: r for r in store.list()}[made["id"]]["closed_at"], closed["closed_at"])


class ClaimTests(unittest.TestCase):
    def test_claim_ready_claims_the_filtered_row_not_an_excluded_one(self):
        # A claim must honour the same exclusions the ready list did. Re-selecting by label alone would claim the
        # first matching row in filename order, so an excluded item that sorts first was claimed anyway.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            held = store.create(id="sofa-aaaa", title="held", description="d", issue_type="chore",
                                labels=["sofa:q-x", "sofa:needs-inspection"])
            clean = store.create(id="sofa-zzzz", title="clean", description="d", issue_type="chore",
                                 labels=["sofa:q-x"])
            claimed = store.claim_ready("sofa", labels=["sofa:q-x"], exclude=["sofa:needs-inspection"])
            self.assertIsNotNone(claimed)
            self.assertEqual(claimed["id"], clean["id"])
            self.assertIsNone(store.issue(held["id"])["assignee"])


class FairQueueTests(unittest.TestCase):
    def test_a_repeatedly_deferred_high_priority_item_rotates_behind_untried_items(self):
        # A failing/deferred priority-0 item kept its old `created` value and won every claim of its step,
        # starving the other pull requests. Untried items go first; priority breaks ties inside an attempt band.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            store = Store(repo)
            store.create(id="sofa-stuck", title="stuck", description="d", issue_type="task", priority=0,
                         labels=["sofa:q-x", "sofa:deferred:review:2"])
            store.create(id="sofa-fresh-low", title="fresh low", description="d", issue_type="task", priority=1,
                         labels=["sofa:q-x"])
            store.create(id="sofa-fresh-high", title="fresh high", description="d", issue_type="task", priority=0,
                         labels=["sofa:q-x"])
            rows = store.ready_from(store.records(), labels=["sofa:q-x"], type="task")
            claimed = store.claim_ready_from(store.records(), "sofa", labels=["sofa:q-x"], type="task",
                                             step="review")
            self.assertEqual(claimed["id"], "sofa-fresh-high")
            stick = store.claim_ready_from(store.records(), "sofa", labels=["sofa:q-x"], type="task",
                                           step="review")
            self.assertEqual(stick["id"], "sofa-fresh-low")
            last = store.claim_ready_from(store.records(), "sofa", labels=["sofa:q-x"], type="task",
                                         step="review")
            self.assertEqual(last["id"], "sofa-stuck")
            self.assertEqual(len(rows), 3)

    def test_attempt_labels_from_another_step_do_not_demote_a_fresh_queue_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            store = Store(repo)
            store.create(id="sofa-a", title="a", description="d", issue_type="task", priority=0,
                         labels=["sofa:q-x", "sofa:deferred:implement.protect-tests:3"])
            store.create(id="sofa-b", title="b", description="d", issue_type="task", priority=1,
                         labels=["sofa:q-x"])
            claimed = store.claim_ready_from(store.records(), "sofa", labels=["sofa:q-x"], type="task",
                                             step="review")
            self.assertEqual(claimed["id"], "sofa-a")


class MemoryTests(unittest.TestCase):
    def test_a_note_reports_its_links_and_the_reverse(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            store.tracker.memory_put("architecture", "the component map", links=["diwan"])
            store.tracker.memory_put("diwan", "the ledger schema")
            self.assertEqual(store.memory_keys(), ["architecture", "diwan"])
            self.assertEqual(store.memory("architecture")["links"], ["diwan"])
            self.assertIsNone(store.memory("no-such-note"))
            self.assertEqual([n["key"] for n in store.memory_linked("diwan")], ["architecture"])


class DependencyReadyTests(unittest.TestCase):
    def test_a_blocked_item_waits_for_its_prerequisite(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            first = store.create(title="first", description="d", issue_type="task", labels=["sofa:q-x"])
            second = store.create(title="second", description="d", issue_type="task", labels=["sofa:q-x"])
            store.link(second["id"], first["id"], "blocks")
            self.assertEqual([r["id"] for r in store.ready(labels=["sofa:q-x"])], [first["id"]])
            self.assertEqual(store.claim_ready("sofa", labels=["sofa:q-x"])["id"], first["id"])
            store.release(first["id"], "sofa")
            self.assertEqual([r["id"] for r in store.ready(labels=["sofa:q-x"])], [first["id"]])
            store.close(first["id"], "done")
            self.assertEqual([r["id"] for r in store.ready(labels=["sofa:q-x"])], [second["id"]])


class SourceDigestTests(unittest.TestCase):
    def test_a_body_edit_refreshes_the_source_digest(self):
        # Editing an issue body changes its source identity. Intake compares the stored body's digest to
        # source.entry_sha256 and refuses a changed item ("claim or source changed"), so the adapter keeps the
        # digest in step with the body; otherwise an edited item can never be dispatched.
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            made = store.create(title="t", description="original", issue_type="chore",
                                metadata={"sofa": {"source": {
                                    "path": "internal",
                                    "entry_sha256": hashlib.sha256(b"original").hexdigest()}}})
            store.update(made["id"], set={"body": "edited"})
            source = store.issue(made["id"])["metadata"]["sofa"]["source"]
            self.assertEqual(source["entry_sha256"], hashlib.sha256(b"edited").hexdigest())


if __name__ == "__main__":
    unittest.main()
