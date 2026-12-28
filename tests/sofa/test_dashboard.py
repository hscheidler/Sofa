"""Dashboard guards: the read-only report helpers and the dashboard core.

The branch task sofa-b22abe8d ("Add read-only report helpers") guards report.queue_groups, report.recent_runs
and the build() key set. The dashboard core (sofa-0647d04d) guards the sofa.dashboard module's contract. Both
sides added a file named tests/sofa/test_dashboard.py, so the two test sets are merged here (add/add conflict).
"""
import http.client
import inspect
import json
import os
import re
import socket
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from sofa import report

_DASHBOARD = Path(__file__).resolve().parents[2] / "src" / "sofa" / "dashboard.py"

_WRITES = re.compile(
    r"store\.(create|update|close)"
    r"|sqlite3\.connect\((?![^)]*mode=ro)"
    r"|\.write_text\(|\.write_bytes\("
)

# The only bind literal the dashboard may carry: loopback on an ephemeral
# port. The pattern tolerates whitespace inside the tuple so a reformat
# cannot hide a second bind literal from the case below.
_LOOPBACK_BIND = re.compile(r'\(\s*"127\.0\.0\.1"\s*,\s*0\s*\)')

# Outbound sensor (C1/C2, C-no-egress): the dashboard serves the loopback
# listener and never makes an outbound request. Server-side http.server and
# bind( are the listener itself and stay allowed; no blanket no-network claim
# is made, so the retarget keeps the loopback sensor and adds this one.
_OUTBOUND = re.compile(
    r"urllib\.request|urlopen|urlretrieve"
    r"|requests\.|http\.client|httpx\.|aiohttp"
    r"|socket\.create_connection"
)


