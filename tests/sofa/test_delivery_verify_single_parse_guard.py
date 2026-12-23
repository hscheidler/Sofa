import unittest
from unittest import mock

from sofa import delivery


class VerifyReplySingleParseGuard(unittest.TestCase):
    def test_each_consumer_reads_the_one_parse_of_the_reply(self):
        output = {
            "integrity": "sensors-intact",
            "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}],
        }
        records = {"c1": {"status": "executed", "exit": 0, "command": "python -m unittest"}}

        self.assertTrue(
            callable(getattr(delivery, "parse_verification", None)),
            "verify-done reply has no single parser for the gate and failure checks",
        )
        seen = []

        def parsed(payload, recs=None):
            seen.append((payload, recs))
            return "sensors-touched", [
                {
                    "id": "c1",
                    "verdict": "fail",
                    "evidence": "forced",
                    "contradicted": False,
                    "record": recs or {},
                }
            ]

        with mock.patch.object(delivery, "parse_verification", side_effect=parsed):
            self.assertFalse(delivery.check_verification(output, {"c1": {}}, records))
            self.assertIn("c1 fail: forced", delivery.criterion_failures(output, records))
            self.assertFalse(delivery.verification_unverifiable(output))

        self.assertEqual(len(seen), 3)
        self.assertIs(seen[0][0], output)
        self.assertEqual(seen[0][1], records)
        self.assertEqual(seen[1][1], records)
        self.assertIsNone(seen[2][1])
