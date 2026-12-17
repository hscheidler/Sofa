"""Schedule declarations for the quality heatmap and review scans."""
import unittest

from sofa.profile import load_profile

QUALITY_STEPS = (
    "compute-heatmap",
    "rank-quality-areas",
    "select-review-skill",
    "review-quality-area",
    "monthly-cross-cutting-review",
    "file-quality-issue",
)

QUALITY_PROCESSES = {
    "code-quality-heatmap": ("compute-heatmap", "internal-enhancements"),
    "quality-review-scan": (
        "rank-quality-areas -> select-review-skill -> review-quality-area -> file-quality-issue",
        "internal-issues",
    ),
    "cross-cutting-review-scan": (
        "monthly-cross-cutting-review -> file-quality-issue",
        "internal-issues",
    ),
}


class QualityScheduleTests(unittest.TestCase):
    def test_quality_processes_and_steps_are_declared(self):
        profile, _ = load_profile(name="sofa")
        steps = profile["steps"]
        processes = {process["name"]: process for process in profile["processes"]}

        for step in QUALITY_STEPS:
            self.assertIn(step, steps)

        for name, (graph, output) in QUALITY_PROCESSES.items():
            self.assertIn(name, processes)
            process = processes[name]
            self.assertEqual(process["in"], [])
            self.assertEqual(process["graph"], graph)
            self.assertEqual(process["out"], output)
            for step in (node.strip() for node in graph.split("->")):
                self.assertIn(step, steps)

        self.assertEqual(steps["compute-heatmap"]["mechanism"], "compute")
        self.assertEqual(steps["compute-heatmap"]["role"], "sensor")
        self.assertEqual(steps["compute-heatmap"]["writes_to"], "internal-enhancements")
        self.assertEqual(steps["file-quality-issue"]["mechanism"], "model")
        self.assertEqual(steps["file-quality-issue"]["skill"], "generate-refactoring")
        for step in QUALITY_STEPS[1:]:
            self.assertEqual(steps[step]["mechanism"], "model", step)
            self.assertEqual(steps[step]["role"], "work", step)
        for step in QUALITY_STEPS[1:5]:
            self.assertEqual(steps[step]["skill"], "review-change-coordinator")

    def test_planning_order_still_equals_the_served_reversal(self):
        groups = ["internal-intake", "improvement-review", "internal-defect", "unreproducible",
                  "enhancement", "imported-refactoring", "imported-ktlo", "self-improvement",
                  "implement", "validate-and-merge"]
        profile, _ = load_profile(name="sofa")
        by_name = {process["name"]: process for process in profile["processes"]}
        emitted = []
        for process_name in groups:
            graph = [step.strip() for step in by_name[process_name]["graph"].split("->")]
            for step in graph:
                if process_name == "internal-defect" and step == "reproduce":
                    continue
                if (process_name == "self-improvement"
                        and profile["steps"][step].get("mechanism") != "compute"):
                    continue
                emitted.append(f"{process_name}.{step}")
        emitted.append("internal-defect.reproduce")
        self.assertEqual(profile["scheduling"]["planning_order"], list(reversed(emitted)))


    def test_quality_steps_pin_declared_inputs_and_costs(self):
        profile, _ = load_profile(name="sofa")
        steps = profile["steps"]
        self.assertEqual(
            steps["compute-heatmap"]["requires"],
            ["defect_fixes", "open_defects", "change_history", "smell_maps"])
        for step, cost, requires in (
                ("rank-quality-areas", "m", ["statistics", "project_memory"]),
                ("select-review-skill", "s", ["project_memory"]),
                ("review-quality-area", "m", ["project_memory"]),
                ("monthly-cross-cutting-review", "m", ["project_memory"]),
                ("file-quality-issue", "s", ["statistics", "project_memory"])):
            self.assertEqual(steps[step]["cost"], cost, step)
            self.assertEqual(steps[step]["requires"], requires, step)


if __name__ == "__main__":
    unittest.main()
