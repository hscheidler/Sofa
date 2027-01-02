"""Regression guards for the request contract of gateway._completion.

Pinned before research-context compaction is added before
ledger.begin_request: the caller's messages — including the work item —
stay byte-identical in every request, requests that fit the route context
are sent verbatim with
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
from unittest import mock

from diwan import Refused

from sofa.gateway import (BYTES_PER_TOKEN, BYTES_PER_TOKEN_FLOOR, _completion, _window_size,
                          compact_research, token_estimate)
from sofa.research import INSPECT

# The gateway's own request-bound formula adds 64 bytes per message plus 64 for the envelope, covering the
# role/name/tool_call_id keys and JSON framing. A case that recomputes `raw` to check what the ledger booked
# must mirror that formula exactly, so the number is named once here instead of repeated as a bare literal.
MESSAGE_SLACK = 64


class LedgerStub:
    """Records metering traffic; empty usage grants one research round per
    configured iteration."""

    def __init__(self, iterations):
        self.iterations = iterations
        self.requests = []
        self.settled = []
        self.not_sent_ids = []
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
        self.not_sent_ids.append(request)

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

    def test_credentials_expired_refuses_once_and_pauses_for_operator_repair(self):
        # CredentialsExpired is terminal: the operator-repair refusal reaches the caller after exactly one
        # provider attempt, with no fallback or second inference, and the pool pauses with the condition
        # recorded so no other step keeps dispatching against refused credentials.
        from sofa.gateway import CredentialsExpired

        class ExpiringGateway(GatewayStub):
            def infer(self, request, route, messages, max_output, **options):
                self.calls.append({"request": request, "messages": messages,
                                   "max_output": max_output, "options": options})
                raise CredentialsExpired("deployment authorization refused")

        class RefusalLedger(LedgerStub):
            """Record refusals separately for this terminal-refusal case."""

            def __init__(self):
                self.iterations = 2
                self.requests = []
                self.settled = []
                self.refused = []
                self.paused = []

            def not_sent(self, request):
                self.refused.append(request)

        original, _, _, events, route = self.prepare(2, 10 ** 9, [final_round()])
        ledger = RefusalLedger()
        gateway = ExpiringGateway([])
        with self.assertRaises(CredentialsExpired) as caught:
            self.start_step(original, ledger, gateway, events, route)
        self.assertIn("deployment authorization refused", str(caught.exception))
        self.assertEqual(1, len(gateway.calls))
        self.assertEqual(1, len(ledger.requests))
        self.assertEqual([], ledger.settled)
        self.assertEqual([r["id"] for r in ledger.requests], ledger.refused)
        self.assertEqual(1, len(ledger.paused))
        self.assertIn("credentials", ledger.paused[0])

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

    def test_a_carried_assistant_turn_drops_provider_reasoning(self):
        # A provider returns chain-of-thought on the assistant message; it is an output-only field, so the loop
        # keeps only role, content and tool_calls when it carries the turn into the next request. Re-sending it
        # bloated every request and pushed long research past the route window.
        turn = tool_round("c1")
        turn["message"]["reasoning_content"] = "x" * 6000
        turn["message"]["provider_specific_fields"] = {"reasoning": "x" * 6000}
        original, ledger, gateway, events, route = self.prepare(2, 10 ** 9, [turn, final_round()])
        self.start_step(original, ledger, gateway, events, route)
        carried = [m for m in gateway.calls[1]["messages"] if m.get("role") == "assistant"]
        self.assertEqual(1, len(carried))
        self.assertNotIn("reasoning_content", carried[0])
        self.assertNotIn("provider_specific_fields", carried[0])
        self.assertIn("tool_calls", carried[0])

    def test_over_threshold_research_is_compacted_before_the_request(self):
        body = {"command": "echo sofa-guard-probe", "exit_status": 0,
                "output": "sofa-guard-probe\n"}
        with mock.patch("sofa.research.inspect", side_effect=[(body, False)] * 3):
            original, ledger, gateway, events, route = self.prepare(
                4, 10 ** 9, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
            context = ledger.requests[1]["bound"] + 256 + 100
        with mock.patch("sofa.research.inspect", side_effect=[(body, False)] * 3):
            original, ledger, gateway, events, route = self.prepare(
                4, context, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
        self.assertEqual(4, len(gateway.calls))
        for request in ledger.requests:
            self.assertLessEqual(request["bound"] + 256, context)
        # The window compare and the booked bound are one token estimate of the raw request, and `context` was
        # fixed from a booked bound: the second request's raw size in bytes is larger than `context`, yet the
        # step sent it. A gateway that books the raw bytes, compares bytes, or divides by another floor moves
        # one of the numbers below, so this guard goes red instead of staying green under that mutation.
        # token_estimate is the seam; 2 is the documented bytes-per-token floor, pinned as a literal so a
        # changed divisor shows up here and not only in the seam's own table.
        raw = (sum(len(json.dumps(m).encode()) + MESSAGE_SLACK
                   for m in gateway.calls[1]["messages"]) + MESSAGE_SLACK
               + len(json.dumps([INSPECT]).encode()) + MESSAGE_SLACK)
        self.assertEqual(token_estimate(raw), ledger.requests[1]["bound"])
        self.assertEqual(-(-raw // 2), ledger.requests[1]["bound"])
        self.assertGreater(raw, context)
        later = gateway.calls[2]["messages"]
        self.assertEqual(original[0], later[0])
        assistant = [m for m in later
                     if m.get("role") == "assistant" and m.get("tool_calls")]
        self.assertEqual(1, len(assistant))
        self.assertEqual("c2", assistant[0]["tool_calls"][0]["id"])
        tools = [m for m in later if m.get("role") == "tool"]
        self.assertEqual(["c2"], [m["tool_call_id"] for m in tools])
        self.assertTrue(later[-1]["content"].startswith("Time left in this step"))
        blurb = [m for m in later if m.get("role") == "user"
                 and m["content"].startswith("Compacted earlier research:")]
        self.assertEqual(1, len(blurb))
        result = [e for e in events
                  if e["event"] == "tool.result" and e["tool_call_id"] == "c1"][0]
        self.assertIn("inspect_source", blurb[0]["content"])
        self.assertIn("echo sofa-guard-probe", blurb[0]["content"])
        self.assertIn("exit_status=0", blurb[0]["content"])
        self.assertIn("sofa-guard-probe", blurb[0]["content"])
        self.assertIn(result["request"], blurb[0]["content"])

    def test_post_compaction_over_threshold_shrinks_the_retained_round(self):
        # When compaction still exceeds the route window, the oversized latest tool result is truncated so the
        # request is admitted under the window; no request is ever sent over it, and the caller's message stays.
        small = {"command": "echo small", "exit_status": 0, "output": "small"}
        huge = {"command": "echo huge", "exit_status": 0, "output": "x" * 20000}
        with mock.patch("sofa.research.inspect", side_effect=[(small, False)] * 3):
            original, ledger, gateway, events, route = self.prepare(
                4, 10 ** 9, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
            context = ledger.requests[1]["bound"] + 256 + 2000
        with mock.patch("sofa.research.inspect",
                        side_effect=[(small, False), (huge, False), (small, True)]):
            original, ledger, gateway, events, route = self.prepare(
                4, context, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
        for request in ledger.requests:
            self.assertLessEqual(request["bound"] + 256, context)
        for call in gateway.calls:
            self.assertEqual(original[0], call["messages"][0])
        huge_round = [m for m in gateway.calls[2]["messages"] if m.get("role") == "tool"]
        self.assertTrue(huge_round)
        self.assertTrue(all(json.loads(m["content"])["truncated"] for m in huge_round))

    def test_protected_prompt_over_threshold_refuses_before_request(self):
        original, ledger, gateway, events, route = self.prepare(2, 100, [final_round()])
        original[0]["content"] = "x" * 10000
        with self.assertRaisesRegex(Refused, "context threshold reached"):
            self.start_step(original, ledger, gateway, events, route)
        self.assertEqual([], ledger.requests)
        self.assertEqual([], gateway.calls)

    def test_compaction_keeps_the_research_instructions(self):
        body = {"command": "echo sofa-guard-probe", "exit_status": 0,
                "output": "sofa-guard-probe\n"}
        with mock.patch("sofa.research.inspect", side_effect=[(body, False)] * 3):
            original, ledger, gateway, events, route = self.prepare(
                4, 10 ** 9, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
            context = ledger.requests[1]["bound"] + 256 + 100
        with mock.patch("sofa.research.inspect", side_effect=[(body, False)] * 3):
            original, ledger, gateway, events, route = self.prepare(
                4, context, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
        self.assertTrue(any(m["content"].startswith("Compacted earlier research:")
                            for call in gateway.calls[2:] for m in call["messages"]))
        for call in gateway.calls[2:]:
            instructions = [m for m in call["messages"] if m.get("role") == "user"
                            and m["content"].startswith("Before answering, inspect the relevant source")]
            self.assertEqual(1, len(instructions))

    def test_repeated_compaction_carries_earlier_rounds_forward(self):
        messages = [{"role": "user", "content": "grade this work item"},
                    {"role": "user", "content": "Before answering, inspect the relevant source"}]
        for cid in ("c1", "c2", "c3"):
            messages.append({"role": "assistant", "content": "", "tool_calls": [
                {"id": cid, "type": "function",
                 "function": {"name": "inspect_source", "arguments": json.dumps({"command": "echo " + cid})}}]})
            messages.append({"role": "tool", "tool_call_id": cid,
                             "content": json.dumps({"command": "echo " + cid, "exit_status": 0,
                                                    "output": cid})})
        messages.append({"role": "user", "content": "Time left in this step: 100 seconds. "})
        requests = {"c1": "req-0", "c2": "req-1", "c3": "req-2", "c4": "req-3"}
        first = compact_research(messages, requests)
        blurb = [m for m in first if m.get("role") == "user"
                 and m["content"].startswith("Compacted earlier research:")]
        self.assertEqual(1, len(blurb))
        self.assertIn("req-0", blurb[0]["content"])
        self.assertIn("req-1", blurb[0]["content"])
        later = [*first,
                 {"role": "assistant", "content": "", "tool_calls": [
                     {"id": "c4", "type": "function",
                      "function": {"name": "inspect_source", "arguments": json.dumps({"command": "echo c4"})}}]},
                 {"role": "tool", "tool_call_id": "c4",
                  "content": json.dumps({"command": "echo c4", "exit_status": 0, "output": "c4"})},
                 {"role": "user", "content": "Time left in this step: 90 seconds. "}]
        second = compact_research(later, requests)
        blurb2 = [m for m in second if m.get("role") == "user"
                  and m["content"].startswith("Compacted earlier research:")]
        self.assertEqual(1, len(blurb2))
        self.assertIn("req-0", blurb2[0]["content"])
        self.assertIn("req-2", blurb2[0]["content"])
        instructions = [m for m in second if m.get("role") == "user"
                        and m["content"].startswith("Before answering")]
        self.assertEqual(1, len(instructions))

    def test_compaction_keeps_the_callers_work_item_verbatim(self):
        # The work item is the caller's second message (after the harness system prompt); a long research run
        # must never compact it away, or the model answers about nothing and reports the item as missing.
        item = {"role": "user", "content": "Work item data:\nAdd process triggers (requirement 5)."}
        messages = [{"role": "system", "content": "You are a coding agent."}, item,
                    {"role": "user", "content": "Before answering, inspect the relevant source"}]
        for cid in ("c1", "c2"):
            messages.append({"role": "assistant", "content": "", "tool_calls": [
                {"id": cid, "type": "function",
                 "function": {"name": "inspect_source", "arguments": json.dumps({"command": "echo " + cid})}}]})
            messages.append({"role": "tool", "tool_call_id": cid,
                             "content": json.dumps({"command": "echo " + cid, "exit_status": 0, "output": cid})})
        messages.append({"role": "user", "content": "Time left in this step: 100 seconds. "})
        requests = {"c1": "req-0", "c2": "req-1", "c3": "req-2"}
        first = compact_research(messages, requests)
        kept = [m for m in first if m.get("role") == "user"
                and m["content"].startswith("Work item data:")]
        self.assertEqual([item], kept)
        # A second compaction (a later round) still keeps exactly one work item and one instruction message.
        later = [*first,
                 {"role": "assistant", "content": "", "tool_calls": [
                     {"id": "c3", "type": "function",
                      "function": {"name": "inspect_source", "arguments": json.dumps({"command": "echo c3"})}}]},
                 {"role": "tool", "tool_call_id": "c3",
                  "content": json.dumps({"command": "echo c3", "exit_status": 0, "output": "c3"})},
                 {"role": "user", "content": "Time left in this step: 90 seconds. "}]
        second = compact_research(later, requests)
        self.assertEqual([item], [m for m in second if m.get("role") == "user"
                                  and m["content"].startswith("Work item data:")])
        self.assertEqual(1, len([m for m in second if m.get("role") == "user"
                                 and m["content"].startswith("Before answering")]))
        self.assertEqual(1, len([m for m in second if m.get("role") == "user"
                                 and m["content"].startswith("Compacted earlier research:")]))

    def test_compaction_keeps_a_corrective_reask(self):
        messages = [{"role": "user", "content": "grade this work item"},
                    {"role": "user", "content": "Before answering, inspect the relevant source"}]
        for cid in ("c1", "c2"):
            messages.append({"role": "assistant", "content": "", "tool_calls": [
                {"id": cid, "type": "function",
                 "function": {"name": "inspect_source", "arguments": json.dumps({"command": "echo " + cid})}}]})
            messages.append({"role": "tool", "tool_call_id": cid,
                             "content": json.dumps({"command": "echo " + cid, "exit_status": 0, "output": cid})})
        messages.append({"role": "user", "content": "Time left in this step: 100 seconds. "})
        corrective = {"role": "user", "content": "Your last reply was rejected: invalid retrospective.cheaper."}
        messages.append(corrective)
        messages.append({"role": "user", "content": "Time left in this step: 90 seconds. "})
        compacted = compact_research(messages, {"c1": "req-0", "c2": "req-1"})
        self.assertLess(len(compacted), len(messages))
        self.assertIn(corrective, compacted)

    def test_compacted_run_records_one_compacted_event_and_stays_one_settled_run(self):
        # C5: one context.compacted event per compaction, through the same
        # record callback, with before>after and a dropped count; the run
        # stays one ledger run: every request settled, run completes.
        huge = {"command": "echo sofa-guard-probe", "exit_status": 0,
                "output": "sofa-guard-probe\n" + "x" * 20000}
        small = {"command": "echo sofa-guard-probe", "exit_status": 0,
                 "output": "sofa-guard-probe\n"}
        with mock.patch("sofa.research.inspect",
                        side_effect=[(huge, False), (small, False), (small, False)]):
            original, ledger, gateway, events, route = self.prepare(
                4, 10 ** 9, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
            context = ledger.requests[1]["bound"] + 256 + 100
        with mock.patch("sofa.research.inspect",
                        side_effect=[(huge, False), (small, False), (small, False)]):
            original, ledger, gateway, events, route = self.prepare(
                4, context, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            result = self.start_step(original, ledger, gateway, events, route)
        compacted = [e for e in events if e["event"] == "context.compacted"]
        self.assertEqual(1, len(compacted))
        self.assertGreater(compacted[0]["before"], compacted[0]["after"])
        self.assertGreaterEqual(compacted[0]["dropped"], 1)
        self.assertEqual("run-1", compacted[0]["run"])
        # Every post-compaction request carries exactly one cumulative blurb that
        # summarises the dropped round. A no-op replacement of compact_research
        # (the declared guard mutation) leaves no blurb line to trim, so the trim
        # loop returns None and the over-threshold request refuses before the
        # record call: this case goes red. A size-only trim that drops messages
        # without summarising them has no blurb and also goes red.
        self.assertEqual(4, len(gateway.calls))
        for call in gateway.calls[2:]:
            blurb = [m for m in call["messages"] if m.get("role") == "user"
                     and m["content"].startswith("Compacted earlier research:")]
            self.assertEqual(1, len(blurb))
            self.assertIn("inspect_source", blurb[0]["content"])
            self.assertIn("echo sofa-guard-probe", blurb[0]["content"])
            self.assertIn("exit_status=0", blurb[0]["content"])
        self.assertFalse(any("x" * 20000 in (m.get("content") or "")
                             for call in gateway.calls[2:] for m in call["messages"]))
        self.assertEqual("final answer", result[3]["content"])
        self.assertEqual(4, len(ledger.requests))
        self.assertEqual([r["id"] for r in ledger.requests], ledger.settled)
        self.assertEqual([], ledger.not_sent_ids)
        self.assertEqual([], ledger.paused)

    def test_a_settled_run_is_never_listed_as_repeated_waste(self):
        # C5: repeated waste keys on state=failed plus a reused repeat_key
        # (experiment_report.py), so a settled compacted run with the same
        # repeat_key is never listed as repeated waste, while a failed run
        # retried by a later settled run still is.
        from sofa.experiment_report import summarize

        def point(states):
            return {
                "manifest": {"kind": "m16", "base": "b0", "todo_sha256": "t",
                             "offered": ["i1"], "limits": {}},
                "items": {"i1": {"children": [], "step": "planned",
                                 "reason": None, "status": "open",
                                 "head": None}},
                "started_at": "2025-01-01T00:00:00+00:00",
                "observed_at": "2025-01-02T00:00:00+00:00",
                "ref": "b0", "deliveries": [], "prepared_deliveries": [],
                "runs": [
                    {"id": "r1", "item": "i1", "step": "classify",
                     "state": states[0], "tokens": 100, "iterations": 1,
                     "ceiling": 0, "period": "p1", "repeat_key": "k1"},
                    {"id": "r2", "item": "i1", "step": "classify",
                     "state": states[1], "tokens": 100, "iterations": 1,
                     "ceiling": 0, "period": "p1", "repeat_key": "k1"}],
                "requests": [
                    {"run": "r1", "state": "settled", "input": 10,
                     "output": 5, "cost": 3},
                    {"run": "r2", "state": "settled", "input": 10,
                     "output": 5, "cost": 3}],
                "pool": {"period": "p1", "spent": 6, "hard": 100,
                         "paused": False},
                "holds": [], "problems": [], "active_event": None,
                "peak_wip": 1, "peak_open_deliveries": 0,
                "supervised_seconds": 0, "corrections": [],
                "repeated_checks": 0}

        settled = summarize(point(["settled", "settled"]))
        self.assertEqual([], settled["waste"]["repeated_model_runs"])
        failed = summarize(point(["failed", "settled"]))
        self.assertEqual(["r1"], [r["run"] for r in
                                  failed["waste"]["repeated_model_runs"]])

    # Criterion c2-gateway-books-tokens: the ledger books the token estimate of the raw bound, never the raw
    # byte count, so the window compare and the booked `max_input` are the same number.
    def test_begin_request_books_the_token_estimate_not_raw_bytes(self):
        original, ledger, gateway, events, route = self.prepare(
            2, 10 ** 9, [tool_round("c1"), final_round()])
        self.start_step(original, ledger, gateway, events, route)
        self.assertEqual(2, len(gateway.calls))
        tools = [INSPECT]
        raw = (sum(len(json.dumps(m).encode()) + MESSAGE_SLACK
                   for m in gateway.calls[0]["messages"]) + MESSAGE_SLACK
               + len(json.dumps(tools).encode()) + MESSAGE_SLACK)
        booked = ledger.requests[0]["bound"]
        self.assertEqual(token_estimate(raw), booked)
        self.assertLess(booked, raw)
        self.assertEqual(256, ledger.requests[0]["output"])

    def test_compaction_stops_at_the_window_threshold(self):
        # Pinned contract: compaction finishes as soon as the request fits, never one token short, so a
        # request that lands exactly on the threshold is sent, not refused. The fixture reuses the round-1
        # body and sizes the route so the fully compacted request lands exactly on the threshold (the last
        # blurb line carries the whole one-line surplus), which is what an off-by-one in the trim loop breaks.
        body = {"command": "echo sofa-guard-probe", "exit_status": 0,
                "output": "sofa-guard-probe\n"}
        with mock.patch("sofa.research.inspect", side_effect=[(body, False)] * 3):
            original, ledger, gateway, events, route = self.prepare(
                4, 10 ** 9, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
            context = ledger.requests[1]["bound"] + 256 + 1
        with mock.patch("sofa.research.inspect", side_effect=[(body, False)] * 3):
            original, ledger, gateway, events, route = self.prepare(
                4, context, [tool_round("c1"), tool_round("c2"), tool_round("c3"), final_round()])
            self.start_step(original, ledger, gateway, events, route)
        self.assertEqual(4, len(gateway.calls))
        self.assertEqual([r["id"] for r in ledger.requests], ledger.settled)
        for request in ledger.requests:
            self.assertLessEqual(request["bound"] + 256, context)
        last = gateway.calls[2]["messages"]
        self.assertEqual(original[0], last[0])
        blurb = [m for m in last if m.get("role") == "user"
                 and m["content"].startswith("Compacted earlier research:")]
        self.assertEqual(1, len(blurb))
        self.assertEqual(1, len(blurb[0]["content"].splitlines()) - 1)

    def test_provider_usage_above_the_booked_maximum_is_refused_not_resettled(self):
        # token_estimate is a domain claim: 2 bytes per token is the floor for the ASCII/JSON these prompts
        # carry. Dense content (base64 or high-entropy tool output echoed into a research result) can tokenize
        # above it, and the provider then reports prompt_tokens above the booked maximum. Settlement must refuse
        # by name with the request already sent: no second inference, no duplicate request, nothing silently
        # settled. Pinning this direction is what keeps the floor an observable claim rather than an assumption.
        class RefusingLedger(LedgerStub):
            """Mimics diwan: settle refuses usage above the booked maximum."""

            def settle(self, request, receipt, actual, tin, tout):
                booked = next(r["bound"] for r in self.requests if r["id"] == request)
                if tin > booked:
                    raise Refused(f"provider usage {tin} exceeds booked maximum {booked}")
                self.settled.append(request)

        class DenseGateway(GatewayStub):
            """Reports far more input tokens than any admitted request can have booked."""

            def infer(self, request, route, messages, max_output, **options):
                receipt, actual, _, tout, choices = super().infer(
                    request, route, messages, max_output, **options)
                return receipt, actual, 10 ** 6, tout, choices

        original, _, _, events, route = self.prepare(2, 10 ** 9, [final_round()])
        ledger, gateway = RefusingLedger(2), DenseGateway([final_round()])
        with self.assertRaisesRegex(Refused, "exceeds booked maximum"):
            self.start_step(original, ledger, gateway, events, route)
        self.assertEqual(1, len(gateway.calls))
        self.assertEqual(1, len(ledger.requests))
        self.assertLess(ledger.requests[0]["bound"], 10 ** 6)
        self.assertEqual([], ledger.settled)
        self.assertEqual([], ledger.not_sent_ids)


class TokenEstimateSeamTests(unittest.TestCase):
    """Criterion c1-token-estimate-seam: one named token seam.

    Red until the seam exists; the window compare and the ledger booking
    must both go through it, with no second bytes/token constant.
    """

    def test_token_estimate_is_the_documented_ceil_seam(self):
        for raw, tokens in ((0, 0), (1, 1), (2, 1), (3, 2), (4, 2),
                            (7, 4), (9, 5), (10, 5), (13, 7)):
            self.assertIsInstance(token_estimate(raw), int)
            self.assertEqual(tokens, token_estimate(raw), raw)
            self.assertGreaterEqual(token_estimate(raw), raw // 4)
            self.assertLessEqual(token_estimate(raw), raw)
        estimates = [token_estimate(raw) for raw in range(64)]
        self.assertEqual(estimates, sorted(estimates))
        # The window compare goes through the seam; no second conversion.
        self.assertEqual(token_estimate(7) + 9, _window_size(7, 9))
        self.assertEqual(token_estimate(0), _window_size(0, 0))
        # The pre-seam name is an alias of the same floor: a module that still imports it (the protected
        # recovery guard) reads the divisor the seam uses, never a second one.
        self.assertEqual(BYTES_PER_TOKEN_FLOOR, BYTES_PER_TOKEN)

    # Criterion c2-gateway-books-tokens lives on GatewayContextContractTests as
    # test_begin_request_books_the_token_estimate_not_raw_bytes: one class per guarded contract, one case
    # per criterion, no duplicate of the same assertions in a second class.


class GatewayClientInterfaceGuardTests(unittest.TestCase):
    """Criterion c1: keep the real client interface visible to _completion tests."""

    def test_completion_timeout_and_tools_reach_the_real_litellm_client(self):
        import inspect

        from sofa.gateway import LiteLLM

        try:
            inspect.signature(LiteLLM.infer).bind(
                None, None, None, None, None, timeout=1, tools=[])
        except TypeError as exc:
            self.fail(f"LiteLLM.infer rejects completion options: {exc}")

        route = {"provider": "strata", "context_tokens": 10 ** 9,
                 "input_usd_per_token": 1.0, "output_usd_per_token": 1.0}
        gateway = LiteLLM("http://127.0.0.1:8000", "key", None,
                          {"deployment-1": ("alias", route)}, 30)
        ledger = LedgerStub(2)
        events = []
        script = [tool_round("c1"), final_round()]
        calls = []

        def fake_local_json(_url, headers, payload, timeout):
            calls.append({"request": headers["x-litellm-call-id"],
                          "payload": payload, "timeout": timeout})
            return ({"usage": {"prompt_tokens": 11, "completion_tokens": 7},
                     "choices": [script.pop(0)]},
                    {"x-litellm-call-id": headers["x-litellm-call-id"],
                     "x-litellm-model-id": "deployment-1"})

        probe = {"command": "echo sofa-guard-probe", "exit_status": 0, "output": ""}
        with tempfile.TemporaryDirectory() as source:
            with mock.patch("sofa.gateway_optimizer.request_extra_body", return_value=None):
                with mock.patch("sofa.gateway.local_json", side_effect=fake_local_json):
                    with mock.patch("sofa.research.inspect", return_value=(probe, False)):
                        result = _completion(
                            ledger, "run-1", route, gateway,
                            [{"role": "user", "content": "grade this work item"}], 256,
                            source, recorder(events), {}, time.monotonic() + 600.0)
        self.assertEqual("final answer", result[3]["content"])
        self.assertEqual(2, len(calls))
        first, second = calls
        self.assertGreater(first["timeout"], 30)
        self.assertLessEqual(first["timeout"], 360.0)
        self.assertEqual([INSPECT], first["payload"]["tools"])
        self.assertGreater(second["timeout"], 30)
        self.assertLessEqual(second["timeout"], 600.0)
        self.assertNotIn("tools", second["payload"])
