"""Guard for the dashboard design document contract (criterion C1)."""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESIGN_DOC = REPO_ROOT / "docs" / "design" / "dashboard-design.md"

REQUIRED_NEEDLES = (
    # Reused read paths the design must name.
    "src/sofa/report.py",
    "src/sofa/controller.py",
    "src/diwan/__init__.py",
    # Routes; "/" is subsumed by the /api/snapshot and /transcript checks.
    "/api/snapshot",
    "/transcript",
    # Loopback-only serving and threat limits.
    "127.0.0.1",
    "no outbound",
    "no writes",
    "no secrets",
)


@unittest.skipUnless(
    DESIGN_DOC.exists(),
    "activates once docs/design/dashboard-design.md exists; file existence "
    "is pinned by the C1 check (test -f plus grep '127.0.0.1')",
)
class DashboardDesignDocGuardTest(unittest.TestCase):
    """Pin the C1 contract of the dashboard design document.

    Green while the document is absent, so the baseline stays green.
    Fails once the document exists but drops any promised element: a
    reused read path, a route, loopback-only serving, or the no-writes
    and no-secrets threat limits.
    """

    def test_c1_design_doc_contract(self) -> None:
        text = DESIGN_DOC.read_text(encoding="utf-8")
        for needle in REQUIRED_NEEDLES:
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
