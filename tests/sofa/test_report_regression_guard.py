"""Regression sensor for the report criterion (C-report-regression), added by protect-tests.

Task sofa-a424953a486d36f8e8f5e8b72c6462ab ("wire sofa dashboard CLI and run gates") promises
report keeps working while the dashboard action is added beside it: tests/sofa/test_report.py
and tests/sofa/test_report_render_parity stay green and report.py:156 and :215 are unchanged.
The supplied inventory registers no case that runs those suites, so this file is the in-suite
sensor verify-done reports against. Belongs to the protected set the implementing step may not
edit.
"""
import inspect
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sofa import project

REPO_ROOT = Path(__file__).resolve().parents[2]


class ReportRegressionGuard(unittest.TestCase):
    def test_report_regression_suite_and_report_dispatch_stay_intact(self):
        # C-report-regression, leg 1: the criterion's declared check command - the
        # pinned report suites - stays green under a writable TMPDIR.
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-m", "unittest",
                 "tests.sofa.test_report", "tests.sofa.test_report_render_parity"],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=600,
                env=dict(os.environ, PYTHONPATH=str(REPO_ROOT / "src"), TMPDIR=tmp))
            self.assertEqual(result.returncode, 0, result.stderr[-4000:])
        # C-report-regression, leg 2: the report dispatch the suites back keeps building
        # report data through report_module under serving() with the ledger/state paths.
        # Wrong change proven against: the dashboard wiring overwriting the report call
        # (report_module.build -> dashboard_module.build, src/sofa/project.py:171-178).
        source = inspect.getsource(project)
        self.assertIn("data = report_module.build(store, ledger_path(repo), "
                      "state_dir(repo), project)", source)


if __name__ == "__main__":
    unittest.main()
