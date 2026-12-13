"""Acceptance guard for criterion c6-doc-recovery: interrupted `sofa init`.

The Operating limits and operator recovery section of
docs/design/requirements.md must record the recovery for an interrupted
`sofa init`: the init is not resumable, the failure wording matches the
ValueError of the ledger/operator-binding pair guard
(tests/sofa/test_project_config_pair_guard.py: "ledger exists but operator
binding is missing"), and the recovery is: delete .sofa/ledger.db and
rerun sofa init.
"""

import unittest
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parents[2] / "docs" / "design" / "requirements.md"
HEADER = "Operating limits and operator recovery:"
NEXT_HEADER = "Budgets and models:"
PAIR_WORDING = "ledger exists but operator binding is missing"


class InterruptedInitRecoveryBulletTest(unittest.TestCase):
    def test_operator_recovery_section_carries_the_interrupted_init_bullet(self):
        text = REQUIREMENTS.read_text(encoding="utf-8")
        self.assertIn(HEADER, text)
        start = text.index(HEADER)
        stop = text.index(NEXT_HEADER, start)
        block = text[start:stop]
        carrying = [
            line
            for line in block.splitlines()
            if "sofa init" in line and "ledger" in line and "delete" in line
        ]
        self.assertTrue(
            carrying,
            "recovery bullet must name sofa init, the ledger file and delete "
            "on one line",
        )
        self.assertIn("interrupted", block)
        self.assertIn("not resumable", block)
        self.assertIn(PAIR_WORDING, block)
        self.assertIn(".sofa/ledger.db", block)
        self.assertIn("rerun sofa init", block)
