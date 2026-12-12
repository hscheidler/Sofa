"""Installed CLI -> interactive discovery -> native Chufu queue -> two metered, synthetic local turns."""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from test_runner import answer


def read_issue(repo, iid):
    return json.loads((repo/".sofa"/"issues"/(iid+".state.json")).read_text())


def read_issues(repo):
    return [json.loads(p.read_text()) for p in sorted((repo/".sofa"/"issues").glob("*.state.json"))]


# A complete, vocabulary-valid classification the classify steps accept; extra keys are ignored by other steps.
ASSESSMENT = {"disposition": "assessed", "impact": "prospective-benefit", "likelihood": "regular",
              "severity": "minor", "change_risk": "low", "reversibility": "readily-reversible", "cost_band": "s",
              "priority": "normal", "source_trust": "confirmed-in-code", "evidence_strength": "static-reasoning",
              "value": "fixture value", "basis": "fixture basis"}
CRITERIA = [{"id": "c1", "kind": "checklist", "check": "fixture check", "expected": "the fixture holds",
             "artifact": "fixture artifact"}]
TASKS = [{"key": "t1", "title": "Fixture task", "description": "Do the fixture work.", "criteria": ["c1"],
          "depends_on": [], "touchpoints": ["fixture_file.py"]}]
# One reply that satisfies every planning step's contract; a step ignores the keys it does not read.
ANSWER = dict(answer(), decision="unique", assessment=ASSESSMENT, design="Fixture design.", criteria=CRITERIA,
              tasks=TASKS, problem="Fixture problem.", in_scope=True, reason="fixture scope reason")


