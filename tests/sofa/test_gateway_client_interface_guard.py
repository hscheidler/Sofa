"""Criterion c1: keep the real gateway interface visible to completion tests."""

import inspect
import time
import unittest

from sofa.gateway import LiteLLM, _completion


class LedgerStub:
    """Minimal metering ledger for one non-research completion."""

    def __init__(self):
        self.requests = []
        self.settled = []

    def begin_request(self, run, route, bound, output):
        request = "req-%d" % len(self.requests)
        self.requests.append({"id": request, "bound": bound, "output": output})
        return request

    def settle(self, request, receipt, actual, tin, tout):
        self.settled.append(request)


class StrictGateway:
    """Mirrors head LiteLLM.infer; no permissive **options escape hatch."""

    def __init__(self):
        self.calls = []

    def infer(self, request, route, messages, max_output, *, timeout=None, tools=None):
        self.calls.append({"request": request, "max_output": max_output,
                           "timeout": timeout, "tools": tools})
        return ("receipt-" + request, route, 11, 7,
                [{"finish_reason": "stop",
                  "message": {"role": "assistant", "content": "final answer"}}])


class GatewayClientInterfaceContractTests(unittest.TestCase):
    def test_real_client_signature_and_strict_completion_call(self):
        try:
            inspect.signature(LiteLLM.infer).bind(
                None, None, None, None, None, timeout=1, tools=[])
        except TypeError as exc:
            self.fail(f"LiteLLM.infer rejects completion options: {exc}")

        ledger = LedgerStub()
        gateway = StrictGateway()
        result = _completion(
            ledger, "run-1", {}, gateway,
            [{"role": "user", "content": "grade this work item"}], 256,
            None, None, {}, time.monotonic() + 600.0, final_reserve=60.0)

        self.assertEqual("final answer", result[3]["content"])
        self.assertEqual(1, len(gateway.calls))
        self.assertEqual(256, gateway.calls[0]["max_output"])
        timeout = gateway.calls[0]["timeout"]
        self.assertIsInstance(timeout, (int, float))
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, 600.0)
        self.assertEqual(1, len(ledger.requests))
        self.assertEqual(["req-0"], ledger.settled)
