"""M1 read-only dashboard slice: URL tabs, per-request rebuild and paged item APIs."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from sofa import dashboard, project


def _start_server(snapshot, state_dir=None):
    server = dashboard.make_server(snapshot, state_dir)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def _get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.headers, response.read()
    finally:
        conn.close()


def _snapshot(**overrides):
    base = {
        "project": "chufu",
        "issues": 2,
        "queues": {"ready": 1},
        "steps": {"implement": 1},
        "controller": "controller running",
        "items": [
            {"id": "sofa-1", "title": "First", "status": "open", "type": "defect",
             "priority": "2", "queue": "ready", "step": "implement", "waiting": False},
            {"id": "sofa-2", "title": "<script>title</script>", "status": "open", "type": "chore",
             "priority": "3", "queue": "ready", "step": "classify", "waiting": False},
            {"id": "sofa-3", "title": "Waiting", "status": "in_progress", "type": "defect",
             "priority": "1", "queue": "ops", "step": "human-gate", "waiting": True},
            {"id": "sofa-4", "title": "Done", "status": "closed", "type": "chore",
             "priority": "2", "queue": "ready", "step": "", "waiting": False},
        ],
    }
    base.update(overrides)
    return base


class DashboardM1RouteTests(unittest.TestCase):
    def test_common_header_links_every_url_addressable_tab(self):
        server, thread = _start_server(_snapshot())
        try:
            port = server.server_address[1]
            for route in ("/", "/inputs", "/in-progress", "/completed",
                          "/inbox", "/experiments", "/settings"):
                status, headers, body = _get(port, route)
                self.assertEqual(status, 200, route)
                self.assertIn("text/html", headers.get("Content-Type"))
                text = body.decode("utf-8")
                for _key, label, href in dashboard.TABS:
                    self.assertIn(f'href="{href}"', text)
                    self.assertIn(label, text)
        finally:
            _stop_server(server, thread)

    def test_item_api_filters_and_paginates_server_side(self):
        server, thread = _start_server(_snapshot())
        try:
            port = server.server_address[1]
            status, _headers, body = _get(port, "/api/items?queue=ready&status=open&page=1&page_size=1")
            self.assertEqual(status, 200)
            payload = json.loads(body.decode("utf-8"))
            self.assertEqual(payload["total"], 2)
            self.assertEqual(payload["pages"], 2)
            self.assertEqual(payload["page"], 1)
            self.assertEqual(payload["page_size"], 1)
            self.assertEqual([row["id"] for row in payload["items"]], ["sofa-1"])
            self.assertEqual(payload["filters"]["queue"], "ready")

            status, _headers, body = _get(port, "/api/items?queue=ready&status=open&page=2&page_size=1")
            payload = json.loads(body.decode("utf-8"))
            self.assertEqual([row["id"] for row in payload["items"]], ["sofa-2"])
        finally:
            _stop_server(server, thread)

    def test_html_list_tab_escapes_items_and_keeps_paging_links(self):
        server, thread = _start_server(_snapshot())
        try:
            port = server.server_address[1]
            status, _headers, body = _get(port, "/inputs?queue=ready&page=1&page_size=1")
            self.assertEqual(status, 200)
            text = body.decode("utf-8")
            self.assertIn("First", text)
            self.assertNotIn("<script>title</script>", text)
            self.assertIn("page=2", text)
            status, _headers, body = _get(port, "/inputs?queue=ready&page=2&page_size=1")
            self.assertEqual(status, 200)
            text = body.decode("utf-8")
            self.assertNotIn("<script>title</script>", text)
            self.assertIn("&lt;script&gt;title&lt;/script&gt;", text)
            self.assertIn("page=1", text)
        finally:
            _stop_server(server, thread)

    def test_snapshot_route_omits_full_item_list_but_items_route_pages_it(self):
        server, thread = _start_server(_snapshot())
        try:
            port = server.server_address[1]
            _status, _headers, body = _get(port, "/api/snapshot")
            payload = json.loads(body.decode("utf-8"))
            self.assertNotIn("items", payload)
            self.assertEqual(payload["project"], "chufu")
        finally:
            _stop_server(server, thread)

    def test_title_uses_plain_project_string_and_tables_have_headers(self):
        server, thread = _start_server(_snapshot(project="sofa", issues=1480))
        try:
            port = server.server_address[1]
            _status, _headers, body = _get(port, "/")
            text = body.decode("utf-8")
            self.assertIn("Sofa dashboard: sofa", text)
            self.assertNotIn("unknown", text.lower())
            self.assertIn("<th>field</th>", text)
            self.assertIn("Work Items by Queue", text)
        finally:
            _stop_server(server, thread)

    def test_static_tabs_use_provider_metadata_without_rebuilding_snapshot(self):
        calls = []
        provider = dashboard.SnapshotProvider(
            lambda: calls.append(1) or _snapshot(),
            {"project": "sofa", "ledger_path": "/ledger.db", "logs": "/repo/.sofa/logs",
             "repo": "/repo"},
        )
        server, thread = _start_server(provider)
        try:
            port = server.server_address[1]
            _status, _headers, body = _get(port, "/experiments")
            self.assertEqual(_status, 200)
            self.assertIn("Sofa dashboard: sofa", body.decode("utf-8"))
            _status, _headers, body = _get(port, "/settings")
            text = body.decode("utf-8")
            self.assertIn("/repo/.sofa/logs", text)
            self.assertIn("<th>setting</th>", text)
            self.assertEqual(calls, [])
            _status, _headers, _body = _get(port, "/api/snapshot")
            self.assertEqual(calls, [1])
        finally:
            _stop_server(server, thread)

    def test_read_panels_filter_by_lifecycle_and_inbox_state(self):
        server, thread = _start_server(_snapshot())
        try:
            port = server.server_address[1]
            _status, _headers, body = _get(port, "/in-progress")
            text = body.decode("utf-8")
            self.assertIn("Waiting", text)
            self.assertNotIn("Done", text)
            _status, _headers, body = _get(port, "/completed")
            self.assertIn("Done", body.decode("utf-8"))
            _status, _headers, body = _get(port, "/inbox")
            self.assertIn("Inbox", body.decode("utf-8"))
            self.assertIn("No open decisions", body.decode("utf-8"))
        finally:
            _stop_server(server, thread)


class DashboardM1RebuildTests(unittest.TestCase):
    def test_provider_is_called_per_request_and_pages_show_fresh_state(self):
        calls = []

        def provider():
            calls.append(1)
            return _snapshot(project=f"project-{len(calls)}", issues=len(calls))

        server, thread = _start_server(provider)
        try:
            port = server.server_address[1]
            _status, _headers, body = _get(port, "/api/snapshot")
            self.assertEqual(json.loads(body.decode("utf-8"))["project"], "project-1")
            _status, _headers, body = _get(port, "/api/snapshot")
            self.assertEqual(json.loads(body.decode("utf-8"))["project"], "project-2")
            _status, _headers, body = _get(port, "/")
            self.assertIn("project-3", body.decode("utf-8"))
            self.assertGreaterEqual(len(calls), 3)
        finally:
            _stop_server(server, thread)

    def test_cli_dashboard_passes_a_per_request_snapshot_provider(self):
        import contextlib
        import io
        from unittest import mock
        from sofa import project

        class Store:
            def __init__(self, issues):
                self.issues = issues

            def list(self):
                return list(self.issues)

        store = Store([{"id": "sofa-a", "title": "A", "labels": ["sofa:q-ready"]}])

        @contextlib.contextmanager
        def serving(_repo, _env):
            yield store

        out = io.StringIO()
        with mock.patch("sofa.project.project_root", return_value="repo"), \
                mock.patch("sofa.project.dashboard_context",
                           return_value=({"name": "proj"}, "ledger.db", "state")), \
                mock.patch("sofa.project.serving", side_effect=serving), \
                mock.patch("sofa.dashboard.serve") as serve, \
                mock.patch("sys.argv", ["sofa", "dashboard", "--port", "0", "repo"]), \
                mock.patch("sys.stdout", out):
            self.assertEqual(project.main(), 0)
            provider = serve.call_args.args[0]
            self.assertTrue(callable(provider))
            first = provider()
            self.assertEqual(first["issues"], 1)
            store.issues.append({"id": "sofa-b", "title": "B", "labels": []})
            second = provider()
            self.assertEqual(second["issues"], 2)

    def test_active_step_uses_issue_title_and_status_tables_show_headers(self):
        class Store:
            def list(self):
                return [{
                    "id": "sofa-abc123", "title": "Fix the widget",
                    "status": "in_progress", "labels": ["sofa:q-ready"],
                }]

        status = {"active_steps": [{"issue": "sofa-abc123", "step_log": "/logs/step.log"}]}
        with mock.patch("sofa.controller.request", return_value=status):
            with mock.patch("sofa.report._ledger", return_value={"requests": [], "runs": []}):
                data = dashboard.build(Store(), "ledger.db", "logs", "sofa", repo="/repo")
        self.assertEqual(data["active_steps"][0]["title"], "Fix the widget")
        html = dashboard._html(data).decode("utf-8")
        self.assertIn("Fix the widget", html)
        self.assertIn("title", html)
        self.assertNotIn("<th>transcript</th>", html)
        self.assertNotIn("/logs/step.log", html)

    def test_ledger_aggregate_shape_reports_real_figures(self):
        ledger = {
            "runs": {"done": 13528, "failed": 2947, "reserved": 2},
            "requests": 34339,
            "spent_pico_usd": 77_654_208_348_000,
            "cost": [{"provider": "strata", "pico_usd": 44_668_281_500_000}],
        }
        class Store:
            def list(self):
                return [{"id": "sofa-a", "labels": ["sofa:retry"]}]

        with mock.patch("sofa.controller.request", return_value=None):
            with mock.patch("sofa.report._ledger", return_value=ledger):
                data = dashboard.build(Store(), "ledger.db", "logs", "sofa", repo="/repo")
        self.assertEqual(data["ledger"],
                         {"spend": 77.654208348, "done": 13528, "failed": 2947,
                          "failures": {}, "retries": 2948})
        self.assertEqual(data["ledger_error"], "")

    def test_dashboard_context_uses_project_log_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "proj"
            repo.mkdir()
            _project, ledger, logs = project.dashboard_context(repo)
            self.assertEqual(ledger, repo / ".sofa" / "ledger.db")
            self.assertEqual(logs, repo / ".sofa" / "logs")

    def test_build_reads_mapping_issues_and_allow_lists_item_rows(self):
        class Store:
            def list(self):
                return [{
                    "id": "sofa-a", "title": "Map issue", "status": "open", "type": "defect",
                    "priority": 2, "labels": ["sofa:q-ready", "sofa:next-implement"],
                    "metadata": {"sofa": {"next_step": "fallback"}},
                }]

        data = dashboard.build(Store(), "ledger.db", "logs", {"name": "proj"})
        self.assertEqual(data["items"], [{
            "id": "sofa-a", "title": "Map issue", "status": "open", "type": "defect",
            "kind": "task", "work_class": "unclassified",
            "priority": "2", "queue": "ready", "step": "implement", "waiting": False,
            "waiting_count": 0, "created_at": "", "execution_order": 0, "model": "",
        }])


if __name__ == "__main__":
    unittest.main()