class DashboardTests(unittest.TestCase):
    def test_queue_groups_by_label(self):
        # Done criterion C3: sofa:q-* labels group under that queue; an issue without a
        # sofa:q-* label lands in the default bucket; the grouping is stable, so members
        # are ordered independently of the caller's input order.
        issues = [
            {"id": "sofa-a", "labels": ["sofa:q-ready-for-implementation"]},
            {"id": "sofa-b", "labels": ["sofa:waiting"]},
            {"id": "sofa-c", "labels": []},
            {"id": "sofa-d", "labels": ["sofa:q-failed-work", "sofa:q-ready-for-implementation"]},
        ]
        groups = report.queue_groups(issues)
        self.assertEqual(groups["sofa:q-ready-for-implementation"], ["sofa-a", "sofa-d"])
        self.assertEqual(groups["sofa:q-failed-work"], ["sofa-d"])
        self.assertEqual(groups["default"], ["sofa-b", "sofa-c"])
        self.assertEqual(groups, report.queue_groups(list(reversed(issues))))

    def test_recent_runs_reads_ledger_read_only(self):
        # Done criterion C4: newest-first rows carrying id, item, step, state, timestamp,
        # error and error_class; the ledger is opened mode=ro; no table changes.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            conn = sqlite3.connect(str(path))
            with conn:
                conn.execute("CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT,"
                             " timestamp TEXT, error TEXT, error_class TEXT)")
                conn.execute("INSERT INTO runs VALUES"
                             " ('r1','sofa-1','plan','done','2026-12-09T01:00:00','','')")
                conn.execute("INSERT INTO runs VALUES ('r2','sofa-2','implement','failed',"
                             " '2026-12-09T02:00:00','Refused: claim changed','fatal')")
                conn.execute("INSERT INTO runs VALUES"
                             " ('r3','sofa-3','plan','done','2026-12-09T03:00:00','','')")
            conn.close()
            real_connect = sqlite3.connect
            opens = []

            def spy(*args, **kwargs):
                opens.append(args)
                return real_connect(*args, **kwargs)

            with mock.patch("sofa.report.sqlite3.connect", side_effect=spy):
                rows = report.recent_runs(path, 2)
            self.assertTrue(opens, "recent_runs must open the ledger through sqlite3")
            self.assertIn("mode=ro", str(opens[0][0]))   # read-only, never a read-write handle
            # The open recent_runs performs is the ledger's own read-only URI, so the
            # mutation that proves this pin is dropping mode=ro from _read_only's connect
            # (src/sofa/report.py), the one connect both _ledger and recent_runs use.
            self.assertIn(Path(path).as_uri(), str(opens[0][0]))
            self.assertEqual([r["id"] for r in rows], ["r3", "r2"])   # newest first, limit honored
            self.assertEqual(set(rows[0]), {"id", "item", "step", "state",
                                            "timestamp", "error", "error_class"})
            self.assertEqual(rows[0]["error"], "")   # a done run carries no error
            self.assertEqual(rows[1]["error"], "Refused: claim changed")
            self.assertEqual(rows[1]["error_class"], "fatal")
            with sqlite3.connect(str(path)) as check:    # the ledger is unchanged
                self.assertEqual(check.execute("SELECT COUNT(*) FROM runs").fetchone()[0], 3)
        # The report module keeps the read-only opener idiom (src/sofa/report.py:101);
        # dropping mode=ro anywhere in it is a caller-visible write risk.
        self.assertGreaterEqual(inspect.getsource(report).count("?mode=ro"), 1)

    def test_recent_runs_never_exceeds_the_requested_limit(self):
        # SQLite reads a negative LIMIT as "no upper bound"; recent_runs clamps it, so a
        # caller that asks for no rows gets an empty slice, never the whole history.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            conn = sqlite3.connect(str(path))
            with conn:
                conn.execute("CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT,"
                             " timestamp TEXT, error TEXT, error_class TEXT)")
                conn.execute("INSERT INTO runs VALUES"
                             " ('r1','sofa-1','plan','done','2026-12-09T01:00:00','','')")
            conn.close()
            self.assertEqual(report.recent_runs(path, 0), [])
            self.assertEqual(report.recent_runs(path, -1), [])

    def test_build_key_set_is_unchanged(self):
        # Done criterion C2: build()'s caller-visible key set stays exactly as it is; the
        # new dashboard helpers must not be wired into (nor remove keys from) this dict.
        class Store:
            def list(self, **kw):
                return []

            def ready(self, **kw):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            data = report.build(Store(), Path(tmp) / "absent-ledger.db", tmp, "sofa")
        self.assertEqual(set(data), {"project", "date", "issues", "incoming", "backlog",
                                     "completed", "tasks", "tasks_completed", "input_queues",
                                     "internal", "parked", "outputs", "failed", "ledger",
                                     "budget"})

    def test_http_routes(self):
        # Done criterion C6: / returns 200 HTML; /api/snapshot returns 200
        # JSON equal to the snapshot; an unknown path is 404; the server is
        # bound only to 127.0.0.1 (no host option; loopback hardcoded).
        # Red before implementation: serve()/make_server() do not exist yet;
        # the implementing step must satisfy this contract as written.
        import sofa.dashboard as dashboard

        self.assertTrue(
            callable(getattr(dashboard, "serve", None)),
            "sofa.dashboard.serve is part of the contract",
        )
        snapshot = {
            "project": "chufu",
            "issues": 3,
            "queues": {"backlog": 2},
            "steps": {"implement": 1},
            "controller": "controller stopped",
            "ledger": {
                "spend": 1.0,
                "done": 1,
                "failed": 0,
                "retries": 0,
                "failures": {},
            },
        }
        server, thread = _start_server(snapshot)
        try:
            port = server.server_address[1]
            self.assertEqual(
                server.server_address[0],
                "127.0.0.1",
                "dashboard must bind the loopback address only",
            )
            status, headers, body = _get(port, "/")
            self.assertEqual(status, 200)
            self.assertIn("text/html", headers.get("Content-Type", ""))
            self.assertIn("chufu", body.decode("utf-8"))
            status, headers, body = _get(port, "/api/snapshot")
            self.assertEqual(status, 200)
            self.assertIn("application/json", headers.get("Content-Type", ""))
            self.assertEqual(json.loads(body.decode("utf-8")), snapshot)
            status, _, _ = _get(port, "/definitely-not-a-route")
            self.assertEqual(status, 404)
        finally:
            _stop_server(server, thread)
        # Mutation addressability: the design literal binds ("127.0.0.1",0)
        # exactly once; a wildcard host must fail this case.
        source = _DASHBOARD.read_text(encoding="utf-8")
        self.assertEqual(source.count('("127.0.0.1",0)'), 1)

    def test_dashboard_module_makes_no_outbound_requests(self):
        # C1/C2 (C-no-egress): the dashboard serves the loopback listener and
        # never makes an outbound request; the _OUTBOUND sensor at module top
        # fails the moment dashboard.py grows urllib.request/urlopen,
        # urlretrieve, requests, http.client, httpx, aiohttp or a raw socket
        # connect. http.server and bind( are the loopback listener itself and
        # stay allowed: no blanket no-network claim is asserted here.
        source = _DASHBOARD.read_text(encoding="utf-8")
        self.assertIsNone(
            _OUTBOUND.search(source),
            "dashboard.py must not make outbound network requests",
        )

    def test_transcript_route_confined(self):
        # Done criterion C7: /transcript/<basename> serves the known
        # state/steps/step-*.log files (created by src/sofa/activity.py:101)
        # and refuses everything else with 404: ../, absolute paths, encoded
        # traversal, symlink escape and directory listing.
        # Red before implementation.
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            steps = state / "steps"
            steps.mkdir()
            (steps / "step-1.log").write_text("step one transcript\n",
                                              encoding="utf-8")
            (steps / "step-2.log").write_text("step two transcript\n",
                                              encoding="utf-8")
            (state / "secret.txt").write_text("outside the steps dir\n",
                                              encoding="utf-8")
            (steps / "sub").mkdir()
            linked = True
            try:
                os.symlink("../secret.txt", str(steps / "escape.log"))
            except (NotImplementedError, OSError):
                linked = False
            server, thread = _start_server({"project": "chufu"}, str(state))
            try:
                port = server.server_address[1]
                status, _, body = _get(port, "/transcript/step-1.log")
                self.assertEqual(status, 200)
                self.assertEqual(body, b"step one transcript\n")
                status, _, _ = _get(port, "/transcript/step-2.log")
                self.assertEqual(status, 200)
                for route in (
                    "/transcript/missing.log",
                    "/transcript/../secret.txt",
                    "/transcript/%2e%2e/secret.txt",
                    "/transcript//etc/passwd",
                    "/transcript/%2Fetc%2Fpasswd",
                    "/transcript/%00",
                    "/transcript/x%00y",
                    "/transcript/",
                    "/transcript/sub",
                ):
                    status, _, _ = _get(port, route)
                    self.assertEqual(status, 404, route)
                if linked:
                    status, _, _ = _get(port, "/transcript/escape.log")
                    self.assertEqual(status, 404, "symlink escape must 404")
            finally:
                _stop_server(server, thread)
        # Mutation addressability: the route prefix is pinned once; renaming
        # it must fail this case (known step logs no longer served).
        source = _DASHBOARD.read_text(encoding="utf-8")
        self.assertEqual(source.count('"/transcript/"'), 1)

    def test_idle_connection_does_not_block_other_viewers(self):
        # Finding 5a6ac932: a connection that sends nothing must not hold the
        # accept loop; another viewer still gets / while the socket is idle.
        server, thread = _start_server({"project": "chufu"})
        idle = None
        try:
            port = server.server_address[1]
            idle = socket.create_connection(("127.0.0.1", port), timeout=10)
            status, _, body = _get(port, "/")
            self.assertEqual(status, 200)
            self.assertIn("chufu", body.decode("utf-8"))
        finally:
            if idle is not None:
                idle.close()
            _stop_server(server, thread)

    def test_a_client_disconnect_mid_reply_is_not_an_unhandled_exception(self):
        # Browsers routinely close the socket while a page or JSON response is
        # being written; the handler must drop the connection quietly instead
        # of letting socketserver print a BrokenPipeError traceback.
        from sofa import dashboard
        for error in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            with self.subTest(error=error.__name__):
                handler = object.__new__(dashboard._DashboardHandler)
                handler.close_connection = False
                handler.send_response = mock.Mock()
                handler.send_header = mock.Mock()
                handler.end_headers = mock.Mock()
                handler.wfile = mock.Mock()
                handler.wfile.write.side_effect = error()
                handler._reply(200, "text/plain; charset=utf-8", b"body")
                self.assertTrue(handler.close_connection)

    def test_html_escapes_untrusted_text(self):
        # Done criterion C8: issue title, park reason and error carrying
        # <script> reach the / body only through html.escape; the raw markup
        # must never appear. Untrusted fields travel as snapshot["issues"][i]
        # keys id/title/park_reason/error. Red before implementation.
        snapshot = {
            "project": "chufu",
            "issues": [
                {
                    "id": "sofa-x",
                    "title": "<script>title</script>",
                    "park_reason": "<script>park</script>",
                    "error": "<script>error</script>",
                }
            ],
        }
        server, thread = _start_server(snapshot)
        try:
            port = server.server_address[1]
            status, _, body = _get(port, "/")
            self.assertEqual(status, 200)
            text = body.decode("utf-8")
            self.assertNotIn("<script>", text)
            self.assertIn("&lt;script&gt;title&lt;/script&gt;", text)
            self.assertIn("&lt;script&gt;park&lt;/script&gt;", text)
            self.assertIn("&lt;script&gt;error&lt;/script&gt;", text)
        finally:
            _stop_server(server, thread)
        # Mutation addressability: untrusted text reaches the body only via
        # the pinned escape helper, canonical shape:
        #   def _esc(value):
        #       return html.escape(str(value))
        # Dropping the escape must fail this case.
        source = _DASHBOARD.read_text(encoding="utf-8")
        self.assertEqual(source.count("def _esc("), 1)
        self.assertIn("return html.escape(str(value))", source)

    def test_cli_dashboard_dispatches(self):
        # Done criterion C10: `sofa dashboard --port 0` parses, resolves the
        # project root via project_root, and calls dashboard.serve once;
        # `sofa report` still reaches its own dispatch branch and its --json
        # output stays the report build's JSON. Red before the wiring change
        # lands: argparse rejects --port and nothing calls dashboard.serve,
        # so the implementing step must satisfy this contract as written.
        import io
        import json
        import subprocess
        import tempfile
        from sofa import project
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "proj"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True,
                           capture_output=True, timeout=60)
            with mock.patch("sofa.project.serving") as serving_ctx:
                serving_ctx.return_value.__enter__.return_value = mock.MagicMock()
                with mock.patch("sofa.project.project_root",
                                return_value=repo) as root:
                    with mock.patch("sofa.dashboard.serve") as serve:
                        with mock.patch("sys.argv",
                                        ["sofa", "dashboard", "--port", "8080",
                                         str(repo)]):
                            project.main()  # parses; an argparse exit fails the case
                    root.assert_called_once()
                    serve.assert_called_once()
                    self.assertEqual(serve.call_args.kwargs.get("port"), 8080)
                # the invariant half: report keeps its own branch.
                with mock.patch("sofa.report.build",
                                return_value={"project": "p"}) as build:
                    with mock.patch("sofa.project_config.ledger_path",
                                    return_value=Path("ledger.db")):
                        with mock.patch("sofa.project_config.state_dir",
                                        return_value=Path("state")):
                            out = io.StringIO()
                            with mock.patch("sys.argv",
                                            ["sofa", "report", "--json", str(repo)]):
                                with mock.patch("sys.stdout", out):
                                    self.assertEqual(project.main(), 0)
                build.assert_called_once()
                self.assertEqual(json.loads(out.getvalue()), {"project": "p"})


