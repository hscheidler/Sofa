"""Guard for the chufu init budget-coverage task (criterion c5-chufu-workflow-limits).

The change adds 20/20 pool limits to the conformance stdin fixtures and asserts
the ledger pool against operator.json. This guard pins what must not change
while that edit lands: the invalid init keeps failing on the step timeout
(not on limits) and the operator.json glob stays as the assertion anchor.
"""

import unittest
from pathlib import Path

CONFORMANCE = Path(__file__).resolve().parents[2] / "tests" / "sofa" / "project_planner_conformance.py"


class ChufuInitBudgetGuard(unittest.TestCase):
    def test_invalid_init_still_fails_on_step_timeout_and_keeps_the_operator_anchor(self):
        text = CONFORMANCE.read_text(encoding="utf-8")
        self.assertEqual(text.count('self.assertIn("less than the step timeout", invalid.stderr)'), 1)
        self.assertIn('(home/"state").glob("sofa/projects/*/operator.json")', text)
