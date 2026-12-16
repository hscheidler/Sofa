"""Regression guard for the read_issue id path (criterion C1-gate-link-one-call).

Drives the real gateway research loop (sofa.gateway._completion) with a scripted
provider so one read_issue{id} tool call must come back through the gateway
dispatch chain carrying the issue, its gates' decision state and the joined
step runs. The fixture mirrors the runner's read-only suppliers (issue, gates,
links, steps); the real Store supplies them where runner.dispatch builds them.
"""

import inspect
import json
import time
import unittest

from sofa.gateway import _completion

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


if __name__ == "__main__":
    unittest.main()