def _start_server(snapshot, state_dir=None):
    """Start the dashboard server on a thread; return (server, thread).

    Contract the implementing step must satisfy (task sofa-6666c39d):
    ``sofa.dashboard.make_server(snapshot, state_dir=None)`` returns an
    HTTPServer already bound to ("127.0.0.1", 0); ``serve(snapshot,
    state_dir=None)`` prints the URL and serves until Ctrl-C. The
    transcript root is <state_dir>/steps.
    """
    from sofa.dashboard import make_server

    server = make_server(snapshot, state_dir)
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


class _Issue:
    """Issue protocol build consumes: a labels list and a metadata dict."""

    def __init__(self, labels, metadata):
        self.labels = labels
        self.metadata = metadata


class _FakeStore:
    """Fake store: replays the given issues and counts list() calls."""

    def __init__(self, issues):
        self._issues = issues
        self.list_calls = 0

    def list(self):
        self.list_calls += 1
        return list(self._issues)


def _build(store):
    # Imported here, not at module scope: with ``sofa.dashboard`` absent each
    # guard fails on its own case (C-backlog-grouping red-before proof) instead
    # of the loader reporting a single import failure for the module.
    from sofa.dashboard import build

    return build(store, Path("ledger.jsonl"), Path("logs"), {"name": "chufu"})


