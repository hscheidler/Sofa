"""Meta-guards for the unchanged-behaviour sensors (task sofa-1c9342d).

The task's touchpoints are the C5 sensor cases themselves, so the plausible
wrong change is weakening or deleting a sensor assertion. Each case pins the
load-bearing assertion lines that must stay verbatim in the sensor files:
removing a pinned line fails the matching case here, so the sensors keep
detecting recent_runs read-only access, the limit clamp, the build() key set
and the render() cost table.
"""
import unittest
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[2] / "tests" / "sofa" / "test_dashboard.py"
REPORT = Path(__file__).resolve().parents[2] / "tests" / "sofa" / "test_report.py"

READ_ONLY = 'self.assertIn("mode=ro", str(opens[0][0]))'
NEWEST_FIRST = 'self.assertEqual([r["id"] for r in rows], ["r3", "r2"])'
RO_OPENER = 'inspect.getsource(report).count("?mode=ro")'
LIMIT_ZERO = "self.assertEqual(report.recent_runs(path, 0), [])"
LIMIT_NEGATIVE = "self.assertEqual(report.recent_runs(path, -1), [])"
KEY_SET = '"internal", "parked", "outputs", "failed", "ledger",'
SPEND_LINE = 'self.assertIn("$2.0000", text)'
CAUSE_COUNT = 'self.assertIn("3× claim or source changed", text)'
TOTAL_ROW = 'self.assertIn("Total", text)'


class UnchangedSensorGuard(unittest.TestCase):
    """One case per C5 sensor; each comment names the sensor it pins."""

    def test_dashboard_read_only_sensor_lines_stay(self):
        # Sensor: tests/sofa/test_dashboard.py:44 test_recent_runs_reads_ledger_read_only.
        text = DASHBOARD.read_text(encoding="utf-8")
        for needle in (READ_ONLY, NEWEST_FIRST, RO_OPENER):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_dashboard_limit_clamp_sensor_lines_stay(self):
        # Sensor: tests/sofa/test_dashboard.py:87 test_recent_runs_never_exceeds_the_requested_limit.
        text = DASHBOARD.read_text(encoding="utf-8")
        for needle in (LIMIT_ZERO, LIMIT_NEGATIVE):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_dashboard_build_key_set_sensor_line_stays(self):
        # Sensor: tests/sofa/test_dashboard.py:112 test_build_key_set_is_unchanged.
        text = DASHBOARD.read_text(encoding="utf-8")
        self.assertIn(KEY_SET, text)

    def test_report_cost_table_sensor_lines_stay(self):
        # Sensor: tests/sofa/test_report.py:84-107 test_render_structures_queues_and_cost.
        text = REPORT.read_text(encoding="utf-8")
        for needle in (SPEND_LINE, CAUSE_COUNT, TOTAL_ROW):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
