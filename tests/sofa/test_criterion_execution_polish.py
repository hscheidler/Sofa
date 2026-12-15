"""Polish guards for the criterion-execution gate: named refusals and a recorded cause.

The bound C1-C3 cases live in tests/sofa/test_criterion_execution.py, which the protection step owns and this
change may not edit. These cases pin what the same gate must do with the shapes those cases leave out: no
``executions`` argument at all, a verdict row citing an id outside the done criteria, a truthy non-dict record,
and the cause a ``not-run`` record carries. Each is a named refusal or a stored reason, never an anonymous
exception out of the projection.
"""

import unittest

from diwan import Refused

from sofa.delivery import check_verification, run_criteria

PASS_ROWS = [
    {"id": "C1", "verdict": "pass", "evidence": "executed and clean"},
    {"id": "C2", "verdict": "pass", "evidence": "executed and clean"},
]
CLEAN = {"C1": {"status": "executed", "exit": 0}, "C2": {"status": "executed", "exit": 0}}


def defined_mapping():
    return {
        "C1": {"kind": "executable", "check": "a pass needs an executed record"},
        "C2": {"kind": "executable", "check": "accept forwards the execution records"},
    }


def reply(rows):
    return {"integrity": "sensors-intact", "criteria": rows}


class MissingExecutionsTests(unittest.TestCase):
    def test_absent_executions_argument_is_refused(self):
        """'Missing executions refuses': the call with no keyword at all, not an empty mapping."""
        with self.assertRaises(Refused):
            check_verification(reply(PASS_ROWS), defined_mapping())


class CorruptedRecordTests(unittest.TestCase):
    def test_verdict_outside_the_done_criteria_is_refused_without_keyerror(self):
        rows = [PASS_ROWS[0], {"id": "C9", "verdict": "pass", "evidence": "executed"}]
        with self.assertRaises(Refused):
            check_verification(reply(rows), {**defined_mapping(), "C9": {"kind": "executable"}},
                               executions=CLEAN)

    def test_non_dict_record_value_refuses_instead_of_raising(self):
        with self.assertRaises(Refused):
            check_verification(reply(PASS_ROWS), defined_mapping(),
                               executions={"C1": "executed", "C2": {"status": "executed", "exit": 0}})

    def test_executed_records_still_accept(self):
        self.assertTrue(check_verification(reply(PASS_ROWS), defined_mapping(), executions=CLEAN))


class ExecutorFailureCauseTests(unittest.TestCase):
    def test_executor_failure_is_recorded_as_the_not_run_cause(self):
        def boom(tree, defined):
            raise RuntimeError("executor exploded")

        records = run_criteria(".", defined_mapping(), executor=boom)
        for cid in ("C1", "C2"):
            self.assertEqual(records[cid]["status"], "not-run")
            self.assertIsNone(records[cid]["exit"])
            self.assertIn("RuntimeError", records[cid]["reason"])
            self.assertIn("executor exploded", records[cid]["reason"])

    def test_executor_reason_is_preserved_on_a_not_run_record(self):
        def partial(tree, defined):
            return {"C1": {"status": "executed", "exit": 0},
                    "C2": {"status": "not-run", "reason": "no command for this criterion"}}

        records = run_criteria(".", defined_mapping(), executor=partial)
        self.assertEqual(records["C1"], {"id": "C1", "status": "executed", "exit": 0})
        self.assertEqual(records["C2"]["reason"], "no command for this criterion")

    def test_a_named_cause_does_not_break_the_clean_pass(self):
        def clean(tree, defined):
            return dict(CLEAN)

        self.assertTrue(check_verification(reply(PASS_ROWS), defined_mapping(),
                                           executions=run_criteria(".", defined_mapping(), executor=clean)))


if __name__ == "__main__":
    unittest.main()
