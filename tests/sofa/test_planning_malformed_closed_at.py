"""Acceptance guards for the dedupe pool's closed_at handling (C0-C4).

The dedupe pool projection raised on closed rows whose flat ``closed_at`` was a
malformed string or a naive ISO stamp (src/sofa/planning.py:226-227), so one bad
timestamp failed the whole pool projection for every item. Pinned here: a closed
row with a malformed, missing or naive ``closed_at`` is treated stale and kept
out of the pool without raising, well-formed stamps keep the configured recency
window, and open rows stay candidates.
"""
import tempfile
import unittest

from sofa.planning import step_context
from sofa.storage import Store

PIN = {"step": "dedupe", "policy": {"recent_seconds": 86400}, "source_path": "internal"}


class MalformedClosedAtTests(unittest.TestCase):
    def _row(self, store, title):
        return store.create(title=title, description="d", issue_type="chore",
                            metadata={"sofa": {"source": {"path": "internal"}}})

    def _closed_row(self, store, title, closed_at):
        # A corruption already on disk is seeded through the raw tracker, not Store.update: the write boundary
        # (src/sofa/storage.py:157-166) now refuses a malformed, naive or None closed_at (task criteria C2-C4),
        # while this case pins the tolerant reader that must still survive such a stored row. Assertions below
        # are unchanged; only the seed route moves.
        row = self._row(store, title)
        store.tracker.update(row["id"], set={"status": "closed", "closed_at": closed_at})
        return row["id"]

    def _pool_ids(self, store, item_id):
        # step_context projects the item it is handed; a bare {"id": ...} has no title or description, which
        # shortlist reads (src/sofa/planning.py:203), so pass the stored record the real caller passes.
        ctx = step_context(store, store.issue(item_id), PIN, None)
        return {r["id"] for r in ctx["_pool"]}

    def test_a_malformed_closed_at_row_is_kept_out_of_the_pool(self):
        # C1, and the C0 reproduction sensor: 'not-a-timestamp' is stale; the
        # projection must not raise a fromisoformat ValueError on it.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            item = self._row(store, "the item")
            bad = self._closed_row(store, "bad stamp", "not-a-timestamp")
            pool = self._pool_ids(store, item["id"])
            self.assertNotIn(bad, pool)

    def test_a_none_closed_at_row_is_kept_out_of_the_pool(self):
        # C2: a closed row with closed_at None is stale, not a crash.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            item = self._row(store, "the item")
            none_stamp = self._closed_row(store, "no stamp", None)
            pool = self._pool_ids(store, item["id"])
            self.assertNotIn(none_stamp, pool)

    def test_a_naive_iso_closed_at_row_is_kept_out_of_the_pool(self):
        # C3: a naive ISO stamp is stale; no offset-naive/aware TypeError.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            item = self._row(store, "the item")
            naive = self._closed_row(store, "naive stamp", "2099-01-01T00:00:00")
            pool = self._pool_ids(store, item["id"])
            self.assertNotIn(naive, pool)

    def test_the_window_keeps_fresh_and_open_rows_and_drops_the_stale(self):
        # C4: well-formed stamps keep the window: fresh '2099...Z' in, stale
        # '2000...Z' out, open row in.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            item = self._row(store, "the item")
            fresh = self._closed_row(store, "fresh stamp", "2099-01-01T00:00:00Z")
            stale = self._closed_row(store, "stale stamp", "2000-01-01T00:00:00Z")
            open_row = self._row(store, "still open")["id"]
            pool = self._pool_ids(store, item["id"])
            self.assertIn(fresh, pool)
            self.assertNotIn(stale, pool)
            self.assertIn(open_row, pool)

    def test_malformed_closed_at_emits_named_activity(self):
        # C2: one named stderr event; valid rows stay silent.
        import io
        import json
        from contextlib import redirect_stderr

        pin = {"step": "dedupe", "policy": {"recent_seconds": 86400}, "source_path": "README.md"}
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)

            def row(title):
                return store.create(title=title, description="d", issue_type="chore",
                                    metadata={"sofa": {"source": {"path": "README.md"}}})

            item = row("the item")
            bad = row("bad stamp")
            store.tracker.update(bad["id"], set={"status": "closed", "closed_at": "not-a-timestamp"})
            fresh = row("fresh stamp")
            store.tracker.update(fresh["id"], set={"status": "closed",
                                                   "closed_at": "2099-01-01T00:00:00Z"})
            row("still open")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                ctx = step_context(store, store.issue(item["id"]), pin, None)
            lines = [line for line in stderr.getvalue().splitlines() if line.strip()]
            self.assertEqual(len(lines), 1, lines)
            event = json.loads(lines[0])
            self.assertEqual(event["event"], "issue.closed_at_invalid")
            self.assertEqual(event["issue"], bad["id"])
            self.assertEqual(event["closed_at"], "not-a-timestamp")
            self.assertEqual(event["path"], "README.md")
            self.assertEqual(event["step"], "dedupe")
            pool = {r["id"] for r in ctx["_pool"]}
            self.assertNotIn(bad["id"], pool)
            self.assertIn(fresh["id"], pool)
