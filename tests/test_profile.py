"""Process profiles: the Chufu experiment (`mvp`) and the Sofa-native self-hosting
process (`sofa`) both load, validate and resolve their bound skills; project
workflows extend a shared default instead of copying it."""
import json
import unittest
from pathlib import Path

from sofa.baseline import APPLICATION, CHECKS
from sofa.profile import load_profile, project_check_commands, resolve_check_plan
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

    def test_project_check_commands_copies_every_command_mapping(self):
        """The read path returns copies: neither the list nor the command
        mappings it holds alias the loaded profile."""
        p, _ = load_profile(name="sofa")
        commands, baseline = project_check_commands(p, "sofa")
        self.assertEqual(baseline, list(p["project_checks"]["sofa"]["baseline"]))
        expected = [dict(c) for c in p["project_checks"]["sofa"]["commands"]]
        commands[0]["cmd"] = "mutated"
        commands.clear()
        self.assertEqual(p["project_checks"]["sofa"]["commands"], expected)

    def test_resolve_check_plan_reads_the_same_validated_block(self):
        """The plan API and the copy API cannot drift: for each shipped profile
        the plan is exactly the validated commands in file order."""
        for name, project in (("sofa", "sofa"), ("mvp", "chufu")):
            with self.subTest(name=name):
                p, _ = load_profile(name=name)
                commands, _ = project_check_commands(p, project)
                self.assertEqual(resolve_check_plan(p),
                                 [(c["name"], c["cmd"], c["expect"]) for c in commands])

    def test_read_path_rejects_a_well_shaped_chufu_deviation(self):
        """`project_checks` enforces the reviewed Chufu command tuple for a
        caller-supplied profile too: one rule serves the load path and the read
        path, so `resolve_check_plan` cannot emit a plan that `validate_profile`
        would have rejected."""
        p, _ = load_profile(name="mvp")
        checks = p["project_checks"]["chufu"]
        commands = [
            {"name": "lint", "cmd": "python -m pytest", "expect": "exit 0"},
            {"name": "unit-tests", "cmd": "python -m pytest", "expect": "exit 0"},
            {"name": "types", "cmd": "python -m pytest", "expect": "exit 0"},
        ]
        self.assertNotEqual([(c["name"], c["cmd"], c["expect"]) for c in commands],
                            [CHECKS[0], APPLICATION, CHECKS[1]])
        checks["commands"] = commands
        checks["baseline"] = [c["name"] for c in commands]
        with self.assertRaises(ValueError):
            resolve_check_plan(p)
        with self.assertRaises(ValueError):
            project_check_commands(p, "chufu")

    def test_read_path_rejects_a_malformed_check_block(self):
        """A malformed check block fails the read path with the same
        `ValueError` the shape rule raises, not a `KeyError` from a lookup."""
        p, _ = load_profile(name="sofa")
        checks = p["project_checks"]["sofa"]
        for command in ({"cmd": "python -m pytest", "expect": "exit 0"}, "not-a-mapping"):
            with self.subTest(command=command):
                p["project_checks"]["sofa"] = {**checks, "commands": [command]}
                try:
                    with self.assertRaises(ValueError):
                        resolve_check_plan(p)
                finally:
                    p["project_checks"]["sofa"] = checks

    def test_read_path_rejects_non_string_baseline_name(self):
        """A baseline entry that is not a string fails the read path with the
        shape rule's `ValueError`, not a `TypeError` from the set subset test."""
        p, _ = load_profile(name="sofa")
        checks = p["project_checks"]["sofa"]
        p["project_checks"]["sofa"] = {**checks, "baseline": [["lint"]]}
        try:
            with self.assertRaises(ValueError):
                resolve_check_plan(p)
        finally:
            p["project_checks"]["sofa"] = checks

    def test_read_path_rejects_a_missing_check_block(self):
        """A profile without the project's check block fails the read path with
        this module's `ValueError`, not a `KeyError` escaping the lookup."""
        p, _ = load_profile(name="sofa")
        checks = p["project_checks"].pop("sofa")
        try:
            with self.assertRaises(ValueError):
                resolve_check_plan(p)
        finally:
            p["project_checks"]["sofa"] = checks


if __name__ == "__main__":
    unittest.main()
