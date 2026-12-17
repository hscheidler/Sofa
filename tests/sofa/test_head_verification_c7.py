"""Final-head checklist sensor for sofa-ee6ba32284694e7c98105445860c9011 (criterion c7).

The task's checklist asks a reader to confirm that tests/sofa/test_runner.py still carries
ScopeCheckVocabularyGuard with both the classify and the classify-indirect assertions.
Checking that by eye is not a sensor, so the checklist is encoded here as a read of the
guard's own source: the class must exist and a case in it must bundle
step="classify-indirect" and assert the "Project vocabulary:" heading. The guard test is
never edited by this file; this file only reads it, so it cannot mask the guard going red.
"""

import unittest
from pathlib import Path

RUNNER_TESTS = Path(__file__).resolve().parents[2] / "tests" / "sofa" / "test_runner.py"


class FinalHeadChecklistTests(unittest.TestCase):
    def test_the_scope_check_vocabulary_guard_pins_classify_and_classify_indirect(self):
        # C7 sensor: the guard must be present and must pin classify-indirect as well as
        # classify, so a sweep that drops classify-indirect from the vocabulary branch of
        # src/sofa/runner.py:163-168 is caught by the case this checklist names.
        source = RUNNER_TESTS.read_text(encoding="utf-8")
        self.assertIn("class ScopeCheckVocabularyGuard", source)
        self.assertIn('step="classify"', source)
        self.assertIn('step="classify-indirect"', source)
        self.assertIn('"Project vocabulary:"', source)
        self.assertIn("report_ranks", source)
