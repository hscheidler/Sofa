"""M3 dashboard guards: charts, metrics, experiments, alarms, settings and Assistant bridge."""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from diwan import Ledger, Refused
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
             "tokens": 100, "cost_usd": 1.25,
             "models": {"deepseek/deepseek-v4.1-flash-1017": 1.0, "z-ai/glm-5.3-flash": 0.25},
             "steps": {"implement": {"deepseek/deepseek-v4.1-flash-1017": 1.0},
                       "review": {"z-ai/glm-5.3-flash": 0.25}}},
            {"day": "2026-12-20", "done": 5, "failed": 0, "runs": 5, "requests": 6,
             "tokens": 200, "cost_usd": 2.5,
             "models": {"deepseek/deepseek-v4.1-flash-1017": 1.5, "z-ai/glm-5.3-flash": 1.0},
             "steps": {"implement": {"deepseek/deepseek-v4.1-flash-1017": 1.5},
                       "review": {"z-ai/glm-5.3-flash": 1.0}}},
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
            self.assertAlmostEqual(today["models"]["one"], 1.5)
            self.assertAlmostEqual(today["steps"]["implement"]["one"], 1.5)

    def test_provider_spend_is_limited_to_current_month(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            self._ledger(path)
            conn = sqlite3.connect(path)
            try:
                conn.execute("INSERT INTO runs VALUES(?,?,?,?,? ,1,0,10,1,?,?, '', '', ?, '', '', 0)",
                             ("r-old", "sofa-old", "sofa-old", "implement", "{}", "done",
                              "t-old", "2020-01-15 00:00:00"))
                conn.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                             ("q-old", "r-old", '{"provider":"openrouter","model":"old"}', 10, 10,
                              "settled", "rc", "", 1, 1, 9 * 10**12))
                conn.commit()
            finally:
                conn.close()
            data = report.ledger_dashboard(path)
        self.assertNotIn("old", {row["model"] for row in data["providers"]})
        self.assertNotIn("old", data["series"][-1]["models"])

    def test_provider_spend_prefers_recorded_provider_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            self._ledger(path)
            conn = sqlite3.connect(path)
            try:
                conn.execute("ALTER TABLE requests ADD COLUMN reported_cost INTEGER")
                conn.execute("UPDATE requests SET reported_cost=? WHERE id=?", (500_000_000_000, "q1"))
                conn.execute("UPDATE requests SET reported_cost=? WHERE id=?", (2_500_000_000_000, "q2"))
                conn.commit()
            finally:
                conn.close()
            data = report.ledger_dashboard(path)
        rows = {row["model"]: row for row in data["providers"]}
        self.assertAlmostEqual(rows["one"]["cost_usd"], 3.0)
        self.assertEqual(rows["one"]["requests"], 2)

    def test_absent_and_corrupt_ledgers_degrade_to_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.db"
            self.assertEqual(report.ledger_dashboard(missing)["series"], [])
            bad = Path(tmp) / "bad.db"
            bad.write_bytes(b"not a database")
            self.assertEqual(report.ledger_dashboard(bad)["items"], [])

    def test_chart_dates_use_the_requested_local_timezone(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from sofa import dashboard_m3
        self.assertEqual(report._local_day("2026-12-24 01:00:00", "America/Los_Angeles"),
                         "2026-12-23")
        today = datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
        intake = dashboard_m3._intake_series([], "America/Los_Angeles")
        self.assertEqual(intake["days"][-1], today)
        self.assertEqual(str(report._display_zone("Not/AZone")), "UTC")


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

    def test_runtime_health_and_ledger_alarm_events_populate_alarms_widget_and_header(self):
        ledger_metrics = {
            "series": [], "steps": [], "items": [],
            "events": [{"at": "2026-12-23 22:12:06", "date": "2026-12-23", "kind": "alarm",
                        "detail": "provider configuration: HTTP 404"}],
            "providers": [], "pool": {"paused": "provider configuration: HTTP 404"},
            "burn_per_day": 0.0, "error": "",
        }
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            cleared_metrics = {**ledger_metrics, "pool": {"paused": None}}
            with mock.patch("sofa.report.ledger_dashboard",
                            side_effect=[ledger_metrics, cleared_metrics]), \
                    mock.patch("sofa.provider_budget.cached", return_value=None):
                extras = dashboard_m3.build_extras(
                    issues=[], items=[], ledger_path="ledger.db", repo=repo,
                    project={"name": "sofa"}, logs=repo / "logs",
                    ledger_figures={"spend": 0, "done": 0, "failed": 0, "retries": 0},
                    health={"planner": {"ok": False, "error": "inspect planning ledger: HTTP 404"}})
                cleared = dashboard_m3.build_extras(
                    issues=[], items=[], ledger_path="ledger.db", repo=repo,
                    project={"name": "sofa"}, logs=repo / "logs",
                    ledger_figures={"spend": 0, "done": 0, "failed": 0, "retries": 0},
                    health={"planner": {"ok": True}})
        self.assertGreaterEqual(extras["alarms"]["open"], 2)
        titles = " ".join(row["title"] for row in extras["alarms"]["items"])
        self.assertIn("provider configuration", titles)
        self.assertIn("planner", titles)
        self.assertEqual(cleared["alarms"]["open"], 0)
        self.assertEqual(cleared["alarms"]["items"], [])
        snapshot = _snapshot(alarms=extras["alarms"], controller="controller running",
                             health={"planner": {"ok": False, "error": "HTTP 404"}})
        html = dashboard._html(snapshot, "status", csrf_token="tok").decode("utf-8")
        self.assertIn("status-chip unreachable", html)
        self.assertIn("component(s) unhealthy", html)
        self.assertIn("provider configuration", html)
        self.assertNotIn("No alarm records in the store.", html)
        transient = _snapshot(controller="controller running",
                              health={"planner": {"ok": False, "error": "gateway rate limit 429, retry later"}})
        transient_html = dashboard._html(transient, "status", csrf_token="tok").decode("utf-8")
        self.assertIn("status-chip warning", transient_html)
        held_only = _snapshot(controller="controller running",
                              health={"interrupted_or_failed": {"ok": False, "error": "held"}})
        held_html = dashboard._html(held_only, "status", csrf_token="tok").decode("utf-8")
        self.assertIn('status-chip running"', held_html)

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
        self.assertIn('id="agent-working"', html)
        self.assertIn('id="agent-send"', html)
        self.assertIn('id="agent-reset"', html)
        self.assertIn('Working on your prompt', html)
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

    def test_sidebar_includes_new_issue_card_below_assistant(self):
        html = dashboard._html(_snapshot(), "status", csrf_token="tok").decode("utf-8")
        self.assertEqual(html.count('id="new-issue-card"'), 1)
        self.assertLess(html.index('id="agent-panel"'), html.index('id="new-issue-card"'))
        self.assertLess(html.index("</aside>"), html.index('id="new-issue-card"'))
        start = html.index('id="new-issue-card"')
        section = html[start:html.index("</section>", start)]
        self.assertIn('<form id="new-issue-form" class="new-issue-form" data-new-issue-form',
                      section)
        self.assertIn('method="post" action="/api/control"', section)
        self.assertIn('name="action" value="create-issue"', section)
        self.assertIn('name="token" value="tok"', section)
        self.assertIn('name="title"', section)
        self.assertIn('name="description"', section)
        self.assertIn(">New issue</h2>", section)
        self.assertIn(">Create issue</button>", section)
        root = Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
        css = (root / "dashboard.css").read_text(encoding="utf-8")
        self.assertIn(".sidebar-column", css)
        self.assertIn(".new-issue-form", css)
        script = (root / "dashboard.js").read_text(encoding="utf-8")
        for needle in ("initNewIssueForm", 'action: "create-issue"', "data-new-issue-form",
                       "data-new-issue-status"):
            self.assertIn(needle, script)

    def test_completed_settings_and_experiments_pages_render_m3_panels(self):
        snapshot = _snapshot()
        completed = dashboard._html(snapshot, "completed", csrf_token="tok").decode("utf-8")
        self.assertIn('data-chart="spend-series"', completed)
        self.assertIn('data-chart="provider-spend"', completed)
        self.assertIn('data-chart="step-cost"', completed)
        settings = dashboard._html(snapshot, "settings", csrf_token="tok").decode("utf-8")
        self.assertIn("Provider remaining", settings)
        self.assertIn("$20.00", settings)
        self.assertNotIn("Project configuration", settings)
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

    def test_assistant_usage_is_recorded_in_the_ledger_provider_spend(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            ledger = Ledger.create(path, 10, 20)
            try:
                recorded = ledger.record_assistant_turn(
                    "ses_dashboard", "openrouter", "deepseek/deepseek-v4.1-flash-1214",
                    [{"receipt": "assistant:ses_dashboard:msg_1",
                      "tokens": {"input": 1200, "output": 300}, "cost_usd": 0.0012}])
                self.assertEqual(recorded, ["assistant:ses_dashboard:msg_1"])
                again = ledger.record_assistant_turn(
                    "ses_dashboard", "openrouter", "deepseek/deepseek-v4.1-flash-1214",
                    [{"receipt": "assistant:ses_dashboard:msg_1",
                      "tokens": {"input": 1200, "output": 300}, "cost_usd": 0.0012}])
                self.assertEqual(again, [])
            finally:
                ledger.close()
            data = report.ledger_dashboard(path)
            row = next(row for row in data["providers"]
                       if row["model"] == "deepseek/deepseek-v4.1-flash-1214")
            self.assertEqual((row["provider"], row["requests"], row["tokens"]),
                             ("openrouter", 1, 1500))
            self.assertAlmostEqual(row["cost_usd"], 0.0012)

    def test_opencode_runner_extracts_and_records_step_finish_usage(self):
        raw = "\n".join([
            json.dumps({"type": "text", "part": {"text": "hello"}}),
            json.dumps({"type": "step_finish", "part": {
                "type": "step-finish", "messageID": "msg_1", "reason": "stop",
                "cost": 0.0012, "tokens": {"input": 1200, "output": 300}}}),
        ])
        usages = OpenCodeRunner._usage_events(raw, "ses_dashboard")
        self.assertEqual(usages, [{"receipt": "assistant:ses_dashboard:msg_1",
                                   "tokens": {"input": 1200, "output": 300},
                                   "cost_usd": 0.0012}])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            ledger = Ledger.create(path, 10, 20)
            ledger.close()
            runner = OpenCodeRunner("/repo", model="openrouter/deepseek/deepseek-v4.1-flash-1214",
                                    ledger_path=path)
            runner._route = {"provider": "openrouter", "model": "deepseek/deepseek-v4.1-flash-1214",
                             "upstream": "deepseek/deepseek-v4.1-flash-1214",
                             "input_rate": 3.4e-08, "output_rate": 6e-07}
            runner._record_usage(raw)
            data = report.ledger_dashboard(path)
            row = next(row for row in data["providers"]
                       if row["model"] == "deepseek/deepseek-v4.1-flash-1214")
            self.assertEqual((row["provider"], row["requests"], row["tokens"]),
                             ("openrouter", 1, 1500))
            self.assertAlmostEqual(row["cost_usd"], 0.0012)

    def test_dashboard_agent_passes_its_ledger_path_to_the_default_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            agent = DashboardAgent(repo=tmp, ledger_path=path)
            self.assertEqual(agent.runner.ledger_path, path)

    def test_agent_accepts_long_prompt_and_refuses_over_the_utf8_byte_limit(self):
        from sofa import dashboard_agent
        self.assertGreaterEqual(dashboard_agent.MAX_TEXT, 64_000)
        agent = DashboardAgent(runner=lambda prompt, context: "ok")
        with self.assertRaisesRegex(ValueError, "message text is too long"):
            agent.send("x" * (dashboard_agent.MAX_TEXT + 1))
        with self.assertRaisesRegex(ValueError, "message text is too long"):
            agent.send("é" * (dashboard_agent.MAX_TEXT // 2 + 1))
        self.assertFalse(agent.state()["busy"])
        self.assertTrue(agent.send("x" * 5000)["ok"])
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and agent.state()["busy"]:
            time.sleep(0.01)
        self.assertFalse(agent.state()["busy"])
        agent.stop()

    def test_agent_busy_status_is_emitted_and_second_prompt_is_refused(self):
        entered = threading.Event()
        release = threading.Event()

        def runner(prompt, context):
            entered.set()
            release.wait(2)
            return "done"

        agent = DashboardAgent(runner=runner)
        subscriber = agent.subscribe()
        agent.send("first")
        self.assertTrue(entered.wait(1))
        events = []
        while not subscriber.empty():
            events.append(subscriber.get_nowait())
        self.assertTrue(any(e["type"] == "status" and e["data"].get("busy") is True for e in events))
        self.assertTrue(agent.state()["busy"])
        with self.assertRaisesRegex(Refused, "already busy"):
            agent.send("second")
        release.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and agent.state()["busy"]:
            time.sleep(0.01)
        self.assertFalse(agent.state()["busy"])
        agent.stop()

    def test_agent_sidebar_has_working_indicator_and_busy_send_button(self):
        html = dashboard._html(_snapshot(), "status", csrf_token="tok").decode("utf-8")
        self.assertIn('id="agent-working"', html)
        self.assertIn('role="status"', html)
        self.assertIn('id="agent-send"', html)
        root = Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
        script = (root / "dashboard.js").read_text(encoding="utf-8")
        css = (root / "dashboard.css").read_text(encoding="utf-8")
        for needle in ("function setBusy", "sendButton.disabled = busy",
                       'sendButton.setAttribute("aria-busy"', "working.hidden = !busy",
                       'if (busy) return;', "state.busy", "data.busy",
                       "agent-reset", "/api/agent/reset", "renderReset", 'kind === "reset"'):
            self.assertIn(needle, script)
        for needle in (".agent-working", ".agent-working .spinner", "@keyframes agent-spin",
                       'button.agent-send[aria-busy="true"]::before'):
            self.assertIn(needle, css)

    def test_layout_fills_viewport_and_gives_assistant_more_width(self):
        css = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
               / "dashboard.css").read_text(encoding="utf-8")
        self.assertNotIn("max-width: 1680px", css)
        self.assertIn("grid-template-columns: minmax(0, 1fr) clamp(430px, 38vw, 820px);", css)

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
                                                    "payload": {"reason": "from assistant"},
                                                    "summary": "Pause"}})
        agent.send("pause it")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not agent.state()["proposals"]:
            time.sleep(0.01)
        proposal = agent.state()["proposals"][0]
        result = agent.confirm(proposal["id"], True)
        self.assertTrue(result["ok"])
        self.assertEqual(control.calls, [("pause", "from assistant")])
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

    def test_reset_clears_conversation_and_switches_session(self):
        class Runner:
            def __init__(self):
                self.session = "ses_dashboard"
                self.stopped = 0

            def __call__(self, prompt, context):
                return {"reply": "Hello", "proposal": {"action": "pause",
                                                       "payload": {"reason": "x"}}}

            def reset_session(self, session=None):
                self.stopped += 1
                self.session = session or "ses_fallback"
                return self.session

        runner = Runner()
        agent = DashboardAgent(runner=runner)
        subscriber = agent.subscribe()
        agent.update_context({"tab": "status"})
        agent.send("hello")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not agent.state()["proposals"]:
            time.sleep(0.01)
        self.assertEqual(len(agent.state()["messages"]), 2)
        old_session = agent.state()["session"]
        state = agent.reset()
        self.assertNotEqual(state["session"], old_session)
        self.assertTrue(state["session"].startswith("ses_"))
        self.assertEqual(state["messages"], [])
        self.assertEqual(state["proposals"], [])
        self.assertEqual(state["context"], {})
        self.assertEqual(runner.stopped, 1)
        self.assertEqual(runner.session, state["session"])
        events = []
        while not subscriber.empty():
            events.append(subscriber.get_nowait())
        self.assertTrue(any(event["type"] == "reset" for event in events))

    def test_reset_discards_an_in_flight_reply(self):
        entered = threading.Event()
        release = threading.Event()

        class Runner:
            session = "ses_dashboard"

            def __call__(self, prompt, context):
                entered.set()
                release.wait(2)
                return "stale answer"

            def reset_session(self, session=None):
                self.session = session
                return self.session

        runner = Runner()
        agent = DashboardAgent(runner=runner)
        agent.send("slow question")
        self.assertTrue(entered.wait(2))
        state = agent.reset()
        self.assertTrue(state["session"].startswith("ses_"))
        self.assertFalse(state["busy"])
        release.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and agent.state()["busy"]:
            time.sleep(0.01)
        self.assertEqual(agent.state()["session"], state["session"])
        self.assertEqual(agent.state()["messages"], [])
        self.assertEqual(agent.state()["proposals"], [])

    def test_reset_button_and_script_hook(self):
        html = dashboard._html(_snapshot(), "status", csrf_token="tok").decode("utf-8")
        self.assertIn('id="agent-reset"', html)
        script = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
                  / "dashboard.js").read_text(encoding="utf-8")
        for needle in ("agent-reset", "/api/agent/reset", "renderReset", 'kind === "reset"'):
            self.assertIn(needle, script)

    def test_agent_conversation_persists_across_dashboard_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "dashboard-agent.json"

            def wait_idle(agent):
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline and agent.state()["busy"]:
                    time.sleep(0.01)

            first = DashboardAgent(runner=lambda prompt, context: {
                "reply": "Persisted answer", "proposal": {"action": "pause",
                                                          "payload": {"reason": "persist"}}},
                state_path=state_path)
            first.update_context({"tab": "inbox", "path": "/inbox"})
            first.send("remember this")
            wait_idle(first)
            original_session = first.state()["session"]
            self.assertTrue(state_path.is_file())

            class Runner:
                session = "ses_new_process_default"

                def __call__(self, prompt, context):
                    return "continued"

            second_runner = Runner()
            second = DashboardAgent(runner=second_runner, state_path=state_path)
            restored = second.state()
            self.assertEqual(restored["session"], original_session)
            self.assertEqual(second_runner.session, original_session)
            self.assertEqual([m["text"] for m in restored["messages"]],
                             ["remember this", "Persisted answer"])
            self.assertEqual(restored["context"], {"tab": "inbox", "path": "/inbox"})
            self.assertEqual(len(restored["proposals"]), 1)
            second.send("continue")
            wait_idle(second)
            self.assertEqual(second.state()["messages"][-1]["text"], "continued")

            second.reset()
            third = DashboardAgent(runner=Runner(), state_path=state_path)
            self.assertEqual(third.state()["messages"], [])
            self.assertEqual(third.state()["proposals"], [])
            self.assertNotEqual(third.state()["session"], original_session)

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
        self.assertIn("assistant", agent._prompt("hello", {}).lower())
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
            old_session = state["session"]
            status, _headers, body = _request(
                port, "POST", "/api/agent/reset", body=b"{}", headers=headers)
            self.assertEqual(status, 200)
            reset_state = json.loads(body)["state"]
            self.assertNotEqual(reset_state["session"], old_session)
            self.assertEqual(reset_state["messages"], [])
            self.assertEqual(reset_state["proposals"], [])
            status, _headers, body = _request(port, "GET", "/api/agent/state")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["session"], reset_state["session"])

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


