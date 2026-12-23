"""Run by m13_sandbox in a private network namespace. Never touches Chufu's work store."""

import json
import os
import secrets
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from store_conformance import CHECKOUT, REVISION, serving
from sofa.decisions import decide, offers, recover_projections, refill, tick
from sofa.gateway import local_json, token_estimate
from sofa.intake import proposals, import_records
from diwan import Ledger, Refused
from sofa.planning import edges
from sofa.runner import dispatch, publish
from test_runner import answer

# The gateway's request-bound formula adds 64 bytes per message plus 64 for the envelope. This fixture
# recomputes a bound from message contents and must stay at or below the gateway's serialized bound (else the
# usage it reports exceeds the booked maximum and settlement refuses), so it reuses the same named slack.
BOUND_SLACK = 64


def rating(cls, risk="low"):
    indirect = cls in ("operations", "refactoring")
    return dict(impact="indirect" if indirect else "wrong-result" if cls == "defect" else "prospective-benefit",
                likelihood="rare", severity="major" if cls == "defect" else "not-applicable",
                change_risk=risk, reversibility="readily-reversible", cost_band="s", priority="normal",
                source_trust="confirmed-in-code", evidence_strength="confirmed-by-check", disposition="assessed",
                value="Remove repeated maintenance work" if indirect else "Restore a documented caller workflow",
                basis="Fixture comparison at the pinned revision", rollback="Revert before releasing; no stored data",
                performance_only=False, scope_changes_cost=False, measurement=None)


