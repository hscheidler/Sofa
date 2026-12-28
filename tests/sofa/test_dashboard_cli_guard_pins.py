"""Sensor-integrity pin for the dashboard CLI guard set (protect-tests).

Task sofa-a424953a486d36f8e8f5e8b72c6462ab: DashboardCliTests in
tests/sofa/test_dashboard.py are the regression sensors for the dashboard CLI
wiring (src/sofa/project.py) and belong to the protected set the implementing
step may not edit. One of them is red at head because production falls short
of criterion C-cli (rework filed), so the cheapest wrong path to green is
weakening that file. This case pins the sensor set's shape: deleting the
class, dropping a case or weakening a pinned assertion fails here too.
"""
import unittest
from pathlib import Path

GUARD_FILE = Path(__file__).resolve().parent / "test_dashboard.py"

# Each needle is an assertion the C-cli / C-full-suite sensors must keep:
# the exact metavar contract, the read-only wording on the subcommand help
# (in-process and through the `python -m sofa.project` probe), the dispatch
# needle and the shared exception path.
NEEDLES = (
    "public_names = {",
    'name for name in actions.choices if not name.startswith("_")',
    "self.assertEqual(listed, public_names)",
    'self.assertNotIn("_controller", listed)',
    'self.assertNotIn("_plan", listed)',
    'assertIn("read-only", text.lower())',
    'assertIn("read-only", probe.stdout.lower())',
    'args.action == "dashboard"',
    'errors.getvalue().startswith("sofa dashboard:")',
)


class DashboardCliGuardPins(unittest.TestCase):
    def test_the_dashboard_cli_sensor_set_is_intact(self):
        # Wrong change proven against: removing or renaming DashboardCliTests,
        # or weakening one of the pinned assertions to reach green without the
        # production fix at src/sofa/project.py:158 (add the read-only
        # description to the dashboard subparser instead).
        suite = unittest.defaultTestLoader.loadTestsFromName(
            "tests.sofa.test_dashboard.DashboardCliTests")
        self.assertGreaterEqual(
            suite.countTestCases(), 2,
            "DashboardCliTests must keep both CLI sensor cases")
        source = GUARD_FILE.read_text(encoding="utf-8")
        for needle in NEEDLES:
            self.assertIn(needle, source)


if __name__ == "__main__":
    unittest.main()