class FeedbackUiTests(unittest.TestCase):
    def test_filters_are_enumeration_dropdowns(self):
        html = dashboard._html(_snapshot(), "inputs", csrf_token="tok").decode("utf-8")
        for name in ("kind", "work_class", "queue", "step", "type", "priority"):
            self.assertIn(f'<select name="{name}">', html)
            self.assertNotIn(f'<input name="{name}"', html)
        self.assertNotIn('<select name="status">', html)
        self.assertIn('<option value="ready">ready</option>', html)
        self.assertIn('<option value="" selected>All</option>', html)

    def test_inputs_only_show_open_items_without_status_filter(self):
        items = [
            {"id": "open-1", "title": "Open input", "status": "open", "type": "defect",
             "priority": "1", "queue": "ready", "step": "implement", "waiting": False,
             "waiting_count": 0},
            {"id": "closed-1", "title": "Closed input", "status": "closed", "type": "defect",
             "priority": "1", "queue": "ready", "step": "implement", "waiting": False,
             "waiting_count": 0},
            {"id": "active-1", "title": "Active item", "status": "in_progress", "type": "task",
             "priority": "1", "queue": "ready", "step": "implement", "waiting": False,
             "waiting_count": 0},
        ]
        html = dashboard._html(_snapshot(items=items), "inputs",
                               {"status": ["closed"]}, csrf_token="tok").decode("utf-8")
        self.assertIn("Open input", html)
        self.assertNotIn("Closed input", html)
        self.assertNotIn("Active item", html)
        self.assertNotIn('name="status"', html)

    def test_scheduled_tasks_are_operations_not_unclassified(self):
        rows = dashboard._item_rows([
            {"id": "sched", "title": "Scheduled retrospective scan", "status": "open",
             "parent": None, "pause": None, "priority": 2, "labels": [],
             "metadata": {"sofa": {"origin": {"kind": "scheduled-review",
                                                "process": "self-improvement"}}}},
        ])
        self.assertEqual(rows[0]["work_class"], "operations")
        snapshot = _snapshot(items=[{**rows[0], "step": "scan-retrospectives"}])
        html = dashboard._html(snapshot, "inputs", {"work_class": ["operations"]},
                               csrf_token="tok").decode("utf-8")
        self.assertIn("Scheduled retrospective scan", html)

    def test_inputs_filters_unclassified_work_and_issue_kind(self):
        items = [
            {"id": "issue-1", "title": "Unclassified source issue", "status": "open",
             "type": "defect", "kind": "issue", "work_class": "unclassified", "priority": "2",
             "queue": "default", "step": "dedupe", "waiting": False, "waiting_count": 0},
            {"id": "task-1", "title": "Classified generated task", "status": "open",
             "type": "task", "kind": "task", "work_class": "defect", "priority": "2",
             "queue": "ready", "step": "protect-tests", "waiting": False, "waiting_count": 0},
        ]
        classified = dashboard._html(_snapshot(items=items), "inputs",
                                     {"work_class": ["unclassified"]}, csrf_token="tok").decode("utf-8")
        self.assertIn("Unclassified source issue", classified)
        self.assertNotIn("Classified generated task", classified)
        issues_only = dashboard._html(_snapshot(items=items), "inputs",
                                      {"kind": ["issue"]}, csrf_token="tok").decode("utf-8")
        self.assertIn("Unclassified source issue", issues_only)
        self.assertNotIn("Classified generated task", issues_only)
        self.assertIn('<option value="unclassified" selected>unclassified</option>', classified)
        self.assertIn('<option value="issue" selected>issue</option>', issues_only)
        derived = dashboard._item_rows([
            {"id": "issue-2", "title": "Source", "status": "open", "type": "defect",
             "priority": 2, "labels": [], "metadata": {"sofa": {"source": {"path": "x"}}}},
            {"id": "task-2", "title": "Child", "status": "open", "type": "task",
             "priority": 2, "labels": [], "metadata": {"sofa": {"parent": "issue-2",
                                                                "work_class": "enhancement"}}},
        ])
        by_id = {row["id"]: row for row in derived}
        self.assertEqual((by_id["issue-2"]["kind"], by_id["issue-2"]["work_class"]),
                         ("issue", "unclassified"))
        self.assertEqual((by_id["task-2"]["kind"], by_id["task-2"]["work_class"]),
                         ("task", "enhancement"))

    def test_top_bar_status_is_on_all_tabs_and_assistant_branding(self):
        server, thread = _start_server(_snapshot(controller="controller stopped"))
        try:
            port = server.server_address[1]
            for path in ("/", "/inputs", "/in-progress", "/completed", "/inbox",
                         "/experiments", "/settings"):
                status, _headers, body = _request(port, "GET", path)
                text = body.decode("utf-8")
                self.assertEqual(status, 200, path)
                self.assertIn("controller stopped", text, path)
                self.assertIn("status-chip", text, path)
                self.assertNotIn("Copilot", text, path)
                self.assertNotIn("data-agent-toggle", text, path)
                self.assertIn("Sofa Assistant", text)
        finally:
            _stop_server(server, thread)

    def test_inputs_waiting_column_counts_blocked_dependents(self):
        issues = [
            {"id": "sofa-prereq", "title": "Prerequisite task", "status": "open",
             "type": "task", "priority": 2, "labels": ["sofa:q-ready"], "links": []},
            {"id": "sofa-a", "title": "Dependent A", "status": "open", "type": "task",
             "priority": 2, "labels": ["sofa:q-ready"],
             "links": [{"type": "blocks", "target": "sofa-prereq"}]},
            {"id": "sofa-b", "title": "Dependent B", "status": "open", "type": "task",
             "priority": 2, "labels": ["sofa:q-ready"],
             "links": [{"type": "blocks", "target": "sofa-prereq"}]},
        ]
        counts = dashboard._blocked_counts(issues)
        rows = dashboard._item_rows(issues, counts)
        prereq = next(row for row in rows if row["id"] == "sofa-prereq")
        self.assertEqual(prereq["waiting_count"], 2)
        html = dashboard._html(_snapshot(items=rows), "inputs", csrf_token="tok").decode("utf-8")
        self.assertIn('<td class="num">2</td>', html)
        self.assertNotIn("<td>False</td>", html)

    def test_completed_work_shows_closing_reason_and_parent_task_progress(self):
        issues = [
            {"id": "sofa-parent", "title": "Parent feature", "status": "open", "type": "enhancement",
             "priority": 1, "labels": ["sofa:q-ready"], "links": []},
            {"id": "sofa-t1", "title": "Finished task", "status": "closed", "type": "task",
             "priority": 2, "labels": ["sofa:q-ready"],
             "metadata": {"sofa": {"parent": "sofa-parent"}},
             "close_reason": "Merged pull request #9", "closed_at": "2026-12-20T01:00:00Z"},
            {"id": "sofa-t2", "title": "Remaining task", "status": "open", "type": "task",
             "priority": 2, "labels": ["sofa:q-ready"],
             "metadata": {"sofa": {"parent": "sofa-parent"}}, "links": []},
            {"id": "sofa-t3", "title": "Second finished task", "status": "closed", "type": "task",
             "priority": 2, "labels": ["sofa:q-ready"],
             "metadata": {"sofa": {"parent": "sofa-parent"}}, "links": [],
             "close_reason": "Merged pull request #10", "closed_at": "2026-12-20T02:00:00Z"},
        ]
        completed = dashboard._completed_rows(issues)
        row = next(entry for entry in completed if entry["id"] == "sofa-t1")
        self.assertEqual(row["close_reason"], "Merged pull request #9")
        self.assertEqual(row["parent_title"], "Parent feature")
        self.assertEqual((row["tasks_completed"], row["tasks_total"], row["tasks_left"]), (2, 3, 1))
        self.assertEqual(row["hierarchy"], "task")
        html = dashboard._html(_snapshot(completed_rows=completed), "completed",
                               {"level": ["tasks"]}, csrf_token="tok").decode("utf-8")
        self.assertIn("Merged pull request #9", html)
        self.assertIn("Parent feature", html)
        self.assertIn("2/3 done, 1 left", html)
        for unwanted in ("<th>status</th>", "<th>queue</th>", "<th>waiting</th>",
                         "<th>step</th>", "<th>type</th>"):
            self.assertNotIn(unwanted, html)

    def test_inbox_card_summarises_situation_problem_question_and_recommendation(self):
        issues = [{
            "id": "sofa-decide", "title": "Deflake ledger tests", "status": "open",
            "description": "Observed: two tests race SQLite.\nExpected: deterministic barriers.\n"
                           "Evidence: thread pool race.\nSuggested change: use explicit outcome assertions.",
            "labels": ["sofa:waiting"],
            "metadata": {"sofa": {
                "next_step": "human-gate",
                "assessment": {"basis": "The concurrency race is unproven from source."},
                "decision": {
                    "id": "gate-hidden", "state": "waiting", "owner": "vscode",
                    "question": "Should whole-dict equality stay?",
                    "deadline": "2099-01-01T00:00:00+00:00", "resume": "classify-indirect",
                },
            }},
        }]
        rows = dashboard._decision_rows(issues)
        row = rows[0]
        self.assertEqual(row["situation"], "two tests race SQLite.")
        self.assertEqual(row["problem"], "deterministic barriers.")
        self.assertEqual(row["recommendation"], "use explicit outcome assertions.")
        self.assertEqual(row["recommendation_source"], "assessment")
        self.assertTrue(row["deadline_left"].endswith("days"))
        html = dashboard._html(_snapshot(decisions=rows), "inbox", csrf_token="tok").decode("utf-8")
        for text in ("Current situation", "Problem to solve", "Question", "Recommendation",
                     "Why:", "Should whole-dict equality stay?", "days left", "Approve", "Deny"):
            self.assertIn(text, html)
        self.assertNotIn('name="actor"', html)
        self.assertNotIn("<th>owner</th>", html)
        self.assertNotIn("No matching items", html)

    def test_referee_history_populates_inbox_recommendation(self):
        issues = [{
            "id": "sofa-r", "title": "Refereed task", "status": "open",
            "description": "Observed: guard loop.\nExpected: fix guard.",
            "metadata": {"sofa": {
                "next_step": "human-gate",
                "impl": {"referee_history": [{
                    "decision": "park", "instruction": "Ask the operator for scope approval.",
                    "root_cause": "The needed path is outside declared touchpoints."}]},
                "decision": {"id": "gate-r", "state": "waiting", "owner": "operator",
                             "question": "Approve the broader scope?",
                             "deadline": "2026-12-20T00:00:00+00:00"},
            }},
        }]
        row = dashboard._decision_rows(issues)[0]
        self.assertEqual(row["recommendation_source"], "referee")
        self.assertIn("Park for an operator decision", row["recommendation"])
        self.assertIn("outside declared touchpoints", row["recommendation_reason"])
        html = dashboard._html(_snapshot(decisions=[row]), "inbox", csrf_token="tok").decode("utf-8")
        self.assertIn(">Referee</span>", html)

    def test_status_controller_controls_start_stop_update_and_no_hero(self):
        stopped = dashboard._html(_snapshot(controller="controller stopped"), "status",
                                  csrf_token="tok").decode("utf-8")
        self.assertIn('name="action" value="start"', stopped)
        self.assertNotIn('name="action" value="stop"', stopped)
        self.assertIn('name="action" value="update"', stopped)
        self.assertIn("<h2>Controller controls</h2>", stopped)
        self.assertIn('class="controller-layout"', stopped)
        self.assertEqual(stopped.count('<div class="sub-card">'), 2)
        self.assertIn("<h3>Start / Stop</h3>", stopped)
        self.assertIn("<h3>Update</h3>", stopped)
        self.assertIn("restarts this dashboard", stopped)
        self.assertIn('name="action" value="restart-dashboard"', stopped)
        self.assertIn("this dashboard stays running", stopped)
        self.assertIn('<span class="field-label">Reason <span class="muted">(optional)</span></span>'
                      ' <input name="reason">', stopped)
        self.assertNotIn("<h2>Update</h2>", stopped)
        self.assertNotIn('name="action" value="pause"', stopped)
        self.assertNotIn('name="action" value="resume"', stopped)
        self.assertNotIn("Live operations", stopped)
        self.assertNotIn("Open inbox", stopped)
        running = dashboard._html(_snapshot(controller="controller running"), "status",
                                  csrf_token="tok").decode("utf-8")
        self.assertIn('name="action" value="stop"', running)
        self.assertIn('name="action" value="update"', running)
        self.assertIn("<h3>Update</h3>", running)
        self.assertIn('<div class="sub-card">', running)
        self.assertNotIn('name="action" value="start"', running)
        self.assertNotIn('name="action" value="pause"', running)
        self.assertNotIn('name="action" value="resume"', running)

    def test_control_route_supports_start_and_update_without_pause_resume_ui(self):
        class Controls:
            def __init__(self):
                self.calls = []

            def start(self, reason):
                self.calls.append(("start", reason))
                return {"state": "running"}

            def stop(self, reason):
                self.calls.append(("stop", reason))
                return {"state": "stopped"}

            def update(self, reason):
                self.calls.append(("update", reason))
                return {"state": "running", "deployed_revision": "abc"}

        controls = Controls()
        server, thread = _start_server(_snapshot(), control=controls, token="tok")
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            for action in ("start", "stop", "update", "restart-dashboard"):
                body = json.dumps({"action": action, "reason": "operator"}).encode()
                status, _headers, payload = _request(
                    port, "POST", "/api/control", body=body,
                    headers={"Content-Type": "application/json",
                             "X-Sofa-Control-Token": "tok", "Origin": origin})
                self.assertEqual(status, 200, payload)
            self.assertEqual([call[0] for call in controls.calls], ["start", "stop", "update"])
        finally:
            _stop_server(server, thread)

    def test_successful_update_requests_dashboard_shutdown_for_reexec(self):
        class Controls:
            def update(self, reason):
                return {"state": "running", "deployed_revision": "abc"}

        server = dashboard.make_server(_snapshot(), None, control=Controls(), csrf_token="tok",
                                       restart=lambda: None)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            status, _headers, body = _request(
                port, "POST", "/api/control",
                body=json.dumps({"action": "update"}).encode(),
                headers={"Content-Type": "application/json",
                         "X-Sofa-Control-Token": "tok", "Origin": origin})
            self.assertEqual(status, 200, body)
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
            self.assertTrue(server._restarting)
        finally:
            server.server_close()

    def test_update_form_buttons_submit_distinct_actions(self):
        html = dashboard._html(_snapshot(controller="controller running"), "status",
                               csrf_token="tok").decode("utf-8")
        start = html.index("<h3>Update</h3>")
        section = html[start:html.index("</section>", start)]
        self.assertIn('name="action" value="update"', section)
        self.assertIn('name="action" value="restart-dashboard"', section)
        self.assertEqual(section.count('name="action"'), 2)
        self.assertNotIn('<input type="hidden" name="action"', section)


