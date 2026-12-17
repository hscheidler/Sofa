"""Regression guards for the planning-order documentation contract.

The task documents ``scheduling.planning_order`` in
``config/process/README.md``. These guards pin the documented contract
(the done criterion and the task description), never the wording the
change happens to produce: the key name, the read path, the fallback,
the controller path, why the old implicit reversal existed, the entry
key shape, the served-order promise, and the intact concurrency
paragraph.
"""

import unittest
from pathlib import Path

README = Path(__file__).resolve().parents[2] / "config" / "process" / "README.md"

CONCURRENCY_ANCHOR = "which of them the controller actually enforces"
LAYERED_ANCHOR = "Layered per"


def readme_text() -> str:
    return README.read_text(encoding="utf-8")


class ProcessReadmePlanningOrderGuard(unittest.TestCase):
    def test_the_planning_order_section_names_the_key_and_read_path_after_the_concurrency_paragraph(self) -> None:
        text = readme_text()
        self.assertIn("scheduling.planning_order", text)
        self.assertIn("project_planner.steps", text)
        start = text.find(CONCURRENCY_ANCHOR)
        self.assertNotEqual(start, -1, "concurrency paragraph vanished")
        end = text.find(LAYERED_ANCHOR)
        self.assertNotEqual(end, -1, "layering paragraph vanished")
        self.assertGreater(text.find("scheduling.planning_order"), start)
        self.assertLess(text.find("scheduling.planning_order"), end)

    def test_the_planning_order_section_states_the_absent_key_fallback_without_reversal(self) -> None:
        text = readme_text()
        self.assertIn("planner emission order", text)
        self.assertIn("no reversal", text)

    def test_the_planning_order_section_names_the_controller_path_and_why_the_old_reversal_existed(self) -> None:
        text = readme_text()
        self.assertIn("Controller.ordered_steps", text)
        self.assertIn("unchanged", text)
        self.assertIn("implicit", text)
        self.assertIn("reversal", text)

    def test_the_planning_order_section_states_the_entry_key_shape_and_the_served_order_promise(self) -> None:
        text = readme_text()
        self.assertIn("process.step", text)
        self.assertIn("served order", text)

    def test_the_existing_concurrency_documentation_stays_intact(self) -> None:
        text = readme_text()
        for knob in (
            "per_project",
            "per_queue",
            "per_provider",
            "per_resource",
            "agent_pool",
            "max_parallel_requests",
        ):
            self.assertIn(f"`{knob}`", text)
        self.assertIn(CONCURRENCY_ANCHOR, text)
        self.assertIn("Process%20Definition.md", text)


if __name__ == "__main__":
    unittest.main()
