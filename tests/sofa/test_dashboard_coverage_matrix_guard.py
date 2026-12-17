"""Guards for the coverage matrix and the delivery phases (criteria C3 and C6).

The task extends docs/design/dashboard-design.md with a matrix that
dispositions every docs/design/requirements.md section 3 statement and
every section 3a-3e bullet, and with three delivery phases (M1 read-only
panels, M2 control routes, M3 metrics and experiments) that ship no control
code. The registered guards pin the shipped literals of the rewritten
document but none of these new promises; this file adds the missing pins
next to them without weakening anything, following the
test_dashboard_design_needles_guard precedent.
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESIGN_DOC = REPO_ROOT / "docs" / "design" / "dashboard-design.md"

# Criterion C3: the matrix exists, dispositions every bullet, and names a
# concrete owner for the section 3e experiments deferral.
MATRIX_NEEDLES = (
    "## Coverage matrix",
    "§3a",
    "§3b",
    "§3c",
    "§3d",
    "§3e",
    "deferred",
    "corrected",
    "src/sofa/experiment_report.py",
)

# Criterion C6: the phases are named, this item ships no control code, the
# per-agent steering gap is named instead of faked, and the stale TODO
# section promising follow-up work is gone.
PHASE_NEEDLES = (
    "Delivery phases",
    "M1",
    "M2",
    "M3",
    "no control code",
    "steering gap",
)
TODO_MARKER = "owned by follow-up task"


class DashboardCoverageMatrixGuardTest(unittest.TestCase):
    """Fail when the doc loses the matrix, the phases, or keeps the marker."""

    def test_c3_matrix_dispositions_every_requirement_bullet(self) -> None:
        text = DESIGN_DOC.read_text(encoding="utf-8")
        for needle in MATRIX_NEEDLES:
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_c6_phases_ship_no_control_code_and_todo_is_gone(self) -> None:
        text = DESIGN_DOC.read_text(encoding="utf-8")
        for needle in PHASE_NEEDLES:
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn(TODO_MARKER, text)