class ControlUpdateTests(unittest.TestCase):
    def test_update_stops_deploys_installs_then_starts_and_decide_defaults_to_owner(self):
        from sofa.dashboard_control import ControlSurface

        calls = []

        class FakeController:
            @staticmethod
            def blocked_state(current):
                return None

        with mock.patch("sofa.controller.blocked_state", FakeController.blocked_state), \
                mock.patch("sofa.controller.request", return_value={"state": "running"}), \
                mock.patch("sofa.controller.stop_controller", side_effect=lambda *a, **k: calls.append("stop") or {"state": "stopped"}), \
                mock.patch("sofa.controller.launch", side_effect=lambda *a, **k: calls.append("launch") or {"pid": 5}):
            surface = ControlSurface(
                "/repo", request=lambda repo, action: calls.append("status") or {"state": "running"},
                stop_controller=lambda repo, current, force=False: calls.append("stop") or {"state": "stopped"},
                launch=lambda repo, env, profile, step_logs, log, progress: calls.append("launch") or {"pid": 5},
                deploy_latest=lambda repo: calls.append("deploy") or {"deployed_revision": "newrev"},
            )
            result = surface.update("refresh")
            self.assertEqual([call for call in calls if call != "status"],
                             ["stop", "deploy", "launch"])
            self.assertEqual(result["pid"], 5)
            self.assertEqual(result["deployed_revision"], "newrev")

        store = mock.Mock()
        store.issue.return_value = {
            "id": "sofa-w", "type": "gate",
            "metadata": {"sofa": {"waiter": "sofa-w",
                                  "decision": {"owner": "vscode", "id": "gate-w"}}},
        }
        waiter = {"id": "sofa-w", "metadata": {"sofa": {
            "decision": {"owner": "vscode", "id": "gate-w", "state": "waiting"}}}}
        store.issue.side_effect = lambda iid: store.issue.return_value if iid == "sofa-w" else waiter
        captured = {}

        @contextlib.contextmanager
        def serving(repo, env):
            yield store

        surface = ControlSurface(
            "/repo", serving=serving,
            decide=lambda *args: captured.setdefault("args", args) or {"state": "approved"},
        )
        surface.decide("sofa-w", "approved", "", "go")
        self.assertEqual(captured["args"][4], "vscode")


