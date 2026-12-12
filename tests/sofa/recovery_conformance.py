"""Kill only forked fixture processes, at observed boundaries; never send signals to the devcontainer."""

import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import delivery_conformance as fixture
from store_conformance import serving
from tests.sofa.planning_conformance import StepResults
from sofa import candidate_checks
from sofa.candidate_checks import REF, git, initialize
from sofa.decisions import decide
from sofa.delivery import Delivery
from sofa.gateway import CredentialsExpired
from diwan import Ledger, Refused, report
from sofa.recovery import Busy, Recovery, health
from test_runner import PRIMARY, answer, pin


@contextmanager
def paused_child(action):
    """Wait until this child stopped at its injected boundary or report its actual error."""
    pid = os.fork()
    if pid == 0:
        try:
            signal.alarm(90)
            action()
        except BaseException:
            import traceback
            traceback.print_exc()
        os._exit(88)
    _, status = os.waitpid(pid, os.WUNTRACED)
    if not os.WIFSTOPPED(status):
        raise RuntimeError("fixture child missed interruption point: " + str(status))
    try:
        yield pid
    finally:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)


def stop_here():
    os.kill(os.getpid(), signal.SIGSTOP)


class InterruptedDelivery(unittest.TestCase):
    def test_recovery(self):
        bundles = json.loads(Path("fixture.json").read_text())
        with tempfile.TemporaryDirectory(prefix="sofa-m15-runtime-", dir="/var/tmp") as temp:
            root = Path(temp)
            src, issues, state, home = [root / v for v in ("source", "issues", "state", "home")]
            for p in (src, issues, home):
                p.mkdir()
            token = root / "token"
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                            BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
                for p in (issues, src):
                    git(p, "init", "-q")
                    git(p, "config", "user.name", "Sofa fixture")
                    git(p, "config", "user.email", "fixture@localhost")
                for name, content in fixture.PROJECT.items():
                    p = src/name
                    p.parent.mkdir(exist_ok=True)
                    p.write_text(content)
                    if name.endswith(".sh"):
                        p.chmod(0o755)
                git(src, "add", ".")
                git(src, "commit", "-qm", "bounded recovery fixture")
                base = git(src, "rev-parse", "HEAD")
                repo = initialize(state, src, base)
                def bd(*args):
                    subprocess.run(["bd", "--sandbox", *args], cwd=issues, check=True, stdout=subprocess.DEVNULL)
                bd("init", "--proxied-server", "--proxied-server-idle-timeout", "0", "--non-interactive",
                   "--skip-hooks", "--skip-agents", "-p", "sofa")
                try:
                    with serving(issues, token) as store:
                        db = state / "ledger.db"
                        ledger = Ledger.create(db, 1, 2)
                        charged = ledger.admit([pin(step="classify", item="synthetic-meter")])
                        receipt = ledger.begin_request(charged, PRIMARY, 8, 4)
                        ledger.settle(receipt, "fixture-prior-charge", PRIMARY, 8, 4)
                        ledger.complete(charged, answer())
                        ledger.published(charged)
                        pool_before = report(db)["pool"]
                        model = StepResults()
                        model.traces = set()
                        worker = Delivery(state, ledger, store, bundles, gateway=model, traces=model,
                                          transport=model.transport, approval_paths=["value.h"],
                                          select_route=lambda s, i: bundles[s]["routes"][int(s != "implement")])
                        ctl = Recovery(worker, stall_seconds=1, retry_delays=(1,))
                        policy = bundles["implement"]["policy"]
                        iid = fixture.plan_task(store, base, policy, "First recovery task", "medium")
                        with patch.dict(bundles["implement"]["host_limits"], workspace_bytes=1):
                            with self.assertRaisesRegex(Refused, "reserve"):
                                ctl.claim()
                        cap = ledger.holds()["capacity"]
                        self.assertEqual((cap["resource"], cap["blocked"]), ("workspace_bytes", [iid]))
                        self.assertFalse(store.issue(iid).get("assignee"))
                        ctl.resume_capacity("operator")
                        self.assertEqual(ctl.claim()["item"], iid)
                        def step(name, value=None, **kw):
                            if value:
                                model.output = {**answer(), **value}
                            return ctl.execute(ctl.submit(iid, name, **kw))
                        def watchdog():
                            proc = subprocess.run([sys.executable, "-m", "sofa.recovery", str(db)], capture_output=True)
                            self.assertEqual(proc.returncode, 1, proc.stderr)
                            return json.loads(proc.stdout)["operations"][0]["health"]
                        partial = candidate_checks.save
                        def midway(out, proof):
                            partial(out, proof)
                            if len(proof["checks"]) == 1:
                                stop_here()
                        model.output = {**answer(), "related": [], "evidence": "Read native dependencies"}
                        step("related")
                        guard = dict(criterion="value", path="test/unit.cpp", case="nonnegative value",
                                     wrong_change="return negative", mutation=fixture.edit(0, -1), evidence="unit assertion")
                        model.output = {**answer(), "verdict": "protected", "guards": [guard], "edits": []}
                        ctl.submit(iid, "protect")
                        with patch.object(candidate_checks, "save", midway), paused_child(lambda: ctl.execute("protect")):
                            time.sleep(1.1)
                            self.assertEqual(watchdog(), "stalled")
                        self.assertEqual(watchdog(), "runner-lost")
                        self.assertEqual(ctl.execute("protect"), "implement")
                        self.assertEqual(len(health(ledger)["repeated_checks"]), 1)
                        with patch.object(model, "health", side_effect=ConnectionError("provider offline")):
                            self.assertEqual(step("outage"), "backoff")
                            with self.assertRaisesRegex(Refused, "backoff"):
                                ctl.execute("outage")
                            time.sleep(1.1)
                            self.assertEqual(ctl.execute("outage"), "parked")
                        ctl.repair("outage", "operator")
                        with patch.object(model, "health", side_effect=CredentialsExpired("expired")):
                            self.assertEqual(step("auth"), "parked")
                        self.assertEqual(ledger.holds()["credentials"]["item"], iid)
                        ctl.repair("auth", "operator")
                        model.output = {**answer(), "edits": [fixture.edit(0, 2)]}
                        ctl.submit(iid, "edit")
                        original = fixture.Delivery.model
                        def after_model(obj, *args, **kw):
                            original(obj, *args, **kw)
                            stop_here()
                        with patch.object(Delivery, "model", after_model), paused_child(lambda: ctl.execute("edit")):
                            pass
                        with ledger.transaction() as conn:
                            before = conn.execute("SELECT count(*) FROM requests").fetchone()[0]
                        self.assertEqual(ctl.execute("edit"), "check-build")
                        with ledger.transaction() as conn:
                            self.assertEqual(conn.execute("SELECT count(*) FROM requests").fetchone()[0], before)
                        def coordinator():
                            ctl.submit(iid, "checks")
                            stop_here()
                        def completed(out, proof):
                            partial(out, proof)
                            if proof.get("complete"):
                                stop_here()
                        # Stop the submitter, then kill it while a different runner still holds the live operation.
                        with paused_child(coordinator) as pid:
                            with patch.object(candidate_checks, "save", completed), paused_child(lambda: ctl.execute("checks")):
                                os.kill(pid, signal.SIGKILL)
                                self.assertEqual(ctl.submit(iid, "checks"), "checks")
                                with self.assertRaises(Busy):
                                    ctl.execute("checks")
                        self.assertEqual(ctl.execute("checks"), "verify-done")
                        self.assertEqual(ctl.execute("checks"), "verify-done")
                        self.assertEqual(len(health(ledger)["repeated_checks"]), 1)
                        step("criteria", dict(integrity="sensors-intact", criteria=[
                            dict(id="value", verdict="pass", evidence="compiled unit result")]))
                        step("predict", dict(probability=.8, checklist=dict.fromkeys(
                            bundles["verify-quality"]["checklist"], "inspected fixture")))
                        step("open", open_review=True)
                        model.output = {**answer(), "verdict": "LGTM", "change_risk": "low",
                                        "evidence": "checked scope", "findings": []}
                        ctl.submit(iid, "review")
                        with patch.object(Recovery, "_finish", lambda *args: stop_here()), paused_child(lambda: ctl.execute("review")):
                            pass
                        self.assertEqual(ctl.inspect(), [])
                        gate = store.issue(iid)["metadata"]["sofa"]["decision"]["id"]
                        decide(store, iid, gate, "approved", "operator", "Accept the reviewed fixture SHA")
                        self.assertEqual(ctl.execute("review"), "human-gate")
                        ctl.submit(iid, "merge")
                        with patch.object(Recovery, "_finish", lambda *args: stop_here()), paused_child(lambda: ctl.execute("merge")):
                            pass
                        self.assertEqual(ctl.execute("merge"), "closed-successful")
                        self.assertEqual(ctl.execute("merge"), "closed-successful")
                        self.assertEqual(report(db)["accepted_merges"], 1)
                        self.assertEqual(report(db)["pool"], pool_before)
                        self.assertNotEqual(git(repo, "rev-parse", REF), base)
                        # An actual pending request is neither a safe retry nor a free cancellation.
                        iid = fixture.plan_task(store, base, policy, "Uncertain receipt", "low")
                        self.assertEqual(ctl.claim()["item"], iid)
                        ctl.submit(iid, "unknown")
                        with patch.object(model, "infer", lambda *args: stop_here()), paused_child(lambda: ctl.execute("unknown")):
                            pass
                        self.assertEqual(ctl.execute("unknown"), "parked")
                        with self.assertRaisesRegex(Refused, "unresolved reservation"):
                            ctl.repair("unknown", "operator")
                        with ledger.transaction() as conn:
                            self.assertEqual(conn.execute("SELECT count(*) FROM requests WHERE state='pending'").fetchone()[0], 1)
                            attempts = [dict(r) for r in conn.execute("SELECT event,state,revision,seal FROM check_attempts")]
                        self.assertIn("reused", [r["state"] for r in attempts if r["event"] == "checks"])
                        Path("recovery-evidence.json").write_text(json.dumps(dict(kind="controlled-interruptions", starting_pool=pool_before,
                            attempts=attempts, capacity=cap, health=health(ledger), ledger=report(db),
                            watchdog=["stalled", "runner-lost"], stale_receipt=store.issue(iid)["metadata"]["sofa"]["park_reason"])))
                finally:
                    bd("dolt", "stop")
