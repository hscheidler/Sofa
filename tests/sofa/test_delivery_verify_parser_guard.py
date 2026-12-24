import unittest

from sofa.delivery import check_verification, criterion_failures, verification_unverifiable


DEFINED = {"c1": {}}


class VerifyReplySingleParseGuard(unittest.TestCase):
    def test_all_three_consumers_agree_on_one_reply_reading(self):
        cases = [
            (
                "all pass",
                {"integrity": "sensors-intact", "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}]},
                None,
                True,
                False,
                "no criterion verdict",
            ),
            (
                "fail",
                {"integrity": "sensors-intact", "criteria": [{"id": "c1", "verdict": "fail", "evidence": "broken"}]},
                None,
                False,
                False,
                "c1 fail: broken",
            ),
            (
                "unverifiable",
                {"integrity": "sensors-intact", "criteria": [{"id": "c1", "verdict": "unverifiable", "evidence": "missing evidence"}]},
                None,
                False,
                True,
                "c1 unverifiable: missing evidence",
            ),
            (
                "touched integrity",
                {"integrity": "sensors-touched", "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}]},
                None,
                False,
                False,
                "test integrity is sensors-touched: do not edit the acceptance tests",
            ),
            (
                "out of scope integrity",
                {"integrity": "out-of-scope", "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}]},
                None,
                False,
                False,
                "test integrity is out-of-scope: do not edit the acceptance tests",
            ),
            (
                "touched integrity and fail",
                {"integrity": "sensors-touched", "criteria": [{"id": "c1", "verdict": "fail", "evidence": "broken"}]},
                None,
                False,
                False,
                "test integrity is sensors-touched: do not edit the acceptance tests | c1 fail: broken",
            ),
            (
                "contradicted pass",
                {"integrity": "sensors-intact", "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}]},
                {"c1": {"status": "executed", "exit": 2, "command": "python -m unittest"}},
                False,
                False,
                "c1 pass contradicted by its executed record: status executed, exit 2, python -m unittest",
            ),
            (
                "zero exit",
                {"integrity": "sensors-intact", "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}]},
                {"c1": {"status": "executed", "exit": 0, "command": "python -m unittest"}},
                True,
                False,
                "no criterion verdict",
            ),
        ]
        for name, output, records, passes, unverifiable, failure in cases:
            with self.subTest(name=name):
                self.assertEqual(check_verification(output, DEFINED, records), passes)
                self.assertEqual(verification_unverifiable(output), unverifiable)
                failures = criterion_failures(output, records)
                if failure == "no criterion verdict":
                    self.assertEqual(failures, failure)
                else:
                    self.assertIn(failure, failures)