class DashboardRuntimeTests(unittest.TestCase):
    def test_stable_port_runtime_state_and_single_instance_claim(self):
        from sofa import dashboard_runtime, project
        self.assertEqual(dashboard_runtime.DEFAULT_PORT, 8787)
        parser = project.build_parser()
        args = parser.parse_args(["dashboard"])
        self.assertEqual(args.port, dashboard_runtime.DEFAULT_PORT)
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            with mock.patch("sofa.dashboard_runtime.state_path",
                            return_value=state_dir / "dashboard.json"), \
                    mock.patch("sofa.dashboard_runtime.lock_path",
                               return_value=state_dir / "dashboard.lock"):
                self.assertEqual(dashboard_runtime.status("/repo")["state"], "stopped")
                with dashboard_runtime.claim("/repo", 8787) as state_file:
                    dashboard_runtime.record_start(state_file, pid=os.getpid(), host="127.0.0.1",
                                                   port=8787, url="http://127.0.0.1:8787/")
                    status = dashboard_runtime.status("/repo")
                    self.assertEqual(status["state"], "running")
                    self.assertEqual(status["url"], "http://127.0.0.1:8787/")
                    with self.assertRaisesRegex(ValueError, "dashboard already running"):
                        with dashboard_runtime.claim("/repo", 8787):
                            pass
                dashboard_runtime.record_stop(state_file, os.getpid())
                self.assertEqual(dashboard_runtime.status("/repo")["state"], "stopped")

    def test_dashboard_serve_records_process_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "dashboard.json"
            class FakeServer:
                server_address = ("127.0.0.1", 34567)
                def serve_forever(self):
                    self.running = True
                    raise KeyboardInterrupt
                def server_close(self):
                    self.closed = True
            class FakeRuntime:
                @staticmethod
                def record_start(path, **fields):
                    Path(path).write_text(json.dumps(fields), encoding="utf-8")
                @staticmethod
                def record_stop(path, pid):
                    Path(path).unlink(missing_ok=True)
            with mock.patch.object(dashboard, "_DashboardServer", return_value=FakeServer()), \
                    mock.patch("sofa.dashboard_runtime.record_start", side_effect=FakeRuntime.record_start), \
                    mock.patch("sofa.dashboard_runtime.record_stop", side_effect=FakeRuntime.record_stop), \
                    mock.patch("sys.stdout", io.StringIO()):
                dashboard.serve({"project": "sofa"}, None, port=34567, state_path=state_file)
            self.assertFalse(state_file.exists())
            events = []
            class RestartingServer(FakeServer):
                _restarting = True
                def server_close(self):
                    events.append("close")
                    super().server_close()
            def restart():
                events.append("restart")
            with mock.patch.object(dashboard, "_DashboardServer", return_value=RestartingServer()), \
                    mock.patch("sofa.dashboard_runtime.record_start"), \
                    mock.patch("sofa.dashboard_runtime.record_stop", side_effect=lambda *a: events.append("state")), \
                    mock.patch("sys.stdout", io.StringIO()):
                dashboard.serve({"project": "sofa"}, None, port=34567, state_path=state_file,
                                restart=restart)
            self.assertEqual(events, ["close", "state", "restart"])


