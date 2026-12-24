import unittest
from unittest import mock

from sofa import delivery


class VerifyDoneReplySingleReaderContract(unittest.TestCase):
    def test_each_consumer_reads_only_the_shared_parse(self):
        output = {
            "integrity": "sensors-intact",
            "criteria": [{"id": "c1", "verdict": "pass", "evidence": "ok"}],
        }
        records = {"c1": {"status": "executed", "exit": 0, "command": "python -m unittest"}}

        calls = []

        def shared_parse(payload, recs=None):
            calls.append((payload, recs))
            return "sensors-intact", [
                {
                    "id": "c1",
                    "verdict": "unverifiable",
                    "evidence": "forced by shared parser",
                    "contradicted": False,
                    "record": recs or {},
                }
            ]

        with mock.patch.object(delivery, "parse_verification", side_effect=shared_parse, create=True):
            self.assertFalse(delivery.check_verification(output, {"c1": {}}, records))
            self.assertIn(
                "c1 unverifiable: forced by shared parser",
                delivery.criterion_failures(output, records),
            )
            self.assertTrue(delivery.verification_unverifiable(output))

        self.assertEqual(len(calls), 3)
        self.assertIs(calls[0][0], output)
        self.assertEqual(calls[0][1], records)
        self.assertEqual(calls[1][1], records)
        self.assertIsNone(calls[2][1])