class ProjectPlanner(unittest.TestCase):
    def test_pool_drains_distinct_claims_and_keeps_malformed_reply(self):
        from sofa.controller import request
        from sofa.project_config import write_json

        hosted = "nvidia/nemotron-3-ultra-550b-a55b:free"
        selected = ("local-fixture", hosted)
        busy = {name: threading.Event() for name in selected}
        release = threading.Event()
        evidence = {}

        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, body):
                self.send_response(200)
                self.send_header("x-litellm-model-id", "openrouter-nemotron-3-ultra-550b-a55b-free")
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                self.reply({"data": [{"id": name} for name in selected]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                model = body["model"]
                if self.headers.get("Authorization") != ("Bearer fixture-client-key" if model == hosted else None):
                    return self.send_error(403)
                rid = self.headers["X-Request-ID"]
                if body.get("tools"):
                    busy[model].set()
                    if not release.wait(50):
                        return self.send_error(503)
                    msg = dict(role="assistant", tool_calls=[dict(id=rid, type="function", function=dict(
                        name="inspect_source", arguments=json.dumps(dict(command="cat fixture.txt", then_answer=True))))])
                    finish = "tool_calls"
                else:
                    evidence[model] = [json.loads(m["content"])["output"].strip() for m in body["messages"]
                                       if m["role"] == "tool"]
                    content = "malformed fixture" if model == hosted else json.dumps(ANSWER)
                    msg = dict(role="assistant", content=content)
                    finish = "stop"
                self.reply(dict(model=model, id="fixture-"+rid, usage=dict(prompt_tokens=40, completion_tokens=20),
                                choices=[dict(finish_reason=finish, message=msg)]))

        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            root = Path(tmp)
            repo = root/"repo"
            repo.mkdir()
            home = root/"home"
            home.mkdir()
            prefix = root/"tools"
            cli = prefix/"bin/sofa"
            env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home/".config"),
                       XDG_STATE_HOME=str(home/"state"), DO_NOT_TRACK="1")

            def run(*argv, stdin=None, check=True):
                p = subprocess.run(argv, cwd=repo, env=env, input=stdin, text=True, capture_output=True, timeout=120)
                if check:
                    self.assertEqual(p.returncode, 0, (p.stdout, p.stderr))
                return p

            try:
                run(sys.executable, Path(__file__).resolve().parents[2]/"src"/"install"/"install.py", "--prefix", prefix)
                run("git", "init", "-q")
                (repo/"TODO.md").write_text("# Fixture\n- First synthetic request\n- Second synthetic request\n")
                (repo/"fixture.txt").write_text("Public test marker\n")
                run("git", "add", ".")
                run("git", "-c", "user.name=test", "-c", "user.email=test@invalid", "commit", "-qm", "test")
                base = f"http://127.0.0.1:{server.server_port}/v1"
                setup = base+"\n1\n\n120\n15\n"
                run(cli, "init", ".", "--workflow", "chufu", stdin=setup+"yes\n")
                operator, = (home/"state").glob("sofa/projects/*/operator.json")
                keyfile = operator.with_name("classifier-gateway.key")
                keyfile.write_text("fixture-client-key\n")
                keyfile.chmod(0o600)
                cfg_path = repo/".sofa/project.json"
                cfg = json.loads(cfg_path.read_text())
                cfg["models"].update(providers={"openrouter": [hosted]}, classifiers=[hosted])
                write_json(cfg_path, cfg)
                self.assertIn("approved binding", run(cli, "launch", ".", check=False).stderr)
                run(cli, "init", ".", "--workflow", "chufu", stdin=setup+base+"\nyes\n")
                run(cli, "import-chufu-todo", ".")
                launch = json.loads(run(cli, "launch", ".").stdout)
                for name in selected:
                    self.assertTrue(busy[name].wait(40), Path(launch["log"]).read_text()[-4000:])
                active = request(repo, "status")["active_steps"]
                self.assertEqual({s["model"] for s in active}, set(selected))
                self.assertEqual(len({s["issue"] for s in active}), 2)
                with subprocess.Popen([cli, "shutdown", "."], cwd=repo, env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True) as drain:
                    try:
                        until = time.monotonic()+10
                        while request(repo, "status")["state"] != "draining":
                            self.assertLess(time.monotonic(), until)
                            time.sleep(.1)
                    finally:
                        release.set()
                    out, err = drain.communicate(timeout=50)
                    self.assertEqual(drain.returncode, 0, err)
                    self.assertEqual(json.loads(out)["state"], "stopped")
                self.assertEqual(evidence, dict.fromkeys(selected, ["Public test marker"]))
                for s in active:
                    path = Path(s["step_log"])
                    transcript = path.read_text()
                    self.assertNotIn("fixture-client-key", transcript)
                    events = [json.loads(line) for line in transcript.splitlines()]
                    bad = s["model"] == hosted
                    self.assertEqual(events[-1]["event"], "step.failed" if bad else "step.completed")
                    self.assertEqual(path.with_suffix(".retro.jsonl").exists(), not bad)
                    self.assertEqual(sum(r["event"] == "provider.response" for r in events), 2)
                    issue = read_issue(repo, s["issue"])
                    if bad:
                        self.assertIn("malformed fixture", path.read_text())
                        self.assertIn("sofa:retry:internal-intake.separate-defects:1", issue["labels"])
                    else:
                        self.assertEqual(issue["metadata"]["sofa"]["work_class"], answer()["work_class"])
            finally:
                release.set()
                if cli.is_file():
                    run(cli, "shutdown", ".", "--force", check=False)
                server.shutdown()
                thread.join()

    def test_init_and_dispatch(self):
        calls = []
        bodies = []
        models = [{"id": "a"}, {"id": "b"}]
        inventories_before_outage = None

        class Local(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, value):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(value).encode())

            def do_GET(self):
                nonlocal inventories_before_outage
                if self.path != "/v1/models" or self.headers.get("Authorization"):
                    return self.send_error(400)
                if inventories_before_outage is not None:
                    if inventories_before_outage == 0:
                        return self.reply({"data": []})
                    inventories_before_outage -= 1
                self.reply({"data": models})

            def do_POST(self):
                if self.path != "/v1/chat/completions":
                    return self.send_error(404)
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append(body["model"])
                bodies.append(body)
                if len(calls) == 1:
                    return  # Drop the connection after accepting the request, before returning usage.
                if "tools" in body:
                    command = ("find . -name probe.py" if len(calls) == 2 else
                               "test ! -e untracked && test ! -e /run && test ! -e .git && ! touch probe.py "
                               "&& python3 -c 'import socket; assert socket.if_nameindex() == [(1, \"lo\")]' "
                               "&& test \"$(ls -A /dev)\" = null && test ! -e /etc/passwd "
                               "&& test -c /dev/null && sed -n '1p' probe.py 2>/dev/null | awk 'NF == 3 {print}'")
                    msg = dict(role="assistant", reasoning_content="research marker "+str(len(calls)),
                               tool_calls=[dict(type="function", id="call-"+str(len(calls)), function=dict(
                                   name="inspect_source", arguments=json.dumps(dict(command=command,
                                   then_answer=len(calls) == 3))))])
                    return self.reply(dict(id="completion-"+str(len(calls)), model=body["model"],
                        usage=dict(prompt_tokens=42, completion_tokens=73),
                        choices=[dict(finish_reason="tool_calls", message=msg)]))
                value = dict(ANSWER, work_class="other", evidence="fixture-evidence-"+str(len(calls)))
                if "response_format" in body:
                    value["retrospective"]["notes"] = ""
                    value["handover"]["invariants_note"] = "extra context"
                self.reply(dict(id="completion-"+str(len(calls)), model=body["model"],
                    usage=dict(prompt_tokens=42, completion_tokens=73),
                    choices=[dict(finish_reason="stop", message=dict(role="assistant", content=json.dumps(value),
                                                                     reasoning_content="final reasoning marker"))]))

        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
            t = threading.Thread(target=server.serve_forever)
            t.start()
            self.addCleanup(t.join)
            self.addCleanup(server.shutdown)
            root = Path(tmp)
            home, repo = root/"home", root/"checkout"
            home.mkdir()
            repo.mkdir()
            prefix = home/"devtools"
            subprocess.run([sys.executable, source/"src"/"install"/"install.py", "--prefix", prefix], check=True)
            cli = prefix/"bin/sofa"
            env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home/".config"),
                       XDG_STATE_HOME=str(home/"state"), DO_NOT_TRACK="1")

            def run(*argv, stdin=None, check=True):
                p = subprocess.run(argv, input=stdin, cwd=repo, env=env, capture_output=True, text=True, timeout=180)
                if check:
                    self.assertEqual(p.returncode, 0, (p.stdout, p.stderr))
                return p

            run("git", "init", "-q")
            (repo/"TODO.md").write_text("# Test\n- Synthetic historical note\n")
            (repo/"probe.py").write_text("SOURCE_MARKER = 748\n")
            run("git", "add", "TODO.md", "probe.py")
            run("git", "-c", "user.name=test", "-c", "user.email=test@invalid", "commit", "-qm", "fixture")
            (repo/"probe.py").write_text("uncommitted changes\n")
            (repo/"untracked").touch()
            try:
                base = "http://127.0.0.1:"+str(server.server_port)+"/v1"
                self.assertIn("choose a model", run(cli, "init", ".", "--workflow", "chufu",
                              stdin=base+"\n3\n", check=False).stderr)
                self.assertFalse((repo/".sofa/project.json").exists())
                invalid = run(cli, "init", ".", "--workflow", "chufu", stdin=base+"\n2\n\n150\n150\n", check=False)
                self.assertIn("less than the step timeout", invalid.stderr)
                self.assertFalse((repo/".sofa/project.json").exists())
                setup = run(cli, "init", ".", "--workflow", "chufu", stdin=base+"\n2\n\n150\n45\nyes\n")
                self.assertIn("2. b", setup.stdout)
                self.assertNotIn("output tokens", setup.stdout)
                config = repo/".sofa/project.json"
                registered = {"openrouter": ["deepseek/deepseek-v4.1-flash-1017",
                              "nvidia/nemotron-3-ultra-550b-a55b:free"]}
                cfg = json.loads(config.read_text())
                cfg["models"]["providers"] = registered
                config.write_text(json.dumps(cfg))
                run(cli, "init", ".", "--workflow", "chufu", stdin=base+"\n2\n\n150\n45\nyes\n")
                self.assertEqual(json.loads(config.read_text())["models"], {"planner": "b", "providers": registered})
                before = config.read_bytes()
                run(cli, "init", ".")
                self.assertEqual(config.read_bytes(), before)
                self.assertNotIn(base, config.read_text())
                self.assertEqual(calls, [])
                run(cli, "import-chufu-todo", ".")
                status = json.loads(run(cli, "status", ".").stdout)
                self.assertEqual(status["health"]["planner"], {"ok": True, "model": "b", "registered_providers": registered})
                self.assertEqual(status["ready"], 1)
                models.clear()
                p = run(cli, "status", ".", check=False)
                unavailable = json.loads(p.stdout)
                self.assertNotEqual(p.returncode, 0)
                self.assertNotIn("BD_JSON_ENVELOPE", p.stderr)
                self.assertFalse(unavailable["health"]["planner"]["ok"])
                self.assertEqual((unavailable["health"]["queue"]["ok"], unavailable["ready"]), (True, 1))
                denied = run(cli, "launch", ".", "--verbose", check=False)
                self.assertNotEqual(denied.returncode, 0)
                self.assertIn("empty inventory", denied.stderr)
                self.assertIn("Checking OpenCode", denied.stderr)
                self.assertIn("load the configured model", denied.stderr)
                models.append({"id": "b", "owned_by": "strata"})
                self.assertTrue(status["workflow"].endswith("/.sofa/chufu-intake.json"))
                # Recreate the old stopped-controller timeout using a real reservation, but no provider call.
                from diwan import Ledger, Refused
                from test_runner import FREE, pin
                issue, = read_issues(repo)
                iid = issue["id"]
                ledger = Ledger(Path(status["log"]).parents[1]/"ledger.db")
                from sofa.controller import request
                for healthy_probes, expected_claims in ((1, 0), (2, 1)):
                    # Outage either before claim or between claim and worker preflight.
                    inventories_before_outage = healthy_probes
                    run(cli, "launch", ".")
                    deadline = time.monotonic()+30
                    while (live := request(repo, "status"))["state"] == "running" and time.monotonic() < deadline:
                        time.sleep(.15)
                    self.assertEqual((live["state"], live["active_steps"]), ("unhealthy", []))
                    self.assertIn("empty inventory", live["error"])
                    after = read_issue(repo, iid)
                    self.assertEqual(after["status"], "open")
                    self.assertFalse(after.get("assignee"))
                    self.assertEqual(after["labels"], issue["labels"])
                    with ledger.transaction() as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0], expected_claims)
                        self.assertEqual(db.execute("SELECT count(*) FROM requests").fetchone()[0], 0)
                        if expected_claims:
                            self.assertEqual(db.execute("SELECT state FROM runs").fetchone()[0], "failed")
                    self.assertEqual(calls, [])
                    run(cli, "shutdown", ".", check=False)
                inventories_before_outage = None
                rid = ledger.admit([{**pin("separate-defects", item=iid, routes=[FREE], ceiling=0),
                                     "claim_actor": "sofa-project-controller", "process": "internal-intake"}])
                qid = ledger.begin_request(rid, FREE, 10, 10)
                with self.assertRaisesRegex(Refused, "unreconciled"):
                    ledger.cancel(rid, "TimeoutError: timed out")
                state_path = repo/".sofa"/"issues"/(iid+".state.json")
                state = json.loads(state_path.read_text())
                if "sofa:needs-inspection" not in state["labels"]:
                    state["labels"].append("sofa:needs-inspection")
                state["notes"] = ((state.get("notes") or "") + "\nSofa step internal-intake.separate-defects "
                                  "exited 1; inspect before retrying").strip("\n")
                state_path.write_text(json.dumps(state, indent=2))
                transcript_dir = root/"custom transcripts"
                run(cli, "launch", ".", "--step-logs", transcript_dir)
                deadline = time.monotonic()+90
                # Poll the ledger for the completed dedupe run.
                with sqlite3.connect(ledger.uri, uri=True) as db:
                    while time.monotonic() < deadline:
                        if db.execute("SELECT 1 FROM runs WHERE item=? AND step='dedupe' AND state='done'", (iid,)).fetchone():
                            break
                        time.sleep(.5)
                rows = read_issues(repo)
                self.assertEqual(rows[0]["status"], "closed", Path(status["log"]).read_text()[-3000:])
                self.assertEqual(calls, ["b"]*5)
                self.assertIn("SOURCE_MARKER = 748", bodies[3]["messages"][-2]["content"])
                self.assertEqual((repo/"probe.py").read_text(), "uncommitted changes\n")
                self.assertIn("attempt 2/3", rows[0]["notes"])
                self.assertFalse(any(label.startswith("sofa:retry:") for label in rows[0].get("labels", [])))
                run(cli, "shutdown", ".")
                activity = [json.loads(s) for s in Path(status["log"]).read_text().splitlines()
                            if s.startswith('{"time":')]
                starts = [e for e in activity if e["event"] == "step.started" and e["issue"] == iid]
                self.assertEqual(len(starts), 3)
                self.assertEqual(len({e["step_log"] for e in starts}), 3)
                self.assertTrue(any(e["event"] == "step.retrospective" and e["retrospective"] == answer()["retrospective"]
                                    and e["issue"] == iid for e in activity))
                for i, start in enumerate(starts):
                    path = Path(start["step_log"])
                    self.assertEqual(path.parent, transcript_dir)
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    text = path.read_text()
                    self.assertNotRegex(text, r"/[a-f0-9]{64}/v1")
                    events = [json.loads(s) for s in text.splitlines()]
                    def get(event):
                        return next(e for e in events if e["event"] == event)
                    header = events[0]
                    self.assertEqual((header["event"], header["issue"], header["model"]), ("issue.claimed", iid, "b"))
                    self.assertEqual(header["workflow_version"], activity[0]["workflow_version"])
                    self.assertEqual(header["skill"], get("run.admitted")["skill"])
                    self.assertEqual(header["skill_version"], hashlib.sha256(Path(header["skill_source"]).read_bytes()).hexdigest())
                    first = get("provider.request")
                    self.assertEqual(first["body"], bodies[[0, 1, 4][i]])
                    self.assertIn("Synthetic historical note", json.dumps(first["body"]["messages"]))
                    self.assertEqual(text.count("Use the shortest answer"), 1)
                    if header["step"] == "internal-intake.separate-defects":
                        self.assertEqual(header["skill"], "route-work-item")
                        self.assertEqual(first["body"]["tools"][0]["function"]["name"], "inspect_source")
                        if i == 1:
                            requests = [e for e in events if e["event"] == "provider.request"]
                            self.assertEqual(len(requests), 3)
                            self.assertIn("Stop research when 45 seconds remain", requests[0]["body"]["messages"][-1]["content"])
                            self.assertIn("Stop research. Use the remaining time", requests[-1]["body"]["messages"][-1]["content"])
                            for prev, nxt in zip(requests, requests[1:]):
                                self.assertEqual(nxt["history_from"], prev["request"])
                                self.assertEqual(nxt["body"]["messages"][0], {"from_response": prev["request"]})
                            self.assertEqual(text.count("SOURCE_MARKER = 748"), 1)
                            self.assertEqual(text.count("research marker 2"), 1)
                            self.assertEqual(text.count("Run a read-only shell command"), 1)
                            self.assertEqual(requests[1]["tools_from"], first["request"])
                            fmt = requests[-1]["body"]["response_format"]
                            self.assertEqual((fmt["type"], fmt["json_schema"]["strict"]), ("json_schema", True))
                            schema = fmt["json_schema"]["schema"]
                            self.assertEqual(set(schema["required"]), set(answer()))
                            self.assertIn("other", schema["properties"]["work_class"]["enum"])
                            for block in ("retrospective", "handover"):
                                self.assertEqual(set(schema["properties"][block]["required"]), set(answer()[block]))
                    else:
                        self.assertNotIn("response_format", first["body"])
                        self.assertNotIn("tools", first["body"])
                    retro_path = path.with_suffix(".retro.jsonl")
                    if i == 0:
                        self.assertFalse(retro_path.exists())
                        self.assertIn("error", get("worker.error"))
                        self.assertEqual(events[-1]["event"], "step.failed")
                        self.assertNotIn("provider.response", [e["event"] for e in events])
                    else:
                        self.assertEqual([json.loads(line) for line in retro_path.read_text().splitlines()],
                                         [answer()["retrospective"]])
                        self.assertEqual(retro_path.stat().st_mode & 0o777, 0o600)
                        response = [e for e in events if e["event"] == "provider.response"][-1]
                        self.assertEqual(response["request"], get("bridge.response")["request"])
                        self.assertEqual(text.count("final reasoning marker"), 1)
                        self.assertEqual(text.count("fixture-evidence-"+str(3+i)), 1)
                        self.assertTrue(any(e["event"] == "opencode.event" and e["body"]["type"] == "text" for e in events))
                        self.assertEqual(events[-1]["event"], "step.completed")
                with sqlite3.connect(Path(status["log"]).parents[1]/"ledger.db") as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM requests WHERE state='settled'").fetchone()[0], 4)
                    self.assertEqual(db.execute("SELECT state,input,output,receipt,cost FROM requests WHERE id=?",
                                                (qid,)).fetchone(), ("interrupted", None, None, None, 0))
                    self.assertEqual(db.execute("SELECT count(*) FROM requests WHERE state='interrupted'").fetchone()[0], 2)
                    # The projection and trace landed, but the controller died just before its ledger acknowledgement.
                    last = rows[0]["metadata"]["sofa"]["last_step_run"]
                    db.execute("UPDATE runs SET state='publishing' WHERE id=?", (last,))
                retro_path.unlink()  # Recreate the sidecar in the original custom directory on replay.
                run(cli, "launch", ".")
                self.assertEqual(ledger.get(last)["state"], "done")
                self.assertEqual(json.loads(retro_path.read_text()), answer()["retrospective"])
                self.assertFalse((Path(status["log"]).parents[1]/"traces").exists())
                self.assertEqual(calls, ["b"]*5)
            finally:
                run(cli, "shutdown", ".", "--force", check=False)
                server.shutdown()
