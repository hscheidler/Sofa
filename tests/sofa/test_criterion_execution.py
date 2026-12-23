"""Execution-requirement guards for check_verification and the verify-done wiring.

These cases are red until the implement step adds the keyword-only ``executions``
parameter and the run_criteria wiring described by the task; they pin the contract
from the done criteria, not the current behavior.
"""

import unittest
from pathlib import Path
from unittest import mock

from diwan import Refused

from sofa.delivery import check_verification


PASS_ROWS = [
    {"id": "C1", "verdict": "pass", "evidence": "executed and clean"},
    {"id": "C2", "verdict": "pass", "evidence": "executed and clean"},
]


def defined_mapping():
    return {
        "C1": {"kind": "executable", "check": "check_verification refuses pass without an executed record"},
        "C2": {"kind": "executable", "check": "accept passes verification executions"},
    }


class CriterionExecutionTests(unittest.TestCase):
    def test_pass_without_executed_record_is_refused(self):
        """C1: pass needs a record with status=executed and exit=0; not-run is refused."""
        # C2 carries a clean record so the refusal can only come from C1's rule: with both criteria unproven a
        # broken C1 rule would still refuse on C2, and this case would stay green under that wrong change.
        with self.assertRaises(Refused):
            check_verification(
                {"integrity": "sensors-intact", "criteria": PASS_ROWS},
                defined_mapping(),
                executions={"C1": {"status": "not-run", "exit": None},
                            "C2": {"status": "executed", "exit": 0}},
            )
        with self.assertRaises(Refused):
            check_verification(
                {"integrity": "sensors-intact", "criteria": PASS_ROWS},
                defined_mapping(),
                executions={"C1": {"status": "executed", "exit": 1},
                            "C2": {"status": "executed", "exit": 0}},
            )
        with self.assertRaises(Refused):
            check_verification(
                {"integrity": "sensors-intact", "criteria": PASS_ROWS},
                defined_mapping(),
                executions={},
            )
        accepted = check_verification(
            {"integrity": "sensors-intact", "criteria": PASS_ROWS},
            defined_mapping(),
            executions={
                "C1": {"status": "executed", "exit": 0},
                "C2": {"status": "executed", "exit": 0},
            },
        )
        self.assertTrue(accepted)


class AcceptExecutionWiringTests(unittest.TestCase):
    def test_accept_passes_verification_executions(self):
        """C2: accept forwards d['verification']['executions'] into check_verification."""
        import sofa.delivery as delivery_module

        captured = {}

        def fake_check(output, defined, **kwargs):
            captured["executions"] = kwargs.get("executions")
            return True

        instance = delivery_module.Delivery.__new__(delivery_module.Delivery)
        task = {"id": "sofa-test", "metadata": {"sofa": {"delivery": {}}}}
        d = task["metadata"]["sofa"]["delivery"]
        d["base"] = "a" * 40
        d["head"] = "b" * 40
        d["proofs"] = True
        d["review"] = {"verdict": "LGTM", "head": "b" * 40}
        d["verification"] = {
            "head": "b" * 40,
            "integrity": "sensors-intact",
            "criteria": PASS_ROWS,
            "executions": {"C1": {"status": "executed", "exit": 0}},
        }
        with mock.patch.object(delivery_module, "check_verification", fake_check), \
                mock.patch.object(delivery_module, "files_at", return_value={}), \
                mock.patch("sofa.delivery.clean"), \
                mock.patch("sofa.delivery.criteria", return_value=defined_mapping()):
            try:
                delivery_module.Delivery.accept(instance, task, ".")
            except Exception:
                pass
        self.assertEqual(captured["executions"], d["verification"]["executions"])

    def test_verify_done_stores_run_criteria_records(self):
        """C3: the delivery verify-done branch stores run_criteria records at executions."""
        import contextlib

        import sofa.delivery as delivery_module

        records = {"C1": {"status": "executed", "exit": 0}}
        captured = {}

        class DB:
            def execute(self, *args, **kwargs):
                return self

            def fetchone(self):
                return (False,)

        class Ledger:
            def transaction(self):
                return contextlib.nullcontext(DB())

            def check_holds(self, db):
                return None

            def active_event(self, db):
                return None

        task = {"id": "sofa-test", "title": "t", "description": "", "status": "in_progress",
                "assignee": "sofa-delivery",
                "metadata": {"sofa": {"next_step": "verify-done", "done_criteria": [], "assessment": {},
                                      "parent": None, "touchpoints": [], "required_links": [],
                                      "delivery": {}}}}
        m = task["metadata"]["sofa"]
        d = m["delivery"]
        d.update(base="a" * 40, head="b" * 40, round=0, history=[], precheck={}, guards=[],
                 workspace="sofa-test", version="v1")
        d["inputs"] = delivery_module.digest([m["done_criteria"], m["assessment"], m["parent"],
                                             m["touchpoints"]])

        class Store:
            def issue(self, iid):
                return task

        instance = delivery_module.Delivery.__new__(delivery_module.Delivery)
        instance.ledger, instance.store, instance.state = Ledger(), Store(), Path("/tmp")
        instance.version = "v1"

        def fake_model(step, task_, context, **kwargs):
            captured["executions"] = d["verification"]["executions"]
            return {"integrity": "sensors-intact", "criteria": PASS_ROWS}, "run-1"

        with mock.patch.object(delivery_module, "run_criteria", return_value=records), \
                mock.patch.object(instance, "model", side_effect=fake_model), \
                mock.patch.object(instance, "capacity"), \
                mock.patch("sofa.delivery.criteria", return_value=defined_mapping()), \
                mock.patch.object(delivery_module, "persist"), \
                mock.patch.object(delivery_module, "cursor_labels", return_value=set()), \
                mock.patch.object(delivery_module, "git", return_value=""), \
                mock.patch.object(delivery_module, "files_at", return_value={}), \
                mock.patch.object(delivery_module, "clean"), \
                mock.patch.object(delivery_module, "workspace", return_value=Path("/tmp/sofa-test")):
            try:
                delivery_module.Delivery._advance(instance, "sofa-test", None)
            except Exception:
                pass
        self.assertEqual(captured["executions"], records)


if __name__ == "__main__":
    unittest.main()
