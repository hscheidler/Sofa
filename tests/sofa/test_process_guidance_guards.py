"""Guards for the three process lessons from the broken `sofa list` release.

`sofa list` shipped crashing: a defect whose metavar fix added a minimal `list` subparser, whose criteria only
checked the usage *string*, and whose review saw the coverage gap but returned LGTM. Three guidance sentences
close the gap; a refactor that drops one must fail here.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ProcessGuidanceTests(unittest.TestCase):
    def _norm(self, rel):
        return " ".join((ROOT / rel).read_text(encoding="utf-8").split())

    def test_define_done_requires_executing_a_caller_visible_surface(self):
        text = self._norm("config/skills/process/define-done/SKILL.md")
        self.assertIn("at least one criterion must EXECUTE that surface", text)
        self.assertIn("Every named surface gets a criterion that runs it.", text)

    def test_define_done_caveat_sentences_stay_pinned(self):
        """Both revision-pin caveat sentences stay in the define-done guidance."""
        text = self._norm("config/skills/process/define-done/SKILL.md")
        self.assertIn("a revision records which revision the check was pinned to", text)
        self.assertIn("the pin is not yet enforced", text)
        self.assertIn("run_criteria still runs the check against the candidate tree", text)

    def test_define_done_contract_carries_the_revision_pin_caveat(self):
        """The define-done CONTRACTS entry states the pin is recorded, not yet enforced."""
        from sofa import planning

        contract = " ".join(planning.CONTRACTS["define-done"].split())
        self.assertIn("recording the revision its check was pinned to", contract)
        self.assertIn("the pin is recorded with the criterion but not yet enforced by run_criteria", contract)
        self.assertIn("which still runs the check in the candidate tree", contract)
        skill = self._norm("config/skills/process/define-done/SKILL.md")
        self.assertIn("the pin is not yet enforced", skill)

    def test_define_done_front_matter_stays_valid_with_the_caveat_as_a_comment(self):
        """The revision-pin caveat rides the SKILL front matter as a YAML comment, not skill metadata."""
        import yaml

        raw = (ROOT / "config/skills/process/define-done/SKILL.md").read_text(encoding="utf-8")
        parts = raw.split("---", 2)
        self.assertGreaterEqual(len(parts), 3)
        header = yaml.safe_load(parts[1])
        self.assertIsInstance(header, dict)
        self.assertEqual(header.get("name"), "define-done")
        self.assertTrue(header.get("description"))
        caveat_lines = [line for line in parts[1].splitlines() if "Revision pin caveat" in line]
        self.assertEqual(len(caveat_lines), 1)
        self.assertTrue(caveat_lines[0].lstrip().startswith("#"))
        self.assertNotIn("Revision pin caveat", " ".join(str(key) for key in header))

    def test_define_done_forbids_stubbing_another_items_surface(self):
        text = self._norm("config/skills/process/define-done/SKILL.md")
        self.assertIn("A change that only makes a string or a contract truthful resolves by matching the "
                      "realised system", text)
        self.assertIn("not by adding a stub", text)
        self.assertIn("is that surface's own item's work", text)

    def test_define_done_forbids_absolute_suite_count(self):
        text = self._norm("config/skills/process/define-done/SKILL.md")
        self.assertIn(
            "State the expected result as the pass condition - exit zero, the full "
            "unfiltered suite, zero failures, no new compiler, analyzer or sanitizer "
            "diagnostic - and never as an absolute suite count.",
            text,
        )
        self.assertIn(
            "An absolute count drifts with every added test and turns a correct pass "
            "into a recorded fail; the runner records the counts, so the prose never "
            "pins one.",
            text,
        )
        self.assertIn(
            "Quote a count only as a counter-example that avoids the unittest output "
            "form the guard test forbids, never as the expected result.",
            text,
        )
        self.assertNotRegex(text, r"Ran [0-9]+ tests")

    def test_define_done_guidance_carries_no_pinned_suite_count(self):
        text = self._norm("config/skills/process/define-done/SKILL.md")
        self.assertNotRegex(text, r"Ran [0-9]+ tests")

    def test_sofa_project_checks_block_stays_pinned(self):
        """config/process/process.sofa.yaml keeps the full unfiltered suite check."""
        config = self._norm("config/process/process.sofa.yaml")
        self.assertIn(
            'name: unit-tests, cmd: "PYTHONPATH=src python -m unittest discover '
            "-s tests -t . -p 'test_*.py'\", expect: full-unfiltered-suite-passed",
            config,
        )

    def test_define_done_contract_states_pass_condition(self):
        """CONTRACTS["define-done"] states the pass condition, never a count."""
        from sofa import planning

        contract = " ".join(planning.CONTRACTS["define-done"].split())
        self.assertIn("pass condition", contract)
        self.assertIn("exit 0", contract)
        self.assertIn("full unfiltered suite", contract)
        self.assertIn("zero failures", contract)
        self.assertIn("no new diagnostic", contract)
        self.assertIn("never an absolute suite count", contract)
        self.assertNotRegex(contract, r"\b\d+ tests\b")

    def test_define_done_criteria_shape_stays_documented(self):
        """criteria() requires nonempty id/kind/check/expected/artifact, nothing more."""
        from sofa import planning

        found = planning.criteria([
            {"id": "c2", "kind": "executable", "check": "echo ok",
             "expected": "exit 0", "artifact": "src/x.py"},
        ])
        self.assertEqual(list(found), ["c2"])
        self.assertEqual(found["c2"]["expected"], "exit 0")

    def test_define_done_criteria_validation_stays_untightened(self):
        """criteria() keeps the documented shape: checklist kind and digit-bearing ids stay accepted."""
        from sofa import planning

        found = planning.criteria([
            {"id": "c7", "kind": "checklist", "check": "read src/x.py",
             "expected": "validation unchanged", "artifact": "src/x.py"},
        ])
        self.assertEqual(list(found), ["c7"])
        self.assertEqual(found["c7"]["kind"], "checklist")

    def test_review_rejects_an_unexecuted_change(self):
        text = self._norm("config/skills/review/review-change-coordinator/SKILL.md")
        self.assertIn("the change's own new path is not executed by any check", text)
        self.assertIn("is a **reject**", text)
