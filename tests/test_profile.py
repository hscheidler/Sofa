"""Process profiles: the Chufu experiment (`mvp`) and the Sofa-native self-hosting
process (`sofa`) both load, validate and resolve their bound skills; project
workflows extend a shared default instead of copying it."""
import json
import unittest
from pathlib import Path

from sofa.profile import load_profile
from sofa.project_config import resolve_workflow

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class ProfileTests(unittest.TestCase):
    def test_both_project_profiles_validate_and_bind_skills(self):
        for name, project in (("mvp", "chufu"), ("sofa", "sofa")):
            with self.subTest(name=name):
                p, versions = load_profile(name=name)
                self.assertEqual(p["project"], project)
                self.assertTrue(p["processes"] and p["steps"])
                self.assertTrue(any(k.endswith("/SKILL.md") for k in versions))

    def test_sofa_native_template_extends_the_default(self):
        p, _ = load_profile(name="sofa")
        raw = json.loads((EXAMPLES / "sofa-native.json").read_text())
        self.assertEqual(raw.get("extends"), "shared:default.json")
        resolved = resolve_workflow(EXAMPLES / "sofa-native.json")
        self.assertEqual(resolved["profile"], "sofa")
        declared = {proc["name"] for proc in p["processes"]}
        self.assertTrue(set(resolved["processes"]) <= declared)
        for proc in ("internal-intake", "internal-defect", "enhancement", "imported-refactoring",
                     "imported-ktlo", "implement", "validate-and-merge"):
            self.assertIn(proc, resolved["processes"])

    def test_chufu_workflow_customizes_the_default_by_reference(self):
        resolved = resolve_workflow(EXAMPLES / "chufu-intake.json")
        self.assertEqual(resolved["profile"], "mvp")
        # The shared default still carries the factory producers; Chufu excludes them.
        self.assertIn("ktlo-producer", resolve_workflow(EXAMPLES / "default.json")["processes"])
        self.assertNotIn("ktlo-producer", resolved["processes"])
        self.assertIn("internal-intake", resolved["processes"])

    def test_sofa_profile_declares_memory_and_checks(self):
        p, _ = load_profile(name="sofa")
        self.assertEqual(p["project_memory"]["source"], "beads-memories")
        self.assertIn("project_memory", p["steps"]["implement"]["requires"])
        commands = {c["name"]: c["cmd"] for c in p["project_checks"]["sofa"]["commands"]}
        self.assertIn("unit-tests", commands)
        self.assertIn("ruff", commands["lint"])
        self.assertIn("mypy", commands["types"])

    def test_intake_classes_route_to_planning_entry_steps(self):
        """c3: for each shipped profile, every internal-intake out_by_class value
        that is not a closed-* terminal is an input queue of a planning process."""
        from sofa.planning import PLANNING_PROCESSES

        for name, project in (("mvp", "chufu"), ("sofa", "sofa")):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                intake = next((proc for proc in p["processes"]
                               if proc["name"] == "internal-intake"), None)
                self.assertIsNotNone(intake, f"{project}: profile has no internal-intake process")
                entry = {proc["in"] for proc in p["processes"]
                         if proc["name"] in PLANNING_PROCESSES}
                self.assertTrue(entry, f"{project}: no planning entry queues")
                for work_class, queue in intake["out_by_class"].items():
                    if queue.startswith("closed-"):
                        continue
                    self.assertIn(queue, entry, f"{project}: internal-intake routes "
                                                f"{work_class!r} to {queue!r} with no "
                                                "planning entry step")


if __name__ == "__main__":
    unittest.main()
