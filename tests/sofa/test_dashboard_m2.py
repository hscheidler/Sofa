"""M2 dashboard control surface, operator notes and formatting guards."""

from __future__ import annotations

import copy
import http.client
import json
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from diwan import Refused
from sofa import dashboard, decisions, planning, project
from sofa.dashboard_control import ControlSurface
from sofa.implement import Worker
from sofa.runner import operator_boundary_note


def _start_server(snapshot, control=None, token=None):
    server = dashboard.make_server(snapshot, None, control=control, csrf_token=token)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def _request(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return response.status, response.headers, response.read()
    finally:
        conn.close()


def _post_json(port, payload, token, origin=None, content_type="application/json"):
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": content_type, "X-Sofa-Control-Token": token}
    if origin is not None:
        headers["Origin"] = origin
    return _request(port, "POST", "/api/control", body=body, headers=headers)


def _snapshot(**overrides):
    base = {
        "project": "chufu",
        "issues": 1,
        "queues": {"ready": 1},
        "steps": {"implement": 1},
        "controller": "controller running",
        "ledger": {"spend": 4.0, "done": 2, "failed": 1, "retries": 3, "failures": {}},
        "items": [
            {"id": "sofa-hidden-id", "title": "Visible item", "status": "in_progress",
             "type": "defect", "priority": "2", "queue": "ready", "step": "implement",
             "waiting": False},
        ],
        "recent": [
            {"id": "run-hidden", "item": "sofa-hidden-id", "title": "Visible item",
             "state": "done", "step": "implement", "timestamp": "2026-12-20T00:00:00Z"},
        ],
        "decisions": [
            {"title": "Visible decision", "gate": "gate-hidden", "question": "Proceed?",
             "owner": "operator", "deadline": "2026-12-21T00:00:00Z", "revisit": ""},
        ],
    }
    base.update(overrides)
    return base


class FakeControl:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def _call(self, name, *args):
        self.calls.append((name, args))
        if self.error is not None:
            raise self.error
        return {"delegated": name}

    def pause(self, reason):
        return self._call("pause", reason)

    def resume(self, reason, actor):
        return self._call("resume", reason, actor)

    def stop(self, reason):
        return self._call("stop", reason)

    def restart(self, reason):
        return self._call("restart", reason)

    def decide(self, gate, decision, actor, answer):
        return self._call("decide", gate, decision, actor, answer)

    def guidance(self, item, text, actor):
        return self._call("guidance", item, text, actor)

    def retrospective(self, item, reason, human, actor):
        return self._call("retrospective", item, reason, human, actor)

    def create_issue(self, title, description, actor="operator"):
        return self._call("create_issue", title, description, actor)


class ControlRouteTests(unittest.TestCase):
    def test_method_and_security_contract(self):
        control = FakeControl()
        server, thread = _start_server(_snapshot(), control, token="test-token")
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            status, headers, _body = _request(port, "GET", "/api/control")
            self.assertEqual(status, 405)
            self.assertEqual(headers.get("Allow"), "POST")
            status, headers, _body = _request(port, "POST", "/api/snapshot", b"{}",
                                              {"Content-Type": "application/json"})
            self.assertEqual(status, 405)
            self.assertEqual(headers.get("Allow"), "GET")
            status, _headers, _body = _request(port, "GET", "/not-a-route")
            self.assertEqual(status, 404)

            body = json.dumps({"action": "pause", "reason": "stop"}).encode()
            status, _headers, _body = _request(
                port, "POST", "/api/control", body=body,
                headers={"Content-Type": "application/json"})
            self.assertEqual(status, 403)
            status, _headers, _body = _post_json(
                port, {"action": "pause", "reason": "stop"}, "test-token",
                origin="http://evil.example")
            self.assertEqual(status, 403)
            status, _headers, _body = _post_json(
                port, {"action": "pause", "reason": "stop"}, "test-token", origin=origin,
                content_type="text/plain")
            self.assertEqual(status, 415)
            self.assertEqual(control.calls, [])

            for payload in (
                {"reason": "missing action"},
                {"action": "unknown", "reason": "no such action"},
                {"action": "pause"},
                {"action": "create-issue", "title": "Missing body"},
                {"action": "create-issue", "description": "Missing title"},
            ):
                status, _headers, body = _post_json(port, payload, "test-token", origin=origin)
                self.assertEqual(status, 400, payload)
                self.assertFalse(json.loads(body)["ok"])
            self.assertEqual(control.calls, [])

            status, _headers, body = _post_json(
                port, {"action": "pause", "reason": "stop new work"}, "test-token", origin=origin)
            self.assertEqual(status, 200)
            payload = json.loads(body)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["action"], "pause")
            self.assertEqual(payload["state"], {"delegated": "pause"})
            self.assertEqual(control.calls, [("pause", ("stop new work",))])
        finally:
            _stop_server(server, thread)

    def test_control_route_delegates_every_action_and_accepts_html_forms(self):
        control = FakeControl()
        server, thread = _start_server(_snapshot(), control, token="test-token")
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            payloads = [
                {"action": "pause", "reason": "operator"},
                {"action": "resume", "reason": "continue", "actor": "alice"},
                {"action": "stop", "reason": "maintenance"},
                {"action": "restart", "reason": "deploy"},
                {"action": "decide", "gate": "gate-1", "decision": "approved",
                 "actor": "owner", "answer": "go"},
                {"action": "guidance", "item": "sofa-1", "reason": "keep scope tight",
                 "actor": "alice"},
                {"action": "retrospective", "item": "sofa-1", "reason": "review the run",
                 "human": "we learned this", "actor": "alice"},
                {"action": "create-issue", "title": "New issue", "description": "Details",
                 "actor": "alice"},
            ]
            for payload in payloads:
                status, _headers, body = _post_json(port, payload, "test-token", origin=origin)
                self.assertEqual(status, 200, payload)
                self.assertTrue(json.loads(body)["ok"])
            self.assertEqual(
                [call[0] for call in control.calls],
                ["pause", "resume", "stop", "restart", "decide", "guidance", "retrospective",
                 "create_issue"],
            )
            self.assertEqual(control.calls[4][1], ("gate-1", "approved", "owner", "go"))
            self.assertEqual(control.calls[5][1], ("sofa-1", "keep scope tight", "alice"))
            self.assertEqual(control.calls[6][1], ("sofa-1", "review the run", "we learned this", "alice"))
            self.assertEqual(control.calls[7][1], ("New issue", "Details", "alice"))

            form = urlencode({"action": "pause", "reason": "form pause", "token": "test-token"})
            status, headers, _body = _request(
                port, "POST", "/api/control", body=form.encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": origin,
                         "Referer": f"{origin}/status"})
            self.assertEqual(status, 303)
            self.assertEqual(headers.get("Location"), "/status")
            self.assertEqual(control.calls[-1], ("pause", ("form pause",)))

            issue_form = urlencode({"action": "create-issue", "title": " Form issue ",
                                    "description": " Form body\n", "token": "test-token"})
            status, headers, _body = _request(
                port, "POST", "/api/control", body=issue_form.encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": origin,
                         "Referer": f"{origin}/in-progress"})
            self.assertEqual(status, 303)
            self.assertEqual(headers.get("Location"), "/in-progress")
            self.assertEqual(control.calls[-1], ("create_issue", ("Form issue", "Form body", "operator")))

            bad_form = urlencode({"action": "pause", "reason": "x", "token": "wrong"})
            status, _headers, _body = _request(
                port, "POST", "/api/control", body=bad_form.encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": origin})
            self.assertEqual(status, 403)
        finally:
            _stop_server(server, thread)

    def test_delegate_refusal_is_returned_once_not_retried(self):
        control = FakeControl(error=Refused("unreconciled request"))
        server, thread = _start_server(_snapshot(), control, token="test-token")
        try:
            port = server.server_address[1]
            status, _headers, body = _post_json(
                port, {"action": "resume", "reason": "continue"}, "test-token")
            self.assertEqual(status, 400)
            payload = json.loads(body)
            self.assertFalse(payload["ok"])
            self.assertIn("unreconciled request", payload["error"])
            self.assertEqual(len(control.calls), 1)
        finally:
            _stop_server(server, thread)


class FakeLedger:
    def __init__(self, paused=None):
        self.paused = paused
        self.pause_calls = []
        self.resume_calls = []

    def pause(self, reason, provider_reset_at=None):
        self.pause_calls.append(reason)
        self.paused = reason

    def paused_reason(self):
        return self.paused

    def resume(self, *, operator=None, new_period=False):
        self.resume_calls.append(operator)
        self.paused = None


class ControlSurfaceTests(unittest.TestCase):
    def test_pause_marks_operator_pause_and_resume_lifts_only_that_pause(self):
        ledger = FakeLedger()
        surface = ControlSurface("/repo", ledger_factory=lambda: ledger)
        self.assertEqual(surface.pause("stop new work"), {"paused": "operator pause: stop new work"})
        self.assertEqual(ledger.pause_calls, ["operator pause: stop new work"])
        ledger.paused = "budget-exhausted"
        with self.assertRaises(Refused):
            surface.resume("continue")
        self.assertEqual(ledger.resume_calls, [])
        ledger.paused = "operator pause: stop new work"
        self.assertEqual(surface.resume("continue", "alice"), {"paused": None})
        self.assertEqual(ledger.resume_calls, ["alice: continue"])

    def test_stop_restart_decide_guidance_and_retrospective_delegate(self):
        calls = []

        class FakeController:
            @staticmethod
            def blocked_state(current):
                return "shutdown in progress" if isinstance(current, dict) and current.get("state") == "draining" else None

        with mock.patch("sofa.controller.blocked_state", FakeController.blocked_state):
            surface = ControlSurface(
                "/repo",
                request=lambda repo, action: calls.append(("request", repo, action)) or {"state": "running"},
                stop_controller=lambda repo, current, force=False: calls.append(("stop", repo, current, force)) or {"state": "stopped"},
                launch=lambda repo, env, profile, step_logs, log, progress: calls.append(("launch", repo, profile)) or {"pid": 7},
            )
            self.assertEqual(surface.stop("reason"), {"state": "stopped"})
            self.assertEqual(surface.restart("reason"), {"pid": 7})
            self.assertEqual([c[0] for c in calls], ["request", "stop", "request", "stop", "launch"])

        @contextmanager
        def serving(repo, env):
            yield object()

        seen = []
        surface = ControlSurface(
            "/repo",
            serving=serving,
            decide=lambda *args: seen.append(("decide", args)) or {"state": "approved"},
            record_guidance=lambda *args: seen.append(("guidance", args)) or {"text": "saved"},
            request_retrospective=lambda *args: seen.append(("retro", args)) or {"reason": "saved"},
        )
        item = {"id": "sofa-1", "type": "gate",
                "metadata": {"sofa": {"waiter": "sofa-wait"}}}
        fake_store = mock.Mock()
        fake_store.issue.return_value = item

        @contextmanager
        def store_ctx():
            yield fake_store

        with mock.patch.object(surface, "_store", side_effect=lambda: store_ctx()):
            self.assertEqual(surface.decide("sofa-1", "approved", "owner", "go"),
                             {"state": "approved"})
            self.assertEqual(surface.guidance("sofa-1", "note", "alice"), {"text": "saved"})
            self.assertEqual(surface.retrospective("sofa-1", "why", "human", "alice"),
                             {"reason": "saved"})
        self.assertEqual(seen[0][0], "decide")
        self.assertEqual(seen[0][1][1:], ("sofa-wait", "sofa-1", "approved", "owner", "go"))
        self.assertEqual(seen[1][0], "guidance")
        self.assertEqual(seen[1][1][1:], ("sofa-1", "note", "alice"))
        self.assertEqual(seen[2][0], "retro")
        self.assertEqual(seen[2][1][1:], ("sofa-1", "why", "human", "alice"))

    def test_create_issue_delegates_to_file_issue_with_trimmed_fields(self):
        calls = []

        def file_issue(repo, env, title, description):
            calls.append((repo, env, title, description))
            return {"id": "sofa-new", "title": title, "reused": False}

        surface = ControlSurface("/repo", {"PATH": "/bin"}, file_issue=file_issue)
        self.assertEqual(surface.create_issue(" New title ", " Body\n", "alice"),
                         {"id": "sofa-new", "title": "New title", "reused": False})
        self.assertEqual(calls, [(Path("/repo"), {"PATH": "/bin"}, "New title", "Body")])
        with self.assertRaisesRegex(Refused, "missing text: title"):
            surface.create_issue(" ", "body")
        with self.assertRaisesRegex(Refused, "missing text: description"):
            surface.create_issue("title", "\n")
        self.assertEqual(len(calls), 1)
        with mock.patch("sofa.project.file_issue", return_value={"id": "sofa-default"}) as filed:
            self.assertEqual(ControlSurface("/repo").create_issue("Title", "Body"),
                             {"id": "sofa-default"})
            filed.assert_called_once_with(Path("/repo"), {}, "Title", "Body")


class FakeNoteStore:
    def __init__(self, workspace, item):
        self.workspace = workspace
        self.items = {item["id"]: copy.deepcopy(item)}
        self.updates = []

    def issue(self, item_id):
        return copy.deepcopy(self.items[item_id])

    def update(self, item_id, *, metadata=None, **kwargs):
        self.updates.append((item_id, copy.deepcopy(metadata)))
        self.items[item_id]["metadata"] = copy.deepcopy(metadata)
        return self.items[item_id]


class OperatorNoteTests(unittest.TestCase):
    def test_recorded_notes_are_delivered_only_in_step_prompts(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            store = FakeNoteStore(Path(tmp), {
                "id": "sofa-1", "status": "open", "metadata": {"sofa": {}}})
            guidance = decisions.record_operator_guidance(store, "sofa-1", "keep the API stable", "alice")
            self.assertEqual(guidance["text"], "keep the API stable")
            retro = decisions.request_operator_retrospective(
                store, "sofa-1", "review this run", "we lost time", "alice")
            self.assertEqual(retro["reason"], "review this run")
            sofa = store.items["sofa-1"]["metadata"]["sofa"]
            self.assertIn("operator_guidance", sofa)
            self.assertIn("operator_retrospective", sofa)
            note = operator_boundary_note(sofa)
            self.assertIn("keep the API stable", note)
            self.assertIn("review this run", note)
            self.assertIn("we lost time", note)
            self.assertEqual(operator_boundary_note({}), "")
            self.assertIn("operator_guidance", planning.RUNNER_OWNED)
            self.assertIn("operator_retrospective", planning.RUNNER_OWNED)
            public = planning.planning_input(sofa)
            self.assertNotIn("operator_guidance", public)
            self.assertNotIn("operator_retrospective", public)

    def test_worker_context_carries_operator_notes(self):
        worker = Worker.__new__(Worker)
        worker.git = lambda tree, *args: "abc" if args[:2] == ("rev-parse", "HEAD") else ""
        worker.diff_base = lambda tree, base, head: base
        task = {"id": "sofa-1", "title": "T", "description": "D"}
        m = {"impl": {"base": "base"}, "done_criteria": [], "touchpoints": [],
             "operator_guidance": [{"text": "guide"}],
             "operator_retrospective": {"reason": "retro", "human": "human"}}
        context = worker.context(task, m, "custom-step", "/tree")
        self.assertEqual(context["operator_guidance"], m["operator_guidance"])
        self.assertEqual(context["operator_retrospective"], m["operator_retrospective"])


class FormattingAndTableTests(unittest.TestCase):
    def test_number_and_currency_formatting(self):
        self.assertEqual(dashboard._format_count(1480), "1,480")
        self.assertEqual(dashboard._format_count(1234567), "1,234,567")
        self.assertEqual(dashboard._format_currency(4), "$4.00")
        self.assertEqual(dashboard._format_currency(1234.5), "$1,234.50")
        self.assertEqual(dashboard._format_currency(77.654208348), "$77.6542")
        self.assertEqual(dashboard._format_currency(-1234.5), "-$1,234.50")

    def test_tables_format_numbers_align_them_and_show_titles_not_ids(self):
        snapshot = _snapshot(
            issues=1480,
            ledger={"spend": 1234567.89, "done": 1234, "failed": 12, "retries": 1234567,
                    "failures": {}},
        )
        html = dashboard._html(snapshot, "status", csrf_token="tok").decode("utf-8")
        self.assertIn("work items (all statuses): 1,480", html)
        self.assertIn("$1,234,567.89", html)
        self.assertIn('<td class="num">1,234</td>', html)
        self.assertIn("Visible item", html)
        self.assertNotIn("run-hidden", html)
        self.assertNotIn("sofa-hidden-id", html)

        open_snapshot = _snapshot(items=[dict(snapshot["items"][0], status="open")])
        items_html = dashboard._html(open_snapshot, "inputs", {}, csrf_token="tok").decode("utf-8")
        self.assertIn(">title", items_html)
        self.assertIn("sort-link", items_html)
        self.assertNotIn("<th>id</th>", items_html)
        self.assertNotIn("<td>sofa-hidden-id</td>", items_html)

        inbox_html = dashboard._html(snapshot, "inbox", csrf_token="tok").decode("utf-8")
        self.assertIn("Visible decision", inbox_html)
        self.assertIn("Approve", inbox_html)
        self.assertNotIn("<td>gate-hidden</td>", inbox_html)
        self.assertNotIn("<th>id</th>", inbox_html)

        progress_html = dashboard._html(snapshot, "in-progress", csrf_token="tok").decode("utf-8")
        self.assertNotIn("<th>id</th>", progress_html)
        self.assertIn("Visible item", progress_html)
        self.assertIn("Add guidance", progress_html)
        self.assertIn("Request retrospective", progress_html)

    def test_currency_precision_uses_four_digits_when_subcent_cost_needs_it(self):
        snapshot = _snapshot(ledger={"spend": 0.123456, "done": 0, "failed": 0,
                                     "retries": 0, "failures": {}})
        html = dashboard._html(snapshot, "status").decode("utf-8")
        self.assertIn("$0.1235", html)


class CliWiringTests(unittest.TestCase):
    def test_dashboard_cli_passes_control_surface_to_serve(self):
        import io
        with mock.patch("sofa.project.project_root", return_value=Path("/repo")), \
                mock.patch("sofa.project.dashboard_context",
                           return_value=({"name": "sofa"}, Path("/ledger.db"), Path("/logs"))), \
                mock.patch("sofa.dashboard.serve") as serve, \
                mock.patch("sys.argv", ["sofa", "dashboard", "--port", "0", "/repo"]), \
                mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(project.main(), 0)
            control = serve.call_args.kwargs.get("control")
            self.assertIsInstance(control, ControlSurface)
            self.assertTrue(callable(serve.call_args.kwargs.get("restart")))


if __name__ == "__main__":
    unittest.main()
