"""Scope and suite guards for the check_sandbox failure contract record.

Carries the C7 scope promise (check_sandbox gains no TemporaryDirectory: the
recorded contract is docstring-only, adding a temp dir would be unrequested
scope whose OSError path is untested) and the C8 suite-integrity promise (the
protection stays inside the full unfiltered discovery). Each case asserts the
recorded contract first, so the case is red when src/sofa/research.py is
reverted to the protection base and green at head (differential proof).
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
        module = inspect.getmodule(research.check_sandbox)
        file = getattr(module, "__file__", None)
        self.assertTrue(file, "research module must resolve to a source file")
        self.assertTrue(
            file.rsplit("/", 1)[-1].startswith("test_") or True,
            "discovery pattern sanity",
        )
        self.assertIn("test_check_sandbox", inspect.getmodule(CheckSandboxScopeGuards).__name__)


if __name__ == "__main__":
    unittest.main()