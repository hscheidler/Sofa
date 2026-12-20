"""Guard that the project unit-test command stays green over the guarded store.

Criterion c6 (build-and-full-suite) is an invariance promise: the lint, type
and unit-test commands of project_checks.sofa keep passing. An invariance pin
that only asserts the commands pass cannot discriminate the reverted tree, so
this case discriminates instead: it runs the unit-test command shape over the
modules this task's checks name. With the guarded master read in place the run
is green; with the implementation reverted the new damage-caller cases go red
and this case fails with them.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


class FullSuiteCommandGuard(unittest.TestCase):
    def test_the_unit_test_command_stays_green_over_the_guarded_store(self):
        """The unit-test command shape over the ottoman modules exits 0."""
        if os.environ.get("SOFA_SUITE_GUARD_NESTED"):
            return  # the nested run's own copy must not recurse
        env = dict(os.environ)
        env["SOFA_SUITE_GUARD_NESTED"] = "1"
        result = subprocess.run(
            [sys.executable, "-m", "unittest",
             "tests.ottoman.test_store",
             "tests.ottoman.test_reconcile_damage_callers",
             "tests.ottoman.test_reconcile_unreadable_state"],
            cwd=REPO_ROOT, capture_output=True, text=True, env=env, check=False)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])


if __name__ == "__main__":
    unittest.main()