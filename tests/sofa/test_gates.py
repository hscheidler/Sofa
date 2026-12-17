"""Guard for the classify restate-park path in sofa.planning.

Criterion C2: when a classification is not plannable and its deciding question
restates one the operator already approved, the projection parks the item and
opens no new gate. Repeating an answered question is a failure the operator
must see, never a second gate.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa.planning import project


QUESTION = "Supply the missing classification evidence: unknown cost driver"


def assessment():
    """A classification answer that cannot be planned and asks the question."""
    return {
        "impact": "wrong-result", "likelihood": "regular", "severity": "major",
        "change_risk": "low", "reversibility": "readily-reversible", "cost_band": "s",
        "priority": "normal", "source_trust": "confirmed-in-code",
        "evidence_strength": "confirmed-by-check", "disposition": "clarification-needed",
        "value": "the answer decides the cost band", "basis": "cost driver unresolved",
        "rollback": "revert the patch", "question": QUESTION,
    }


POLICY = {"ranks": {"priority": {"normal": 2}}}


class FakeStore:
    """Just enough of the Store for planning.project: workspace, issue, update."""

    def __init__(self, root, item):
        self.workspace = Path(root)
        self.item = item

    def issue(self, iid):
        return self.item

    def update(self, iid, **kwargs):
        item = self.item
        add = list(kwargs.get("add") or [])
        remove = set(kwargs.get("remove") or ())
        labels = [label for label in item.get("labels", []) if label not in remove]
        item["labels"] = labels + [label for label in add if label not in labels]
        if kwargs.get("set"):
            item.update(kwargs["set"])
        if kwargs.get("priority") is not None:
            item["priority"] = kwargs["priority"]
        return item


class ClassifyRestateParkTests(unittest.TestCase):
    def _item(self):
        return {
            "id": "sofa-restate",
            "status": "in_progress",
            "assignee": "planner",
            "labels": ["sofa:q-classify", "sofa:next-classify"],
            "metadata": {"sofa": {
                "source": {"revision": "r0", "path": "TODO.md"},
                "work_class": "defect",
                "decisions": [{"state": "approved", "question": QUESTION,
                               "operator_answer": "Approved."}],
                "step_runs": [],
            }},
        }

    def _pin(self):
        return {"step": "classify", "queue": "classify", "next": "define-done",
                "policy": POLICY, "process": "internal-defect", "version": "v1"}

    def test_classify_restates_answered_question_does_not_open_gate(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / ".sofa").mkdir()
            item = self._item()
            store = FakeStore(root, item)
            out = {"assessment": assessment()}
            with mock.patch("sofa.decisions.open_decision") as open_decision:
                project(store, "sofa-restate", "run-1", "planner", "trace-1",
                        self._pin(), out)
            open_decision.assert_not_called()
            sofa_meta = item["metadata"]["sofa"]
            self.assertEqual(sofa_meta["next_step"], "parked")
            self.assertTrue(sofa_meta["park_reason"].startswith(
                "classification repeated an answered question"))
            self.assertNotIn("sofa:waiting", item["labels"])
            self.assertIn("sofa:q-failed-work", item["labels"])
