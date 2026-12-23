"""Provider-reported usage cost is captured and passed to ledger settlement."""

import time
import unittest
from unittest import mock

from sofa.gateway import LiteLLM, _completion, reported_usage_cost, take_reported_cost


class ReportedUsageCostTests(unittest.TestCase):
    def test_usage_cost_prefers_top_level_cost_and_falls_back_to_details(self):
        self.assertEqual(reported_usage_cost({"cost": 0.00406478}), 0.00406478)
        self.assertEqual(reported_usage_cost(
            {"cost": None, "cost_details": {"upstream_inference_cost": 0.002}}), 0.002)
        self.assertEqual(reported_usage_cost({"cost": 0}), 0.0)

    def test_invalid_usage_cost_values_are_ignored(self):
        for usage in (None, {}, {"cost": -1}, {"cost": True}, {"cost": "0.1"},
                      {"cost": float("nan")}, {"cost": float("inf")},
                      {"cost_details": {"upstream_inference_cost": -2}}):
            with self.subTest(usage=usage):
                self.assertIsNone(reported_usage_cost(usage))

    def test_take_reported_cost_consumes_only_the_matching_request(self):
        gateway = type("Gateway", (), {"reported_costs": {"req-1": 0.25, "req-2": 0.5}})()
        self.assertEqual(take_reported_cost(gateway, "req-1"), 0.25)
        self.assertIsNone(take_reported_cost(gateway, "req-1"))
        self.assertEqual(gateway.reported_costs, {"req-2": 0.5})


class _Ledger:
    def __init__(self):
        self.settled = []

    def begin_request(self, run, route, bound, output):
        return "req-1"

    def settle(self, request, receipt, actual, tin, tout, **kwargs):
        self.settled.append((request, receipt, tin, tout, kwargs))

    def not_sent(self, request):
        raise AssertionError("request should not be marked not sent")

    def pause(self, reason):
        raise AssertionError("request should not pause the ledger")


class _Gateway:
    def __init__(self):
        self.reported_costs = {}

    def infer(self, request, route, messages, max_output, **options):
        self.reported_costs[request] = 0.00406478
        return ("receipt-1", route, 100, 10,
                [{"finish_reason": "stop", "message": {"role": "assistant",
                                                        "content": "final answer"}}])


class LiteLLMReportedCostTests(unittest.TestCase):
    def test_litellm_records_provider_reported_cost_for_the_request(self):
        route = {"provider": "openrouter", "model": "deepseek/deepseek-v4.1-flash-1017",
                 "version": "deepseek/deepseek-v4.1-flash-1017", "options": {}}
        gateway = LiteLLM("http://127.0.0.1:4000", "key", None, {"dep-1": ("alias", route)}, 5)
        data = {"usage": {"prompt_tokens": 100, "completion_tokens": 10, "cost": 0.00406478},
                "choices": [{"finish_reason": "stop"}]}
        headers = {"x-litellm-call-id": "req-1", "x-litellm-model-id": "dep-1"}
        with mock.patch("sofa.gateway.local_json", return_value=(data, headers)):
            receipt, actual, tin, tout, choices = gateway.infer("req-1", route, [], 10)
        self.assertEqual((receipt, actual, tin, tout), ("req-1", route, 100, 10))
        self.assertEqual(len(choices), 1)
        self.assertEqual(gateway.reported_costs, {"req-1": 0.00406478})
        self.assertEqual(take_reported_cost(gateway, "req-1"), 0.00406478)


class CompletionReportedCostTests(unittest.TestCase):
    def test_completion_passes_provider_reported_cost_to_settle(self):
        ledger, gateway = _Ledger(), _Gateway()
        route = {"provider": "strata", "model": "deepseek/deepseek-v4.1-flash-1017",
                 "input_usd_per_token": 5e-8, "output_usd_per_token": 3e-7}
        _completion(ledger, "run-1", route, gateway,
                    [{"role": "user", "content": "question"}], 256,
                    None, None, {}, time.monotonic() + 60.0)
        self.assertEqual(ledger.settled,
                         [("req-1", "receipt-1", 100, 10, {"reported_cost": 0.00406478})])


if __name__ == "__main__":
    unittest.main()
