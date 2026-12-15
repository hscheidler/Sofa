"""Guards for the locality-only network contract (task sofa-57b4edd026ce4a1c21f846122cfefbe9).

Two sensors the existing set lacked:

1. Criterion C4: the design guard's REQUIRED_NEEDLES must carry "no outbound"
   and the Serving section must carry the matching sentence. The registered
   design guard only checks needles it holds, so dropping the new needle
   would silence it silently; this file pins the needle itself.
2. The Serving sentence promises "a test guard flags an added client call":
   the second case is that guard. It statically rejects outbound client-call
   shapes in src/sofa/dashboard.py. Loopback serving stays allowed; this is
   the retargeted loopback claim, not the retired "no network code" one.

Case 1 is red before implementation by design (suite precedent:
tests/sofa/test_dashboard.py DashboardCliTests): it passes once the
implementing step adds the needle and the sentence, and must stay green
afterwards. Case 2 is green now and must stay green.
"""
import unittest
from pathlib import Path

from tests.sofa.test_dashboard_design_guard import REQUIRED_NEEDLES

REPO_ROOT = Path(__file__).resolve().parents[2]
DESIGN_DOC = REPO_ROOT / "docs" / "design" / "dashboard-design.md"
DASHBOARD = REPO_ROOT / "src" / "sofa" / "dashboard.py"

# Outbound client-call shapes. The dashboard is a loopback server only; a
# client call is the wrong change the Serving sentence promises to flag.
_OUTBOUND_CALLS = (
    "urlopen(",
    "urllib.request",
    "http.client",
    "socket.create_connection(",
    "socket.connect(",
    "import requests",
    "import httpx",
    "import aiohttp",
    "import urllib3",
)


class NoOutboundContractGuardTest(unittest.TestCase):
    """C4 needle/sentence pin and the client-call guard the sentence names."""

    def test_c4_no_outbound_needle_and_sentence(self) -> None:
        # C4: "no outbound" sits in REQUIRED_NEEDLES and in the Serving
        # section, so the registered design guard flags a deleted sentence
        # and cannot be silenced by dropping the needle.
        self.assertIn("no outbound", REQUIRED_NEEDLES)
        text = DESIGN_DOC.read_text(encoding="utf-8")
        serving = text.split("## Serving", 1)[1].split("## Threat limits", 1)[0]
        self.assertIn("no outbound", serving)

    def test_dashboard_module_makes_no_outbound_request(self) -> None:
        # Serving sentence promise: the server "makes no outbound request"
        # and "a test guard flags an added client call". This case is that
        # guard: any outbound client-call shape in dashboard.py fails here.
        source = DASHBOARD.read_text(encoding="utf-8")
        for token in _OUTBOUND_CALLS:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
