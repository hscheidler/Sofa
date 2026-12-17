"""Regression guard for the read_issue id path (criterion C1-gate-link-one-call).

Drives the real gateway research loop (sofa.gateway._completion) with a scripted
provider so one read_issue{id} tool call must come back through the gateway
dispatch chain carrying the issue, its gates' decision state and the joined
step runs. The fixture mirrors the runner's read-only suppliers (issue, gates,
links, steps); the real Store supplies them where runner.dispatch builds them.
"""

import inspect
import json
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from diwan import Refused
from sofa.gateway import _completion, bridge
from sofa.research import read_issue as read_issue_reader
from sofa.runner import issue_detail_suppliers

ISSUE_ID = "sofa-detail-1"
ISSUE = {"id": ISSUE_ID, "title": "read_issue id form", "status": "open",
         "labels": ["sofa:q-implement"], "type": "task", "priority": 2,
         "description": "fixture issue"}
LINKS = [{"kind": "related", "to": "sofa-detail-2"}]
GATES = [{"id": "gate-1", "status": "open",
          "metadata": {"decision": {"state": "answered", "actor": "owner"}}}]
STEPS = [{"run": "run-1", "step": "classify", "state": "done"},
         {"run": "run-2", "step": "plan-tasks", "state": "publishing"}]
ROUTE = {"provider": "strata", "model": "test-model", "version": "test-model",
         "options": {}, "input_usd_per_token": 0, "output_usd_per_token": 0,
         "max_output_tokens": 4096}


def _suppliers():
    """Read-only supplier dict: each callable gets the requested id, positionally."""
    return {"issue": lambda issue_id: dict(ISSUE) if issue_id == ISSUE_ID else None,
            "gates": lambda issue_id: [dict(gate) for gate in GATES],
            "links": lambda issue_id: [dict(link) for link in LINKS],
            "steps": lambda issue_id: [dict(step) for step in STEPS]}


class _ScriptedLedger:
    def __init__(self):
        self.row = {"pin": json.dumps({"item": ISSUE_ID}), "iterations": 10}

    def get(self, run):
        return self.row

    def usage(self, run):
        return []

    def begin_request(self, run, route, tokens, output):
        return "req"

    def settle(self, request, receipt, actual, tin, tout):
        self.settled = (request, tin, tout)


class _ScriptedGateway:
    """Turn 1: one read_issue tool call. Turn 2: final answer echoing the result."""

    def __init__(self):
        self.turn = 0
        self.options = None
        self.tool_content = None

    def infer(self, request, route, messages, output, **options):
        self.turn += 1
        if self.turn == 1:
            self.options = options
            call = {"id": "call-1", "type": "function",
                    "function": {"name": "read_issue",
                                 "arguments": json.dumps({"id": ISSUE_ID,
                                                          "then_answer": True})}}
            choice = {"finish_reason": "tool_calls",
                      "message": {"role": "assistant", "content": None,
                                  "tool_calls": [call]}}
            return "rcpt-1", route, 10, 5, [choice]
        for message in reversed(messages):
            if message.get("role") == "tool":
                self.tool_content = message["content"]
                break
        choice = {"finish_reason": "stop",
                  "message": {"role": "assistant", "content": self.tool_content}}
        return "rcpt-2", route, 10, 5, [choice]


def _seam_ready():
    return "read_issue" in inspect.signature(_completion).parameters


