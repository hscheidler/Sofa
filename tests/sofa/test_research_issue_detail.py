"""Regression guard for the read_issue id path (criterion C1-gate-link-one-call).

Drives the real gateway research loop (sofa.gateway._completion) with a scripted
provider so one read_issue{id} tool call must come back through the gateway
dispatch chain carrying the issue, its gates' decision state and the joined
step runs. The fixture mirrors the runner's read-only suppliers (issue, gates,
links, steps); the real Store supplies them where runner.dispatch builds them.
"""

import inspect
import json
import os
import tempfile
import time
import unittest
import urllib.request
from unittest import mock
from pathlib import Path

from diwan import Refused
from sofa.activity import new_step_log, record
from sofa.gateway import _completion, bridge
from sofa.research import READ_ISSUE, SEARCH
from sofa.research import read_issue as read_issue_reader
from sofa.research import search as research_search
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


class ToolTextTruthTests(unittest.TestCase):
    """Criterion C3-tool-text-truthful: the tool text and schema a provider reads.

    Asserts the documented contract, never head output: SEARCH's description
    must name the fields every match carries (labels, status, path, links),
    the 800-character cut and the {matches, total, truncated, window_seconds}
    envelope, and READ_ISSUE's parameters must require exactly one of
    id|step_log plus then_answer in the schema itself, so a call naming both
    id and step_log is refused by the provider.
    """

    def test_search_description_names_returned_fields_cut_and_envelope(self):
        description = SEARCH["function"]["description"]
        # One exact pin of the whole added sentence: a rewrite that drops 'labels' or 'path' but keeps the
        # short tokens the old loop checked must turn this guard red, as its wrong_change declares.
        self.assertIn("Every match carries its id, title, description cut at 800 characters, path, labels, "
                      "status, closed_at, type and links; labels and links are cut at 20 entries", description)
        self.assertIn("{matches, total, truncated, window_seconds}", description)
        params = READ_ISSUE["function"]["parameters"]
        self.assertEqual(params["required"], ["then_answer"])
        self.assertEqual(params["oneOf"],
                         [{"required": ["id"]}, {"required": ["step_log"]}])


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
            # run-2's pin is corrupt in this fixture: a damaged row is unavailability, never absence.
            self.assertEqual(_call(suppliers, step_log="run-2")["error"], "log unavailable")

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


# ---------------------------------------------------------------------------
# Guards for the redesigned step_log form (criteria C4-step-log-tail,
# C5-input-and-path-guard, C7-read-only). Every case asserts the redesigned
# contract directly, with no readiness probe, so the runner's differential
# proof holds: green at head, red against the reverted implementation, whose
# reader still answers the old {"step_log": {"run", "text", "truncated"}}
# envelope.


def _payload(value):
    """The step_log payload, whether the result nests it or serves it at the top level."""
    if isinstance(value, dict) and isinstance(value.get("step_log"), dict):
        return value["step_log"]
    return value if isinstance(value, dict) else {}


def _served_error(value):
    if isinstance(value, dict) and value.get("error"):
        return value["error"]
    return _payload(value).get("error")


class _SpyStore(_FakeStore):
    """Store double that records reads and raises on any write the read path must not take."""

    def __init__(self, issue, gates):
        super().__init__(issue, gates)
        self.reads = []

    def issue(self, issue_id):
        self.reads.append("issue")
        return super().issue(issue_id)

    def gates_for(self, issue_id):
        self.reads.append("gates_for")
        return super().gates_for(issue_id)

    def list(self, *args, **kwargs):
        self.reads.append("list")
        return []

    def update(self, *args, **kwargs):
        raise AssertionError("read_issue must not update")

    def create(self, *args, **kwargs):
        raise AssertionError("read_issue must not create")

    def close(self, *args, **kwargs):
        raise AssertionError("read_issue must not close")

    def project_step(self, *args, **kwargs):
        raise AssertionError("read_issue must not project")


