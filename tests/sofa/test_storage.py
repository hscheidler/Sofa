"""The sofa->tracker seam presents the record shape the workflow reads.

ottoman stores an issue body as ``body``; the workflow reads ``description``, so the adapter must
normalize every record it hands out (issue, list, create, update).
"""
import tempfile
import unittest
from pathlib import Path

from sofa.storage import Beads


class ShapeTests(unittest.TestCase):
    def test_records_present_description_from_the_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Beads(repo)
            made = store.create(title="Fix it", description="the body text", issue_type="chore")
            self.assertEqual(made["description"], "the body text")
            self.assertEqual(store.issue(made["id"])["description"], "the body text")
            rows = {r["id"]: r for r in store.list()}
            self.assertEqual(rows[made["id"]]["description"], "the body text")
            self.assertEqual(store.update(made["id"], set={"status": "open"})["description"], "the body text")

    def test_links_returns_typed_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Beads(repo)
            a = store.create(title="A", description="a")
            b = store.create(title="B", description="b")
            store.link(a["id"], b["id"], "blocks")
            self.assertIn({"target": b["id"], "type": "blocks"}, store.links(a["id"]))


class LeaseTests(unittest.TestCase):
    def test_heartbeat_extends_a_claim_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Beads(repo)
            made = store.create(title="T", description="d", issue_type="chore",
                                labels=["sofa:q-internal-issues"])
            claimed = store.claim_ready("sofa", labels=["sofa:q-internal-issues"])
            token = claimed["lease"]["token"]
            before = store.issue(made["id"])["lease"]["expires"]
            store.heartbeat(token, ttl=9999)
            self.assertGreater(store.issue(made["id"])["lease"]["expires"], before)


if __name__ == "__main__":
    unittest.main()