class ReadIssueOneCallTests(unittest.TestCase):
    def test_one_read_issue_call_carries_issue_gates_and_steps(self):
        if not _seam_ready():
            self.skipTest("read_issue seam not wired into gateway._completion yet")
        ledger = _ScriptedLedger()
        gateway = _ScriptedGateway()
        _, _, _, reply = _completion(
            ledger, "run-1", ROUTE, gateway,
            [{"role": "user", "content": "work item"}], 512, object(), None,
            {"used": False, "charged": False, "error": None},
            time.monotonic() + 600, read_issue=_suppliers())
        value = json.loads(reply["content"])
        self.assertEqual(reply["role"], "assistant")
        self.assertEqual(gateway.tool_content, reply["content"])
        self.assertEqual(value["issue"]["id"], ISSUE_ID)
        self.assertEqual(value["issue"]["status"], "open")
        self.assertEqual(value["issue"]["labels"], ["sofa:q-implement"])
        self.assertEqual(value["issue"]["links"], LINKS)
        self.assertEqual(value["gates"][0]["id"], "gate-1")
        self.assertEqual(value["gates"][0]["metadata"]["decision"]["state"], "answered")
        self.assertEqual([s["run"] for s in value["steps"]], ["run-1", "run-2"])
        self.assertEqual([s["step"] for s in value["steps"]],
                         ["classify", "plan-tasks"])
        self.assertEqual([s["state"] for s in value["steps"]], ["done", "publishing"])
        self.assertFalse(value["truncated"])
        tools = gateway.options["tools"]
        self.assertIn("read_issue", [t["function"]["name"] for t in tools])
        read_issue_tool = next(
            t for t in tools if t["function"]["name"] == "read_issue")
        params = read_issue_tool["function"]["parameters"]
        self.assertEqual(set(params["properties"]),
                         {"id", "step_log", "then_answer"})
        self.assertIn("then_answer", params["required"])


DETAIL_ITEM = {"id": ISSUE_ID,
               "metadata": {"sofa": {"step_runs": [{"run": "run-1"}, "run-2", {"run": ""}]}}}
DETAIL_LEDGER = {"run-1": {"pin": json.dumps({"step": "classify"}), "state": "done"},
                 "run-2": {"pin": "{not json", "state": "failed"}}


class _FakeStore:
    """The two Store reads the suppliers make; shapes mirror Store.issue and Store.gates_for."""

    def __init__(self, issue, gates):
        self.record, self.gate_rows, self.calls = issue, gates, 0

    def issue(self, issue_id):
        self.calls += 1
        return dict(self.record) if issue_id == self.record["id"] else None

    def gates_for(self, issue_id):
        return [dict(gate) for gate in self.gate_rows] if issue_id == self.record["id"] else []


class _FakeLedger:
    def __init__(self, rows):
        self.rows = rows

    def get(self, run):
        return self.rows.get(run)


class _FaultingStore:
    """Every read faults, as a locked or torn store does."""

    def issue(self, issue_id):
        raise OSError("store fault")

    def gates_for(self, issue_id):
        raise OSError("store fault")


def _call(suppliers, **args):
    args.setdefault("then_answer", True)
    return read_issue_reader(suppliers, {"name": "read_issue", "arguments": json.dumps(args)})[0]


