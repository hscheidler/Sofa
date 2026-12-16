"""A duplicate of a *closed* issue is not closed as a duplicate.

``sofa-2hdbqt4ar4oovxsg`` and nineteen others were closed as "duplicate of ``sofa-cuam2cb7r2zmde42``" - an
original that was itself already closed. Closing the new item too leaves the problem both unfixed and unrecorded
(if it never was fixed) or without a regression guard (if it recurred). The projection must keep the new item and
route it, recording what it recurs from. This drives the real ``planning.project`` contract over a fixture store,
the way ``test_duplicate_chain`` does.
"""

import copy
import shutil
import tempfile
import unittest
from pathlib import Path

from sofa.planning import project

ACTOR = "operator"
RUN = "run-dedupe"
TRACE = "trace-dedupe"
PIN = {"step": "dedupe", "process": "internal-defect", "queue": "dedupe", "next": "classify", "version": 1,
       "policy": {"ranks": {"priority": {"normal": 2}},
                  "class_queues": {"defect": "internal-defects"},
                  "entry_steps": {"internal-defects": "reproduce"}}}


class Store:
    def __init__(self, workspace):
        self.workspace = workspace
        (workspace / ".sofa").mkdir(parents=True, exist_ok=True)
        self.items = {}
        self._links = []

    def add_item(self, item_id, *, description="", status="open", assignee="", work_class=None):
        self.items[item_id] = {"id": item_id, "title": item_id, "description": description, "status": status,
                               "assignee": assignee, "labels": [], "metadata": {"sofa": {}}}
        if work_class:
            self.items[item_id]["metadata"]["sofa"]["work_class"] = work_class

    def issue(self, item_id):
        return copy.deepcopy(self.items[item_id])

    def item(self, item_id):
        return self.items[item_id]

    def link(self, src, dst, kind="duplicates"):
        self._links.append((src, kind, dst))

    def unlink(self, src, dst, kind="duplicates"):
        if (src, kind, dst) in self._links:
            self._links.remove((src, kind, dst))

    def links(self, item_id):
        return [{"type": k, "target": d} for s, k, d in self._links if s == item_id]

    def update(self, item_id, *, add=(), remove=(), guard=None, set=None, metadata=None, priority=None):
        stored = self.items[item_id]
        for key, value in (set or {}).items():
            stored[key] = value
        if metadata is not None:
            stored["metadata"] = metadata
        for label in add:
            if label not in stored["labels"]:
                stored["labels"].append(label)
        for label in remove:
            if label in stored["labels"]:
                stored["labels"].remove(label)
        return copy.deepcopy(stored)

    def close(self, item_id, reason=None):
        self.items[item_id]["status"] = "closed"
        return copy.deepcopy(self.items[item_id])

    def create(self, id=None, **fields):
        item_id = id or str(fields.get("title") or "new")
        self.add_item(item_id, description=str(fields.get("description", "")))
        return copy.deepcopy(self.items[item_id])


def sofa(item):
    return item["metadata"]["sofa"]


class ClosedOriginalTest(unittest.TestCase):
    def setUp(self):
        self.workspace = Path(tempfile.mkdtemp(prefix="sofa-closed-original-"))
        self.addCleanup(shutil.rmtree, self.workspace, True)

    def _project(self, store, original, item="D"):
        project(store, item, RUN, ACTOR, TRACE, PIN,
                {"decision": "duplicate", "original": original, "compared": [original],
                 "evidence": "same collector, same failure"})

    def test_a_duplicate_of_a_closed_original_is_kept_and_routed(self):
        store = Store(self.workspace)
        store.add_item("O", description="the collector defect", status="closed")
        store.add_item("D", description="same collector defect again", status="in_progress",
                       assignee=ACTOR, work_class="defect")
        self._project(store, "O")
        d = store.item("D")
        self.assertNotEqual(d["status"], "closed")              # not closed
        self.assertIsNone(sofa(d).get("duplicate_of"))          # not left a duplicate
        self.assertEqual(sofa(d).get("recurrence_of"), "O")     # records what it recurs from
        self.assertIn(("D", "duplicates", "O"), store._links)   # reachable from the closed original
        self.assertEqual(sofa(d)["next_step"], "reproduce")     # processed, not closed
        self.assertEqual(sofa(d)["dedupe"]["kept_for_closed_original"], "O")
        self.assertIn("sofa:q-internal-defects", d["labels"])

    def test_a_duplicate_of_an_open_original_is_still_closed_as_a_duplicate(self):
        store = Store(self.workspace)
        store.add_item("O", description="the collector defect")
        store.add_item("D", description="same collector defect again", status="in_progress",
                       assignee=ACTOR, work_class="defect")
        self._project(store, "O")
        d = store.item("D")
        self.assertEqual(d["status"], "closed")
        self.assertEqual(sofa(d).get("duplicate_of"), "O")
        self.assertEqual(sofa(store.item("O"))["duplicate_sources"], {"D": "same collector defect again"})

    def test_naming_a_sibling_already_marked_this_items_duplicate_keeps_item_routed(self):
        # Two sibling items are deduped concurrently: the sibling is closed as a duplicate of this item after
        # this item's candidate list was built, and the model still names that sibling as its original. The
        # projection must recognise this item as the canonical original and route it as unique, not raise and
        # interrupt the controller.
        store = Store(self.workspace)
        store.add_item("Z", description="the canonical defect", status="in_progress",
                       assignee=ACTOR, work_class="defect")
        store.add_item("F", description="the sibling duplicate", status="closed")
        sofa(store.item("F"))["duplicate_of"] = "Z"
        store.link("F", "Z")
        sofa(store.item("Z"))["duplicate_sources"] = {"F": "the sibling duplicate"}
        self._project(store, "F", item="Z")
        z = store.item("Z")
        self.assertNotEqual(z["status"], "closed")
        self.assertIsNone(sofa(z).get("duplicate_of"))
        self.assertEqual(sofa(z)["dedupe"]["kept_for_own_duplicate"], "F")
        self.assertEqual(sofa(z)["next_step"], "reproduce")
        self.assertIn(("F", "duplicates", "Z"), store._links)
        self.assertEqual(sofa(z)["duplicate_sources"], {"F": "the sibling duplicate"})


if __name__ == "__main__":
    unittest.main()
