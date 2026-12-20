"""Column guards for the read-only tasklist rows.

Added by the protect-tests step for task sofa-31ff471c2f420c45a20883fc88bf2493.
Each case pins one promised contract of the row builder and fails while the
rows still lack the column, so a wrong implementation cannot slip past.
"""

import importlib
import tempfile
import unittest
from pathlib import Path

from sofa.storage import Store


class ListColumnsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name))
        self.tasklist = importlib.import_module("sofa.tasklist")

    def task(self, title, label=None, parent=None, type="task"):
        return self.store.create(
            title=title, type=type, labels=[label] if label else [], parent=parent
        )

    def row_of(self, rows, task_id):
        for row in rows:
            if row["id"] == task_id:
                return row
        self.fail(f"task {task_id} is missing from the built rows")

    def test_dependents_counts_open_blocks_edges_targeting_the_task(self):
        blocked = self.task("Blocked", label="sofa:step:only")
        dependent = self.task("Waiting on it")
        self.store.update(
            dependent["id"], links=[{"type": "blocks", "target": blocked["id"]}]
        )
        rows = self.tasklist.build(self.store, {"only": {"type": "task"}})
        self.assertEqual(1, self.row_of(rows, blocked["id"])["dependents"])

    def test_dependents_ignores_a_closed_dependent(self):
        blocked = self.task("Blocked", label="sofa:step:only")
        dependent = self.task("Waiting on it")
        self.store.update(
            dependent["id"], links=[{"type": "blocks", "target": blocked["id"]}]
        )
        self.store.update(dependent["id"], status="closed")
        rows = self.tasklist.build(self.store, {"only": {"type": "task"}})
        self.assertEqual(0, self.row_of(rows, blocked["id"])["dependents"])

    def test_task_without_dependents_reports_zero(self):
        unblocked = self.task("Unblocked", label="sofa:step:only")
        rows = self.tasklist.build(self.store, {"only": {"type": "task"}})
        self.assertEqual(0, self.row_of(rows, unblocked["id"])["dependents"])

    def test_dependents_is_an_int_count(self):
        blocked = self.task("Blocked", label="sofa:step:only")
        for title in ("First dependent", "Second dependent"):
            dependent = self.task(title)
            self.store.update(
                dependent["id"], links=[{"type": "blocks", "target": blocked["id"]}]
            )
        rows = self.tasklist.build(self.store, {"only": {"type": "task"}})
        dependents = self.row_of(rows, blocked["id"])["dependents"]
        self.assertIsInstance(dependents, int)
        self.assertEqual(2, dependents)

    def test_type_column_carries_the_task_type(self):
        issue = self.store.create(title="Alpha")
        task = self.task("Do A", label="sofa:step:only", parent=issue["id"])
        rows = self.tasklist.build(self.store, {"only": {"type": "task"}})
        self.assertEqual("task", self.row_of(rows, task["id"])["type"])

    def test_type_falls_back_to_the_parent_issue_type(self):
        issue = self.store.create(title="Alpha")
        task = self.task("Do A", label="sofa:step:only", parent=issue["id"])
        self.store.update(task["id"], type=None)
        rows = self.tasklist.build(self.store, {"only": {"type": "task"}})
        self.assertEqual(issue.get("type") or "", self.row_of(rows, task["id"])["type"])


if __name__ == "__main__":
    unittest.main()
