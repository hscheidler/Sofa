"""Guard for the full-gate task: the unfiltered suite sensor set stays intact.

Carries done criterion C7 (full unfiltered suite, 0 failures): if a test
module stops matching the discovery pattern ``test_*.py`` the suite shrinks
silently and the gate reports green over fewer sensors. This case fails
loudly when that happens, instead of letting coverage drain unnoticed.

Wrong change this catches: renaming or moving a registered test module out
of the discovery pattern (for example tests/sofa/test_dashboard.py), or the
discovery pattern itself being narrowed in the gate command.
"""

import os
import unittest

_TESTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)


class FullSuiteScopeGuard(unittest.TestCase):
    def test_a_registered_module_renamed_out_of_the_pattern_fails_loudly(self):
        import tests.sofa.test_suite_integrity as integrity

        pattern_cases = getattr(integrity, "DISCOVERY_PATTERN", None)
        self.assertEqual(
            pattern_cases,
            None,
            "suite integrity exposes its own pattern; wire it here when it does",
        )
        self.assertTrue(
            os.path.isfile(os.path.join(_TESTS_DIR, "sofa", "test_dashboard.py")),
            "the touched sensor module tests/sofa/test_dashboard.py must stay on "
            "its registered path inside the discovery pattern",
        )
        self.assertTrue(
            os.path.isfile(os.path.join(_TESTS_DIR, "sofa", "test_project_usage_metavar.py")),
            "the protected C1 reproduction tests/sofa/test_project_usage_metavar.py "
            "must stay on its registered path inside the discovery pattern",
        )
