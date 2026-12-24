"""C8 sensor: the delivery admission carries a project claim without touching the pin digest.

The delivery run pin (src/sofa/delivery.py, Delivery.model) feeds digest(pin) into
 delivery_key, and the replay lookup matches publishing/done runs on that key, so
 claim_actor must stay out of the digest input. The admitted candidate must carry
 claim_actor=PROJECT_ACTOR so diwan.project_flat_rate_pin admits delivery pins.
"""

import contextlib
import unittest
from pathlib import Path
from unittest import mock

from diwan import PROJECT_ACTOR, project_flat_rate_pin

from sofa.delivery import Delivery, digest


class _Stopped(Exception):
    pass


class _RefusingGateway:
    def health(self, route):
        raise _Stopped()


class _Rows:
    def fetchone(self):
        return None


class _DB:
    def execute(self, *args):
        return _Rows()


class _RecordingLedger:
    def __init__(self):
        self.admitted = []

    def transaction(self):
        return contextlib.nullcontext(_DB())

    def admit(self, calls):
        self.admitted.extend(calls)
        return "run-1"

    def get(self, run):
        return {"state": "reserved"}

    def cancel(self, run, reason):
        pass


class DeliveryPinAdmission(unittest.TestCase):
    def test_delivery_pin_key_input_has_no_claim_actor_and_admitted_actor_is_project(self):
        route = {"provider": "strata", "model": "local-model", "version": "v1",
                 "input_usd_per_token": 0, "output_usd_per_token": 0}
        bundles = {"implement": {"routes": [route], "tokens": 5, "iterations": 3,
                                 "skill_version": "skill-test"}}
        ledger = _RecordingLedger()
        instance = Delivery.for_task(Path(__file__).resolve().parent, ledger, object(), bundles,
                                     ports={"gateway": _RefusingGateway(),
                                            "select_route": lambda step, reviewer: route})
        task = {"id": "sofa-test-item", "metadata": {"sofa": {
            "parent": "sofa-test-parent",
            "delivery": {"base": "b" * 40, "head": "h" * 40, "round": 0}}}}
        op_var = mock.Mock()
        op_var.get.return_value = None
        with mock.patch("sofa.recovery.current_operation", op_var):
            with self.assertRaises(_Stopped):
                instance.model("implement", task, {"task": "sofa-test-item"})
        candidate, = ledger.admitted
        # claim_actor is added to the admitted dict after digest(pin), so it must stay out of the digest
        # input: delivery_key remains byte-identical for every already-stored publishing/done run.
        self.assertEqual(candidate["claim_actor"], PROJECT_ACTOR)
        key_input = {k: v for k, v in candidate.items()
                     if k not in ("delivery_key", "recovery_event", "claim_actor")}
        self.assertEqual(candidate["delivery_key"], digest(key_input))
        self.assertTrue(project_flat_rate_pin(candidate))
        self.assertTrue(all(r.get("provider") == "strata" for r in candidate["routes"]))
        self.assertTrue(candidate["delivery"])


if __name__ == "__main__":
    unittest.main()
