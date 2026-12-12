"""Extra design-contract needles for the dashboard design doc (criterion C1).

The registered guard tests.sofa.test_dashboard_design_guard pins the read
paths, the /api/snapshot and /transcript routes, loopback serving and the
no-writes and no-secrets limits. Review findings 5cc5f948 and d4ab1af note
that the root route, transcript confinement and no execution are unpinned.
Editing that existing guard is outside this task's permitted files, so this
file adds the missing pins next to it without weakening anything.
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESIGN_DOC = REPO_ROOT / "docs" / "design" / "dashboard-design.md"

REQUIRED_NEEDLES = (
    # Root route promised as its own row of the route table.
    "`/` | the single HTML page",
    # Threat limits the registered guard does not pin.
    "transcript confinement",
    "no execution",
)


class DashboardDesignNeedlesGuardTest(unittest.TestCase):
    """Fail when the design doc drops one of these promises (criterion C1)."""

    def test_c1_design_doc_unpinned_needles(self) -> None:
        text = DESIGN_DOC.read_text(encoding="utf-8")
        for needle in REQUIRED_NEEDLES:
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
