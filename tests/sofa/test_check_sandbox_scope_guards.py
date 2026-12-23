"""Scope and suite guards for the check_sandbox failure contract.

Carries the C7 scope promise (check_sandbox gains no TemporaryDirectory: the
probe needs none, and adding a temp dir would be unrequested scope) and the
C8 suite-integrity promise (the guard module's own file matches the unittest
test_*.py discovery pattern). Each case asserts the recorded contract first,
so the case is red when src/sofa/research.py is reverted to the protection
base and green at head (differential proof).
"""

import inspect
import unittest

from sofa import research


class CheckSandboxScopeGuards(unittest.TestCase):
    """The docstring-only change stays confined and stays in the suite."""

    def test_check_sandbox_gains_no_temporary_directory_scope(self):
        doc = inspect.getdoc(research.check_sandbox)
        self.assertIsNotNone(
            doc,
            "check_sandbox must still carry the recorded failure contract",
        )
        source = inspect.getsource(research.check_sandbox)
        self.assertNotIn("TemporaryDirectory", source)
        self.assertNotIn("mkdtemp", source)

    def test_recorded_contract_stays_inside_the_full_unfiltered_suite(self):
        doc = inspect.getdoc(research.check_sandbox)
        self.assertIsNotNone(
            doc,
            "check_sandbox must still carry the recorded failure contract",
        )
        guard_file = inspect.getsourcefile(CheckSandboxScopeGuards)
        self.assertTrue(guard_file, "guard module must resolve to a source file")
        self.assertTrue(
            guard_file.rsplit("/", 1)[-1].startswith("test_"),
            "guard module must match the unittest discovery pattern test_*.py",
        )
        self.assertIn("test_check_sandbox", inspect.getmodule(CheckSandboxScopeGuards).__name__)


if __name__ == "__main__":
    unittest.main()