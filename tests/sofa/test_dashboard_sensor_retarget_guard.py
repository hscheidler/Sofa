"""Guard for the no-network -> loopback-only sensor retarget (sofa-883ddc50).

Added by protect-tests before the retarget lands. Each case names its done
criterion and belongs to the protected set the implementing step may not
edit. Claim tokens are split below so the criterion greps stay scoped to
tests/sofa/test_dashboard.py.
"""
import inspect
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = REPO_ROOT / "src" / "sofa" / "dashboard.py"
TEST_FILE = REPO_ROOT / "tests" / "sofa" / "test_dashboard.py"

STALE_CLAIM = "test_dashboard_module_has" "_no_network_code"
LOOPBACK_CLAIM = "test_dashboard_module_serves" "_loopback_only"
_LOOPBACK_BIND = re.compile(r'\(\s*"127\.0\.0\.1"\s*,\s*0\s*\)')
_WRITE_NEEDLES = (
    '_WRITES = re.compile(',
    'r"store\.(create|update|close)"',
    'r"|sqlite3\.connect\((?![^)]*mode=ro)"',
    'r"|\.write_text\(|\.write_bytes\("',
)


class DashboardSensorRetargetGuard(unittest.TestCase):
    """C1/C2/C3 guards for the sensor retarget; each comment names its criterion."""

    def test_the_no_network_claim_is_retargeted_not_duplicated(self):
        # C1-stale-claim-gone: exactly one of the two network claims may
        # exist in tests/sofa/test_dashboard.py. Green while only the stale
        # claim is there (pre-change tree) and after the retarget (loopback
        # only); red if the stale claim survives beside the new one, or if
        # the retarget deletes both.
        source = TEST_FILE.read_text(encoding="utf-8")
        stale = STALE_CLAIM in source
        loopback = LOOPBACK_CLAIM in source
        self.assertTrue(stale or loopback, "the network sensor must exist")
        self.assertFalse(stale and loopback, "retarget must not duplicate")

    def test_the_loopback_contract_is_pinned_statically(self):
        # C2-loopback-contract-pinned: src/sofa/dashboard.py keeps exactly
        # one loopback bind literal and make_server gains no host/addr
        # parameter (test_http_routes comment: "no host option; loopback
        # hardcoded"). Red for a wildcard host or a host parameter.
        source = DASHBOARD.read_text(encoding="utf-8")
        self.assertEqual(source.count('("127.0.0.1",0)'), 1)
        self.assertGreaterEqual(len(_LOOPBACK_BIND.findall(source)), 1)
        import sofa.dashboard as dashboard

        parameters = inspect.signature(dashboard.make_server).parameters
        for name in ("host", "addr"):
            self.assertNotIn(name, parameters)

    def test_the_readonly_write_sensor_stays_intact(self):
        # C3-readonly-sensor-intact: the retarget deletes the stale network
        # sensor (test_dashboard.py:19, :203-207), never the write sensor;
        # the _WRITES regex (:20-24) and its case are pinned verbatim so the
        # deletion cannot quietly weaken them.
        source = TEST_FILE.read_text(encoding="utf-8")
        self.assertIn("def test_dashboard_module_never_writes", source)
        for needle in _WRITE_NEEDLES:
            self.assertIn(needle, source, needle)


    def test_the_dashboard_design_guard_files_stay_unweakened(self):
        # C4-design-guards-intact: the retarget must not weaken the three
        # dashboard guard files. The design guard's REQUIRED_NEEDLES lines
        # are pinned verbatim, so a dropped needle shows here, not only in
        # the C4 git diff check; the companion guard files must still exist.
        source = (REPO_ROOT / "tests" / "sofa" / "test_dashboard_design_guard.py").read_text(
            encoding="utf-8"
        )
        for needle in (
            '"src/sofa/report.py",',
            '"src/sofa/controller.py",',
            '"src/diwan/__init__.py",',
            '"/api/snapshot",',
            '"/transcript",',
            '"127.0.0.1",',
            '"no writes",',
            '"no secrets",',
        ):
            self.assertIn(needle, source, needle)
        for name in (
            "test_dashboard_cli_guard_pins.py",
            "test_dashboard_design_needles_guard.py",
        ):
            self.assertTrue(
                (REPO_ROOT / "tests" / "sofa" / name).exists(), name
            )

    def test_the_touched_sensor_module_still_collects_and_passes(self):
        # C5-full-suite-no-new-failure: a botched retarget must fail this
        # case, not only the discover run. The touched module stays
        # collectable and its cases green; a failed load or any failing
        # case inside tests/sofa/test_dashboard.py turns this red.
        import io

        suite = unittest.defaultTestLoader.loadTestsFromName(
            "tests.sofa.test_dashboard"
        )
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        self.assertTrue(
            result.wasSuccessful(), "tests/sofa/test_dashboard.py must stay green"
        )
        self.assertGreaterEqual(result.testsRun, 20)


if __name__ == "__main__":
    unittest.main()