class StepResults:
    """Only the model output and trace sink are deterministic; requests use the actual budget bridge."""
    def health(self, route):
        pass

    def infer(self, request, route, messages, cap):
        # The gateway books token_estimate of the request as the ledger's max_input, so this fixture must
        # report usage inside that bound or settlement refuses a request the gateway already admitted (a
        # hard-coded 91 input tokens did exactly that for a small prompt). The bound is taken from message
        # contents, which is never larger than the gateway's own serialized bound and never includes the tool
        # schema it adds, so token_estimate(bound) is always <= the booked maximum; the same seam does the
        # conversion (no second bytes-per-token constant).
        bound = (sum(len(str(m.get("content") or "").encode()) + BOUND_SLACK for m in messages)
                 + BOUND_SLACK)
        return request, route, token_estimate(bound), 80, [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": json.dumps(self.output)}}]

    def publish(self, row, usage):
        self.traces.add(row["trace"])

    def transport(self, **kw):
        body, _ = local_json(kw["base_url"] + "/chat/completions", {}, {"model": kw["model"],
                             "messages": [{"role": "user", "content": kw["prompt"]}]}, 15)
        return body["choices"][0]["message"]["content"]


class PlanningCase(unittest.TestCase):
    def test_mixed_excerpt_and_durable_gates(self):
        bundles = json.loads(Path("fixture.json").read_text())
        snapshot = subprocess.check_output(["git", "-C", CHECKOUT, "show", REVISION + ":TODO.md"])
        records = {r["metadata"]["sofa"]["source"]["line"]: r for r in proposals(snapshot, REVISION)}
        with tempfile.TemporaryDirectory(prefix="sofa-m13-") as tmp:
            root = Path(tmp)
            repo, state, token, home = (root/n for n in ("issues", "state", "token", "home"))
            for d in (repo, state, home):
                d.mkdir()
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home/".config"),
                            XDG_STATE_HOME=str(home/"state"), BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
                subprocess.run(["git", "init", "-q", str(repo)], check=True)
                for k, v in (("user.name", "Sofa conformance"), ("user.email", "fixture@localhost")):
                    subprocess.run(["git", "-C", repo, "config", k, v], check=True)
                try:
                    ledger = Ledger.create(state/"ledger.db", 2, 4)
                    model = StepResults()
                    model.traces = set()
                    with serving(repo, token) as store:
                        def run(iid, queue, step, value, obs=None):
                            bundle = bundles[queue][step]
                            model.output = {**answer(), **value}
                            opts = dict(output_cap=1024, checkout=CHECKOUT, state=state, transport=model.transport,
                                        observations={iid: obs} if obs else {})
                            if iid == records[32]["id"] and step == "separate-defects":
                                r = refill(ledger, store, model, model, bundles, select_routes=lambda b: b["routes"][:1],
                                           **opts)
                                self.assertEqual((r["action"], r["step"]), ("intake", step))
                                rid = r["run"]
                            else:
                                rid = dispatch(ledger, store, model, model, bundle, routes=bundle["routes"][:1], **opts)
                            self.assertEqual(ledger.get(rid)["item"], iid)
                            q, = ledger.usage(rid)
                            self.assertEqual(q["state"], "settled")
                            self.assertGreater(q["cost"], 0)
                            publish(ledger, store, model, rid)
                            return store.issue(iid)["metadata"]["sofa"]

                        def intake(line, cls, **decision):
                            record = records[line]
                            self.assertEqual(next(import_records(store, [record]))["outcome"], "created")
                            iid = record["id"]
                            run(iid, "internal-issues", "separate-defects", dict(work_class=cls))
                            run(iid, "internal-issues", "dedupe", dict(decision="unique", evidence="Compared the "
                                "specified caller contract and outcome") | decision)
                            return iid

                        criterion = {"id": "contract", "kind": "executable", "check": "run fixture sensor",
                                     "expected": "exit 0 and same decoded identifier", "artifact": "sensor:decode"}
                        def finish(iid, queue, cls, high=False, two=False, obs=None):
                            s = "classify-indirect" if cls == "refactoring" else "classify"
                            run(iid, queue, s, dict(assessment=rating(cls, "high" if high else "low")), obs)
                            run(iid, queue, "define-done", dict(design="Preserve the pinned contract",
                                                               criteria=[criterion]))
                            a = dict(key="a", title="First change", description="Implement the contract",
                                     criteria=["contract"], touchpoints=["reader"], depends_on=[])
                            tasks = [a, {**a, "key": "b", "title": "Integration", "depends_on": ["a"]}] if two else [a]
                            return run(iid, queue, "plan-tasks", dict(tasks=tasks))["planned_tasks"]

                        original = intake(32, "defect")
                        duplicate = intake(145, "defect", decision="duplicate", original=original)
                        self.assertIn((original, "duplicates"), edges(store, duplicate))
                        self.assertEqual(store.issue(duplicate)["status"], "closed")
                        obs = dict(revision=REVISION, scenario="read the fixture ID", environment="fixture/Linux",
                                   source="fixture contract", expected="17", observed="71", test_ref="sensor:decode",
                                   status="reproduced", diagnostic_gaps=[])
                        run(original, "internal-defects", "reproduce", {"status": "reproduced"}, obs)
                        run(original, "internal-defects", "diagnostic-coverage", {"tasks": []})
                        a, b = finish(original, "internal-defects", "defect", two=True)
                        self.assertEqual(offers(store)["tasks"], [a])
                        invalid = store.create(title="Unclassified task", issue_type="task",
                                               labels=["sofa:q-ready-for-implementation"])["id"]
                        status = offers(store)
                        self.assertNotIn(invalid, status["tasks"])
                        self.assertIn(invalid, [r["item"] for r in status["blockers"]])
                        self.assertEqual(offers(store, "worker-a")["item"], a)
                        self.assertEqual(offers(store)["action"], "blocked")
                        store.close(a, "fixture completed prerequisite")
                        self.assertEqual(offers(store)["tasks"], [b])

                        failed = intake(38, "defect")
                        obs = {**obs, "status": "not-in-current-build", "observed": "17",
                               "reason": "Pinned build returned expected ID", "diagnostic_gaps": ["missing trace"]}
                        run(failed, "internal-defects", "reproduce", {"status": obs["status"]}, obs)
                        diag = dict(title="Instrument fixture", description="Report the ID at decode",
                                    gap="missing trace", criteria=[criterion], assessment=rating("operations"))
                        ops, = run(failed, "unreproducible-defects", "diagnostic-coverage",
                                   {"tasks": [diag]})["diagnostics"]
                        self.assertIn((failed, "discovered-from"), edges(store, ops))
                        self.assertEqual(store.issue(failed)["status"], "closed")
                        self.assertNotIn(failed, offers(store)["tasks"])

                        # Real evidence even though the model steps above/below are deterministic.
                        source = subprocess.check_output(["git", "-C", CHECKOUT, "show", REVISION+":tpcc_generate.py"])
                        script = root/"generator.py"
                        script.write_bytes(source)
                        check = subprocess.run(["python3", script, "--duration", "60"], capture_output=True)
                        self.assertEqual(check.returncode, 2)
                        self.assertIn(b"unrecognized arguments: --duration", check.stderr)
                        self.assertIn("tpmC", records[979]["description"])
                        feature = intake(979, "enhancement")
                        high, = finish(feature, "internal-enhancements", "enhancement", high=True,
                                       obs={"revision": REVISION, "check": "generator --duration 60",
                                            "observed": "exit 2: unrecognized arguments; TODO requests timed tpmC"})
                        gate = store.issue(high)["metadata"]["sofa"]["decision"]
                        self.assertNotIn(high, offers(store)["tasks"])
                        self.assertIn(offers(store, "other-worker")["item"], (b, ops))
                        with self.assertRaises(Refused):
                            decide(store, high, gate["id"], "approved", "not-owner", "ok")
                        for _ in range(2):
                            decide(store, high, gate["id"], "approved", "operator", "Approved fixture rollback")
                        self.assertIn(high, offers(store)["tasks"])
                        self.assertEqual(len(store.issue(high)["metadata"]["sofa"]["decisions"]), 1)
                        # The verdict question is asked once and answered once: approving it resumes design
                        # (A3's real-store half), and re-running the same verdict after that approval parks
                        # instead of opening a third gate (A4's real-store half). Only approved decisions feed
                        # the repeat guard, and this item has none yet at the first dispatch.
                        feature_verdict = intake(11, "enhancement")
                        high2, = finish(feature_verdict, "internal-enhancements", "enhancement", high=True,
                                        obs={"revision": REVISION, "check": "generator --duration 60",
                                             "observed": "exit 2: unrecognized arguments; TODO requests timed tpmC"})
                        gate2 = store.issue(high2)["metadata"]["sofa"]["decision"]
                        decide(store, high2, gate2["id"], "approved", "operator", "Approved fixture rollback")
                        bundle_design = bundles["internal-enhancements"]["design"]
                        opts = dict(output_cap=1024, checkout=CHECKOUT, state=state, transport=model.transport,
                                    observations={})
                        model.output = {**answer(), "design": "Preserve the pinned contract",
                                        "design_verdict": "not-intended-design"}
                        rid2 = dispatch(ledger, store, model, model, bundle_design,
                                        routes=bundle_design["routes"][:1], **opts)
                        publish(ledger, store, model, rid2)
                        m2 = store.issue(feature_verdict)["metadata"]["sofa"]
                        self.assertEqual(m2["next_step"], "human-gate")
                        self.assertIn("sofa:waiting", store.issue(feature_verdict)["labels"])
                        self.assertNotIn("sofa:q-failed-work", store.issue(feature_verdict)["labels"])
                        decide(store, feature_verdict, m2["decision"]["id"], "approved", "operator", "Ship as designed")
                        self.assertEqual(store.issue(feature_verdict)["metadata"]["sofa"]["next_step"], "design")
                        self.assertEqual(store.issue(feature_verdict)["metadata"]["sofa"]["operator_answer"],
                                         "Ship as designed")
                        rid3 = dispatch(ledger, store, model, model, bundle_design,
                                        routes=bundle_design["routes"][:1], **opts)
                        publish(ledger, store, model, rid3)
                        m3 = store.issue(feature_verdict)["metadata"]["sofa"]
                        self.assertEqual(m3["next_step"], "parked")
                        self.assertIn("repeated an answered question", m3["park_reason"])
                        # The deny half runs on its own enhancement item: no approved design question exists
                        # there, so the repeat guard is inert and the first verdict genuinely opens a gate to
                        # deny. A one-token variant after an approval cannot do this - the guard parks it.
                        deny_line = next(line for line in records
                                         if line not in (10, 11, 32, 38, 86, 145, 979))
                        feature_deny = intake(deny_line, "enhancement")
                        high3, = finish(feature_deny, "internal-enhancements", "enhancement", high=True,
                                        obs={"revision": REVISION, "check": "generator --duration 60",
                                             "observed": "exit 2: unrecognized arguments; TODO requests timed tpmC"})
                        gate3 = store.issue(high3)["metadata"]["sofa"]["decision"]
                        decide(store, high3, gate3["id"], "approved", "operator", "Approved fixture rollback")
                        rid4 = dispatch(ledger, store, model, model, bundle_design,
                                        routes=bundle_design["routes"][:1], **opts)
                        publish(ledger, store, model, rid4)
                        self.assertEqual(store.issue(feature_deny)["metadata"]["sofa"]["next_step"], "human-gate")
                        decide(store, feature_deny,
                               store.issue(feature_deny)["metadata"]["sofa"]["decision"]["id"], "denied",
                               "operator", "Revise the design")
                        m4 = store.issue(feature_deny)["metadata"]["sofa"]
                        # The shared decide contract records a deny on one of two paths: the answer (as the
                        # classifier gate does) or the park reason (as the refactoring deny case above does).
                        # Assert the operator's word survives on either path and the item is not stranded
                        # closed, so this block cannot green a deny that silently dropped it.
                        self.assertIn("Revise the design", (m4.get("operator_answer"), m4.get("park_reason")))
                        self.assertNotEqual(store.issue(feature_deny)["status"], "closed")
                        ref = intake(86, "refactoring")
                        denied, = finish(ref, "refactoring", "refactoring", high=True)
                        g = store.issue(denied)["metadata"]["sofa"]["decision"]["id"]
                        decide(store, denied, g, "denied", "operator", "Restore not rehearsed")
                        self.assertEqual(store.issue(denied)["metadata"]["sofa"]["park_reason"], "Restore not rehearsed")
                        wait_item = intake(10, "enhancement")
                        m = run(wait_item, "internal-enhancements", "classify", {"assessment": {
                            **rating("enhancement"), "scope_changes_cost": True}})
                        self.assertEqual((m["assessment"]["disposition"], m["assessment"]["cost_band"]),
                                         ("assessed", "s"))
                        wait, = finish(wait_item, "internal-enhancements", "enhancement", high=True)
                        wait_gate = store.issue(wait)["metadata"]["sofa"]["decision"]
                        deadline = datetime.fromisoformat(wait_gate["deadline"])
                    with serving(repo, token) as store:
                        expired, = tick(store, deadline + timedelta(seconds=1))
                        self.assertEqual(expired["state"], "expired")
                        self.assertEqual(store.issue(wait)["metadata"]["sofa"]["notification"]["recipient"], "operator")
                        self.assertFalse(tick(store, deadline + timedelta(seconds=2)))
                        self.assertNotIn(denied, offers(store)["tasks"])
                        self.assertEqual(store.issue(ref)["metadata"]["sofa"]["assessment"]["impact"], "indirect")
                        # The recovery leg imports a TODO line of its own, so it must skip line 11 (the design
                        # verdict item) and the deny leg's line: a second import of one line strands this leg on
                        # an existing item instead of a fresh one, and the deny leg never reaches its gate.
                        extra = next(r for line, r in records.items()
                                     if line not in (10, 11, 32, 38, 86, 145, 979, deny_line))
                        list(import_records(store, [extra]))
                        iid = extra["id"]
                        run(iid, "internal-issues", "separate-defects", dict(work_class="enhancement"))
                        with patch("sofa.planning.park_failed", side_effect=ConnectionError("Store unavailable")):
                            with self.assertRaisesRegex(ConnectionError, "unavailable"):
                                run(iid, "internal-issues", "dedupe", dict(decision="invalid", evidence="fixture"))
                        rid = store.issue(iid)["assignee"].removeprefix("sofa-")
                        recover_projections(ledger, store, model)
                        self.assertEqual(store.issue(iid)["metadata"]["sofa"]["failed_run"], rid)
                        self.assertFalse(store.issue(iid).get("assignee"))
                        receipt, = ledger.usage(rid)
                        self.assertEqual(receipt["state"], "settled")
                finally:
                    pass
