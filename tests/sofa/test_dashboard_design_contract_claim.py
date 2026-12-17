"""Protected sensor for the Contract-tests guard-edit sentence (criteria C1-C3).

Added by protect-tests before the doc rewrite lands. This file belongs to
the protected set: the implementing step may not edit it. Assertions pin
the documented done criteria, never the wording the rewrite will produce:
red while docs/design/dashboard-design.md still carries the present-tense
claim at :99-101, green once the rewrite removes it and names the
REQUIRED_NEEDLES extension inside '## Contract tests'.
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESIGN_DOC = REPO_ROOT / "docs" / "design" / "dashboard-design.md"
SECTION_HEADER = "## Contract tests"
BANNED_CLAIM = "this task does not edit it"
EXTENSION_NEEDLE = "REQUIRED_NEEDLES"


class DashboardContractClaimSensor(unittest.TestCase):
    """Fail while the unscoped no-edit claim survives the doc rewrite."""

    def test_no_unscoped_never_edit_claim_in_contract_tests_section(self) -> None:
        text = DESIGN_DOC.read_text(encoding="utf-8")
        start = text.index(SECTION_HEADER)
        section = text[start:]
        next_section = section.find("\n## ", len(SECTION_HEADER))
        if next_section >= 0:
            section = section[:next_section]
        with self.subTest(promise="C1/C2: no unscoped present-tense no-edit claim"):
            self.assertNotIn(BANNED_CLAIM, text)
        with self.subTest(promise="C3: REQUIRED_NEEDLES extension named in section"):
            self.assertIn(EXTENSION_NEEDLE, section)


if __name__ == "__main__":
    unittest.main()
