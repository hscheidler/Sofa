"""Regression guards for the separate-defects gate-limit clause (protect-tests).

C1: the route-work-item guidance carries both clauses the change adds -- the
classifier performs the cited inspection itself and the human gate is limited
to a genuine scope question. C2: separate-defects keeps its research tools; the
guard reads CLASSIFIERS and the versioned config skills file. C4: both process
profiles keep the separate-defects clarification-needed human-gate route. C5:
the inspection mandate and the classes list stay intact beside the new clause.
"""

import unittest
from pathlib import Path

from sofa.research import CLASSIFIERS, INSPECT

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "config/skills/process/route-work-item/SKILL.md"
MANDATE = (
    "Read the item's actual request, not just the TODO heading or proposed fix.\n"
    "Inspect relevant source and existing tests at the item's revision when the\n"
    "runner grants source inspection. Cite concrete paths or symbols for what you\n"
    "verified, distinguish the reporter's observations from your own, and say what\n"
    "remains unknown. Reading a test is not running it."
)
GATE_LIMIT = "never ask a person to read cited lines"
ROUTE = "      separate-defects: { clarification-needed: human-gate }"


class SeparateDefectsRoutingGuard(unittest.TestCase):
    def test_guidance_carries_both_clauses(self):
        # C1: the classifier does the cited inspection itself with its research tools,
        # and the human gate / clarification-needed is limited to a genuine scope
        # question a person must settle. Red until implement inserts the clause after
        # the inspection mandate; fails for any later dilution of the clause.
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("performs the cited inspection itself", text)
        self.assertIn("only for a genuine scope question", text)
        self.assertIn(GATE_LIMIT, text)
        self.assertLess(text.index(MANDATE), text.index(GATE_LIMIT))

    def test_guidance_limits_human_gate_to_scope_questions(self):
        # C1: cited inspection stays with classifier; only scope questions gate.
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("performs the cited inspection itself", text)
        self.assertIn("only for a genuine scope question", text)
        self.assertIn(GATE_LIMIT, text)
        from sofa import decisions
        classify = getattr(decisions, "classify_question", None)
        self.assertIsNotNone(classify)
        self.assertEqual(classify("Approve: yes"), ("other", []))

    def test_the_inspection_mandate_and_classes_stay_intact(self):
        # C5: the change adds only the gate-limit clause. The inspection mandate, the
        # skill id and the five routable classes are untouched.
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn(MANDATE, text)
        self.assertIn("name: route-work-item", text)
        for bullet in ("- `defect`:", "- `enhancement`:", "- `refactoring`:",
                       "- `ktlo`:", "- `other`:"):
            self.assertIn(bullet, text)

    def test_separate_defects_keeps_its_research_tools(self):
        # C2: the clause is guidance only. CLASSIFIERS and inspect_source are
        # unchanged, and the guidance names the tool it relies on.
        self.assertIn("separate-defects", CLASSIFIERS)
        self.assertEqual(INSPECT["function"]["name"], "inspect_source")
        self.assertIn("inspect_source", SKILL.read_text(encoding="utf-8"))

    def test_both_profiles_keep_the_separate_defects_human_gate_route(self):
        # C4: real scope questions still reach the human gate in both profiles. The
        # clause limits when the classifier asks; it never retargets the route.
        for name in ("process.sofa.yaml", "process.mvp.yaml"):
            with self.subTest(profile=name):
                text = (ROOT / "config/process" / name).read_text(encoding="utf-8")
                self.assertIn(ROUTE, text)


if __name__ == "__main__":
    unittest.main()
