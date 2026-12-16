"""Guards for the operator-console contract the rewritten design must carry.

The rewrite (criteria C2, C4, C5) turns the read-only observation document
into an inspect-and-act console: ``/api/control`` documented, threat limits
kept, §3c actions delegated to the existing controller, ledger and decision
entry points, status current. ``test_dashboard_design_guard`` and
``test_dashboard_design_needles_guard`` pin the surviving literals but
cannot pin the new claims: those needles are absent before the change, so a
needle guard on them would be red at baseline. These guards wake the moment
the document first names ``/api/control``; from then on a reintroduced
read-only claim, a handler-executed control contract or a stale status
fails here. The §3c source the contract cites and the delegated symbols it
names are pinned unconditionally.
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESIGN_DOC = REPO_ROOT / "docs" / "design" / "dashboard-design.md"
REQUIREMENTS = REPO_ROOT / "docs" / "design" / "requirements.md"
DASHBOARD_MODULE = REPO_ROOT / "src" / "sofa" / "dashboard.py"
CONTROLLER_MODULE = REPO_ROOT / "src" / "sofa" / "controller.py"
LEDGER_MODULE = REPO_ROOT / "src" / "diwan" / "__init__.py"
DECISIONS_MODULE = REPO_ROOT / "src" / "sofa" / "decisions.py"

CONTROL_ROUTE = "/api/control"
CONTRADICTIONS = ("never a control surface", "observation surface")

# §3c Inspector actions: the source the control contract cites. Losing
# these verbs loses the contract's authority (requirements.md §3c).
REQUIREMENTS_NEEDLES = (
    "### 3c. Inspector",
    "Pause, stop or restart a running agent",
    "Enter steering guidance",
    "Trigger observer retrospectives",
)

# Delegation the design promises (control semantics): pause/resume through
# the ledger pool, stop/restart through the controller, decide through the
# decisions surface.
DELEGATION_NEEDLES = (
    "src/diwan/__init__.py:306",
    ":312",
    "paused_reason():287",
    "operator pause",
    "src/sofa/controller.py:602",
    ":617",
    "src/sofa/decisions.py:51",
)

# The delegated entry points must keep existing in the code the doc names.
DELEGATE_SYMBOLS = (
    (CONTROLLER_MODULE, "def stop_controller("),
    (CONTROLLER_MODULE, "def launch("),
    (LEDGER_MODULE, "def pause("),
    (LEDGER_MODULE, "def resume("),
    (LEDGER_MODULE, "def paused_reason("),
    (DECISIONS_MODULE, "def decide("),
    (DASHBOARD_MODULE, "def build("),
    (DASHBOARD_MODULE, "def serve("),
)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class DashboardControlContractGuardTest(unittest.TestCase):
    """Fail the rewrite's wrong changes once ``/api/control`` is documented."""

    def test_c2_control_route_must_not_be_contradicted(self) -> None:
        text = _text(DESIGN_DOC)
        if CONTROL_ROUTE not in text:
            # Route not documented yet: the read-only claim is still the
            # accepted contract, so the contradiction pin stays dormant.
            return
        lowered = text.lower()
        for phrase in CONTRADICTIONS:
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, lowered)

    def test_c4_control_contract_delegates_to_existing_entry_points(self) -> None:
        requirements = _text(REQUIREMENTS)
        for needle in REQUIREMENTS_NEEDLES:
            with self.subTest(needle=needle):
                self.assertIn(needle, requirements)
        for path, symbol in DELEGATE_SYMBOLS:
            with self.subTest(symbol=symbol):
                self.assertIn(symbol, _text(path))
        text = _text(DESIGN_DOC)
        if CONTROL_ROUTE not in text:
            return
        for needle in DELEGATION_NEEDLES:
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_c5_status_names_the_shipped_build(self) -> None:
        text = _text(DESIGN_DOC)
        if CONTROL_ROUTE not in text:
            return
        self.assertNotIn("no implementation yet", text)
        self.assertIn("src/sofa/dashboard.py", text)
