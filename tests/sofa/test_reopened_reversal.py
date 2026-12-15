"""Repeating a reversed action needs its own reason.

``sofa-6vywtklyz3o7lj76`` ("Design the operations dashboard") was closed as a duplicate, reopened by a person,
then closed as a duplicate again - the same reversed action, silently repeated. The pipeline must not undo a
reopen without a word: closing an item the same way it was closed before it was reopened opens a decision that
demands why the reopen was wrong and the close was right, and puts that answer in the close reason.
"""

import copy
import shutil
import tempfile
import unittest
from pathlib import Path

from sofa.planning import close_kind, project, reopened_after_close

ACTOR = "operator"
RUN = "run-dedupe"
TRACE = "trace-dedupe"
POLICY = {"owner": "vscode", "gate_seconds": 604800,
          "ranks": {"priority": {"normal": 2}},
          "class_queues": {"defect": "internal-defects"},
          "entry_steps": {"internal-defects": "reproduce"}}
PIN = {"step": "dedupe", "process": "internal-defect", "queue": "internal-defects", "next": "classify",
       "version": 1, "policy": POLICY}


class Store:
    def __init__(self, workspace):
        self.workspace = workspace
        (workspace / ".sofa").mkdir(parents=True, exist_ok=True)
        self.items = {}
        self._links = []
        self._history = {}
        self._gates = set()
        self._seq = 0

    def add_item(self, item_id, *, description="", status="open", assignee="", work_class=None, history=None):
        self.items[item_id] = {"id": item_id, "title": item_id, "description": description, "status": status,
                               "assignee": assignee, "labels": [], "metadata": {"sofa": {}},
                               "created_at": "2026-01-01T00:00:00Z", "rev": 1}
        if work_class:
            self.items[item_id]["metadata"]["sofa"]["work_class"] = work_class
        self._history[item_id] = list(history or [{"event": "created"}])

    def item(self, item_id):
        return self.items[item_id]

    def issue(self, item_id):
        return copy.deepcopy(self.items[item_id])

    def history(self, item_id):
        return list(self._history.get(item_id, []))

    def link(self, src, dst, kind="duplicates"):
        self._links.append((src, kind, dst))

    def unlink(self, src, dst, kind="duplicates"):
        if (src, kind, dst) in self._links:
            self._links.remove((src, kind, dst))

    def links(self, item_id):
        return [{"type": k, "target": d} for s, k, d in self._links if s == item_id]

    def gates_for(self, target):
        wanted = {d for s, k, d in self._links if s == target and k == "blocks"}
        return [copy.deepcopy(self.items[g]) for g in wanted if g in self._gates]

    def manual_gate(self, waiter, question):
        self._seq += 1
        gid = "gate-%d" % self._seq
        self.add_item(gid)
        self.items[gid]["title"] = question
        self._gates.add(gid)
        self.link(waiter, gid, "blocks")
        return copy.deepcopy(self.items[gid])

    def create(self, id=None, **fields):
        item_id = id or str(fields.get("title") or "new")
        self.add_item(item_id, description=str(fields.get("description", "")))
        return copy.deepcopy(self.items[item_id])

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
        self._history[item_id].append({"event": "closed", "reason": reason})
        return copy.deepcopy(self.items[item_id])


def sofa(item):
    return item["metadata"]["sofa"]


class ReopenedAfterCloseTests(unittest.TestCase):
    def test_a_close_followed_by_a_reopen_is_returned(self):
        got = reopened_after_close(_Mini([{"event": "closed", "reason": "Duplicate of sofa-o: x"},
                                          {"event": "open"}]), "i")
        self.assertEqual(got["reason"], "Duplicate of sofa-o: x")

    def test_a_close_not_reopened_is_not_returned(self):
        self.assertIsNone(reopened_after_close(_Mini([{"event": "closed", "reason": "x"}]), "i"))

    def test_a_reopen_before_the_last_close_is_not_relevant(self):
        got = reopened_after_close(_Mini([{"event": "closed", "reason": "first"},
                                          {"event": "open"},
                                          {"event": "closed", "reason": "second"}]), "i")
        self.assertIsNone(got)

    def test_close_kind_is_the_leading_word(self):
        self.assertEqual(close_kind("Duplicate of sofa-o: same"), close_kind("Duplicate of sofa-p: other"))
        self.assertNotEqual(close_kind("Duplicate of sofa-o"), close_kind("Not reproduced: no test"))


class _Mini:
    def __init__(self, history):
        self._history = history

    def history(self, item):
        return list(self._history)


class ReversalGuardTests(unittest.TestCase):
    def setUp(self):
        self.workspace = Path(tempfile.mkdtemp(prefix="sofa-reversal-"))
        self.addCleanup(shutil.rmtree, self.workspace, True)

    def _store(self, *, operator_answer=None):
        store = Store(self.workspace)
        store.add_item("O", description="the original")
        store.add_item("D", description="closed as a duplicate, then reopened",
                       status="in_progress", assignee=ACTOR, work_class="defect",
                       history=[{"event": "created"}, {"event": "closed", "reason": "Duplicate of O: same work"},
                                {"event": "open", "actor": "vscode"}, {"event": "claimed", "actor": ACTOR}])
        if operator_answer:
            sofa(store.item("D"))["reversal_question"] = "why?"
            sofa(store.item("D"))["operator_answer"] = operator_answer
        return store

    def _project(self, store):
        project(store, "D", RUN, ACTOR, TRACE, PIN,
                {"decision": "duplicate", "original": "O", "compared": ["O"],
                 "evidence": "same work item again"})

    def test_repeating_the_close_opens_a_decision_instead(self):
        store = self._store()
        self._project(store)
        d = store.item("D")
        self.assertNotEqual(d["status"], "closed")                       # did not repeat the close
        self.assertEqual(sofa(d)["next_step"], "human-gate")
        self.assertIn("reversal_question", sofa(d))
        self.assertIn("reopen was wrong", sofa(d)["reversal_question"])
        self.assertIn("sofa:waiting", d["labels"])

    def test_an_answered_reversal_closes_with_the_reason_in_the_evidence(self):
        store = self._store(operator_answer="the reopen cited a stale draft that main later removed")
        self._project(store)
        self.assertEqual(store.item("D")["status"], "closed")
        self.assertIn("Reversal accepted: the reopen cited a stale draft",
                      store.history("D")[-1]["reason"])

    def test_a_first_close_with_no_reopen_is_not_blocked(self):
        store = Store(self.workspace)
        store.add_item("O", description="the original")
        store.add_item("D", description="a fresh duplicate", status="in_progress", assignee=ACTOR,
                       work_class="defect", history=[{"event": "created"}, {"event": "claimed"}])
        self._project(store)
        self.assertEqual(store.item("D")["status"], "closed")


if __name__ == "__main__":
    unittest.main()