class ReadIssueStoreSuppliersTests(unittest.TestCase):
    def _suppliers(self, store=None, step_log=None):
        return issue_detail_suppliers(store or _FakeStore(ISSUE, GATES), _FakeLedger(DETAIL_LEDGER),
                                      DETAIL_ITEM, "run-1", step_log)

    def test_store_suppliers_join_gates_and_step_runs(self):
        store = _FakeStore(ISSUE, GATES)
        value = _call(self._suppliers(store), id=ISSUE_ID)
        self.assertEqual(value["gates"][0]["metadata"]["decision"]["state"], "answered")
        self.assertEqual([(s["run"], s["step"], s["state"]) for s in value["steps"]],
                         [("run-1", "classify", "done"), ("run-2", None, "failed")])
        self.assertEqual(store.calls, 1)

    def test_gate_metadata_json_text_keeps_its_decision(self):
        store = _FakeStore(ISSUE, [{"id": "gate-1", "status": "open",
                                    "metadata": json.dumps({"decision": {"state": "answered"}})}])
        value = _call(self._suppliers(store), id=ISSUE_ID)
        self.assertEqual(value["gates"][0]["metadata"]["decision"]["state"], "answered")

    def test_step_log_tail_reports_its_cut_and_own_run_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "step.log"
            path.write_text("x" * 9000, encoding="utf-8")
            suppliers = self._suppliers(step_log=path)
            served = _call(suppliers, step_log="run-1")
            self.assertTrue(served["step_log"]["truncated"])
            self.assertEqual(served["step_log"]["text"], "x" * 8000)
            self.assertEqual(_call(suppliers, step_log="run-2")["error"], "no such step log")

    def test_over_cap_labels_report_truncated(self):
        issue = {**ISSUE, "labels": ["sofa:label-%d" % index for index in range(60)]}
        value = _call(self._suppliers(_FakeStore(issue, GATES)), id=ISSUE_ID)
        self.assertEqual(len(value["issue"]["labels"]), 50)
        self.assertTrue(value["truncated"])

    def test_store_fault_is_not_reported_as_a_missing_issue(self):
        suppliers = issue_detail_suppliers(_FaultingStore(), _FakeLedger(DETAIL_LEDGER), DETAIL_ITEM, "run-1")
        self.assertEqual(_call(suppliers, id=ISSUE_ID)["error"], "issue read failed")

    def test_unknown_id_and_bad_arguments(self):
        suppliers = self._suppliers()
        self.assertEqual(_call(suppliers, id="sofa-nope")["error"], "no such issue")
        for args in ({"id": ISSUE_ID, "step_log": "run-1", "then_answer": True},
                     {"then_answer": True},
                     {"id": ISSUE_ID},
                     {"id": ISSUE_ID, "then_answer": "yes"}):
            function = {"name": "read_issue", "arguments": json.dumps(args)}
            with self.assertRaises(Refused):
                read_issue_reader(suppliers, function)

    def test_residual_refusals_and_degradations(self):
        """Every malformed call refuses; a missing or bad supplier reads as rows, not as a failed turn."""
        suppliers = self._suppliers()
        for function in ({"name": "read_issue", "arguments": "{not json"},
                         {"name": "read_issue", "arguments": None},
                         {"name": "other_tool", "arguments": json.dumps({"id": ISSUE_ID})},
                         {"name": "read_issue",
                          "arguments": json.dumps({"id": "a\0b", "then_answer": True})},
                         {"name": "read_issue",
                          "arguments": json.dumps({"id": "   ", "then_answer": True})},
                         {"name": "read_issue",
                          "arguments": json.dumps({"id": "x" * 513, "then_answer": True})},
                         {"name": "read_issue",
                          "arguments": json.dumps({"id": ISSUE_ID, "then_answer": True, "extra": 1})}):
            with self.assertRaises(Refused):
                read_issue_reader(suppliers, function)
        value = _call({"issue": lambda issue_id: dict(ISSUE),
                       "gates": lambda issue_id: {"not": "a list"},
                       "links": lambda issue_id: None}, id=ISSUE_ID)
        self.assertEqual(value["issue"]["id"], ISSUE_ID)
        self.assertEqual(value["gates"], [])
        self.assertEqual(value["issue"]["links"], [])
        self.assertEqual(_call({}, id=ISSUE_ID)["error"], "no such issue")

    def test_step_log_fault_is_not_reported_as_absent(self):
        """A directory stands in for an unreadable log: the open raises IsADirectoryError, an OSError that is
        not a missing file, so the reader answers the fault envelope, never 'no such step log'."""
        with tempfile.TemporaryDirectory() as directory:
            value = _call(self._suppliers(step_log=Path(directory)), step_log="run-1")
        self.assertEqual(value["error"], "step log read failed")


class ReadIssueBridgePassThroughTests(unittest.TestCase):
    """The runner-to-bridge hop: bridge must thread read_issue into the completion loop for a research turn.

    Dropping or misplacing the read_issue argument in bridge's _completion call leaves the tool out of the
    request, so the tools assertion below fails even though every direct _completion case stays green.
    """

    def test_bridge_threads_read_issue_into_the_turn(self):
        gateway, ledger = _ScriptedGateway(), _ScriptedLedger()
        with bridge(ledger, "run-1", ROUTE, "alias", gateway, 512, source=object(),
                    deadline=time.monotonic() + 600, read_issue=_suppliers()) as (url, turn):
            body = json.dumps({"model": "alias",
                               "messages": [{"role": "user", "content": "work item"}]}).encode()
            request = urllib.request.Request(url + "/chat/completions", data=body,
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = json.loads(response.read())
        self.assertTrue(turn["charged"])
        content = payload["choices"][0]["message"]["content"]
        self.assertIn(ISSUE_ID, content)
        self.assertIn("read_issue", [t["function"]["name"] for t in gateway.options["tools"]])


if __name__ == "__main__":
    unittest.main()
