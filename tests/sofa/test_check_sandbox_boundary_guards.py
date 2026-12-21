"""Boundary guards for the check_sandbox failure contract record.

Carries the C1 boundary promise: the contract is recorded as a docstring
only, so the refusal machinery the promise relies on stays untouched -
check_sandbox keeps its parameter-free signature, check_research still
surfaces a failing sandbox as a diwan Refused, and the controller's ERRORS
tuple still catches diwan.Refused so the controller defers and retires the
attempt instead of crashing. The case asserts the recorded contract first,
so it is red when src/sofa/research.py is reverted to the protection base
and green at head (differential proof); the machinery pins are read from the
criterion, not from the current output.
"""

import inspect
import unittest
from unittest import mock

import diwan

from sofa import controller, project_planner, research


class CheckSandboxBoundaryGuards(unittest.TestCase):
    """The docstring-only record leaves the refusal machinery intact."""

    def test_the_boundary_refusal_machinery_stays_untouched(self):
        # Discriminator first: red on revert to the protection base.
        doc = inspect.getdoc(research.check_sandbox)
        self.assertIsNotNone(
            doc,
            "check_sandbox must still carry the recorded failure contract",
        )
        # check_sandbox keeps its no-parameter signature (C1 boundary).
        self.assertEqual(
            list(inspect.signature(research.check_sandbox).parameters),
            [],
            "check_sandbox must keep its parameter-free signature",
        )
        # The controller's ERRORS tuple still catches diwan.Refused (C1 boundary).
        self.assertIn(
            diwan.Refused,
            controller.ERRORS,
            "controller ERRORS must keep catching diwan.Refused",
        )
        # check_research still refuses unapproved source research via diwan.Refused.
        # check_research lives in project_planner ("from .research import ... check_sandbox"),
        # so the seam pinned here is that module's, not research's.
        with self.assertRaises(diwan.Refused):
            project_planner.check_research({})
        # A failing sandbox check still surfaces as diwan.Refused through
        # check_research, so the controller defers and retires the attempt
        # instead of crashing. Patched at the seam: no sandbox is spawned.
        with mock.patch.object(
            project_planner,
            "check_sandbox",
            side_effect=diwan.Refused("offline shell check failed"),
        ):
            with self.assertRaises(diwan.Refused):
                project_planner.check_research({"source_research": "offline-read-only-history"})


if __name__ == "__main__":
    unittest.main()
