"""M3 dashboard guards: charts, metrics, experiments, alarms, settings and Copilot bridge."""

from __future__ import annotations

import http.client
import json
import re
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa import dashboard, dashboard_m3, report
from sofa.dashboard_agent import DashboardAgent, OpenCodeRunner


def _start_server(snapshot, control=None, agent=None, token="test-token"):
    server = dashboard.make_server(snapshot, None, control=control, agent=agent, csrf_token=token)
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


def _snapshot(**overrides):
    base = {
        "project": "sofa",
        "issues": 3,
        "queues": {"ready": 2, "ops": 1},
        "steps": {"implement": 2, "merge": 1},
        "controller": "controller running",
        "ledger": {"spend": 12.5, "done": 43, "failed": 2, "retries": 3, "failures": {}},
        "items": [
            {"id": "sofa-1", "title": "First item", "status": "open", "type": "defect",
             "priority": "1", "queue": "ready", "step": "implement", "waiting": False},
            {"id": "sofa-2", "title": "Second item", "status": "in_progress", "type": "chore",
             "priority": "2", "queue": "ops", "step": "implement", "waiting": True},
        ],
        "recent": [{"id": "run-1", "item": "sofa-1", "title": "First item", "state": "done",
                    "step": "implement", "timestamp": "2026-12-20 01:00:00"}],
        "series": [
            {"day": "2026-12-19", "done": 3, "failed": 1, "runs": 4, "requests": 4,
             "tokens": 100, "cost_usd": 1.25},
            {"day": "2026-12-20", "done": 5, "failed": 0, "runs": 5, "requests": 6,
             "tokens": 200, "cost_usd": 2.5},
        ],
        "events": [{"at": "2026-12-20 01:00:00", "date": "2026-12-20", "kind": "alarm",
                    "detail": "budget low"}],
        "cost_by_provider": [
            {"provider": "strata", "model": "deepseek", "requests": 8, "tokens": 1000,
             "cost_usd": 3.75},
        ],
        "ledger_steps": [
            {"step": "implement", "done": 5, "failed": 1, "runs": 6, "tokens": 1000,
             "cost_usd": 3.75},
        ],
        "ledger_items": [
            {"item": "sofa-1", "title": "First item", "done": 5, "failed": 1, "runs": 6,
             "tokens": 1000, "cost_usd": 3.75},
        ],
        "budget": {"provider": {"remaining_usd": 20.0, "limit_usd": 50.0, "spend_usd": 30.0},
                   "pool": {"soft_usd": 40.0, "hard_usd": 50.0, "paused": None, "period": 1},
                   "forecast": {"burn_per_day": 4.0, "remaining_usd": 20.0, "runway_days": 5.0,
                                "source": "provider"}},
        "alarms": {"items": [{"title": "Provider budget low", "severity": "major",
                              "kind": "provider_budget", "key": "openrouter", "occurrences": 3,
                              "first_seen": "2026-12-19T00:00:00+00:00",
                              "last_seen": "2026-12-20T00:00:00+00:00",
                              "silenced_until": "", "state": "open"}],
                   "open": 1, "silenced": 0,
                   "counts": {"critical": 0, "major": 1, "minor": 0, "trivial": 0}},
        "experiments": [{
            "name": "demo", "file": ".sofa/experiments/demo.json", "status": "stopped",
            "kind": "fixture", "stop_reason": "backlog-complete",
            "started_at": "2026-12-19T00:00:00+00:00",
            "observed_at": "2026-12-20T00:00:00+00:00", "elapsed_seconds": 86400,
            "offered": 4, "accepted_merges": 2, "unfinished": 0, "parked": 0,
            "usage": {"pico_usd": 2_500_000_000_000, "input_tokens": 120, "output_tokens": 30,
                      "iterations": 4},
            "pool": {"soft": 40_000_000_000_000, "hard": 50_000_000_000_000, "paused": None},
            "available_pico_usd": 30_000_000_000_000, "reserved_pico_usd": 0,
            "quality": {"reviewed_rounds": 2, "rejected_rounds": 1, "started_tasks": 4,
                        "corrected_tasks": 1, "accepted_denominator": 2,
                        "recorded_defects": 0, "recorded_reverts": 0,
                        "fewer_than_two_merges": False,
                        "interpretation": "Inconclusive for sustained quality."},
            "error": "",
        }],
        "settings": {
            "project_config": {"workflow": "sofa-native.json",
                               "models": {"planner": "deepseek"}},
            "paths": {"ledger": "/repo/.sofa/ledger.db", "logs": "/repo/.sofa/logs",
                      "repo": "/repo"},
            "provider_budget": {"remaining_usd": 20.0},
            "budgets": {"provider": {"remaining_usd": 20.0, "limit_usd": 50.0, "spend_usd": 30.0},
                        "pool": {"soft_usd": 40.0, "hard_usd": 50.0, "paused": None},
                        "forecast": {"burn_per_day": 4.0, "remaining_usd": 20.0,
                                     "runway_days": 5.0}},
            "providers": [{"provider": "strata", "model": "deepseek", "requests": 8,
                           "tokens": 1000, "cost_usd": 3.75}],
        },
        "metrics": {"priorities": {"1": 1, "2": 1}, "types": {"defect": 1, "chore": 1},
                    "statuses": {"open": 1, "in_progress": 1},
                    "queues": {"ready": 1, "ops": 1}, "steps": {"implement": 2},
                    "waiting": 1, "in_progress": 1, "throughput_per_day": 4.0,
                    "waste": {"failed": 2, "retries": 3}},
        "quality": {"completed": 14, "last_component": "runner", "last_at": "2026-12-20T04:41:00Z",
                    "last_status": "completed", "filed": 21, "reused": 67, "leads": 0},
    }
    base.update(overrides)
    return base


