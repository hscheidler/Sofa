"""Bound cases for the missing-executions shape of the criterion-execution gate.

The C1-C3 cases live in tests/sofa/test_criterion_execution.py, which the protection step owns and this
change may not edit. These cases pin the call shape those leave out: no ``executions`` argument at all, and
that the same reply still passes once the executed records are supplied.
"""

import unittest

from diwan import Refused

from sofa.delivery import check_verification

PASS_ROWS = [{"id": "C1", "verdict": "pass", "evidence": "executed and clean"}]


def defined_mapping():
    return {"C1": {"kind": "executable", "check": "a pass needs an executed record"}}


def reply():
    return {"integrity": "sensors-intact", "criteria": PASS_ROWS}


class MissingExecutionsTests(unittest.TestCase):
    def test_absent_executions_argument_is_refused(self):
        with self.assertRaises(Refused):
            check_verification(reply(), defined_mapping())

    def test_executed_record_accepts_the_same_reply(self):
        self.assertTrue(check_verification(reply(), defined_mapping(),
                                           executions={"C1": {"status": "executed", "exit": 0}}))


if __name__ == "__main__":
    unittest.main()
