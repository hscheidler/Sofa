"""Regression guards for the request contract of gateway._completion.

Pinned before research-context compaction is added before
ledger.begin_request: the caller's first message stays byte-identical in
every request, requests that fit the route context are sent verbatim with
exactly the documented per-round additions, request-admission refusals open
no request and run no inference, and every tool result is recorded under the
request id that produced it. Every case must stay green through the
compaction change; over-threshold expectations are the change's own
acceptance checks, not these guards.
"""

import json
import tempfile
import time
import unittest

from diwan import Refused

from sofa.gateway import _completion


class LedgerStub:
    """Records metering traffic; empty usage grants one research round per
    configured iteration."""

    def __init__(self, iterations):
        self.iterations = iterations
        self.requests = []
        self.settled = []
        self.not_sent = []
        self.paused = []

    def get(self, run):
        return {"pin": json.dumps({"session": "s"}), "iterations": self.iterations}

    def usage(self, run):
        return []

    def begin_request(self, run, route, bound, output):
        request = "req-%d" % len(self.requests)
        self.requests.append({"id": request, "bound": bound, "output": output})
        return request

    def settle(self, request, receipt, actual, tin, tout):
        self.settled.append(request)

    def not_sent(self, request):
        self.not_sent.append(request)

    def pause(self, reason):
        self.paused.append(reason)


class GatewayStub:
    """Replays scripted provider choices; captures every request handed over."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def infer(self, request, route, messages, max_output, **options):
        self.calls.append({"request": request, "messages": messages,
                           "max_output": max_output, "options": options})
        return "receipt-" + request, route, 11, 7, [self.script.pop(0)]


def tool_round(call_id):
    return {"finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": "",
        "tool_calls": [{"id": call_id, "type": "function",
                        "function": {"name": "inspect_source",
                                     "arguments": "{\"command\": \"echo sofa-guard-probe\"}"}}]}}


def final_round():
    return {"finish_reason": "stop",
            "message": {"role": "assistant", "content": "final answer"}}


def recorder(events):
    def record(event, **fields):
        events.append({"event": event, **fields})
    return record


class GatewayContextContractTests(unittest.TestCase):
    def prepare(self, iterations, context_tokens, script):
        original = [{"role": "user", "content": "grade this work item"}]
        ledger = LedgerStub(iterations)
        gateway = GatewayStub(script)
        events = []
        # Metered route and strata provider keep the stub off diwan.zero_rate
        # and classifier_pin; both checks read from gateway source.
        route = {"provider": "strata", "context_tokens": context_tokens,
                 "input_usd_per_token": 1.0, "output_usd_per_token": 1.0}
        return original, ledger, gateway, events, route

    def start_step(self, original, ledger, gateway, events, route):
        return _completion(ledger, "run-1", route, gateway,
                           [dict(message) for message in original], 256,
                           tempfile.mkdtemp(), recorder(events), {},
                           time.monotonic() + 600.0)

    def test_first_message_and_latest_round_reach_every_request(self):
        original, ledger, gateway, events, route = self.prepare(
            2, 10 ** 9, [tool_round("c1"), final_round()])
        result = self.start_step(original, ledger, gateway, events, route)
        self.assertEqual(2, len(gateway.calls))
        for call in gateway.calls:
            self.assertEqual(original[0], call["messages"][0])
        later = gateway.calls[1]["messages"]
        assistant = [m for m in later
                     if m.get("role") == "assistant" and m.get("tool_calls")]
        self.assertEqual(1, len(assistant))
        self.assertEqual("c1", assistant[0]["tool_calls"][0]["id"])
        tools = [m for m in later if m.get("role") == "tool"]
        self.assertEqual(["c1"], [m["tool_call_id"] for m in tools])
        self.assertEqual("user", later[-1]["role"])
        self.assertTrue(later[-1]["content"].startswith("Time left in this step"))
        self.assertEqual("final answer", result[3]["content"])
        self.assertEqual(2, len(ledger.requests))

    def test_requests_that_fit_are_sent_verbatim(self):
        original, ledger, gateway, events, route = self.prepare(
            2, 10 ** 9, [tool_round("c1"), final_round()])
        self.start_step(original, ledger, gateway, events, route)
        self.assertEqual(2, len(gateway.calls))
        first = gateway.calls[0]["messages"]
        later = gateway.calls[1]["messages"]
        self.assertEqual(first, later[:len(first)])
        self.assertEqual(len(first) + 3, len(later))
        for call in gateway.calls:
            self.assertEqual(original[0], call["messages"][0])
        self.assertEqual(2, len(ledger.settled))
        self.assertEqual(256, ledger.requests[0]["output"])

    def test_request_admission_refusal_opens_no_request(self):
        original, ledger, gateway, events, route = self.prepare(1, 10 ** 9, [final_round()])
        with self.assertRaises(Refused):
            self.start_step(original, ledger, gateway, events, route)
        self.assertEqual([], ledger.requests)
        self.assertEqual([], gateway.calls)

    def test_tool_results_are_recorded_under_their_producing_request(self):
        original, ledger, gateway, events, route = self.prepare(
            2, 10 ** 9, [tool_round("c1"), final_round()])
        self.start_step(original, ledger, gateway, events, route)
        results = [e for e in events if e["event"] == "tool.result"]
        self.assertEqual(1, len(results))
        self.assertEqual(gateway.calls[0]["request"], results[0]["request"])
        self.assertEqual("c1", results[0]["tool_call_id"])
        tools = [m for m in gateway.calls[1]["messages"] if m.get("role") == "tool"]
        self.assertEqual(1, len(tools))
        self.assertEqual(results[0]["body"], json.loads(tools[0]["content"]))
