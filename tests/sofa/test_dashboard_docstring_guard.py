"""Guard the dashboard module docstring against the design contract.

Pins done criterion ``C8-docstring-matches-contract``: the module docstring
of ``src/sofa/dashboard.py`` must state loopback-only serving, per the
"Serving" section of ``docs/design/dashboard-design.md`` (the listener binds
``127.0.0.1`` and nothing else), and must not carry the removed claim that
the module "never opens a network connection".
"""

from __future__ import annotations

import unittest
from pathlib import Path

DASHBOARD_SOURCE = (
    Path(__file__).resolve().parents[2] / "src" / "sofa" / "dashboard.py"
)
REMOVED_CLAIM = "never opens a network connection"


class DashboardDocstringGuard(unittest.TestCase):
    """The docstring's serving statement matches the accepted design."""

    def test_docstring_states_loopback_only_serving(self) -> None:
        text = DASHBOARD_SOURCE.read_text(encoding="utf-8")
        self.assertTrue(
            text.startswith('"""'),
            "src/sofa/dashboard.py lost its module docstring",
        )
        docstring = text.split('"""', 2)[1]
        # The design promises loopback-only serving; the docstring must say so.
        self.assertIn(
            "loopback",
            docstring,
            "docstring no longer states the loopback-only serving contract",
        )
        # The removed false claim must stay out of the docstring.
        self.assertNotIn(
            REMOVED_CLAIM,
            docstring,
            "docstring re-claims the removed 'never opens a network connection'",
        )