class BacklogTests(unittest.TestCase):
    """Guards for the dashboard core; each comment names its criterion."""

    def test_queue_count_comes_from_the_sofa_q_label(self):
        # C-backlog-grouping: queue counted from the sofa:q- label.
        store = _FakeStore(
            [
                _Issue(["sofa:q-backlog", "sofa:next-implement"], {}),
                _Issue(["sofa:q-backlog"], {}),
                _Issue(["sofa:q-ops"], {}),
            ]
        )
        data = _build(store)
        self.assertEqual(data["queues"], {"backlog": 2, "ops": 1})

    def test_step_count_comes_from_the_sofa_next_label(self):
        # C-backlog-grouping: step counted from the sofa:next- label.
        store = _FakeStore(
            [
                _Issue(["sofa:q-backlog", "sofa:next-implement"], {}),
                _Issue(["sofa:q-backlog", "sofa:next-review"], {}),
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"implement": 1, "review": 1})

    def test_step_pending_label_and_metadata_fallback_count_once(self):
        # C-backlog-grouping: step-pending label wins and the metadata
        # fallback must not count the same issue a second time.
        store = _FakeStore(
            [
                _Issue(
                    ["sofa:q-backlog", "sofa:step-pending"],
                    {"sofa.next_step": "verify"},
                )
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"step-pending": 1})

    def test_metadata_next_step_is_the_fallback_without_step_labels(self):
        # C-backlog-grouping: metadata sofa.next_step is the last fallback.
        store = _FakeStore(
            [_Issue(["sofa:q-backlog"], {"sofa.next_step": "verify"})]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"verify": 1})

    def test_issues_are_read_once_via_store_list(self):
        # C-backlog-grouping / C-readonly-diff: read issues exactly once.
        store = _FakeStore([_Issue(["sofa:q-backlog"], {})])
        _build(store)
        self.assertEqual(store.list_calls, 1)

    def test_dashboard_module_serves_loopback_only(self):
        # C2-loopback-contract-pinned: exactly one bind literal, the loopback
        # address on an ephemeral port (whitespace inside the tuple allowed,
        # a wildcard host or a second bind is not), and make_server exposes
        # no host/addr parameter, so a caller cannot widen what the dashboard
        # serves.
        from sofa.dashboard import make_server

        source = _DASHBOARD.read_text(encoding="utf-8")
        self.assertEqual(
            len(_LOOPBACK_BIND.findall(source)),
            1,
            "dashboard.py must carry exactly one loopback bind literal",
        )
        self.assertNotIn(
            '"0.0.0.0"',
            source,
            "dashboard.py must never bind a wildcard address",
        )
        parameters = inspect.signature(make_server).parameters
        self.assertNotIn("host", parameters)
        self.assertNotIn("addr", parameters)

    def test_the_stale_no_network_claim_is_gone(self):
        # C1-stale-claim-gone: the retarget replaced the claim instead of
        # keeping both. The tokens are split, so this case cannot satisfy its
        # own grep and no full claim name is left in this module; a stale
        # claim restored beside the loopback one fails here as well as in the
        # guard (tests/sofa/test_dashboard_sensor_retarget_guard.py).
        source = Path(__file__).read_text(encoding="utf-8")
        self.assertNotIn("test_dashboard_module_has" "_no_network_code", source)
        self.assertIn("test_dashboard_module_serves" "_loopback_only", source)

    def test_outbound_sensor_is_retargeted_add_only(self):
        # C6-retarget-add-only: the retarget adds the outbound sensor, never
        # keeps stale and new side by side: the stale blanket pattern name
        # and its core must stay out of this module, and the loopback sensor
        # case must stay beside the outbound one. Split tokens keep this case
        # from matching its own greps, as in the stale-claim case above.
        source = Path(__file__).read_text(encoding="utf-8")
        self.assertNotIn(
            "_NET" "WORK",
            source,
            "the stale blanket pattern must not return beside _OUTBOUND",
        )
        self.assertNotIn(
            "http\\.server|bind\\(",
            source,
            "the blanket socket|http.server|bind( claim must not return",
        )
        self.assertIn("test_dashboard_module_serves" "_loopback_only", source)
        self.assertIn(
            "test_dashboard_module_makes" "_no_outbound_requests", source
        )
        # C6-mutation-addressable: the retargeted sensor must fire on an
        # outbound-appended copy of the serving module and stay quiet on the
        # tree itself, so an outbound call added beside this case turns it red
        # instead of leaving this add-only guard green under the mutation.
        dashboard = _DASHBOARD.read_text(encoding="utf-8")
        outbound_copy = (
            dashboard + "\nimport urllib.request\n"
            "urllib.request.urlopen('http://x')\n"
        )
        self.assertIsNotNone(_OUTBOUND.search(outbound_copy))
        self.assertIsNone(_OUTBOUND.search(dashboard))

    def test_outbound_sensor_matches_each_outbound_needle(self):
        # C2-pattern-strength: the _OUTBOUND sensor must fire on every
        # outbound needle, so a weakened pattern (an alternative dropped)
        # fails here even though the tree itself carries no outbound call
        # yet; the absence case above pins the serving module, this one the
        # sensor's own strength.
        for needle in (
            "import urllib.request",
            "from urllib.request import urlopen",
            "urlopen('http://x')",
            "urlretrieve('http://x')",
            "requests.get('http://x')",
            "import http.client",
            "httpx.get('http://x')",
            "import aiohttp",
            "socket.create_connection(('h', 80))",
        ):
            with self.subTest(needle=needle):
                self.assertIsNotNone(_OUTBOUND.search(needle), needle)

    def test_dashboard_module_never_writes(self):
        # C-readonly-diff: no store.create/update/close, no sqlite open
        # without mode=ro, no Path.write_text/write_bytes.
        source = _DASHBOARD.read_text(encoding="utf-8")
        match = _WRITES.search(source)
        self.assertIsNone(match, "dashboard.py must stay read-only")

    def test_next_step_label_wins_over_step_pending_and_metadata(self):
        # Finding 9101ff48: sofa:next- beats sofa:step-pending and the
        # metadata fallback; the issue is counted once, under the next- step.
        store = _FakeStore(
            [
                _Issue(
                    ["sofa:q-backlog", "sofa:next-implement", "sofa:step-pending"],
                    {"sofa.next_step": "verify"},
                )
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"implement": 1})
        self.assertEqual(data["issues"], 1)

    def test_render_prints_populated_tables(self):
        # Finding 7535a87a: render() text output for a populated mapping.
        from sofa.dashboard import render

        data = {
            "project": "chufu",
            "queues": {"backlog": 2},
            "steps": {"implement": 1},
        }
        text = render(data)
        self.assertEqual(text.splitlines()[0], "Sofa dashboard: chufu")
        self.assertIn("backlog", text)
        self.assertIn("implement", text)
        self.assertTrue(text.endswith("\n"), "render ends with a newline")
        self.assertFalse(text.endswith("\n\n"), "render has no trailing blank line")
        self.assertEqual(text, text.rstrip("\n") + "\n")

    def test_render_reports_empty_counts_and_unknown_project(self):
        # Finding 7535a87a: empty queues/steps branch and project fallback.
        from sofa.dashboard import render

        text = render({"project": None, "queues": {}, "steps": {}})
        self.assertIn("Sofa dashboard: unknown", text)
        self.assertIn("No queue counts.", text)
        self.assertIn("No step counts.", text)
        self.assertTrue(text.endswith("\n"))
        self.assertFalse(text.endswith("\n\n"))