class LedgerMetricsTests(unittest.TestCase):
    def _ledger(self, path):
        conn = sqlite3.connect(path)
        try:
            conn.executescript("""
                CREATE TABLE pool(soft INTEGER,hard INTEGER,period INTEGER,paused TEXT,reset_at INTEGER);
                CREATE TABLE runs(id TEXT PRIMARY KEY, item TEXT, family TEXT, step TEXT, pin TEXT,
                    period INTEGER, ceiling INTEGER, tokens INTEGER, iterations INTEGER, state TEXT,
                    trace TEXT, output TEXT, report TEXT, timestamp TEXT, error TEXT,
                    error_class TEXT, progress INTEGER);
                CREATE TABLE requests(id TEXT PRIMARY KEY, run TEXT, route TEXT, max_input INTEGER,
                    max_output INTEGER, state TEXT, receipt TEXT, actual TEXT, input INTEGER,
                    output INTEGER, cost INTEGER);
                CREATE TABLE events(at TEXT DEFAULT CURRENT_TIMESTAMP, kind TEXT, detail TEXT);
            """)
            now = datetime_now()
            conn.execute("INSERT INTO pool VALUES(?,?,1,NULL,NULL)", (10 * 10**12, 20 * 10**12))
            conn.execute("INSERT INTO runs VALUES(?,?,?,?,? ,1,0,10,1,?,?, '', '', ?, '', '', 0)",
                         ("r1", "sofa-1", "sofa-1", "implement", "{}", "done", "t1", now))
            conn.execute("INSERT INTO runs VALUES(?,?,?,?,? ,1,0,10,1,?,?, '', '', ?, '', '', 0)",
                         ("r2", "sofa-2", "sofa-2", "protect-tests", "{}", "failed", "t2", now))
            conn.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         ("q1", "r1", '{"provider":"strata","model":"one"}', 10, 10, "settled",
                          "rc", "", 4, 2, 1_000_000_000_000))
            conn.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         ("q2", "r1", '{"provider":"strata","model":"one"}', 10, 10, "settled",
                          "rd", "", 3, 1, 500_000_000_000))
            conn.execute("INSERT INTO events(kind, detail) VALUES('alarm', 'budget low')")
            conn.commit()
        finally:
            conn.close()

    def test_metrics_reads_series_attribution_events_and_pool(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            self._ledger(path)
            data = report.ledger_dashboard(path)
            self.assertEqual(data["error"], "")
            today = data["series"][-1]
            self.assertEqual(today["done"], 1)
            self.assertEqual(today["failed"], 1)
            self.assertAlmostEqual(today["cost_usd"], 1.5)
            self.assertIn("protect-tests", {row["step"] for row in data["steps"]})
            self.assertEqual(next(row for row in data["steps"] if row["step"] == "implement")["cost_usd"], 1.5)
            self.assertEqual(next(row for row in data["items"] if row["item"] == "sofa-1")["done"], 1)
            self.assertEqual(data["providers"][0]["model"], "one")
            self.assertEqual(data["events"][0]["kind"], "alarm")
            self.assertAlmostEqual(data["pool"]["hard_usd"], 20.0)
            self.assertGreater(data["burn_per_day"], 0)

    def test_absent_and_corrupt_ledgers_degrade_to_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.db"
            self.assertEqual(report.ledger_dashboard(missing)["series"], [])
            bad = Path(tmp) / "bad.db"
            bad.write_bytes(b"not a database")
            self.assertEqual(report.ledger_dashboard(bad)["items"], [])


def datetime_now():
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ProjectionTests(unittest.TestCase):
    def test_experiment_checkpoints_use_shared_summarizer_and_report_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            folder = repo / ".sofa" / "experiments"
            folder.mkdir(parents=True)
            point = {
                "manifest": {"kind": "fixture", "offered": ["src"], "limits": {}, "base": "base",
                             "todo_sha256": "digest"},
                "started_at": "2026-01-01T00:00:00+00:00",
                "observed_at": "2026-01-01T01:00:00+00:00",
                "supervised_seconds": 3600, "peak_wip": 1, "peak_open_deliveries": 0, "ref": "base",
                "items": {"src": {"status": "closed", "step": "closed", "reason": None,
                                  "children": [], "head": None}},
                "pool": {"soft": 10, "hard": 20, "spent": 0, "paused": None, "period": 1},
                "holds": {}, "problems": [], "runs": [], "requests": [], "deliveries": [],
                "prepared_deliveries": [], "active_event": None, "corrections": [],
                "repeated_checks": [],
            }
            (folder / "demo.json").write_text(json.dumps(point), encoding="utf-8")
            (folder / "broken.json").write_text("{broken", encoding="utf-8")
            rows = dashboard_m3.collect_experiments(repo)
            by_name = {row["name"]: row for row in rows}
            self.assertEqual(by_name["demo"]["stop_reason"], "backlog-complete")
            self.assertTrue(by_name["broken"]["error"])
            self.assertEqual(dashboard_m3.collect_experiments(None), [])

    def test_alarm_projection_counts_severity_and_silence(self):
        issues = [
            {"id": "sofa-a", "title": "Bad budget", "status": "open", "labels": ["sofa:alarm"],
             "metadata": {"sofa": {"alarm": {"severity": "critical", "kind": "budget", "key": "k",
                                             "occurrences": 2, "last_seen": "2026-12-20T00:00:00+00:00",
                                             "silenced_until": "2099-01-01T00:00:00+00:00"}}}},
            {"id": "sofa-b", "title": "Flaky step", "status": "open", "labels": [],
             "metadata": {"sofa": {"alarm": {"severity": "minor", "kind": "stall", "key": "s",
                                             "last_seen": "2026-12-20T01:00:00+00:00"}}}},
        ]
        alarms = dashboard_m3.collect_alarms(issues)
        self.assertEqual(alarms["open"], 1)
        self.assertEqual(alarms["silenced"], 1)
        self.assertEqual(alarms["counts"]["critical"], 0)
        self.assertEqual(alarms["counts"]["minor"], 1)
        self.assertEqual(alarms["items"][0]["title"], "Flaky step")

    def test_build_extras_projects_metrics_settings_budget_and_quality(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa" / "quality").mkdir(parents=True)
            (repo / ".sofa" / "project.json").write_text(json.dumps({
                "workflow": "sofa-native.json", "models": {"planner": "deepseek"},
                "secret_token": "never-show"}), encoding="utf-8")
            (repo / ".sofa" / "quality" / "review-state.json").write_text(json.dumps({
                "daily": {"completed": {"runner": {"done": True}},
                          "last_run": {"component": "runner", "at": "2026-12-20T04:41:00Z",
                                       "status": "completed", "filed": ["a"], "reused": ["b"],
                                       "leads": 0}}}), encoding="utf-8")
            metrics = {
                "series": [{"day": "2026-12-20", "done": 2, "failed": 1, "runs": 3,
                            "requests": 3, "tokens": 10, "cost_usd": 4.0}],
                "events": [{"date": "2026-12-20", "kind": "alarm", "at": "2026-12-20 01:00:00"}],
                "steps": [{"step": "implement", "done": 2, "failed": 1, "runs": 3,
                           "tokens": 10, "cost_usd": 4.0}],
                "items": [{"item": "sofa-1", "done": 2, "failed": 1, "runs": 3,
                           "tokens": 10, "cost_usd": 4.0}],
                "providers": [{"provider": "strata", "model": "deepseek", "requests": 3,
                               "tokens": 10, "cost_usd": 4.0}],
                "pool": {"soft_usd": 40.0, "hard_usd": 50.0, "paused": None, "period": 1},
                "burn_per_day": 4.0, "error": "",
            }
            issues = [
                {"id": "sofa-1", "title": "First item", "status": "open", "type": "defect",
                 "priority": 1, "labels": ["sofa:q-ready"], "created_at": "2026-12-19T00:00:00+00:00",
                 "metadata": {"sofa": {"alarm": {"severity": "major", "kind": "budget",
                                                 "key": "k", "occurrences": 1}}}},
            ]
            items = [{"id": "sofa-1", "title": "First item", "status": "open", "type": "defect",
                      "priority": "1", "queue": "ready", "step": "implement", "waiting": False}]
            with mock.patch("sofa.report.ledger_dashboard", return_value=metrics), \
                    mock.patch("sofa.provider_budget.cached",
                               return_value={"remaining_usd": 8.0, "limit_usd": 50.0,
                                             "spend_usd": 42.0}):
                extras = dashboard_m3.build_extras(
                    issues=issues, items=items, ledger_path="ledger.db", repo=repo,
                    project={"name": "sofa"}, logs=repo / ".sofa" / "logs",
                    ledger_figures={"spend": 10.0, "done": 2, "failed": 1, "retries": 3})
            self.assertEqual(extras["budget"]["forecast"]["remaining_usd"], 8.0)
            self.assertEqual(extras["budget"]["forecast"]["runway_days"], 2.0)
            self.assertEqual(extras["quality"]["completed"], 1)
            self.assertEqual(extras["metrics"]["in_progress"], 0)
            self.assertEqual(extras["ledger_items"][0]["title"], "First item")
            self.assertNotIn("secret_token", extras["settings"]["project_config"])
            self.assertEqual(extras["alarms"]["open"], 1)


class M3HtmlTests(unittest.TestCase):
    def _partial_json(self, html, chart_id):
        match = re.search(r'<script type="application/json" id="chart-data-' + re.escape(chart_id)
                          + r'">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match, chart_id)
        return json.loads(match.group(1))

    def test_status_page_is_themed_charts_sidebar_and_alarms(self):
        html = dashboard._html(_snapshot(), "status", csrf_token="tok").decode("utf-8")
        self.assertIn('/assets/dashboard.css', html)
        self.assertIn('/assets/chart.umd.min.js', html)
        self.assertIn('/assets/dashboard.js', html)
        self.assertIn('id="agent-panel"', html)
        self.assertIn('data-chart="spend-series"', html)
        self.assertIn('data-chart="provider-spend"', html)
        self.assertIn("Provider budget low", html)
        self.assertIn("Open alarms", html)
        self.assertNotIn("<script>", html)
        config = self._partial_json(html, "spend-series")
        self.assertEqual(config["type"], "line")
        self.assertEqual(config["data"]["labels"], ["2026-12-19", "2026-12-20"])
        self.assertTrue(config["overlays"]["goalLines"])
        self.assertEqual(config["overlays"]["events"][0]["kind"], "alarm")
        self.assertIsNone(self._partial_json(html, "spend-series").get("overlays", {}).get("bad"))

    def test_completed_settings_and_experiments_pages_render_m3_panels(self):
        snapshot = _snapshot()
        completed = dashboard._html(snapshot, "completed", csrf_token="tok").decode("utf-8")
        self.assertIn('data-chart="spend-series"', completed)
        self.assertIn('data-chart="provider-spend"', completed)
        self.assertIn('data-chart="step-cost"', completed)
        settings = dashboard._html(snapshot, "settings", csrf_token="tok").decode("utf-8")
        self.assertIn("Provider remaining", settings)
        self.assertIn("$20.00", settings)
        self.assertIn("sofa-native.json", settings)
        self.assertIn("provider", settings)
        experiments = dashboard._html(snapshot, "experiments", csrf_token="tok").decode("utf-8")
        self.assertIn("demo", experiments)
        self.assertIn("Accepted merges", experiments)
        self.assertIn("2", experiments)
        self.assertIn("$2.50", experiments)
        empty = dashboard._html({"project": "sofa"}, "experiments", csrf_token="tok").decode("utf-8")
        self.assertIn("No experiment checkpoints found", empty)

    def test_chart_json_escapes_untrusted_markup(self):
        snapshot = _snapshot(queues={"</script><script>alert(1)</script>": 2})
        html = dashboard._html(snapshot, "inputs", csrf_token="tok").decode("utf-8")
        self.assertIn("\\u003c/script\\u003e", html)
        self.assertNotIn("</script><script>alert(1)", html)


class AssetAndAgentHttpTests(unittest.TestCase):
    def test_asset_routes_serve_local_assets_and_refuse_traversal(self):
        server, thread = _start_server({"project": "sofa"})
        try:
            port = server.server_address[1]
            status, headers, body = _request(port, "GET", "/assets/dashboard.css")
            self.assertEqual(status, 200)
            self.assertIn("text/css", headers.get("Content-Type"))
            self.assertIn(b"--accent", body)
            status, headers, body = _request(port, "GET", "/assets/chart.umd.min.js")
            self.assertEqual(status, 200)
            self.assertIn("javascript", headers.get("Content-Type"))
            self.assertGreater(len(body), 10000)
            status, _headers, _body = _request(port, "GET", "/assets/dashboard.js")
            self.assertEqual(status, 200)
            for path in ("/assets/missing.js", "/assets/../dashboard.py", "/assets/%2e%2e/dashboard.py"):
                status, _headers, _body = _request(port, "GET", path)
                self.assertEqual(status, 404, path)
        finally:
            _stop_server(server, thread)


class FakeControl:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail

    def pause(self, reason):
        self.calls.append(("pause", reason))
        if self.fail:
            raise self.fail
        return {"paused": "operator pause: " + reason}


class AgentTests(unittest.TestCase):
    def test_context_is_allow_listed_and_bounded(self):
        agent = DashboardAgent(runner=lambda prompt, context: "ok")
        context = agent.update_context({
            "tab": "status", "secret": "drop", "summary": "x" * 500,
            "filters": {"queue": "ready", "_private": "drop"},
            "selected": {"title": "T", "_internal": "drop"},
        })
        self.assertEqual(context["tab"], "status")
        self.assertEqual(len(context["summary"]), 300)
        self.assertNotIn("secret", context)
        self.assertNotIn("_private", context["filters"])
        self.assertNotIn("_internal", context["selected"])

    def test_message_proposal_requires_confirmation_and_streams_events(self):
        control = FakeControl()
        replies = [
            'I can pause dispatch.\nPROPOSE {"action":"pause","payload":{"reason":"agent asks"},'
            '"summary":"Pause dispatch"}',
            "Second answer",
        ]

        def runner(prompt, context):
            return replies.pop(0)

        agent = DashboardAgent(control=control, runner=runner)
        subscriber = agent.subscribe()
        agent.update_context({"tab": "status"})
        agent.send("please pause")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            state = agent.state()
            if not state["busy"] and any(p["status"] == "pending" for p in state["proposals"]):
                break
            time.sleep(0.01)
        state = agent.state()
        self.assertEqual(len(state["messages"]), 2)
        self.assertNotIn("PROPOSE", state["messages"][-1]["text"])
        proposal = state["proposals"][0]
        self.assertEqual(proposal["action"], "pause")
        self.assertEqual(proposal["status"], "pending")
        self.assertEqual(control.calls, [])
        self.assertTrue(agent.confirm(proposal["id"], False)["ok"])
        self.assertEqual(control.calls, [])
        self.assertEqual(agent.state()["proposals"][0]["status"], "rejected")

        agent.send("again")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if not agent.state()["busy"] and len(agent.state()["messages"]) >= 4:
                break
            time.sleep(0.01)
        proposal = agent.state()["proposals"][0]
        # The first proposal is rejected, so create a fresh pending proposal through a new reply.
        self.assertEqual(proposal["status"], "rejected")
        events = []
        while not subscriber.empty():
            events.append(subscriber.get_nowait())
        kinds = [event["type"] for event in events]
        self.assertIn("message", kinds)
        self.assertIn("proposal", kinds)

    def test_confirmed_proposal_delegates_and_failure_is_reported(self):
        control = FakeControl()
        agent = DashboardAgent(control=control, runner=lambda prompt, context: {
            "reply": "Paused request", "proposal": {"action": "pause",
                                                    "payload": {"reason": "from copilot"},
                                                    "summary": "Pause"}})
        agent.send("pause it")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not agent.state()["proposals"]:
            time.sleep(0.01)
        proposal = agent.state()["proposals"][0]
        result = agent.confirm(proposal["id"], True)
        self.assertTrue(result["ok"])
        self.assertEqual(control.calls, [("pause", "from copilot")])
        self.assertEqual(agent.state()["proposals"][0]["status"], "confirmed")

        failing = DashboardAgent(control=FakeControl(fail=Refused("nope")),
                                 runner=lambda prompt, context: {
                                     "reply": "try", "proposal": {"action": "pause",
                                                                  "payload": {"reason": "x"}}})
        failing.send("try")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not failing.state()["proposals"]:
            time.sleep(0.01)
        result = failing.confirm(failing.state()["proposals"][0]["id"], True)
        self.assertFalse(result["ok"])
        self.assertEqual(failing.state()["proposals"][0]["status"], "failed")

    def test_opencode_runner_reports_missing_binary(self):
        with mock.patch("sofa.dashboard_agent.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "not installed"):
                OpenCodeRunner(Path.cwd())("hello", {})

    def test_agent_http_routes_and_sse_stream(self):
        control = FakeControl()
        agent = DashboardAgent(control=control, runner=lambda prompt, context: {
            "reply": "Hello operator", "proposal": {"action": "pause",
                                                    "payload": {"reason": "http"},
                                                    "summary": "HTTP pause"}})
        server, thread = _start_server(_snapshot(), control=control, agent=agent,
                                       token="agent-token")
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            status, _headers, body = _request(port, "GET", "/api/agent/state")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["session"], "ses_dashboard")
            status, _headers, _body = _request(
                port, "POST", "/api/agent/context", body=b"{}",
                headers={"Content-Type": "application/json"})
            self.assertEqual(status, 403)
            headers = {"Content-Type": "application/json", "X-Sofa-Control-Token": "agent-token",
                       "Origin": origin}
            status, _headers, body = _request(
                port, "POST", "/api/agent/context",
                body=json.dumps({"tab": "status", "secret": "no"}).encode(), headers=headers)
            self.assertEqual(status, 200)
            self.assertNotIn("secret", json.loads(body)["context"])
            status, _headers, body = _request(
                port, "POST", "/api/agent/message",
                body=json.dumps({"text": "hello"}).encode(), headers=headers)
            self.assertEqual(status, 200)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                status, _headers, body = _request(port, "GET", "/api/agent/state")
                state = json.loads(body)
                if state["proposals"]:
                    break
                time.sleep(0.02)
            proposal = state["proposals"][0]
            status, _headers, body = _request(
                port, "POST", "/api/agent/confirm",
                body=json.dumps({"id": proposal["id"], "confirm": True}).encode(), headers=headers)
            self.assertEqual(status, 200)
            self.assertEqual(control.calls, [("pause", "http")])

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("GET", "/api/agent/events")
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn("text/event-stream", response.getheader("Content-Type", ""))
                chunk = response.read1(1024) if hasattr(response, "read1") else response.fp.read1(1024)
                self.assertIn(b"event: state", chunk)
            finally:
                conn.close()
        finally:
            _stop_server(server, thread)
            agent.stop()


if __name__ == "__main__":
    unittest.main()
