"""Boundary guards for the check_sandbox failure contract.

Carries the C1 boundary promise: the refusal fix stays inside
src/sofa/research.py, so the refusal machinery the contract relies on stays
untouched - check_sandbox keeps its parameter-free signature, converts a
probe timeout, a spawn OSError and a nonzero returncode into diwan.Refused
naming the failed step, check_research still surfaces a failing sandbox as a
diwan Refused, and the controller's ERRORS tuple still catches diwan.Refused
so the controller defers and retires the attempt instead of crashing. The
written-contract case asserts the recorded docstring first, so it is red
when src/sofa/research.py is reverted to the protection base and green at
head (differential proof); the behavior cases exercise the real check_sandbox
with subprocess.run stubbed.
"""

import inspect
import subprocess
import unittest
from unittest import mock

import diwan

from sofa import controller, project_planner, research


class CheckSandboxBoundaryGuards(unittest.TestCase):
    """The failure-contract fix leaves the refusal machinery intact."""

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
        # instead of crashing. Patched at both seams so the case does not
        # depend on whether project_planner binds check_sandbox at module
        # level or imports it locally: no sandbox is spawned.
        mock_check = mock.Mock(side_effect=diwan.Refused("offline shell check failed"))
        with mock.patch.object(research, "check_sandbox", new=mock_check), \
                mock.patch.object(project_planner, "check_sandbox", new=mock_check, create=True):
            with self.assertRaises(diwan.Refused) as caught:
                project_planner.check_research({"source_research": "offline-read-only-history"})
        self.assertEqual(mock_check.call_count, 1)
        self.assertEqual(str(caught.exception), "offline shell check failed")

    def test_probe_timeout_surfaces_as_refused_naming_the_failed_step(self):
        with mock.patch.object(research, "sandbox_command", return_value=["/bin/true"]), \
                mock.patch.object(research.subprocess, "run",
                                  side_effect=subprocess.TimeoutExpired(cmd="/bin/true", timeout=5)):
            with self.assertRaises(diwan.Refused) as caught:
                research.check_sandbox()
        self.assertIn("offline shell check failed", str(caught.exception))
        self.assertIn("timed out", str(caught.exception))

    def test_spawn_oserror_surfaces_as_refused_naming_the_failed_step(self):
        with mock.patch.object(research, "sandbox_command", return_value=["/bin/true"]), \
                mock.patch.object(research.subprocess, "run", side_effect=OSError("spawn failed")):
            with self.assertRaises(diwan.Refused) as caught:
                research.check_sandbox()
        self.assertIn("offline shell check failed", str(caught.exception))
        self.assertIn("spawn", str(caught.exception))

    def test_nonzero_returncode_surfaces_as_refused_naming_the_failed_step(self):
        probe = subprocess.CompletedProcess(args=["/bin/true"], returncode=1, stderr="probe boom")
        with mock.patch.object(research, "sandbox_command", return_value=["/bin/true"]), \
                mock.patch.object(research.subprocess, "run", return_value=probe):
            with self.assertRaises(diwan.Refused) as caught:
                research.check_sandbox()
        self.assertIn("offline shell check failed", str(caught.exception))
        self.assertIn("probe boom", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