class ActiveStepTests(unittest.TestCase):
    """Guards for the controller status view; each comment names its criterion.

    Red before implementation (the criteria mark the behaviour absent today).
    Seams pinned here: ``build`` takes the repository as the ``repo`` keyword,
    reads the controller status through the ``sofa.controller.request`` module
    attribute (src/sofa/controller.py:161) and the ledger through
    ``sofa.report._ledger`` (src/sofa/report.py:101); both are patched here.
    """

    def test_a_none_status_renders_controller_stopped(self):
        # C-active-stopped: request returns None -> "controller stopped",
        # no crash.
        from sofa.dashboard import build, render

        ledger = {"requests": [], "runs": []}
        with mock.patch("sofa.controller.request", return_value=None) as request:
            with mock.patch("sofa.report._ledger", return_value=ledger):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        request.assert_called_once()
        self.assertEqual(data["controller"], "controller stopped")
        self.assertIn("controller stopped", render(data))

    def test_a_raising_request_renders_controller_unreachable(self):
        # Fallback pinned: only the documented None contract means "stopped";
        # an exception is a distinct state and the build does not crash.
        from sofa.dashboard import build, render

        ledger = {"requests": [], "runs": []}
        with mock.patch(
            "sofa.controller.request", side_effect=RuntimeError("timeout")
        ):
            with mock.patch("sofa.report._ledger", return_value=ledger):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        self.assertEqual(data["controller"], "controller unreachable")
        self.assertEqual(data["active_steps"], [])
        text = render(data)
        self.assertIn("controller unreachable", text)
        self.assertNotIn("controller stopped", text)

    def test_active_steps_render_issue_id_and_absolute_step_log(self):
        # C-active-transcript: entry carries the issue id and the step_log
        # path resolved to an absolute path under the repo.
        from sofa.dashboard import build, render

        status = {
            "active_steps": [
                {"issue": "sofa-abc123", "step_log": "logs/run-1/step.log"}
            ]
        }
        ledger = {"requests": [], "runs": []}
        with mock.patch("sofa.controller.request", return_value=status):
            with mock.patch("sofa.report._ledger", return_value=ledger):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        entry = data["active_steps"][0]
        self.assertEqual(entry["issue"], "sofa-abc123")
        step_log = Path(entry["step_log"])
        self.assertTrue(step_log.is_absolute(), "step_log must be absolute")
        self.assertEqual(step_log.parent.name, "run-1")
        self.assertEqual(step_log.name, "step.log")
        self.assertIn("sofa-abc123", render(data))
        self.assertIn(entry["step_log"], render(data))


