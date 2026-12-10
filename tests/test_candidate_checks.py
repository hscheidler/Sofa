"""The check plan a loaded profile resolves: `resolve_check_plan` emits the
profile's own `project_checks` commands in file order, and the Chufu experiment
keeps the reviewed [CHECKS[0], APPLICATION, CHECKS[1]] sandwich."""
import unittest

from sofa.baseline import APPLICATION, CHECKS
from sofa.profile import load_profile, resolve_check_plan


class CheckPlanTests(unittest.TestCase):
    def test_resolve_check_plan(self):
        p, _ = load_profile(name="sofa")
        self.assertEqual([(name, cmd) for name, cmd, _ in resolve_check_plan(p)],
                         [("lint", "python -m ruff check ."),
                          ("types", "python -m mypy sofa"),
                          ("unit-tests",
                           "python -m unittest discover -s tests -p 'test_*.py'")])
        p, _ = load_profile(name="mvp")
        self.assertEqual(p["project"], "chufu")
        self.assertEqual(resolve_check_plan(p), [CHECKS[0], APPLICATION, CHECKS[1]])
        self.assertEqual(len(resolve_check_plan(p)), 3)


if __name__ == "__main__":
    unittest.main()
