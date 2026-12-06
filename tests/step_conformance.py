"""Opt-in, no-spend M1.2 integration. All endpoints, identities and databases here are fixtures."""

import json
import os
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from beads_conformance import CHECKOUT, REVISION, serving
from sofa.gateway import Langfuse, LiteLLM
from sofa.intake import import_records, proposals
from sofa.ledger import Ledger, Refused, report
from sofa.runner import dispatch, publish, worktree
from test_runner import answer


@contextmanager
def fixture_server(dbpath):
    with closing(sqlite3.connect(dbpath)) as db, db:
        db.executescript("""
CREATE TABLE LiteLLM_SpendLogs(request_id TEXT PRIMARY KEY,model_id TEXT,prompt_tokens INT,completion_tokens INT);
CREATE TABLE traces(id TEXT PRIMARY KEY,body TEXT);
CREATE TABLE strata_calls(id TEXT PRIMARY KEY);
""")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, obj, **headers):
            self.send_response(code)
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(json.dumps(obj).encode())

        def do_GET(self):
            if self.path == "/health/readiness":
                self.reply(200, {"status": "healthy", "db": "connected"})
                return
            if self.path != "/key/info":
                self.send_error(404)
                return
            self.reply(200, {"info": {"max_budget": 1, "budget_reset_at":
                                     (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with closing(sqlite3.connect(dbpath)) as db, db:
                if self.path == "/api/public/ingestion":
                    event, = payload["batch"]
                    db.execute("INSERT OR IGNORE INTO traces VALUES(?,?)", (event["id"], json.dumps(event["body"])))
                    self.reply(207, {"errors": [], "successes": [{"id": event["id"], "status": 201}]})
                elif self.path == "/v1/chat/completions" and payload["model"] == "absent":
                    self.reply(404, {"error": {"code": "model_not_found"}})
                elif self.path == "/v1/chat/completions" and payload["model"] == "available":
                    rid = self.headers["x-litellm-call-id"]
                    if not 0 < payload["max_tokens"] <= 1024:
                        self.send_error(400)
                        return
                    db.execute("INSERT INTO LiteLLM_SpendLogs VALUES(?,?,?,?)", (rid, "second", 123, 91))
                    db.commit()
                    self.reply(200, {"choices": [{"finish_reason": "stop", "message": {
                        "role": "assistant", "content": json.dumps(answer())}}]},
                               **{"x-litellm-call-id": rid, "x-litellm-model-id": "second"})
                elif self.path == "/v1/chat/completions" and payload["model"] == "local":
                    rid = self.headers["x-litellm-call-id"]
                    db.execute("INSERT INTO strata_calls VALUES(?)", (rid,))
                    self.reply(200, {"choices": [{"finish_reason": "stop", "message": {
                                         "role": "assistant", "content": json.dumps(answer())}}],
                                     "usage": {"prompt_tokens": 99, "completion_tokens": 71}},
                               **{"x-litellm-call-id": rid, "x-litellm-model-id": "flat-rate"})
                else:
                    self.send_error(404)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


class FixtureDB:
    """SQLite emulates the read-only gateway spend query, not a real LiteLLM/Postgres service."""
    def __init__(self, path):
        self.path = path

    @contextmanager
    def cursor(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            class Cursor:
                def execute(self, sql, args=()):
                    self.row = db.execute(sql.replace("%s", "?"), args)

                def fetchone(self):
                    return self.row.fetchone()
            yield Cursor()


class StepConformance(unittest.TestCase):
    def test_claim_charge_fallback_replay_and_trace(self):
        bundle = json.loads(Path("fixture.json").read_text())
        snapshot = subprocess.check_output(["git", "-C", CHECKOUT, "show", REVISION + ":TODO.md"])
        records = proposals(snapshot, REVISION, [10, 32, 38, 86])
        with tempfile.TemporaryDirectory(prefix="sofa-m12-") as tmp:
            root = Path(tmp)
            home, repo, state, token = root/"home", root/"work", root/"runner", root/"token"
            for path in (home, repo, state):
                path.mkdir(mode=0o700)
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                            DO_NOT_TRACK="1", BD_NON_INTERACTIVE="1"), fixture_server(root/"gateway") as url:
                def bd(*args):
                    subprocess.run(["bd", "--sandbox", *args], cwd=repo, check=True, stdout=subprocess.DEVNULL)

                subprocess.run(["git", "init", "-q", str(repo)], check=True)
                for key, value in (("user.name", "M1.2 conformance"), ("user.email", "fixture@localhost")):
                    subprocess.run(["git", "-C", str(repo), "config", key, value], check=True)
                bd("init", "--proxied-server", "--non-interactive", "--skip-hooks", "--skip-agents", "-p", "sofa")
                try:
                    with serving(repo, token) as store:
                        list(import_records(store, records))
                        ids = [r["id"] for r in records]
                        for i, priority in zip(ids, [0, 2, 1, 1]):
                            bd("update", i, "-p", str(priority))
                        store.link(ids[0], ids[1], "blocks")
                        expected = min((store.issue(i) for i in ids[2:]), key=lambda i: (i["created_at"], i["id"]))
                        ledger = Ledger.create(state/"ledger.db", .1, 1)
                        routes = bundle["routes"][:2]
                        gateway = LiteLLM(url, "synthetic", FixtureDB(root/"gateway"),
                                          {"first": ("absent", routes[0]), "second": ("available", routes[1])}, 10)
                        traces = Langfuse(url, "fixture", "fixture", 10)

                        def launch(ledger, transport):
                            return dispatch(ledger, store, traces, gateway, bundle, routes=routes, output_cap=1024,
                                            checkout=CHECKOUT, state=state, transport=transport)

                        # No claim or provider call under budget refusal or unreadable spend DB.
                        tiny = Ledger.create(state/"tiny", .01, .02)
                        with self.assertRaisesRegex(Refused, "budget-exhausted"):
                            launch(tiny, None)
                        with tiny.transaction() as db:
                            self.assertIsNotNone(db.execute("SELECT reset_at FROM pool").fetchone()[0])
                        with self.assertRaisesRegex(Refused, "waiting"):
                            tiny.resume()
                        with patch.dict(bundle["host_limits"], min_free_memory_bytes=2**62):
                            with self.assertRaisesRegex(Refused, "host capacity"):
                                launch(ledger, None)
                        ledger.resume(operator="fixture operator")
                        with patch.object(gateway, "db", None), self.assertRaisesRegex(Refused, "database"):
                            launch(ledger, None)
                        self.assertTrue(all(not store.issue(i).get("assignee") for i in ids))
                        ledger.resume(operator="fixture operator")
                        with closing(sqlite3.connect(root/"gateway")) as db:
                            self.assertEqual(db.execute("SELECT count(*) FROM LiteLLM_SpendLogs").fetchone()[0], 0)

                        from sofa.opencode import run_turn
                        # Simulate losing the publishing acknowledgement after Langfuse, before Beads.
                        with patch.object(store, "project_step", side_effect=ConnectionError("interrupted projection")):
                            with self.assertRaisesRegex(ConnectionError, "interrupted projection"):
                                launch(ledger, run_turn)
                        ledger = Ledger(state/"ledger.db")
                        with ledger.transaction() as db:
                            run, = db.execute("SELECT id FROM runs WHERE state='publishing'").fetchone()
                        r = ledger.get(run)
                        self.assertEqual(r["item"], expected["id"])
                        pin = json.loads(r["pin"])
                        self.assertEqual(worktree(state, CHECKOUT, REVISION, pin["workspace"]), state/pin["workspace"])
                        # Lose the ack after BOTH projections; replay must not update Beads a second time.
                        with patch.object(ledger, "published", side_effect=ConnectionError("lost ack")):
                            with self.assertRaisesRegex(ConnectionError, "lost ack"):
                                publish(ledger, store, traces, run)
                        with patch.object(store, "native", side_effect=AssertionError("duplicate Beads write")):
                            ledger.complete(run, json.loads(r["output"]))
                            publish(ledger, store, traces, run)
                        ledger.complete(run, json.loads(r["output"]))
                        publish(ledger, store, traces, run)
                        q1, q2 = ledger.usage(run)
                        self.assertEqual((q1["state"], q2["state"], q2["input"], q2["output"]),
                                         ("not-sent", "settled", 123, 91))
                        self.assertGreater(q2["cost"], 0)
                        self.assertEqual(json.loads(q2["actual"])["options"], routes[1]["options"])
                        with closing(sqlite3.connect(root/"gateway")) as db:
                            self.assertEqual(db.execute("SELECT count(*) FROM LiteLLM_SpendLogs").fetchone()[0], 1)
                            body, = db.execute("SELECT body FROM traces").fetchall()
                            trace = json.loads(body[0])
                            self.assertEqual((trace["id"], trace["metadata"]["step_run"], trace["output"]),
                                             (r["trace"], run, answer()))
                        meta = store.issue(r["item"])["metadata"]["sofa"]
                        self.assertEqual((meta["step_runs"], meta["next_step"], meta["process_version"]),
                                         ([r["trace"]], "dedupe", bundle["version"]))
                        self.assertFalse(store.issue(ids[0]).get("assignee"))
                        self.assertNotIn(r["item"], [i["id"] for i in store.step_ready("internal-issues")])
                        evidence = report(state/"ledger.db", run)
                        self.assertEqual(evidence["pool"]["spent"], q2["cost"])
                        print(json.dumps({"fixture": True, "run": run, "item": r["item"], "trace": r["trace"],
                                          "next_step": meta["next_step"], "actual": json.loads(q2["actual"]),
                                          "input_tokens": q2["input"], "output_tokens": q2["output"],
                                          "simulated_pico_usd": evidence["pool"]["spent"],
                                          "handover": trace["output"]["handover"],
                                          "retrospective": trace["output"]["retrospective"]}), flush=True)

                        # Competing real offers while the first zero-dollar turn owns the slot.
                        flat = bundle["routes"][-1]
                        gateway = LiteLLM(url, "synthetic", None, {"flat-rate": ("local", flat)}, 10)
                        routes = [flat]
                        entered, release = threading.Event(), threading.Event()

                        def hold(**args):
                            entered.set()
                            if not release.wait(30):
                                raise RuntimeError("timed out waiting for competing offer")
                            return run_turn(**args)
                        with ThreadPoolExecutor(max_workers=1) as pool:
                            first = pool.submit(launch, ledger, hold)
                            try:
                                self.assertTrue(entered.wait(30))
                                with self.assertRaisesRegex(Refused, "slot occupied"):
                                    launch(ledger, None)
                            finally:
                                release.set()
                            free_run = first.result()
                        free, = ledger.usage(free_run)
                        self.assertEqual((free["input"], free["output"], free["cost"]), (99, 71, 0))
                        with closing(sqlite3.connect(root/"gateway")) as db:
                            self.assertEqual(db.execute("SELECT count(*) FROM strata_calls").fetchone()[0], 1)
                finally:
                    bd("dolt", "stop")