class ReadIssueStepLogGuardTests(unittest.TestCase):
    """Guards the redesigned step_log contract through the runner's read-only suppliers."""

    def _fixture(self, directory, name, content):
        path = Path(directory) / name
        path.write_text(content, encoding="utf-8")
        return path

    def _suppliers(self, directory, pins):
        store = _FakeStore(ISSUE, GATES)
        item = {"id": ISSUE_ID,
                "metadata": {"sofa": {"step_runs": [{"run": run} for run in pins]}}}
        ledger = _FakeLedger({run: {"pin": json.dumps(pin), "state": "done"}
                              for run, pin in pins.items()})
        return issue_detail_suppliers(store, ledger, item, "run-1")

    def test_step_log_form_serves_last_6000_chars_from_the_pinned_dir(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": directory}):
                content = "HEAD" * 250 + "TAIL" * 1500
                path = self._fixture(directory, "step-run-1.jsonl", content)
                served = _call(self._suppliers(
                    directory,
                    {"run-1": {"step": "classify", "step_log": str(path)}}),
                    step_log="run-1")
                payload = _payload(served)
                self.assertEqual(payload.get("run"), "run-1")
                self.assertEqual(payload.get("step"), "classify")
                self.assertEqual(payload.get("log"), "TAIL" * 1500)
                # 10000 characters were written and 6000 served: the cut must be reported.
                self.assertTrue(payload.get("truncated"))
                short = self._fixture(directory, "step-run-2.jsonl", "tail" * 10)
                short_served = _call(self._suppliers(
                    directory,
                    {"run-1": {"step": "classify", "step_log": str(short)}}),
                    step_log="run-1")
                # The other side of the flag: a log inside the bound is whole, so truncated stays false.
                self.assertFalse(_payload(short_served).get("truncated"))
                self.assertEqual(_payload(short_served).get("log"), "tail" * 10)

    def test_missing_log_file_serves_log_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": directory}):
                missing = str(Path(directory) / "absent.jsonl")
                served = _call(self._suppliers(
                    directory,
                    {"run-1": {"step": "classify", "step_log": missing}}),
                    step_log="run-1")
                self.assertEqual(_served_error(served), "log unavailable")

    def test_foreign_run_serves_run_belongs_to_another_item(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": directory}):
                path = self._fixture(directory, "step-run-1.jsonl", "x" * 10)
                served = _call(self._suppliers(
                    directory,
                    {"run-1": {"step": "classify", "step_log": str(path)}}),
                    step_log="run-9")
                self.assertEqual(_served_error(served), "run belongs to another item")

    def test_step_log_form_still_serves_the_joined_steps(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": directory}):
                path = self._fixture(directory, "step-run-1.jsonl", "x" * 10)
                pins = {"run-1": {"step": "classify", "step_log": str(path)},
                        "run-2": {"step": "plan-tasks",
                                  "step_log": str(Path(directory) / "step-run-2.jsonl")}}
                served = _call(self._suppliers(directory, pins), step_log="run-1")
                steps = served.get("steps") if isinstance(served, dict) else None
                if steps is None:
                    steps = _payload(served).get("steps")
                self.assertEqual([step.get("run") for step in (steps or [])],
                                 ["run-1", "run-2"])

    def test_steps_join_fault_is_named_and_never_served_as_empty(self):
        def boom(run_id):
            raise OSError("ledger fault")

        served = _call({"step_log": lambda run_id: "tail" * 10, "steps": boom}, step_log="run-1")
        payload = _payload(served)
        self.assertNotIn("steps", payload)
        self.assertEqual(payload.get("steps_error"), "step runs unavailable")

    def test_ledger_fault_on_owned_run_serves_log_unavailable(self):
        class _FaultLedger:
            def get(self, run):
                raise OSError("ledger fault")

        store = _FakeStore(ISSUE, GATES)
        item = {"id": ISSUE_ID,
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
        suppliers = issue_detail_suppliers(store, _FaultLedger(), item, "run-1")
        served = _call(suppliers, step_log="run-1")
        self.assertEqual(_served_error(served), "log unavailable")

    def test_malformed_pin_row_serves_log_unavailable_not_absence(self):
        store = _FakeStore(ISSUE, GATES)
        item = {"id": ISSUE_ID,
                "metadata": {"sofa": {"step_runs": [{"run": "run-1"}, {"run": "run-2"}]}}}
        ledger = _FakeLedger({"run-1": {"pin": json.dumps({"step": "classify"}), "state": "done"},
                              "run-2": {"pin": "{not json", "state": "failed"}})
        suppliers = issue_detail_suppliers(store, ledger, item, "run-0")
        # Well formed pin naming no transcript, and not this attempt's own run: still no such log.
        self.assertEqual(_served_error(_call(suppliers, step_log="run-1")), "no such step log")
        # A pin that does not parse is a damaged row: unavailability, never a claim the run has no log.
        self.assertEqual(_served_error(_call(suppliers, step_log="run-2")), "log unavailable")

    def test_layer_slices_an_unflagged_long_dict_log_and_reports_the_cut(self):
        served = _call({"step_log": lambda run_id: {"step": "classify", "log": "x" * 9000}},
                       step_log="run-1")
        payload = _payload(served)
        self.assertEqual(len(payload.get("log") or ""), 8000)
        self.assertTrue(payload.get("truncated"))

    def test_step_log_arguments_over_the_cap_or_with_path_separators_are_refused(self):
        touched = []

        def supplier(run_id):
            touched.append(run_id)
            return None

        for argument in ("r" * 300, "x" * 10000, "sofa-../x",
                         str(Path("/tmp") / "escape.jsonl"), "run-1/../run-2"):
            with self.assertRaises(Refused):
                read_issue_reader({"step_log": supplier},
                                  {"name": "read_issue",
                                   "arguments": json.dumps({"step_log": argument,
                                                            "then_answer": True})})
        self.assertEqual(touched, [])

    def test_non_file_symlinked_and_outside_log_targets_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with tempfile.TemporaryDirectory() as outside:
                with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": directory}):
                    real = self._fixture(directory, "real.jsonl", "served-secret")
                    link = Path(directory) / "link.jsonl"
                    link.symlink_to(real)
                    escape = Path(outside) / "escape.jsonl"
                    escape.write_text("escaped-secret", encoding="utf-8")
                    pins = {"run-1": {"step": "classify", "step_log": str(link)},
                            "run-2": {"step": "plan-tasks", "step_log": str(escape)},
                            "run-3": {"step": "design", "step_log": str(Path(directory))}}
                    suppliers = self._suppliers(directory, pins)
                    for run in ("run-1", "run-2", "run-3"):
                        try:
                            served = _call(suppliers, step_log=run)
                        except Refused:
                            continue
                        self.assertEqual(_served_error(served), "log unavailable")
                        self.assertNotIn("secret", json.dumps(served))

    def test_read_paths_touch_only_reads_and_never_write(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": directory}):
                path = self._fixture(directory, "step-run-1.jsonl", "tail" * 10)
                store = _SpyStore(ISSUE, GATES)
                ledger = _FakeLedger({"run-1": {
                    "pin": json.dumps({"step": "classify", "step_log": str(path)}),
                    "state": "done"}})
                item = {"id": ISSUE_ID,
                        "metadata": {"sofa": {"step_runs": [{"run": "run-1"}]}}}
                suppliers = issue_detail_suppliers(store, ledger, item, "run-1")
                id_served = _call(suppliers, id=ISSUE_ID)
                self.assertEqual(id_served["issue"]["id"], ISSUE_ID)
                step_served = _call(suppliers, step_log="run-1")
                self.assertEqual(_payload(step_served).get("log"), "tail" * 10)

                def tracker(query, **filters):
                    return store.list(query)

                research_search(tracker, {"name": "search_issues",
                                          "arguments": json.dumps({"query": "tail",
                                                                   "then_answer": True})})
                self.assertTrue(set(store.reads) <= {"issue", "gates_for", "list"},
                                store.reads)

    def test_tail_serves_the_transcript_activity_record_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": str(folder)}):
                log = new_step_log(folder, True)
                record(log, "tool.result", request="req", tool_call_id="call-1",
                       body={"output": "served-tail-check"})
                served = _call(self._suppliers(
                    str(folder),
                    {"run-1": {"step": "classify", "step_log": str(log)}}),
                    step_log="run-1")
                self.assertIn("tool.result", _payload(served).get("log") or "")


# ---------------------------------------------------------------------------
# Contract guards for the redesigned step_log form (criteria C4-step-log-tail,
# C5-input-and-path-guard, C7-read-only). Deliberately self-contained: the
# fixtures below use only interfaces that exist at the protection base, so this
# block applies to the reverted tree and every case reaches its own assertion
# there. The pre-redesign reader never serves a ledger-pinned transcript tail
# (it reads only this attempt's own log file, empty in these fixtures), so each
# case below is red at the protection base and green at head.


def _step_log_guard_payload(served):
    """The step_log payload whether the result nests it or serves an error flat."""
    if isinstance(served, dict) and isinstance(served.get("step_log"), dict):
        return served["step_log"]
    return served if isinstance(served, dict) else {}


def _step_log_guard_call(suppliers, **args):
    args.setdefault("then_answer", True)
    return read_issue_reader(suppliers, {"name": "read_issue",
                                         "arguments": json.dumps(args)})[0]


class _StepLogGuardStore:
    """Read-only store double: raises on any write the read_issue path must not take."""

    def __init__(self):
        self.reads = []

    def issue(self, issue_id):
        self.reads.append("issue")
        return {"id": ISSUE_ID, "title": "step_log guard", "status": "open",
                "labels": ["sofa:q-implement"], "type": "task", "description": "fixture"}

    def gates_for(self, issue_id):
        self.reads.append("gates_for")
        return []

    def update(self, *args, **kwargs):
        raise AssertionError("read_issue must not update")

    def create(self, *args, **kwargs):
        raise AssertionError("read_issue must not create")

    def close(self, *args, **kwargs):
        raise AssertionError("read_issue must not close")

    def project_step(self, *args, **kwargs):
        raise AssertionError("read_issue must not project")


class _StepLogGuardLedger:
    def __init__(self, rows):
        self.rows = rows

    def get(self, run):
        return self.rows[run]


class ReadIssueStepLogContractTests(unittest.TestCase):
    """One guard per step_log criterion, asserted directly with no readiness probe."""

    def _guard_read(self, root, pins, store=None):
        import os
        from unittest import mock
        attempt = root / "attempt.log"
        attempt.write_text("", encoding="utf-8")
        ledger = _StepLogGuardLedger({run: {"pin": json.dumps(pin), "state": "done"}
                                      for run, pin in pins.items()})
        item = {"id": ISSUE_ID,
                "metadata": {"sofa": {"step_runs": [{"run": run} for run in pins]}}}
        with mock.patch.dict(os.environ, {"SOFA_STEP_LOG_DIR": str(root)}):
            suppliers = issue_detail_suppliers(store or _StepLogGuardStore(),
                                               ledger, item, "run-1", str(attempt))
            return _step_log_guard_call(suppliers, step_log="run-1")

    def test_step_log_tail_serves_the_pinned_6000_char_tail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "step-run-1.jsonl"
            path.write_text("H" * 4000 + "T" * 6000, encoding="utf-8")
            served = self._guard_read(root, {"run-1": {"step": "classify",
                                                       "step_log": str(path)}})
            payload = _step_log_guard_payload(served)
            self.assertEqual(payload.get("run"), "run-1")
            self.assertEqual(payload.get("step"), "classify")
            # 10000 characters written, last 6000 served: the dropped head is reported.
            self.assertEqual(payload.get("log"), "T" * 6000)
            self.assertTrue(payload.get("truncated"))

    def test_step_log_argument_carrying_a_separator_or_over_256_chars_is_refused(self):
        touched = []

        def supplier(run_id):
            touched.append(run_id)
            return None

        for argument in ("sofa-../x", "r" * 300, "run-1/../run-2"):
            with self.assertRaises(Refused):
                read_issue_reader({"step_log": supplier},
                                  {"name": "read_issue",
                                   "arguments": json.dumps({"step_log": argument,
                                                            "then_answer": True})})
        self.assertEqual(touched, [])

    def test_read_issue_step_log_read_only_and_pinned_tail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "step-run-1.jsonl"
            path.write_text("tail" * 10, encoding="utf-8")
            served = self._guard_read(root, {"run-1": {"step": "classify",
                                                       "step_log": str(path)}},
                                      _StepLogGuardStore())
            payload = _step_log_guard_payload(served)
            # The double raises on any write, so reaching this assert pins the
            # read-only promise beside the served transcript tail.
            self.assertEqual(payload.get("log"), "tail" * 10)

    def test_activity_record_writes_the_transcript_the_tail_serves(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            from sofa.activity import new_step_log, record
            log = new_step_log(root, True)
            record(log, "tool.result", request="req", tool_call_id="call-1",
                   body={"output": "served-tail-check"})
            served = self._guard_read(root, {"run-1": {"step": "classify",
                                                       "step_log": str(log)}})
            self.assertIn("tool.result", _step_log_guard_payload(served).get("log") or "")


if __name__ == "__main__":
    unittest.main()
