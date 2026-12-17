"""Guards for the design skill's design_verdict declaration.

config/skills/process/design/SKILL.md must declare the optional
design_verdict value ``not-intended-design`` (criterion A9) and must state
that the agent may not close or park an enhancement on design grounds --
the operator gate is raised instead -- inside the Ask a Human section.
Without these guards a wrong change could drop the declaration, misspell
the value, or flip the statement so the agent closes or parks the
enhancement itself.
"""

import pathlib
import re
import unittest

DESIGN_SKILL = (
    pathlib.Path(__file__).resolve().parents[2]
    / "config"
    / "skills"
    / "process"
    / "design"
    / "SKILL.md"
)
FORBIDDEN_SELF_DISPOSAL = re.compile(r"(?:may not|must not) close or park", re.IGNORECASE)


class DesignSkillVerdictGuard(unittest.TestCase):
    """Criterion A9: the design skill declares optional design_verdict not-intended-design."""

    def setUp(self):
        self.paragraphs = re.split(r"\n\s*\n", DESIGN_SKILL.read_text(encoding="utf-8"))

    def _ask_a_human_region(self):
        region = []
        for index, paragraph in enumerate(self.paragraphs):
            if "Ask a Human" in paragraph:
                region.extend(self.paragraphs[max(0, index - 1) : index + 2])
        return region

    def test_the_skill_declares_the_optional_not_intended_design_verdict(self):
        declaring = [
            paragraph
            for paragraph in self._ask_a_human_region()
            if "design_verdict" in paragraph
            and "not-intended-design" in paragraph
            and "optional" in paragraph.lower()
        ]
        self.assertTrue(
            declaring,
            "the design skill must declare the optional design_verdict value not-intended-design in its Ask a Human section",
        )

    def test_the_skill_raises_the_operator_gate_over_closing_or_parking_an_enhancement(self):
        gating = [
            paragraph
            for paragraph in self._ask_a_human_region()
            if FORBIDDEN_SELF_DISPOSAL.search(paragraph)
            and "enhancement" in paragraph
            and "operator gate" in paragraph.lower()
        ]
        self.assertTrue(
            gating,
            "the design skill must state the agent may not close or park an enhancement on design grounds and raises the operator gate",
        )
