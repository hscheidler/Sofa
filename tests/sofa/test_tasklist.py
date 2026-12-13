"""Done-criterion guards for the read-only tasklist builder and renderer.

Added by the protect-tests step before src/sofa/tasklist.py exists. Each case
carries one done criterion of sofa-e61affee802aa6a3320232e63f18c2b0 and fails
until the implement step lands a module satisfying the documented contract.
The implementing agent may not edit this file.
"""

import importlib
import re
import tempfile
import time
import unittest
from pathlib import Path

from sofa.storage import Store

HOLD = "sofa:needs-inspection"
SOURCE = Path(__file__).resolve().parents[2] / "src" / "sofa" / "tasklist.py"


class TasklistGuardsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name))
        self.tasklist = importlib.import_module("sofa.tasklist")

    def steps(self, *names):
        return {name: {"type": "task"} for name in names}

    def task(self, title, label, parent=None, priority=2):
        return self.store.create(
            title=title, type="task", labels=[label], priority=priority, parent=parent
        )

    def test_c2_line_format_is_id_title_for_issue_title_step(self):
        issue_a = self.store.create(title="Alpha")
        issue_b = self.store.create(title="Beta")
        task_a = self.task("Do A", "sofa:step:first", parent=issue_a["id"])
        task_b = self.task("Do B", "sofa:step:second", parent=issue_b["id"])
        rows = self.tasklist.build(self.store, self.steps("first", "second"))
        self.assertEqual(
            f"{task_a['id']} Do A for {issue_a['id']} Alpha: first\n"
            f"{task_b['id']} Do B for {issue_b['id']} Beta: second\n",
            self.tasklist.render(rows),
        )

    def test_c7_priority_then_created_then_step_then_id_order(self):
        older = self.task("Old", "sofa:step:second", priority=1)
        time.sleep(1.1)
        newer = self.task("New", "sofa:step:first", priority=1)
        top = self.task("Top", "sofa:step:first", priority=0)
        rows = self.tasklist.build(self.store, self.steps("first", "second"))
        self.assertEqual([top["id"], older["id"], newer["id"]], [row["id"] for row in rows])

    def test_c8_task_ready_at_second_step_is_tagged_with_that_step(self):
        held = self.task("Held", "sofa:step:first")
        self.store.update(held["id"], add=[HOLD])
        later = self.task("Later", "sofa:step:second")
        rows = self.tasklist.build(self.store, self.steps("first", "second"))
        self.assertEqual(
            [(later["id"], "second")],
            [(row["id"], row["step"]) for row in rows],
        )

    def test_c9_build_and_render_leave_every_issue_unchanged(self):
        issue = self.store.create(title="Alpha")
        self.task("Do A", "sofa:step:first", parent=issue["id"])

        def snapshot():
            fields = ("status", "assignee", "lease", "labels", "metadata")
            ordered = sorted(self.store.list(), key=lambda row: row["id"])
            return [{k: row.get(k) for k in fields} for row in ordered]

        before = snapshot()
        self.tasklist.render(self.tasklist.build(self.store, self.steps("first")))
        self.assertEqual(before, snapshot())
        self.assertIsNone(
            re.search(r"\.(update|claim)\(", SOURCE.read_text(encoding="utf-8")),
            "tasklist.py must only read the store",
        )

    def test_c12_control_characters_in_titles_become_spaces_on_one_line(self):
        issue = self.store.create(title="Auth\rservice")
        task = self.task("Fix\tlogin\npanel", "sofa:step:only", parent=issue["id"])
        out = self.tasklist.render(self.tasklist.build(self.store, self.steps("only")))
        self.assertEqual(
            f"{task['id']} Fix login panel for {issue['id']} Auth service: only\n", out
        )


if __name__ == "__main__":
    unittest.main()