class FeedbackRoundTwoTests(unittest.TestCase):
    def test_sort_controls_show_current_order_and_list_defaults_to_execution_order(self):
        issues = [
            {"id": "sofa-late", "title": "Late task", "status": "open", "type": "task",
             "priority": 2, "created_at": "2026-12-20T02:00:00Z", "labels": ["sofa:q-ready"]},
            {"id": "sofa-early", "title": "Early task", "status": "open", "type": "task",
             "priority": 1, "created_at": "2026-12-20T03:00:00Z", "labels": ["sofa:q-ready"]},
            {"id": "sofa-old", "title": "Older low", "status": "open", "type": "task",
             "priority": 3, "created_at": "2026-12-18T03:00:00Z", "labels": ["sofa:q-ready"]},
        ]
        rows = dashboard._item_rows(issues, {}, dashboard._execution_ranks(issues))
        snapshot = _snapshot(items=rows)
        html = dashboard._html(snapshot, "inputs", csrf_token="tok").decode("utf-8")
        self.assertLess(html.index("Early task"), html.index("Late task"))
        self.assertLess(html.index("Late task"), html.index("Older low"))
        self.assertIn("sort=priority", html)
        self.assertIn('aria-sort="ascending"', html)
        sorted_html = dashboard._html(snapshot, "inputs", {"sort": ["title"], "order": ["desc"]},
                                     csrf_token="tok").decode("utf-8")
        self.assertLess(sorted_html.index("Older low"), sorted_html.index("Late task"))
        self.assertIn("order=asc&amp;sort=title", sorted_html)
        self.assertIn('aria-sort="descending"', sorted_html)

    def test_item_popup_payload_includes_details_links_history_and_comments(self):
        rows = [{"id": "sofa-1", "title": "Detailed item", "status": "closed", "type": "task",
                 "priority": "2", "queue": "ready", "step": "implement", "waiting": False,
                 "waiting_count": 0, "execution_order": 0, "description": "A full description",
                 "metadata": {"sofa": {"parent": "sofa-parent", "duplicate_of": "sofa-dup",
                                       "operator_guidance": [{"text": "keep this"}]}},
                 "notes": "first comment\nsecond comment", "history": [{"at": "t1", "event": "created"}],
                 "links": [{"type": "blocks", "target": "sofa-dep"}], "guidance": []}]
        server, thread = _start_server(_snapshot(items=rows))
        try:
            port = server.server_address[1]
            status, headers, body = _request(port, "GET", "/api/item/sofa-1")
            self.assertEqual(status, 200)
            self.assertIn("application/json", headers.get("Content-Type", ""))
            detail = json.loads(body)
            self.assertEqual(detail["title"], "Detailed item")
            self.assertEqual(detail["description"], "A full description")
            self.assertEqual(detail["notes"], ["first comment", "second comment"])
            self.assertEqual(detail["history"][0]["event"], "created")
            self.assertEqual(detail["metadata"]["sofa"]["parent"], "sofa-parent")
            self.assertEqual(detail["priority_label"], "2-normal")
            self.assertEqual({link["type"] for link in detail["links"]},
                             {"blocks", "parent-child", "duplicate"})
        finally:
            _stop_server(server, thread)

    def test_item_popup_lists_child_tasks_including_closed_ones(self):
        rows = [
            {"id": "sofa-parent", "title": "Parent issue", "status": "open", "type": "defect",
             "priority": "2", "queue": "ready", "step": "plan", "waiting": False,
             "metadata": {"sofa": {"planned_tasks": ["sofa-child-open", "sofa-child-done"]}},
             "links": []},
            {"id": "sofa-child-open", "title": "Open task", "status": "in_progress", "type": "task",
             "priority": "2", "queue": "ready", "step": "implement", "waiting": False,
             "metadata": {"sofa": {"parent": "sofa-parent"}}, "links": []},
            {"id": "sofa-child-done", "title": "Done task", "status": "closed", "type": "task",
             "priority": "1", "queue": "done", "step": "done", "waiting": False,
             "metadata": {"sofa": {"parent": "sofa-parent"}}, "links": []},
        ]
        server, thread = _start_server(_snapshot(items=rows))
        try:
            port = server.server_address[1]
            status, _headers, body = _request(port, "GET", "/api/item/sofa-parent")
            self.assertEqual(status, 200)
            detail = json.loads(body)
            children = {link["target"]: link for link in detail["links"] if link["type"] == "child"}
            self.assertEqual(set(children), {"sofa-child-open", "sofa-child-done"})
            self.assertEqual(children["sofa-child-open"]["status"], "in_progress")
            self.assertEqual(children["sofa-child-done"]["status"], "closed")
            self.assertEqual(children["sofa-child-done"]["title"], "Done task")
        finally:
            _stop_server(server, thread)

    def test_store_item_detail_finds_children_not_named_as_outgoing_links(self):
        parent = {"id": "sofa-parent", "title": "Parent issue", "status": "open", "type": "defect",
                  "priority": 2, "labels": [], "metadata": {"sofa": {"planned_tasks": ["sofa-child"]}}}
        child = {"id": "sofa-child", "title": "Child task", "status": "closed", "type": "task",
                 "priority": 1, "labels": [], "metadata": {"sofa": {"parent": "sofa-parent"}}}

        class Store:
            def issue(self, item_id):
                return {"sofa-parent": parent, "sofa-child": child}[item_id]

            def list(self):
                return [parent, child]

        detail = dashboard.item_detail_from_store(Store(), "sofa-parent")
        self.assertEqual([(link["type"], link["target"], link["status"])
                          for link in detail["links"]],
                         [("child", "sofa-child", "closed")])

    def test_in_progress_shows_workflow_execution_card(self):
        rows = [{"id": "sofa-1", "title": "Active work", "status": "in_progress", "type": "task",
                 "priority": "2", "queue": "ready", "step": "implement", "waiting": False,
                 "waiting_count": 0, "model": "deepseek/deepseek-v4.1-flash-1214",
                 "execution_order": 0}]
        activity = [{"step": "implement.implement", "model": "deepseek/deepseek-v4.1-flash-1214",
                     "executions": 42, "success_pct": 75.0, "p50": 12.3, "p90": 65.0, "p100": 120.0}]
        html = dashboard._html(_snapshot(items=rows, workflow_activity=activity),
                               "in-progress", csrf_token="tok").decode("utf-8")
        self.assertIn("data-workflow-activity", html)
        self.assertIn("Workflow execution", html)
        self.assertIn("backward transitions", html)
        self.assertIn("All time", html)
        self.assertIn("Last hour", html)
        self.assertIn("Last 24 hours", html)
        self.assertIn("Last week", html)
        self.assertIn('name="wtime"', html)
        self.assertIn("data-workflow-time-filter", html)
        self.assertIn("wsort=executions", html)
        self.assertIn("wsort=success_pct", html)
        self.assertIn("wsort=p100", html)
        self.assertIn("implement.implement", html)
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", html)
        self.assertIn("42", html)
        self.assertIn("75.0%", html)
        self.assertIn("12.3s", html)
        self.assertIn("1m 05s", html)
        self.assertIn("2m 00s", html)

    def test_workflow_activity_timeframe_selects_window_rows(self):
        rows = [{"id": "sofa-1", "title": "Active work", "status": "in_progress", "type": "task",
                 "priority": "2", "queue": "ready", "step": "implement", "waiting": False,
                 "waiting_count": 0, "model": "deepseek/deepseek-v4.1-flash-1214",
                 "execution_order": 0}]
        windows = {
            "": [{"step": "implement.implement", "model": "deepseek/deepseek-v4.1-flash-1214",
                  "executions": 99, "success_pct": 80.0, "p50": 10.0, "p90": 20.0, "p100": 30.0}],
            "1h": [{"step": "implement.check-build", "model": "deepseek/deepseek-v4.1-flash-1214",
                    "executions": 2, "success_pct": 50.0, "p50": 1.0, "p90": 2.0, "p100": 3.0}],
            "24h": [{"step": "implement.check-build", "model": "deepseek/deepseek-v4.1-flash-1214",
                     "executions": 7, "success_pct": 71.4, "p50": 1.5, "p90": 2.5, "p100": 3.5}],
            "7d": [{"step": "implement.check-build", "model": "deepseek/deepseek-v4.1-flash-1214",
                    "executions": 20, "success_pct": 75.0, "p50": 2.0, "p90": 3.0, "p100": 4.0}],
        }
        html = dashboard._html(_snapshot(items=rows, workflow_activity_windows=windows),
                               "in-progress", {"wtime": ["24h"]}, csrf_token="tok").decode("utf-8")
        self.assertIn('<option value="24h" selected>Last 24 hours</option>', html)
        self.assertIn("implement.check-build", html)
        self.assertNotIn('<td class="num">99</td>', html)

    def test_workflow_activity_aggregates_ledger_runs_by_step_and_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "ledger.db"
            con = sqlite3.connect(db_path)
            con.execute("CREATE TABLE runs(id TEXT, step TEXT, state TEXT, pin TEXT, timestamp TEXT, output TEXT)")
            start = datetime(2026, 12, 25, 1, 0, 0, tzinfo=timezone.utc)
            start_text = start.strftime("%Y-%m-%d %H:%M:%S")
            records = [
                ("r1", "implement", "done", "implement", "deepseek/deepseek-v4.1-flash-1214", 10.0, None),
                ("r2", "implement", "done", "implement", "deepseek/deepseek-v4.1-flash-1214", 20.0, None),
                ("r3", "implement", "failed", "implement", "deepseek/deepseek-v4.1-flash-1214", 100.0, None),
                ("r4", "referee", "done", "implement", "mistralai/mistral-5-flash", 5.0, None),
                ("r5", "adversarial-review", "done", "validate-and-merge", "mistralai/mistral-5-flash",
                 5.0, json.dumps({"verdict": "LGTM", "findings": []})),
                ("r6", "adversarial-review", "done", "validate-and-merge", "mistralai/mistral-5-flash",
                 5.0, json.dumps({"verdict": "LGTM", "findings": [{"status": "open"}]})),
            ]
            for rid, step, state, process, model, duration, output in records:
                log = root / (rid + ".jsonl")
                log.write_text("{}", encoding="utf-8")
                os.utime(log, (start.timestamp() + duration, start.timestamp() + duration))
                pin = {"process": process, "routes": [{"model": model}], "step_log": str(log)}
                con.execute("INSERT INTO runs VALUES(?,?,?,?,?,?)",
                            (rid, step, state, json.dumps(pin), start_text, output))
            con.commit()
            con.close()
            dashboard._WORKFLOW_ACTIVITY_CACHE.clear()
            try:
                rows = dashboard._workflow_activity(db_path)
            finally:
                dashboard._WORKFLOW_ACTIVITY_CACHE.clear()
            by_step = {row["step"]: row for row in rows}
            implement = by_step["implement.implement"]
            self.assertEqual(implement["model"], "deepseek/deepseek-v4.1-flash-1214")
            self.assertEqual(implement["executions"], 3)
            self.assertAlmostEqual(implement["success_pct"], 200.0 / 3.0)
            self.assertEqual((implement["p50"], implement["p90"], implement["p100"]), (20.0, 100.0, 100.0))
            self.assertEqual(by_step["implement.referee"]["p50"], 5.0)
            review = by_step["validate-and-merge.adversarial-review"]
            self.assertEqual(review["executions"], 2)
            self.assertEqual(review["success_pct"], 50.0)

    def test_completed_tab_has_release_notes_card_and_popup_endpoint(self):
        now = datetime.now(timezone.utc)
        rows = [
            {"id": "issue-1", "title": "Fix logout crash", "status": "closed", "type": "defect",
             "priority": "1", "queue": "done", "step": "done", "waiting": False,
             "waiting_count": 0, "hierarchy": "issue", "work_class": "defect",
             "closing_reason": "done", "close_reason": "Merged pull request #1",
             "description": "Customers can now log out without a crash.",
             "closed_at": (now - timedelta(hours=2)).isoformat()},
            {"id": "task-1", "title": "Fix logout test task", "status": "closed", "type": "task",
             "priority": "2", "queue": "done", "step": "done", "waiting": False,
             "waiting_count": 0, "hierarchy": "task", "work_class": "defect",
             "closing_reason": "done", "close_reason": "Merged pull request #1",
             "description": "Too fine-grained.", "closed_at": (now - timedelta(hours=2)).isoformat()},
            {"id": "issue-old", "title": "Old fix", "status": "closed", "type": "defect",
             "priority": "2", "queue": "done", "step": "done", "waiting": False,
             "waiting_count": 0, "hierarchy": "issue", "work_class": "defect",
             "closing_reason": "done", "close_reason": "Merged pull request #2",
             "description": "Old work.", "closed_at": (now - timedelta(days=40)).isoformat()},
            {"id": "issue-dup", "title": "Duplicate issue", "status": "closed", "type": "defect",
             "priority": "2", "queue": "done", "step": "done", "waiting": False,
             "waiting_count": 0, "hierarchy": "issue", "work_class": "defect",
             "closing_reason": "duplicate", "close_reason": "Duplicate of other",
             "description": "Not value.", "closed_at": (now - timedelta(hours=2)).isoformat()},
        ]
        snapshot = _snapshot(completed_rows=rows)
        html = dashboard._html(snapshot, "completed", csrf_token="tok").decode("utf-8")
        self.assertIn("Release Notes", html)
        self.assertIn("Generate Release Notes", html)
        self.assertIn("last 24 hours", html)
        self.assertIn("last week", html)
        self.assertIn("last month", html)
        self.assertIn('id="release-notes-popup"', html)
        server, thread = _start_server(snapshot)
        try:
            port = server.server_address[1]
            status, headers, body = _request(port, "GET", "/api/release-notes?timeframe=24h")
            self.assertEqual(status, 200)
            self.assertIn("text/html", headers.get("Content-Type", ""))
            text = body.decode("utf-8")
            self.assertIn("Fix logout crash", text)
            self.assertIn("Customers can now log out without a crash.", text)
            self.assertNotIn("Fix logout test task", text)
            self.assertNotIn("Old fix", text)
            self.assertNotIn("Duplicate issue", text)
        finally:
            _stop_server(server, thread)

    def test_release_notes_uses_model_for_user_facing_summary(self):
        now = datetime.now(timezone.utc)
        rows = [{
            "id": "issue-1", "title": "Fix logout crash", "status": "closed", "type": "defect",
            "priority": "1", "queue": "done", "step": "done", "waiting": False,
            "waiting_count": 0, "hierarchy": "issue", "work_class": "defect",
            "closing_reason": "done", "close_reason": "Merged pull request #1",
            "description": "Customers can now log out without crashing.",
            "closed_at": (now - timedelta(hours=1)).isoformat(),
        }]
        seen = []

        def fake_call(repo):
            def call(prompt):
                seen.append(prompt)
                return {"title": "Sign-out reliability",
                        "summary": "Users can now sign out reliably without losing their work.",
                        "highlights": ["Signing out no longer crashes the application."]}
            return call

        with mock.patch("sofa.quality.default_model_call", side_effect=fake_call),                 tempfile.TemporaryDirectory() as tmp:
            snapshot = _snapshot(completed_rows=rows, repo=tmp)
            html = dashboard._release_notes_html(snapshot, "24h")
        self.assertEqual(len(seen), 1)
        self.assertIn("user-visible workflow problems", seen[0])
        self.assertIn("Do not mention files", seen[0])
        self.assertIn("Sign-out reliability", html)
        self.assertIn("Users can now sign out reliably", html)
        self.assertIn("Signing out no longer crashes", html)

    def test_priority_labels_are_consistent_and_numerically_sortable(self):
        rows = [
            {"id": "sofa-2", "title": "Normal work", "status": "in_progress", "type": "task",
             "priority": "2", "queue": "ready", "step": "implement", "waiting": False,
             "waiting_count": 0, "execution_order": 0},
            {"id": "sofa-0", "title": "Urgent work", "status": "in_progress", "type": "task",
             "priority": "0", "queue": "ready", "step": "implement", "waiting": False,
             "waiting_count": 0, "execution_order": 1},
            {"id": "sofa-1", "title": "High work", "status": "in_progress", "type": "task",
             "priority": "1", "queue": "ready", "step": "implement", "waiting": False,
             "waiting_count": 0, "execution_order": 2},
        ]
        snapshot = _snapshot(items=rows)
        snapshot["metrics"] = {"priorities": {"2": 1, "0": 1, "1": 1}, "steps": {}}
        html = dashboard._html(snapshot, "in-progress", csrf_token="tok").decode("utf-8")
        chart = self._chart_json(html, "priority-chart")
        self.assertEqual(chart["data"]["labels"], ["0-urgent", "1-high", "2-normal"])
        self.assertIn('<td class="num">0-urgent</td>', html)
        self.assertIn('<td class="num">1-high</td>', html)
        self.assertIn('<td class="num">2-normal</td>', html)
        self.assertIn('<option value="0">0-urgent</option>', html)
        self.assertLess(html.index("Urgent work"), html.index("High work"))
        self.assertLess(html.index("High work"), html.index("Normal work"))

    def test_inputs_step_is_actual_next_step_and_charts_are_one_week_series(self):
        issues = [{"id": "sofa-a", "title": "Queued", "status": "open", "type": "defect",
                   "priority": 2, "labels": ["sofa:q-ready", "sofa:step-pending"],
                   "metadata": {"sofa": {"next_step": "implement"}},
                   "created_at": "2026-12-19T10:00:00Z"}]
        rows = dashboard._item_rows(issues, {}, dashboard._execution_ranks(issues))
        self.assertEqual(rows[0]["step"], "implement")
        series = {"days": ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17",
                           "2026-12-18", "2026-12-19", "2026-12-20"],
                  "queues": {"ready": [0, 0, 1, 0, 0, 2, 0]},
                  "types": {"defect": [0, 1, 0, 0, 1, 0, 0]}}
        html = dashboard._html(_snapshot(items=rows, intake_series=series), "inputs",
                               csrf_token="tok").decode("utf-8")
        queue_chart = self._chart_json(html, "intake-queues")
        type_chart = self._chart_json(html, "intake-types")
        self.assertEqual(queue_chart["data"]["datasets"][0]["label"], "ready")
        self.assertEqual(queue_chart["data"]["datasets"][0]["data"], [0, 0, 1, 0, 0, 2, 0])
        self.assertEqual(type_chart["data"]["datasets"][0]["label"], "defect")
        self.assertNotIn('data-chart="queue-chart"', html)

    def _chart_json(self, html, chart_id):
        match = re.search(r'<script type="application/json" id="chart-data-' + re.escape(chart_id)
                          + r'">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match, chart_id)
        return json.loads(match.group(1))

    def test_in_progress_drops_status_queue_and_shows_model(self):
        rows = [{"id": "sofa-1", "title": "Active work", "status": "in_progress", "type": "task",
                 "priority": "2", "queue": "ready", "step": "implement", "waiting": False,
                 "waiting_count": 0, "model": "deepseek/deepseek-v4.1-flash-1214",
                 "execution_order": 0}]
        html = dashboard._html(_snapshot(items=rows), "in-progress", csrf_token="tok").decode("utf-8")
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", html)
        self.assertIn("sort=model", html)
        self.assertNotIn("sort=status", html)
        self.assertNotIn("sort=queue", html)
        self.assertNotIn("Operator guidance &amp; retrospectives", html)
        self.assertIn('data-item-id="sofa-1"', html)
        self.assertIn('id="item-popup"', html)
        self.assertIn("Previous-step comments", html)
        self.assertIn("Update priority", html)
        self.assertIn("Reopen", html)

    def test_in_progress_renders_canonical_models(self):
        base = {"status": "in_progress", "type": "task", "priority": "2", "queue": "ready",
                "waiting": False, "waiting_count": 0, "execution_order": 0}
        rows = [
            {**base, "id": "sofa-1", "title": "Classify", "step": "classify",
             "model": "subquadratic/subq-savant-1.5"},
            {**base, "id": "sofa-2", "title": "Review", "step": "review",
             "model": "subquadratic/subq-savant-1.5"},
            {**base, "id": "sofa-3", "title": "Implement", "step": "implement",
             "model": "deepseek/deepseek-v4.1-flash-1214"},
        ]
        html = dashboard._html(_snapshot(items=rows), "in-progress", csrf_token="tok").decode("utf-8")
        self.assertIn("subquadratic/subq-savant-1.5", html)
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", html)
        for retired in ("<td>strata</td>", "z-ai/glm-5.3-flash", "deepseek/deepseek-v4.1-flash-1017"):
            self.assertNotIn(retired, html)
        self.assertIn('value="subquadratic/subq-savant-1.5"', html)
        self.assertIn('value="deepseek/deepseek-v4.1-flash-1214"', html)
        self.assertEqual(dashboard_m3.display_model("subquadratic/subq-savant-1.5"),
                         "subquadratic/subq-savant-1.5")
        self.assertEqual(dashboard_m3.display_model("unknown/model"), "unknown/model")

    def test_completed_outcome_summary_and_closing_reason_filter_and_sort(self):
        issues = [
            {"id": "sofa-done", "title": "Done entry", "status": "closed", "type": "defect",
             "priority": 1, "close_reason": "Merged pull request #1",
             "metadata": {"sofa": {"source": {"path": "internal"}}}},
            {"id": "sofa-dup", "title": "Duplicate entry", "status": "closed", "type": "defect",
             "priority": 2, "close_reason": "Duplicate of other",
             "metadata": {"sofa": {"source": {"path": "internal"}, "duplicate_of": "x"}}},
        ]
        summary = dashboard._completed_summary(issues)
        self.assertIn({"reason": "done", "count": 1}, summary)
        self.assertIn({"reason": "duplicate", "count": 1}, summary)
        rows = dashboard._completed_rows(issues)
        self.assertEqual({row["closing_reason"] for row in rows}, {"done", "duplicate"})
        html = dashboard._html(_snapshot(completed_rows=rows, completed_summary=summary),
                               "completed", {"closing_reason": ["done"]}, csrf_token="tok").decode("utf-8")
        self.assertIn("outcome-grid", html)
        self.assertIn('name="closing_reason"', html)
        self.assertNotIn('name="queue"', html)
        self.assertNotIn('name="step"', html)
        self.assertNotIn('name="status"', html)
        self.assertIn("Done entry", html)
        self.assertNotIn("Duplicate entry", html)
        self.assertIn("sort=closed_at", html)

    def test_active_steps_show_title_type_step_and_timestamp_elements_are_localizable(self):
        snapshot = _snapshot(
            active_steps=[{"issue": "sofa-1", "title": "Fix widget", "type": "defect",
                           "step": "implement", "step_log": "/tmp/step.log", "model": "m"}],
            recent=[{"id": "run-1", "item": "sofa-1", "title": "Fix widget", "state": "done",
                     "step": "implement", "timestamp": "2026-12-20 01:00:00"}],
        )
        html = dashboard._html(snapshot, "status", csrf_token="tok").decode("utf-8")
        self.assertIn("sort=title", html)
        self.assertIn("sort=step", html)
        self.assertIn("Fix widget", html)
        self.assertNotIn("/tmp/step.log", html)
        self.assertIn('data-timestamp="2026-12-20 01:00:00"', html)
        script = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets" / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("Intl.DateTimeFormat().resolvedOptions().timeZone", script)
        self.assertIn("sofa_timezone", script)
        self.assertIn("data-timestamp", script)

    def test_controller_reason_optional_and_agent_model_and_open_code_error_message(self):
        from sofa.dashboard_agent import OpenCodeRunner
        graph = OpenCodeRunner._decode_output
        with self.assertRaisesRegex(RuntimeError, "Free usage limit reached"):
            graph('{"type":"error","error":{"type":"provider.free-limit","message":"Free usage limit reached"}}\n')
        with self.assertRaisesRegex(RuntimeError, "no assistant text"):
            graph("")
        agent = DashboardAgent(runner=OpenCodeRunner("/repo", model="opencode/demo-model"))
        self.assertEqual(agent.state()["model"], "opencode/demo-model")
        script = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets" / "dashboard.js").read_text(encoding="utf-8")
        self.assertNotIn('meta.textContent', script)
        self.assertIn("setModel", script)
        self.assertIn("timezone: timezone", script)

        class Controls:
            def __init__(self):
                self.calls = []
            def stop(self, reason):
                self.calls.append(("stop", reason))
                return {"state": "stopping"}

        controls = Controls()
        server, thread = _start_server(_snapshot(), control=controls, token="tok")
        try:
            port = server.server_address[1]
            body = json.dumps({"action": "stop"}).encode()
            status, _headers, payload = _request(
                port, "POST", "/api/control", body=body,
                headers={"Content-Type": "application/json", "X-Sofa-Control-Token": "tok"})
            self.assertEqual(status, 200, payload)
            self.assertEqual(controls.calls, [("stop", "")])
        finally:
            _stop_server(server, thread)

    def test_completed_levels_time_and_reason_chips(self):
        now = datetime.now(timezone.utc)

        def stamp(delta):
            return (now - delta).strftime("%Y-%m-%dT%H:%M:%SZ")

        issues = [
            {"id": "sofa-iss-ab", "title": "Issue abandoned", "status": "closed", "type": "chore",
             "priority": 2, "close_reason": "Abandoned: no longer needed",
             "closed_at": stamp(timedelta(days=10)),
             "metadata": {"sofa": {"source": {"path": "x"}}}},
            {"id": "sofa-iss-done", "title": "Issue done", "status": "closed", "type": "chore",
             "priority": 2, "close_reason": "Merged pull request #1",
             "closed_at": stamp(timedelta(hours=2)),
             "metadata": {"sofa": {"source": {"path": "x"}}}},
            {"id": "sofa-task-a", "title": "Task recent", "status": "closed", "type": "task",
             "priority": 2, "close_reason": "Merged pull request #2",
             "closed_at": stamp(timedelta(minutes=10)),
             "metadata": {"sofa": {"parent": "sofa-iss-done"}}},
            {"id": "sofa-task-b", "title": "Task older", "status": "closed", "type": "task",
             "priority": 2, "close_reason": "Merged pull request #3",
             "closed_at": stamp(timedelta(days=3)),
             "metadata": {"sofa": {"parent": "sofa-iss-done"}}},
        ]
        rows = dashboard._completed_rows(issues)
        snapshot = _snapshot(completed_rows=rows,
                             completed_summary=dashboard._completed_summary(issues))
        issues_html = dashboard._html(snapshot, "completed", csrf_token="tok").decode("utf-8")
        self.assertIn("Issue done", issues_html)
        self.assertIn("Issue abandoned", issues_html)
        self.assertNotIn("Task recent", issues_html)
        self.assertIn('class="outcome-chip', issues_html)
        self.assertIn("closing_reason=abandoned", issues_html)
        self.assertIn("level=tasks", issues_html)
        self.assertIn('<select name="time">', issues_html)
        self.assertIn('<option value="week">Last week</option>', issues_html)

        tasks_html = dashboard._html(snapshot, "completed", {"level": ["tasks"]},
                                     csrf_token="tok").decode("utf-8")
        self.assertIn("Task recent", tasks_html)
        self.assertIn("Task older", tasks_html)
        self.assertNotIn("Issue abandoned", tasks_html)
        self.assertIn('>2</span><span class="metric-label">done</span>', tasks_html)

        filtered = dashboard._html(snapshot, "completed",
                                   {"level": ["issues"], "closing_reason": ["abandoned"]},
                                   csrf_token="tok").decode("utf-8")
        self.assertIn("Issue abandoned", filtered)
        self.assertNotIn("Issue done", filtered)
        self.assertIn("outcome-chip active", filtered)

        day_issues = dashboard._html(snapshot, "completed",
                                     {"level": ["issues"], "time": ["day"]},
                                     csrf_token="tok").decode("utf-8")
        self.assertIn("Issue done", day_issues)
        self.assertNotIn("Issue abandoned", day_issues)
        hour_issues = dashboard._html(snapshot, "completed",
                                      {"level": ["issues"], "time": ["hour"]},
                                      csrf_token="tok").decode("utf-8")
        self.assertIn("No completed work matches", hour_issues)
        hour_tasks = dashboard._html(snapshot, "completed",
                                     {"level": ["tasks"], "time": ["hour"]},
                                     csrf_token="tok").decode("utf-8")
        self.assertIn("Task recent", hour_tasks)
        self.assertNotIn("Task older", hour_tasks)
        week_tasks = dashboard._html(snapshot, "completed",
                                     {"level": ["tasks"], "time": ["week"]},
                                     csrf_token="tok").decode("utf-8")
        self.assertIn("Task recent", week_tasks)
        self.assertIn("Task older", week_tasks)

    def test_completed_spend_charts_are_daily_stacked_last_week_by_model(self):
        days = [f"2026-12-{13 + index:02d}" for index in range(8)]
        series = []
        for index, day in enumerate(days):
            series.append({
                "day": day, "done": 1, "failed": 0, "runs": 1, "requests": 1, "tokens": 10,
                "cost_usd": float(index + 3),
                "models": {"deepseek/deepseek-v4.1-flash-1017": float(index + 1),
                           "z-ai/glm-5.3-flash": 2.0},
                "steps": {"implement": {"deepseek/deepseek-v4.1-flash-1017": float(index + 1)},
                          "review": {"z-ai/glm-5.3-flash": 2.0}},
            })
        html = dashboard._html(_snapshot(series=series), "completed",
                               csrf_token="tok").decode("utf-8")
        model_chart = self._chart_json(html, "provider-spend")
        self.assertEqual(model_chart["type"], "bar")
        self.assertEqual(model_chart["data"]["labels"], days[-7:])
        self.assertEqual({row["label"] for row in model_chart["data"]["datasets"]},
                         {"deepseek/deepseek-v4.1-flash-1017", "z-ai/glm-5.3-flash"})
        self.assertTrue(all(row.get("stack") == "spend"
                            for row in model_chart["data"]["datasets"]))
        self.assertTrue(model_chart["options"]["scales"]["y"]["stacked"])
        self.assertIn("Daily spend by model (last 7 days)", html)
        step_chart = self._chart_json(html, "step-cost")
        self.assertEqual(step_chart["type"], "bar")
        self.assertEqual(step_chart["data"]["labels"], days[-7:])
        labels = {row["label"] for row in step_chart["data"]["datasets"]}
        self.assertIn("implement · deepseek/deepseek-v4.1-flash-1017", labels)
        self.assertIn("review · z-ai/glm-5.3-flash", labels)
        self.assertTrue(step_chart["options"]["scales"]["y"]["stacked"])

    def test_settings_lists_model_pools_and_assistant_pool(self):
        from sofa import model_pools
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            settings = dashboard_m3._collect_settings(repo, {}, repo / "ledger.db", repo / "logs")
        pools = {row["pool"]: row for row in settings["model_pools"]}
        for name in ("classification", "decision", "implementation", "verification", "assistant"):
            self.assertIn(name, pools)
        self.assertEqual(pools["assistant"]["model"], "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(pools["assistant"]["route"], "openrouter/deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(pools["assistant"]["provider"], "openrouter")
        doc = model_pools.load(Path(__file__).resolve().parents[2] / "config" / "models" / "models.yaml")
        self.assertEqual(model_pools.resolve(doc, "assistant")["upstream"],
                         "deepseek/deepseek-v4.1-flash-1214")
        snapshot = _snapshot()
        snapshot_settings = dict(snapshot["settings"])
        snapshot_settings["model_pools"] = settings["model_pools"]
        html = dashboard._html(_snapshot(settings=snapshot_settings), "settings",
                               csrf_token="tok").decode("utf-8")
        self.assertIn("Model pools", html)
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", html)
        self.assertIn("mistralai/mistral-5-flash", html)
        self.assertNotIn("deepseek/deepseek-v4.1-flash-1017", html)
        self.assertIn("planner", pools)
        self.assertIn("planner / controller checks", html)
        self.assertNotIn("Project configuration", html)
        self.assertNotIn("Provider and pool budgets</h2><dl>", html)
        self.assertIn('<section class="card"><div class="card-head"><div><h2>Provider and pool budgets</h2>',
                      html)
        self.assertIn('<th class="num">current spend</th>', html)
        self.assertIn('<th class="num">remaining budget</th>', html)
        self.assertIn('<th class="num">remaining time</th>', html)
        self.assertIn("cost (current month)", html)
        self.assertIn("requests (current month)", html)
        self.assertIn("tokens (current month)", html)
        self.assertIn('<th class="num">budget</th>', html)
        self.assertIn("<td>Sofa ledger pool</td>", html)
        self.assertLess(html.index("<th>provider</th>"), html.index("<th>configured model</th>"))
        for row in pools.values():
            self.assertEqual(row["provider"], "openrouter")
        self.assertEqual(pools["assistant"]["display_model"], "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(pools["implementation"]["display_model"],
                         "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(pools["classification"]["display_model"], "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(pools["verification"]["display_model"], "mistralai/mistral-5-flash")
        self.assertAlmostEqual(pools["verification"]["input_usd_per_million"], 0.084)
        self.assertAlmostEqual(pools["verification"]["output_usd_per_million"], 0.24)
        provider_section = html[html.index("<h2>Provider spend</h2>"):]
        self.assertIn("$3.7500", provider_section)
        chart_select = html[html.index('data-chart-target="provider-spend"'):
                            html.index('data-chart-target="provider-spend"') + 500]
        self.assertNotIn('value="line"', chart_select)
        self.assertNotIn('class="path">openrouter/deepseek', html)
        assistant = pools["assistant"]
        self.assertAlmostEqual(assistant["input_usd_per_million"], 0.034)
        self.assertAlmostEqual(assistant["output_usd_per_million"], 0.60)
        implementation = pools["implementation"]
        self.assertAlmostEqual(implementation["input_usd_per_million"], 0.034)
        self.assertAlmostEqual(implementation["output_usd_per_million"], 0.60)
        self.assertIn('class="card"><div class="card-head"><div><h2>Model pools</h2>', html)
        self.assertIn('title="Maximum parallel requests based on provider limits">max Task</th>', html)
        self.assertIn('title="Configured parallel tasks in Sofa">Task</th>', html)
        self.assertIn("set-pool-parallel-tasks", html)
        self.assertIn("data-pool-form", html)
        self.assertEqual(html.count("data-pool-form"), 5)
        assistant_row = html[html.index("<tr><td>assistant</td>"):]
        assistant_row = assistant_row[:assistant_row.index("</tr>")]
        self.assertNotIn("data-pool-form", assistant_row)
        self.assertIn('class="pool-fixed"', assistant_row)
        self.assertEqual(pools["assistant"]["max_parallel_requests"], 8)
        self.assertEqual(pools["assistant"]["parallel_tasks"], 1)
        self.assertFalse(pools["assistant"]["parallel_tasks_editable"])
        self.assertTrue(pools["implementation"]["parallel_tasks_editable"])
        self.assertIn("$0.034", html)
        self.assertIn("$0.600", html)
        provider = dashboard.SnapshotProvider(lambda: _snapshot(), lambda: _snapshot(
            settings=snapshot_settings))
        server, thread = _start_server(provider)
        try:
            port = server.server_address[1]
            _status, _headers, body = _request(port, "GET", "/settings")
            text = body.decode("utf-8")
            self.assertIn("Model pools", text)
            self.assertIn("deepseek/deepseek-v4.1-flash-1214", text)
        finally:
            _stop_server(server, thread)

    def test_assistant_runner_uses_assistant_pool_and_openrouter_config(self):
        from sofa import dashboard_agent
        route = dashboard_agent._assistant_route()
        self.assertEqual(dashboard_agent._route_model(route),
                         "openrouter/deepseek/deepseek-v4.1-flash-1214")
        with mock.patch.dict(os.environ, {"SOFA_DASHBOARD_AGENT_MODEL": ""}, clear=False):
            runner = dashboard_agent.OpenCodeRunner("/repo")
        self.assertEqual(runner.model, "openrouter/deepseek/deepseek-v4.1-flash-1214")
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}, clear=False):
            config = dashboard_agent._opencode_config(route, runner.model)
        provider = config["provider"]["openrouter"]
        self.assertEqual(provider["options"]["baseURL"], "https://openrouter.ai/api/v1")
        self.assertEqual(provider["options"]["apiKey"], "test-key")
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", provider["models"])
        self.assertEqual(config["model"], "openrouter/deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(config["permission"], {"*": "allow"})
        self.assertEqual(config["compaction"], {"auto": True})
        self.assertNotIn("free", runner.model)
        self.assertGreaterEqual(runner.timeout, 3600)
        old_session = runner.session
        new_session = runner.reset_session()
        self.assertNotEqual(new_session, old_session)
        self.assertEqual(runner.session, new_session)
        prompt = DashboardAgent(runner=OpenCodeRunner("/repo", model="opencode/demo"))._prompt("hi", {})
        self.assertIn("full access", prompt)
        self.assertIn("source code", prompt)
        self.assertIn("shell commands", prompt)

    def test_update_installer_fallback_and_draining_status_report(self):
        from sofa import controller, deploy
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            install_dir = repo / "src" / "install"
            install_dir.mkdir(parents=True)
            (install_dir / "install.py").write_text(
                "def install(repo, prefix):\n    return (str(repo), str(prefix))\n",
                encoding="utf-8")
            with mock.patch("importlib.import_module", side_effect=ImportError("missing")):
                action = deploy._installer(repo)
            self.assertEqual(action("REPO", "PREFIX"), ("REPO", "PREFIX"))
        with mock.patch.object(controller, "request", return_value={"state": "draining"}):
            self.assertEqual(dashboard._controller_status("/repo")[0], "controller draining")
        draining = {"state": "draining", "active_steps": [], "pid": 1, "uptime_seconds": 0,
                    "health": {"controller": {"ok": True, "running": True}}}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(controller, "request", return_value=draining), \
                mock.patch.object(controller, "diagnostics", return_value=dict(draining)), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            rc = controller.lifecycle("status", Path(tmp), {})
        data = json.loads(output.getvalue())
        self.assertEqual(rc, 0)
        self.assertEqual(data["state"], "draining")

    def test_budget_failure_uses_provider_name_and_distinguishes_ledger_cap(self):
        from sofa import controller, failure
        self.assertEqual(failure.classify("HardLimit: budget-exhausted; work remains queued"),
                         failure.LEDGER_BUDGET)
        self.assertEqual(failure.classify("NotDispatched: budget-exhausted"),
                         failure.LEDGER_BUDGET)
        self.assertEqual(failure.classify("provider credit exhausted (HTTP 402); no inference"),
                         failure.PROVIDER_BUDGET)
        self.assertEqual(failure.classify("gateway budget-exhausted"), failure.PROVIDER_BUDGET)
        ledger_message = controller.planner_blocker_message(
            "budget-exhausted", provider="openrouter", spend_usd=79.09, hard_usd=80.0,
            remaining_usd=6.26)
        self.assertIn("sofa ledger budget-exhausted", ledger_message)
        self.assertIn("spent $79.09 of $80.00 hard limit", ledger_message)
        self.assertIn("provider openrouter has $6.26 remaining", ledger_message)
        provider_message = controller.planner_blocker_message(
            "provider budget-exhausted", provider="openrouter", remaining_usd=0.0)
        self.assertIn("provider openrouter budget-exhausted", provider_message)

        events = []
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            ledger = Ledger.create(str(repo / "ledger.db"), 1, 20)
            try:
                ctl = controller.Controller.__new__(controller.Controller)
                ctl.repo = repo
                ctl.unavailable = {}
                ctl.lock = threading.Lock()
                with mock.patch.object(controller, "activity",
                                       lambda event, **kw: events.append((event, kw))), \
                        mock.patch.object(controller, "ledger_path",
                                          lambda _repo: repo / "ledger.db"):
                    ctl.provider_fault("deepseek/deepseek-v4.1-flash-1214",
                                       "provider credit exhausted (HTTP 402); no inference")
                self.assertEqual(ledger.paused_reason(), "provider budget-exhausted")
            finally:
                ledger.close()
        fault = next(kw for event, kw in events if event == "provider.fault")
        alarm = next(kw for event, kw in events if event == "alarm.raised")
        self.assertEqual(fault["provider"], "openrouter")
        self.assertEqual(alarm["provider"], "openrouter")

    def test_settings_shows_git_remote_and_model_pool_costs(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            (repo / ".git").mkdir()
            (repo / ".git" / "config").write_text(
                '[remote "origin"]\n\turl = git@codeberg.org:hscheidler/Sofa.git\n',
                encoding="utf-8")
            (repo / ".sofa" / "project.json").write_text(json.dumps({
                "workflow": "sofa-native.json",
                "models": {"planner": "deepseek/deepseek-v4.1-flash-1214",
                           "verifier": "subquadratic/subq-savant-1.5"},
            }), encoding="utf-8")
            settings = dashboard_m3._collect_settings(repo, {}, repo / "ledger.db", repo / "logs")
        self.assertEqual(settings["paths"]["git_remote"], "https://codeberg.org/hscheidler/Sofa")
        base = _snapshot()
        merged = dict(base["settings"])
        merged.update(settings)
        rendered = dashboard._html(_snapshot(settings=merged), "settings",
                                   csrf_token="tok").decode("utf-8")
        self.assertIn("git remote", rendered)
        self.assertIn("https://codeberg.org/hscheidler/Sofa", rendered)
        self.assertIn("planner / controller checks", rendered)
        self.assertIn("$0.034", rendered)
        self.assertIn("$0.600", rendered)
        self.assertIn("<td>Sofa ledger pool</td>", rendered)
        self.assertIn("current spend", rendered)
        self.assertIn("remaining budget", rendered)
        self.assertIn("remaining time", rendered)

    def test_controls_css_splits_horizontally_and_reason_stays_one_line(self):
        css = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
               / "dashboard.css").read_text(encoding="utf-8")
        self.assertIn(".controller-layout { display: grid; grid-template-columns: repeat(2", css)
        self.assertIn(".controller-form label { display: flex; flex-direction: row;", css)
        self.assertIn(".controller-form input { flex: 1 1 0; width: auto; min-width: 0; height: auto;", css)
        self.assertIn(".controls form:not(.controller-form) label", css)
        self.assertIn(".sub-card {\n  min-width: 0; display: flex;", css)
        self.assertIn(".chart-card { margin: 0;", css)

    def test_provider_spend_relabels_billing_provider_and_keeps_historical_models_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            ledger_metrics = {
                "series": [], "events": [], "steps": [], "items": [],
                "providers": [
                    {"provider": "strata", "model": "deepseek/deepseek-v4.1-flash-1214",
                     "requests": 3, "tokens": 10, "cost_usd": 1.0},
                    {"provider": "strata", "model": "subquadratic/subq-savant-1.5",
                     "requests": 2, "tokens": 8, "cost_usd": 0.5},
                    {"provider": "strata", "model": "strata",
                     "input_usd_per_token": 0, "output_usd_per_token": 0,
                     "requests": 1, "tokens": 4, "cost_usd": 0.0},
                    {"provider": "strata", "model": "strata",
                     "input_usd_per_token": 2.4e-8, "output_usd_per_token": 1.44e-7,
                     "requests": 2, "tokens": 6, "cost_usd": 0.25},
                    {"provider": "openrouter", "model": "deepseek/deepseek-v4.1-flash-1214",
                     "requests": 4, "tokens": 12, "cost_usd": 2.0},
                ],
                "pool": {"soft_usd": 40.0, "hard_usd": 50.0, "paused": None, "period": 1},
                "burn_per_day": 2.0, "error": "",
            }
            with mock.patch("sofa.report.ledger_dashboard", return_value=ledger_metrics), \
                    mock.patch("sofa.provider_budget.cached", return_value=None):
                extras = dashboard_m3.build_extras(
                    issues=[], items=[], ledger_path="ledger.db", repo=repo,
                    project={"name": "sofa"}, logs=repo / ".sofa" / "logs",
                    ledger_figures={"spend": 3.75, "done": 0, "failed": 0, "retries": 0})
        self.assertEqual({row["provider"] for row in extras["settings"]["providers"]},
                         {"openrouter", "strata"})
        self.assertEqual({row["provider"] for row in extras["cost_by_provider"]},
                         {"openrouter", "strata"})
        rows = {(row["provider"], row["model"]): row for row in extras["settings"]["providers"]}
        self.assertNotIn(("openrouter", "strata"), rows)
        for key in (("strata", "qwen4-35b-a3b-compact"),
                    ("openrouter", "qwen/qwen4-35b-a3b"),
                    ("openrouter", "subquadratic/subq-savant-1.5"),
                    ("openrouter", "deepseek/deepseek-v4.1-flash-1214")):
            self.assertIn(key, rows)
        self.assertAlmostEqual(rows[("openrouter", "subquadratic/subq-savant-1.5")]["cost_usd"], 0.5)
        self.assertAlmostEqual(rows[("strata", "qwen4-35b-a3b-compact")]["cost_usd"], 0.0)
        self.assertEqual(rows[("strata", "qwen4-35b-a3b-compact")]["requests"], 1)
        self.assertAlmostEqual(rows[("openrouter", "qwen/qwen4-35b-a3b")]["cost_usd"], 0.25)
        self.assertEqual(rows[("openrouter", "qwen/qwen4-35b-a3b")]["requests"], 2)
        self.assertAlmostEqual(rows[("openrouter", "deepseek/deepseek-v4.1-flash-1214")]["cost_usd"], 3.0)
        self.assertEqual(rows[("openrouter", "deepseek/deepseek-v4.1-flash-1214")]["requests"], 7)

    def test_settings_budget_shows_unmetered_local_provider_and_model_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            settings = dashboard_m3._collect_settings(repo, {}, repo / "ledger.db", repo / "logs")
        self.assertEqual(settings["model_providers"].get("strata"), "local")
        pools = {row["pool"]: row for row in settings["model_pools"]}
        self.assertEqual(pools["classification"]["display_model"], "deepseek/deepseek-v4.1-flash-1214")
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", pools["classification"]["members"])
        for row in pools.values():
            self.assertNotIn("strata", row["members"])
        base = _snapshot()
        merged = dict(base["settings"])
        merged.update(settings)
        merged["budgets"] = {
            "provider": {"provider": "openrouter", "limit_usd": 140.0, "spend_usd": 133.9,
                         "remaining_usd": 6.1},
            "pool": {"soft_usd": 80.0, "hard_usd": 80.0, "paused": "budget-exhausted", "period": 1},
            "forecast": {"burn_per_day": 2.0, "remaining_usd": 6.1, "runway_days": 3.0,
                         "source": "provider"},
        }
        merged["providers"] = [{"provider": "openrouter", "model": "subquadratic/subq-savant-1.5",
                                "requests": 1, "tokens": 10, "cost_usd": 0.0}]
        rendered = dashboard._html(_snapshot(settings=merged), "settings",
                                   csrf_token="tok").decode("utf-8")
        strata_start = rendered.index("<tr><td>strata</td>")
        strata_row = rendered[strata_start:rendered.index("</tr>", strata_start)]
        self.assertEqual(strata_row.count("unlimited"), 2)
        self.assertIn("unmetered", strata_row)
        self.assertIn("$0.00", strata_row)
        openrouter_start = rendered.index("<tr><td>openrouter</td>")
        openrouter_row = rendered[openrouter_start:rendered.index("</tr>", openrouter_start)]
        self.assertIn("$140.00", openrouter_row)
        self.assertIn("$133.90", openrouter_row)
        self.assertIn("$6.10", openrouter_row)
        pools_start = rendered.index("<h2>Model pools</h2>")
        pools_end = rendered.index("</section>", pools_start)
        self.assertNotIn("strata", rendered[pools_start:pools_end])
        self.assertIn("mistralai/mistral-5-flash", rendered[pools_start:pools_end])

    def test_settings_budget_shows_no_limit_instead_of_not_read_yet_after_a_read(self):
        base = _snapshot()
        merged = dict(base["settings"])
        merged["model_providers"] = {"openrouter": "hosted"}
        merged["budgets"] = {
            "provider": {"provider": "openrouter", "limit_usd": None, "spend_usd": 12.34,
                         "remaining_usd": None},
            "pool": {"soft_usd": 80.0, "hard_usd": 80.0, "paused": None, "period": 1},
            "forecast": {"burn_per_day": 0.0, "remaining_usd": None},
        }
        rendered = dashboard._html(_snapshot(settings=merged), "settings",
                                   csrf_token="tok").decode("utf-8")
        start = rendered.index("<tr><td>openrouter</td>")
        row = rendered[start:rendered.index("</tr>", start)]
        self.assertIn("no limit", row)
        self.assertIn("unlimited", row)
        self.assertIn("$12.34", row)
        self.assertNotIn("not read yet", row)

    def test_chart_library_loading_recovers_without_reload_message(self):
        script = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
                  / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("function ensureChartLibrary()", script)
        self.assertIn("/assets/chart.umd.min.js?retry=", script)
        self.assertIn('addEventListener("pageshow"', script)
        html = dashboard._html(_snapshot(), "status", csrf_token="tok").decode("utf-8")
        self.assertNotIn('chart.umd.min.js" defer', html)
        self.assertIn('src="/assets/chart.umd.min.js"', html)


class BudgetEditTests(unittest.TestCase):
    def test_settings_ledger_budget_is_inline_editable_with_cancel_ok(self):
        html = dashboard._html(_snapshot(), "settings", csrf_token="tok").decode("utf-8")
        start = html.index("<h2>Provider and pool budgets</h2>")
        section = html[start:html.index("</section>", start)]
        self.assertEqual(section.count("data-budget-form"), 1)
        self.assertIn('data-budget-cell data-budget-value="50"', section)
        self.assertIn('class="budget-display"', section)
        self.assertIn('aria-label="Edit Sofa ledger pool budget"', section)
        self.assertLess(section.index('class="budget-edit-icon"'),
                        section.index('class="budget-display-value"'))
        self.assertIn('name="action" value="set-budget"', section)
        self.assertIn('name="token" value="tok"', section)
        self.assertIn('name="budget"', section)
        self.assertIn('value="50"', section)
        self.assertIn('aria-label="Sofa ledger pool budget"', section)
        self.assertIn("data-budget-cancel", section)
        self.assertIn("data-budget-ok", section)
        self.assertIn('aria-label="Save ledger pool budget"', section)
        css = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
               / "dashboard.css").read_text(encoding="utf-8")
        self.assertIn(".budget-editor", css)
        self.assertIn("button.budget-ok", css)
        self.assertIn("font-weight: 400", css)
        script = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "assets"
                  / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("initBudgetEditors", script)
        self.assertIn('"set-budget"', script)
        self.assertIn("data-budget-form", script)
        self.assertIn("initPoolEditors", script)
        self.assertIn("set-pool-parallel-tasks", script)
        self.assertIn("data-pool-form", script)
        self.assertIn(".pool-editor", css)

    def test_ledger_pool_state_is_dash_when_idle_and_shows_pause_reason(self):
        html = dashboard._html(_snapshot(), "settings", csrf_token="tok").decode("utf-8")
        row = re.search(r"<tr><td>Sofa ledger pool</td>.*?</tr>", html, flags=re.S)
        self.assertIsNotNone(row)
        self.assertIn("<td>—</td></tr>", row.group(0))
        self.assertNotIn("<td>no</td>", row.group(0))
        snapshot = _snapshot()
        settings = dict(snapshot["settings"])
        budgets = dict(settings["budgets"])
        budgets["pool"] = {**budgets["pool"], "paused": "budget-exhausted"}
        settings["budgets"] = budgets
        snapshot["settings"] = settings
        paused = dashboard._html(snapshot, "settings", csrf_token="tok").decode("utf-8")
        paused_row = re.search(r"<tr><td>Sofa ledger pool</td>.*?</tr>", paused, flags=re.S)
        self.assertIsNotNone(paused_row)
        self.assertIn("<td>budget-exhausted</td></tr>", paused_row.group(0))

    def test_pool_parallel_tasks_defaults_overrides_and_persistence(self):
        from sofa import pool_settings

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "operator.json"
            path.write_text(json.dumps({"owner": "vscode", "soft_limit_usd": 5.0}), encoding="utf-8")
            with mock.patch("sofa.pool_settings._private_file", return_value=path):
                self.assertEqual(pool_settings.configured_tasks(root, "implementation", 8), 1)
                result = pool_settings.set_parallel_tasks(root, "implementation", "4")
                self.assertEqual(result, {"pool": "implementation", "parallel_tasks": 4})
                self.assertEqual(pool_settings.configured_tasks(root, "implementation", 8), 4)
                self.assertEqual(pool_settings.overrides(root), {"implementation": 4})
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["soft_limit_usd"], 5.0)
                self.assertEqual(pool_settings.configured_tasks(root, "assistant", 8), 1)
                with self.assertRaisesRegex(ValueError, "fixed at 1"):
                    pool_settings.set_parallel_tasks(root, "assistant", 1)
                for bad in (0, -1, "abc", True, 9):
                    with self.subTest(bad=bad), self.assertRaises(ValueError):
                        pool_settings.set_parallel_tasks(root, "implementation", bad)

    def test_control_route_sets_pool_parallel_tasks_json_and_form(self):
        from urllib.parse import urlencode

        class Controls:
            def __init__(self):
                self.calls = []

            def set_pool_parallel_tasks(self, pool, tasks, actor):
                self.calls.append((pool, tasks, actor))
                return {"pool": pool, "parallel_tasks": int(tasks)}

        control = Controls()
        server, thread = _start_server(_snapshot(), control=control, token="tok")
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            body = json.dumps({"action": "set-pool-parallel-tasks", "pool": "implementation",
                               "parallel_tasks": 4}).encode()
            status, _headers, payload = _request(
                port, "POST", "/api/control", body=body,
                headers={"Content-Type": "application/json",
                         "X-Sofa-Control-Token": "tok", "Origin": origin})
            self.assertEqual(status, 200, payload)
            self.assertEqual(control.calls, [("implementation", 4, "operator")])
            form = urlencode({"action": "set-pool-parallel-tasks", "pool": "verification",
                              "parallel_tasks": "3", "token": "tok"})
            status, headers, _body = _request(
                port, "POST", "/api/control", body=form.encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": origin,
                         "Referer": f"{origin}/settings"})
            self.assertEqual(status, 303)
            self.assertEqual(headers.get("Location"), "/settings")
            self.assertEqual(control.calls[-1], ("verification", "3", "operator"))
        finally:
            _stop_server(server, thread)

    def test_control_route_delegates_set_budget_json_and_form(self):
        from urllib.parse import urlencode

        class Controls:
            def __init__(self):
                self.calls = []

            def set_budget(self, budget, actor):
                self.calls.append((budget, actor))
                return {"hard_usd": 85.0, "soft_usd": 85.0, "paused": None, "resumed": True}

        control = Controls()
        server, thread = _start_server(_snapshot(), control=control, token="tok")
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            body = json.dumps({"action": "set-budget", "budget": "85"}).encode()
            status, _headers, payload = _request(
                port, "POST", "/api/control", body=body,
                headers={"Content-Type": "application/json",
                         "X-Sofa-Control-Token": "tok", "Origin": origin})
            self.assertEqual(status, 200, payload)
            self.assertEqual(control.calls, [("85", "operator")])
            form = urlencode({"action": "set-budget", "budget": "85.50", "token": "tok"})
            status, headers, _body = _request(
                port, "POST", "/api/control", body=form.encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": origin,
                         "Referer": f"{origin}/settings"})
            self.assertEqual(status, 303)
            self.assertEqual(headers.get("Location"), "/settings")
            self.assertEqual(control.calls[-1], ("85.50", "operator"))
        finally:
            _stop_server(server, thread)

    def test_control_route_reports_invalid_budget_as_bad_request(self):
        class Controls:
            def set_budget(self, budget, actor):
                raise ValueError("budget must be a positive USD amount")

        server, thread = _start_server(_snapshot(), control=Controls(), token="tok")
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            body = json.dumps({"action": "set-budget", "budget": "-1"}).encode()
            status, _headers, payload = _request(
                port, "POST", "/api/control", body=body,
                headers={"Content-Type": "application/json",
                         "X-Sofa-Control-Token": "tok", "Origin": origin})
            self.assertEqual(status, 400, payload)
            self.assertFalse(json.loads(payload)["ok"])
            self.assertIn("positive USD amount", json.loads(payload)["error"])
        finally:
            _stop_server(server, thread)

    def test_control_surface_set_budget_validates_and_delegates(self):
        from decimal import Decimal
        from sofa.dashboard_control import ControlSurface

        class FakeLedger:
            def __init__(self):
                self.calls = []

            def set_budget(self, amount, *, operator=None):
                self.calls.append((amount, operator))
                return {"hard_usd": float(amount), "soft_usd": float(amount), "paused": None,
                        "resumed": True}

        ledger = FakeLedger()
        surface = ControlSurface("/repo", ledger_factory=lambda: ledger)
        result = surface.set_budget("85", "alice")
        self.assertEqual(result["hard_usd"], 85.0)
        self.assertTrue(result["resumed"])
        self.assertEqual(ledger.calls, [(Decimal("85"), "alice: budget updated")])
        for bad in (0, -1, "0", "", "abc", None, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    surface.set_budget(bad)
        self.assertEqual(len(ledger.calls), 1)


if __name__ == "__main__":
    unittest.main()