class LedgerTests(unittest.TestCase):
    """Guard for the ledger figures (C-ledger-figures).

    The fake ledger mirrors ``report._ledger``: chronological ``requests``
    with pico-USD ``cost``, ``runs`` with ``state`` and ``error_class``.
    Figures: spend = sum(cost) / 1e12; done/failed from runs.state; failures
    grouped by runs.error_class; retries = sofa:retry labels on issues plus
    failed runs (src/sofa/planning.py:636-642).
    """

    def test_ledger_figures_come_from_the_read_only_ledger(self):
        from sofa.dashboard import build, render

        ledger = {
            "requests": [
                {"cost": 3_000_000_000_000},
                {"cost": 1_000_000_000_000},
            ],
            "runs": [
                {"state": "done"},
                {"state": "done"},
                {"state": "failed", "error_class": "sofa:transient"},
            ],
        }
        store = _FakeStore([_Issue(["sofa:q-backlog", "sofa:retry"], {})])
        with mock.patch("sofa.controller.request", return_value=None):
            with mock.patch(
                "sofa.report._ledger", return_value=ledger
            ) as ledger_reader:
                data = build(
                    store,
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        ledger_reader.assert_called_once_with(Path("ledger.jsonl"))
        figures = data["ledger"]
        self.assertEqual(figures["spend"], 4.0)
        self.assertEqual(figures["done"], 2)
        self.assertEqual(figures["failed"], 1)
        self.assertEqual(figures["failures"], {"sofa:transient": 1})
        self.assertEqual(figures["retries"], 2)
        text = render(data)
        self.assertIn("Ledger", text)
        self.assertIn("spend: 4.0", text)
        self.assertIn("done: 2", text)
        self.assertIn("failed: 1", text)
        self.assertIn("retries: 2", text)
        self.assertIn("sofa:transient", text)

    def test_unreadable_ledger_renders_a_marker_not_zero_figures(self):
        # Fallback pinned: a raising reader is a distinct state, never zero
        # figures that look like a valid empty project.
        from sofa.dashboard import build, render

        with mock.patch("sofa.controller.request", return_value=None):
            with mock.patch(
                "sofa.report._ledger", side_effect=RuntimeError("ledger locked")
            ):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        self.assertEqual(data["ledger_error"], "ledger locked")
        self.assertEqual(data["recent"], [])
        text = render(data)
        self.assertIn("ledger unreadable: ledger locked", text)
        self.assertNotIn("spend:", text)
        self.assertNotIn("done:", text)

    def test_non_mapping_ledger_renders_the_unreadable_marker(self):
        # Fallback pinned: a reader that returns no mapping is unreadable too.
        from sofa.dashboard import build, render

        with mock.patch("sofa.controller.request", return_value=None):
            with mock.patch(
                "sofa.report._ledger", return_value=["not", "a", "mapping"]
            ):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        self.assertEqual(data["recent"], [])
        self.assertIn("ledger unreadable:", render(data))


class ReadOnlyTests(unittest.TestCase):
    """Guard for read-only ledger access (C-ledger-readonly)."""

    def test_dashboard_build_leaves_the_ledger_file_untouched(self):
        # Ledger bytes and mtime unchanged after build; the ledger is reached
        # only through report._ledger (patched here; ?mode=ro lives inside it).
        from sofa.dashboard import build

        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "ledger.sqlite3"
            ledger_path.write_bytes(b"ledger-bytes")
            mtime_before = ledger_path.stat().st_mtime_ns
            with mock.patch("sofa.controller.request", return_value=None):
                with mock.patch(
                    "sofa.report._ledger", return_value={"requests": [], "runs": []}
                ):
                    build(
                        _FakeStore([]),
                        ledger_path,
                        Path(tmp) / "logs",
                        {"name": "chufu"},
                        repo=tmp,
                    )
            self.assertEqual(ledger_path.read_bytes(), b"ledger-bytes")
            self.assertEqual(ledger_path.stat().st_mtime_ns, mtime_before)


class RecentTests(unittest.TestCase):
    """Guard for the recent-runs view (C-recent-view).

    The ledger's ``runs`` list is chronological; the dashboard renders the
    last N runs newest-first, synthesized in memory: no file may appear
    anywhere under the state directory.
    """

    def test_recent_runs_are_synthesized_and_nothing_is_written(self):
        from sofa.dashboard import build, render

        ledger = {
            "requests": [],
            "runs": [
                {"id": "run-1", "state": "done"},
                {"id": "run-2", "state": "failed"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            before = sorted(str(path) for path in Path(tmp).rglob("*"))
            with mock.patch("sofa.controller.request", return_value=None):
                with mock.patch("sofa.report._ledger", return_value=ledger):
                    data = build(
                        _FakeStore([]),
                        Path(tmp) / "ledger.sqlite3",
                        Path(tmp) / "logs",
                        {"name": "chufu"},
                        repo=tmp,
                    )
            self.assertEqual(
                [run["id"] for run in data["recent"]], ["run-2", "run-1"]
            )
            self.assertEqual(data["recent"][0]["state"], "failed")
            self.assertIn("run-2", render(data))
            after = sorted(str(path) for path in Path(tmp).rglob("*"))
            self.assertEqual(after, before)

    def test_recent_runs_keep_only_the_newest_limit(self):
        # C-recent-view tail boundary: more runs than RECENT_LIMIT render
        # exactly the last RECENT_LIMIT, newest first, and still write nothing.
        from sofa.dashboard import RECENT_LIMIT, build, render

        runs = [{"id": f"run-{index}", "state": "done"} for index in range(1, 8)]
        ledger = {"requests": [], "runs": runs}
        with tempfile.TemporaryDirectory() as tmp:
            before = sorted(str(path) for path in Path(tmp).rglob("*"))
            with mock.patch("sofa.controller.request", return_value=None):
                with mock.patch("sofa.report._ledger", return_value=ledger):
                    data = build(
                        _FakeStore([]),
                        Path(tmp) / "ledger.sqlite3",
                        Path(tmp) / "logs",
                        {"name": "chufu"},
                        repo=tmp,
                    )
            self.assertEqual(len(runs), 7)
            self.assertEqual(RECENT_LIMIT, 5)
            self.assertEqual(
                [run["id"] for run in data["recent"]],
                ["run-7", "run-6", "run-5", "run-4", "run-3"],
            )
            text = render(data)
            self.assertIn("run-7", text)
            self.assertNotIn("run-1 ", text)
            self.assertNotIn("run-2 ", text)
            after = sorted(str(path) for path in Path(tmp).rglob("*"))
            self.assertEqual(after, before)


class DashboardCliTests(unittest.TestCase):
    """Guards for the sofa dashboard CLI wiring (src/sofa/project.py).

    Added by protect-tests for the wire-dashboard-CLI task; red before
    implementation because the dashboard action does not exist in the CLI
    yet. Each case carries its done criterion and belongs to the protected
    set the implementing step may not edit.
    """

    def test_sofa_dashboard_cli_help_contract(self):
        # C-cli: the subparser metavar lists dashboard; `sofa dashboard
        # --help` exits 0, names the read-only view and offers --json and the
        # optional project argument beside report; and the verify-done
        # command `python -m sofa.project dashboard --help` itself runs.
        # The metavar membership is derived from the registered public
        # subcommands: scripts and completions read it, and a new public
        # registration must be admitted without a literal edit.
        import io
        import os
        import subprocess
        import sys
        from sofa import project
        import argparse
        actions = next(
            action for action in project.build_parser()._actions
            if isinstance(action, argparse._SubParsersAction)
        )
        public_names = {
            name for name in actions.choices if not name.startswith("_")
        }
        with mock.patch.dict(os.environ, {"COLUMNS": "200"}):
            out = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "--help"]):
                with mock.patch("sys.stdout", out):
                    with self.assertRaises(SystemExit) as stopped:
                        project.main()
            self.assertEqual(stopped.exception.code, 0)
            usage = out.getvalue()
            match = re.search(r"\{([^}]*)\}", usage)
            self.assertIsNotNone(match, usage)
            listed = set(match.group(1).split(","))
            self.assertEqual(listed, public_names)
            self.assertIn("list", listed)
            self.assertIn("reconcile-prs", listed)
            self.assertIn("quality", listed)
            self.assertNotIn("_controller", listed)
            self.assertNotIn("_plan", listed)
            out = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "dashboard", "--help"]):
                with mock.patch("sys.stdout", out):
                    with self.assertRaises(SystemExit) as stopped:
                        project.main()
            self.assertEqual(stopped.exception.code, 0)
            text = out.getvalue()
            self.assertIn("read-only", text.lower())
            self.assertRegex(text, r"(?<![\w-])--json(?![\w-])")
            self.assertRegex(text, r"\[project\]")
            # Mutation targets stay addressable: pin the wiring the asserts
            # above read (the shape of the report block it is cloned from).
            source = inspect.getsource(project)
            # Retargeted to behaviour (sofa-df1d14558bbf46cbeb2239c76866e8a4,
            # criterion C5-dashboard-pin-green): the optional project argument
            # is pinned by the `\[project\]` usage regex above plus the root
            # metavar that lists dashboard; no source-text pin for project is
            # kept, so a reworded subparser call cannot break this sensor.
            self.assertIn('dashboard.add_argument("--json"', source)
        probe = subprocess.run(
            [sys.executable, "-m", "sofa.project", "dashboard", "--help"],
            capture_output=True, text=True, timeout=120,
            env=dict(os.environ,
                     PYTHONPATH=str(Path(__file__).resolve().parents[2] / "src")))
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertIn("read-only", probe.stdout.lower())
        self.assertRegex(probe.stdout, r"(?<![\w-])--json(?![\w-])")

    def test_sofa_dashboard_dispatch_renders_the_repo_dashboard(self):
        # Dispatch promise (src/sofa/project.py dispatch block, carried for
        # C-full-suite): `sofa dashboard --json <repo>` builds the dashboard
        # from the repo tracker under serving() with the state-dir ledger and
        # exits 0 with the JSON mapping; a path that is not a Git work tree
        # takes the same exception path as every other action: exit 1, the
        # message prefixed with the action name, never a traceback.
        import io
        import json
        import subprocess
        import tempfile
        from sofa import project
        # Needle: the dispatch compares args.action to "dashboard", so the
        # guard's mutation proof has an addressable target.
        self.assertIn('args.action == "dashboard"', inspect.getsource(project))
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "proj"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True,
                           capture_output=True, timeout=60)
            out = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "dashboard", "--json", str(repo)]):
                with mock.patch("sys.stdout", out):
                    self.assertEqual(project.main(), 0)
            data = json.loads(out.getvalue())
            self.assertIn("queues", data)
            self.assertIn("steps", data)
            bad = Path(tmp) / "not-a-repo"
            bad.mkdir()
            errors = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "dashboard", str(bad)]):
                with mock.patch("sys.stderr", errors):
                    self.assertEqual(project.main(), 1)
            self.assertTrue(errors.getvalue().startswith("sofa dashboard:"))


if __name__ == "__main__":
    unittest.main()
