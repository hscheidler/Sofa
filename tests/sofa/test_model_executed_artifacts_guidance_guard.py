"""Regression guard: model-executed artifacts (skills, instructions, criteria) are valid work.

C1: both classifier skills tell the model that changes to skills, prompts,
workflow definitions, templates and done criteria are classified by their effect
(defect / enhancement / refactoring), not dismissed as `other`. `other` stays
reserved for questions, support requests, spam, or items with no actionable
repository or workflow change.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ROOT / "config/skills/process/route-work-item/SKILL.md"
CLASSIFY = ROOT / "config/skills/process/classify-work-items/SKILL.md"


class ModelExecutedArtifactsGuidanceGuard(unittest.TestCase):
    def test_both_skills_treat_model_executed_artifacts_as_valid_work(self):
        for path in (ROUTE, CLASSIFY):
            with self.subTest(skill=path.parent.name):
                text = " ".join(path.read_text(encoding="utf-8").split())
                self.assertIn("skills, prompts", text)
                self.assertIn("done criteria", text)
                self.assertIn("not `other`", text)
                self.assertIn("questions, support requests, spam", text)

    def test_route_keeps_the_five_routable_classes(self):
        text = ROUTE.read_text(encoding="utf-8")
        for bullet in ("- `defect`:", "- `enhancement`:", "- `refactoring`:",
                       "- `ktlo`:", "- `other`:"):
            self.assertIn(bullet, text)


if __name__ == "__main__":
    unittest.main()
