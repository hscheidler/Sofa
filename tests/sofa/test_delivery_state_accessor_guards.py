import unittest
from unittest.mock import patch

from sofa.delivery import DELIVERY_CONTRACTS, freeze_delivery


EXPECTED_STEPS = {
    "related-tasks",
    "risk-audit",
    "reproduce",
    "protect-tests",
    "implement",
    "referee",
    "merge-conflict",
    "verify-done",
    "verify-quality",
    "adversarial-review",
}

EXPECTED_PROCESSES = {
    "related-tasks": "implement",
    "risk-audit": "validate-and-merge",
    "reproduce": "internal-defect",
    "protect-tests": "implement",
    "implement": "implement",
    "referee": "implement",
    "merge-conflict": "validate-and-merge",
    "verify-done": "implement",
    "verify-quality": "implement",
    "adversarial-review": "validate-and-merge",
}


class DeliveryStepTableGuard(unittest.TestCase):
    def test_contract_and_freeze_share_every_step_with_its_process(self):
        self.assertEqual(set(DELIVERY_CONTRACTS), EXPECTED_STEPS)
        for step, contract in DELIVERY_CONTRACTS.items():
            self.assertIsInstance(contract, str, step)
            self.assertTrue(contract.strip(), step)

        calls = []

        def fake_freeze(_settings, _capacity, **kwargs):
            calls.append(kwargs)
            return {
                "routes": [{"provider": "strata", "model": "local", "version": "local"}]
            }

        with patch("sofa.runner.freeze", side_effect=fake_freeze):
            bundles = freeze_delivery(object(), object(), owner="delivery-test")

        self.assertEqual(set(bundles), EXPECTED_STEPS)
        processes = {call["step"]: call["process"] for call in calls}
        self.assertEqual(processes, EXPECTED_PROCESSES)
        self.assertEqual(len(calls), len(EXPECTED_STEPS))
        for call in calls:
            self.assertEqual(call["gate_owner"], "delivery-test")
