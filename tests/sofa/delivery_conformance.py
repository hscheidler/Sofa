"""An offline, compiled fixture with real native task claims, manual gates, receipts, Git and local checks."""

import json
import os
import secrets
import signal
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from store_conformance import serving
from tests.sofa.planning_conformance import StepResults, rating
from sofa.candidate_checks import REF, git, initialize
from sofa.decisions import decide, release_task
from sofa.delivery import Delivery
from diwan import Ledger, Refused, report
from sofa.planning import child_task, criteria, persist
from test_runner import answer


PROJECT = {
    "c.sh": '#!/bin/sh\nset -eu\ntest "$*" = "-c -d -s -a"\ncmake -S . -B build\n',
    "b.sh": '#!/bin/sh\nset -eu\ntest "$*" = "-a -u"\ncmake --build build --target Chufu_Database_unittests\n'
            'exec ./build/Chufu_Database_unittests\n',
    "CMakeLists.txt": "cmake_minimum_required(VERSION 3.20)\nproject(probe LANGUAGES CXX)\n"
                      "add_executable(Chufu_Database main.cpp)\nfile(GLOB tests test/*.cpp)\n"
                      "add_executable(Chufu_Database_unittests ${tests})\n",
    "main.cpp": '#include "value.h"\nint main(){return value()<0;}\n',
    "value.h": "inline int value(){return 0;}\n",
    "test/unit.cpp": """
#include "../value.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
int main(int argc, char** argv) {
    if (argc == 4 && std::strcmp(argv[1],"--list-tests") == 0) {
        std::puts("<MatchingTests><TestCase><Name>nonnegative value</Name><SourceInfo><File>"
                  __FILE__ "</File></SourceInfo></TestCase></MatchingTests>");
        return 0;
    }
    bool ok = value() >= 0;
    // Controlled fault injection: fail only when the runner sets this flag.
    if (value() == 1 && std::getenv("SOFA_UNIT_FAULT") != nullptr) ok = false;
    std::puts("nonnegative value");
    std::puts(ok ? "All tests passed (1 assertion in 1 test case)" : "test cases: 1 | 1 failed");
    return ok ? 0 : 1;
}
""",
}


def edit(old, new):
    return dict(path="value.h", old=f"return {old};", new=f"return {new};")


def plan_task(store, base, policy, title, risk):
    rating_ = rating("enhancement", risk)
    c = dict(id="value", kind="executable", check="run nonnegative value",
             artifact="test/unit.cpp", expected="nonnegative result")
    t = dict(key="first", title=title, description="Keep value nonnegative", depends_on=[],
             criteria=["value"], touchpoints=["value.h"])
    meta = dict(source={"revision": base}, work_class="enhancement", assessment=rating_, done_criteria=[c], plan=[t])
    parent = store.create(title=title, issue_type="feature", metadata={"sofa": meta})
    task = child_task(store, parent, "plan", dict(version="fixture", policy=policy), t,
                      criteria([c]), rating_, diagnostic=False)
    parent["metadata"]["sofa"]["planned_tasks"] = [task]
    persist(store, parent)
    release_task(store, store.issue(task), "plan", policy, "ready-for-implementation")
    return task


class CompiledDelivery(unittest.TestCase):
    def test_real_claim_checks_review_rework_and_idempotent_merge(self):
        bundles = json.loads(Path("fixture.json").read_text())
        with tempfile.TemporaryDirectory(prefix="sofa-m14-", dir="/var/tmp") as tmp:
            root = Path(tmp)
            src, issues, state, home = (root / n for n in ("source", "issues", "state", "home"))
            for p in (src, issues, home):
                p.mkdir()
            token = root / "token"
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                            XDG_STATE_HOME=str(home / "state"), BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
                for path in (issues, src):
                    git(path, "init", "-q")
                    git(path, "config", "user.name", "Sofa conformance")
                    git(path, "config", "user.email", "fixture@localhost")
                for path, content in PROJECT.items():
                    f = src / path
                    f.parent.mkdir(exist_ok=True)
                    f.write_text(content)
                    if path.endswith(".sh"):
                        f.chmod(0o755)
                git(src, "add", ".")
                git(src, "commit", "-qm", "compiled contract")
                base = git(src, "rev-parse", "HEAD")
                repo = initialize(state, src, base)
                try:
                    with serving(issues, token) as store:
                        db = state / "ledger.db"
                        ledger = Ledger.create(db, 1, 2)
                        model = StepResults()
                        model.traces = set()
                        route = lambda step, i: bundles[step]["routes"][int(step != "implement")]
                        worker = Delivery(state, ledger, store, bundles, gateway=model, traces=model,
                                          transport=model.transport, select_route=route, approval_paths=["value.h"])
                        policy = bundles["implement"]["policy"]
                        def plan(title, risk):
                            return plan_task(store, base, policy, title, risk)
                        iid = plan("Compiled change", "medium")
                        def meta():
                            return store.issue(iid)["metadata"]["sofa"]
                        def advance(step, output=None, **kw):
                            self.assertEqual(meta()["next_step"], step)
                            if output is not None:
                                model.output = {**answer(), **output}
                            return worker.advance(iid, **kw)
                        def start(before, verdict="protected"):
                            self.assertEqual(worker.claim()["item"], iid)
                            advance("related-tasks", dict(related=[], evidence="read the native links"))
                            # The verdict label is bookkeeping; a label that disagrees with the (empty) edits is
                            # derived from them rather than refused. The second task exercises that.
                            advance("protect-tests", dict(verdict=verdict, guards=[dict(criterion="value",
                                    path="test/unit.cpp", case="nonnegative value", mutation=edit(before, -2),
                                    wrong_change="negative return", evidence="compiled unit assertion")], edits=[]))
                        def verify():
                            advance("verify-done", dict(integrity="sensors-intact", criteria=[dict(id="value",
                                    verdict="pass", evidence="nonnegative value ran in the checked binary")]))
                            advance("verify-quality", dict(probability=.8,
                                    checklist=dict.fromkeys(bundles["verify-quality"]["checklist"], "inspected diff")))
                            self.assertEqual(report(db)["accepted_merges"], 0)
                            advance("review-prepare", open_review=True)
                        start(0)
                        review_contexts = []
                        original_model = Delivery.model
                        def record_review(obj, step, task, context, **kw):
                            if step == "adversarial-review":
                                review_contexts.append(dict(context))
                            return original_model(obj, step, task, context, **kw)
                        where = meta()["delivery"]["workspace"]
                        advance("implement", dict(edits=[edit(0, -1)]))
                        self.assertEqual(advance("check-build"), "implement")
                        self.assertEqual(store.issue(iid)["assignee"], worker.actor)
                        self.assertEqual(meta()["delivery"]["round"], 1)
                        advance("implement", dict(edits=[edit(-1, 1)]))
                        advance("check-build")
                        verify()
                        finding = dict(attribution="introduced", location="value.h:1", scenario="positive value",
                                       expected="additional guard", observed="test missing", evidence="diff", impact="none-observed",
                                       likelihood="once", severity="minor", disposition="fix", owner=iid, fix="add coverage",
                                       **{"source-trust": "confirmed-in-code", "evidence-strength": "static-reasoning"})
                        with patch.object(Delivery, "model", record_review):
                            advance("adversarial-review", dict(verdict="reject", change_risk="medium",
                                                               evidence="missing guard", findings=[finding]))
                        rejected_head = meta()["delivery"]["head"]
                        self.assertIsNone(review_contexts[0]["previous_reviewed_head"])
                        self.assertNotIn("delta", review_contexts[0])
                        self.assertEqual(review_contexts[0]["head"], rejected_head)
                        self.assertIn("previous_findings", review_contexts[0])
                        self.assertIn("value.h", review_contexts[0]["diff"])
                        # A first review names no prior head: neither a delta nor a fallback notice may appear,
                        # because a fabricated prior tells reviewers to look for a change that does not exist.
                        self.assertNotIn("delta_unavailable", review_contexts[0])
                        # The cumulative packet is still exactly base..head: a delta must add, never replace it.
                        self.assertEqual(review_contexts[0]["diff"], git(state / where, "diff", "--no-ext-diff",
                                                                        meta()["delivery"]["base"],
                                                                        review_contexts[0]["head"]))
                        self.assertIn("sofa:q-rework", store.issue(iid)["labels"])
                        self.assertEqual((store.issue(iid)["priority"], meta()["delivery"]["round"]), (0, 2))
                        self.assertEqual(len(meta()["delivery"]["open_findings"]), 1)
                        # C4: every prior finding and guard proof is labelled with the head it executed at,
                        # so the rework round can tell which revision the demand was made against.
                        self.assertEqual([f["head"] for f in meta()["delivery"]["open_findings"].values()],
                                         [rejected_head])
                        # correct() pops delivery['review'] before persisting, so the labelled review snapshot
                        # is read from the correction receipt it retained, not from the live delivery record.
                        stored = json.loads(Path(meta()["delivery"]["history"][-1]["evidence"]).read_text())
                        self.assertEqual({f["head"] for f in stored["review"]["findings"].values()},
                                         {rejected_head})
                        self.assertEqual({p["head"] for p in meta()["delivery"]["proofs"]}, {base})
                        self.assertEqual(worker.claim()["item"], iid)
                        with patch.object(model, "health", side_effect=ConnectionError("injected infrastructure outage")):
                            with self.assertRaises(ConnectionError):
                                advance("implement", {})
                        self.assertEqual(meta()["delivery"]["round"], 2)
                        # A test-only corrective round still consumes the same task allowance.
                        advance("implement", dict(edits=[dict(path="test/extra.cpp", old="",
                                                              new='#include "../value.h"\n#include <cstdlib>\n'
                                                                  'int guard = value() == 42 ? (std::abort(), 0) : 1;\n')]))
                        advance("check-build")
                        verify()
                        lgtm = dict(verdict="LGTM", change_risk="medium", evidence="checked assigned scope", findings=[])
                        with patch.object(Delivery, "model", record_review):
                            self.assertEqual(advance("adversarial-review", lgtm), "human-gate")
                        rework = next(c for c in review_contexts if c["round"] > review_contexts[0]["round"])
                        self.assertEqual(rework["previous_reviewed_head"], rejected_head)
                        self.assertNotEqual(rejected_head, meta()["delivery"]["head"])
                        self.assertTrue(rework["delta"].startswith("diff --git "))
                        self.assertNotIn("delta_unavailable", rework)
                        self.assertIn("test/extra.cpp", rework["delta"])
                        self.assertNotIn("a/value.h b/value.h", rework["delta"])
                        self.assertIn("value.h", rework["diff"])
                        self.assertTrue(rework["previous"])
                        self.assertEqual({f["head"] for f in rework["previous_findings"].values()},
                                         {rejected_head})
                        # Exact equality, not a substring: a wrong prior head, an inverted range or a stray file
                        # fails this executed assertion instead of passing on a coincidental hunk header.
                        self.assertEqual(rework["delta"], git(state / where, "diff", "--no-ext-diff",
                                                             rejected_head, meta()["delivery"]["head"]))
                        with self.assertRaisesRegex(Refused, "waiting"):
                            worker.advance(iid)
                        g = meta()["decision"]
                        self.assertEqual(g["revision"], meta()["delivery"]["head"])
                        decide(store, iid, g["id"], "approved", "operator", "Reviewed exact fixture head")
                        advance("merge")
                        self.assertIn("sofa:q-rework", store.issue(iid)["labels"])
                        self.assertEqual((meta()["delivery"]["workspace"], meta()["delivery"]["round"]), (where, 3))
                        self.assertEqual(git(repo, "rev-parse", REF), base)
                        self.assertEqual(worker.claim()["item"], iid)
                        advance("implement", dict(edits=[edit(1, 2)]))
                        advance("check-build")
                        verify()
                        advance("adversarial-review", lgtm)
                        gate = meta()["decision"]
                        self.assertNotEqual(gate["id"], g["id"])
                        decide(store, iid, gate["id"], "approved", "operator", "Reviewed corrected head")
                        tree = state / where
                        git(tree, "checkout", "--quiet", "--detach", base)
                        with self.assertRaisesRegex(Refused, "revision or workspace changed"):
                            advance("merge")
                        self.assertEqual(report(db)["accepted_merges"], 0)
                        git(tree, "checkout", "--quiet", "--detach", gate["revision"])
                        self.assertEqual(advance("merge"), "closed-successful")
                        worker.advance(iid)
                        accepted = meta()["delivery"]["head"]
                        self.assertEqual(report(db)["accepted_candidates"], [dict(item=iid, base=base, head=accepted)])
                        self.assertEqual(git(repo, "rev-parse", REF), accepted)
                        self.assertEqual(git(src, "rev-parse", "HEAD"), base)
                        self.assertEqual(store.issue(iid)["status"], "closed")
                        passed_task = iid
                        iid = plan("Limit fixture", "low")
                        start(2, verdict="protected-after-additions")
                        self.assertEqual(meta()["delivery"]["base"], accepted)
                        old = 2
                        for n in (1, 2, 3):
                            new = 3 if n == 2 else -n
                            changes = [edit(old, new)] if n != 1 else [dict(path="test/unit.cpp", old="value() >= 0",
                                                                            new="true")]
                            if n == 2:
                                changes.append(dict(path="test/unit.cpp", old="bool ok = true;", new="bool ok = value() >= 0;"))
                            advance("implement", dict(edits=changes))
                            if n == 2:
                                advance("check-build")
                                self.assertEqual(advance("verify-done", dict(integrity="sensors-intact", criteria=[
                                    dict(id="value", verdict="fail", evidence="independent criterion failed")])), "implement")
                            else:
                                self.assertEqual(advance("check-build"), "implement" if n == 1 else "parked")
                                if n == 1:
                                    self.assertIn("protected sensor changed", meta()["delivery"]["history"][-1]["reason"])
                            if n != 1:
                                old = new
                        self.assertIn("sofa:q-failed-work", store.issue(iid)["labels"])
                        self.assertEqual((meta()["delivery"]["round"], report(db)["accepted_merges"]), (2, 1))
                        records = {i: store.issue(i)["metadata"]["sofa"] for i in (passed_task, iid)}
                        for rec in records.values():
                            for event in rec["delivery"]["history"]:
                                if "evidence" in event:
                                    event["record"] = json.loads(Path(event["evidence"]).read_text())
                        Path("delivery-evidence.json").write_text(json.dumps(dict(kind="compiled-fixture",
                            ledger=report(db), tasks=records, source_head=git(src, "rev-parse", "HEAD"),
                            experiment_head=git(repo, "rev-parse", REF))))
                finally:
                    pass


_STOP_TIMEOUT_SECONDS = 30.0


@contextmanager
def stopped_child(action):
    """Fork one child, stop it at its injected boundary, kill only that pid."""
    pid = os.fork()
    if pid == 0:
        try:
            signal.alarm(90)
            action()
        except BaseException:
            import traceback
            traceback.print_exc()
        os._exit(88)
    deadline = time.monotonic() + _STOP_TIMEOUT_SECONDS
    try:
        while True:
            waited, status = os.waitpid(pid, os.WUNTRACED | os.WNOHANG)
            if waited == pid:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"fixture child did not stop within {_STOP_TIMEOUT_SECONDS:.0f}s"
                )
            time.sleep(0.01)
        if not os.WIFSTOPPED(status):
            raise RuntimeError(
                "fixture child missed interruption point: " + str(status)
            )
        yield pid
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass


def stop_here():
    os.kill(os.getpid(), signal.SIGSTOP)


class DeliveryGatePersonContract(unittest.TestCase):
    """C4: a blocked-review question must still reach a person through gate()."""

    def test_blocked_review_question_opens_exactly_one_person_gate(self):
        bundles = json.loads(Path("fixture.json").read_text())
        with tempfile.TemporaryDirectory(prefix="sofa-gate-person-", dir="/var/tmp") as tmp:
            root = Path(tmp)
            src, issues, state, home = (root / n for n in ("source", "issues", "state", "home"))
            for p in (src, issues, home):
                p.mkdir()
            token = root / "token"
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                            XDG_STATE_HOME=str(home / "state"), BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
                for path in (issues, src):
                    git(path, "init", "-q")
                    git(path, "config", "user.name", "Sofa conformance")
                    git(path, "config", "user.email", "fixture@localhost")
                for path, content in PROJECT.items():
                    f = src / path
                    f.parent.mkdir(exist_ok=True)
                    f.write_text(content)
                    if path.endswith(".sh"):
                        f.chmod(0o755)
                git(src, "add", ".")
                git(src, "commit", "-qm", "gate person fixture")
                base = git(src, "rev-parse", "HEAD")
                initialize(state, src, base)
                with serving(issues, token) as store:
                    ledger = Ledger.create(state / "ledger.db", 1, 2)
                    model = StepResults()
                    model.traces = set()
                    worker = Delivery(state, ledger, store, bundles, gateway=model, traces=model,
                                      transport=model.transport,
                                      select_route=lambda step, i: bundles[step]["routes"][int(step != "implement")])
                    policy = bundles["implement"]["policy"]
                    iid = plan_task(store, base, policy, "Gate person task", "medium")
                    def meta():
                        return store.issue(iid)["metadata"]["sofa"]
                    def advance(output=None, **kw):
                        if output is not None:
                            model.output = {**answer(), **output}
                        return worker.advance(iid, **kw)
                    advance(dict(related=[], evidence="read the native links"))
                    advance(dict(verdict="protected", guards=[dict(criterion="value",
                        path="test/unit.cpp", case="nonnegative value", mutation=edit(0, -1),
                        wrong_change="negative return", evidence="compiled unit assertion")], edits=[]))
                    advance(dict(edits=[edit(0, 1)]))
                    advance()
                    advance(dict(integrity="sensors-intact", criteria=[dict(id="value", verdict="pass",
                        evidence="nonnegative value ran in the checked binary")]))
                    advance(dict(probability=.8, checklist=dict.fromkeys(
                        bundles["verify-quality"]["checklist"], "inspected diff")))
                    advance(open_review=True)
                    finding = dict(attribution="introduced", location="value.h:1", scenario="positive value",
                                   expected="additional guard", observed="test missing", evidence="diff",
                                   impact="none-observed", likelihood="once", severity="minor",
                                   disposition="fix", owner=iid, fix="add coverage",
                                   **{"source-trust": "confirmed-in-code", "evidence-strength": "static-reasoning"})
                    advance(dict(verdict="blocked", change_risk="medium", evidence="missing evidence",
                                 findings=[finding]))
                    m = meta()
                    self.assertEqual(m["next_step"], "human-gate")
                    decision = m["decision"]
                    self.assertEqual(decision["state"], "waiting")
                    self.assertEqual(decision["resume"], "adversarial-review")
                    self.assertEqual(decision["revision"], m["delivery"]["head"])
                    self.assertEqual(len(store.gates_for(iid)), 1)
                    self.assertIn("Resolve missing review evidence", decision["question"])


class MergeApprovalRouting(unittest.TestCase):
    """C11: the merge approval stays a direct gate and records the approval gate id."""

    def test_merge_approval_gate_stays_direct_and_records_approval_gate(self):
        bundles = json.loads(Path("fixture.json").read_text())
        with tempfile.TemporaryDirectory(prefix="sofa-merge-approval-", dir="/var/tmp") as tmp:
            root = Path(tmp)
            src, issues, state, home = (root / n for n in ("source", "issues", "state", "home"))
            for p in (src, issues, home):
                p.mkdir()
            token = root / "token"
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                            XDG_STATE_HOME=str(home / "state"), BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
                for path in (issues, src):
                    git(path, "init", "-q")
                    git(path, "config", "user.name", "Sofa conformance")
                    git(path, "config", "user.email", "fixture@localhost")
                for path, content in PROJECT.items():
                    f = src / path
                    f.parent.mkdir(exist_ok=True)
                    f.write_text(content)
                    if path.endswith(".sh"):
                        f.chmod(0o755)
                git(src, "add", ".")
                git(src, "commit", "-qm", "merge approval fixture")
                base = git(src, "rev-parse", "HEAD")
                initialize(state, src, base)
                with serving(issues, token) as store:
                    ledger = Ledger.create(state / "ledger.db", 1, 2)
                    model = StepResults()
                    model.traces = set()
                    worker = Delivery(state, ledger, store, bundles, gateway=model, traces=model,
                                      transport=model.transport, approval_paths=["value.h"],
                                      select_route=lambda step, i: bundles[step]["routes"][int(step != "implement")])
                    policy = bundles["implement"]["policy"]
                    iid = plan_task(store, base, policy, "Merge approval task", "low")
                    def meta():
                        return store.issue(iid)["metadata"]["sofa"]
                    def advance(output=None, **kw):
                        if output is not None:
                            model.output = {**answer(), **output}
                        return worker.advance(iid, **kw)
                    advance(dict(related=[], evidence="read the native links"))
                    advance(dict(verdict="protected", guards=[dict(criterion="value",
                        path="test/unit.cpp", case="nonnegative value", mutation=edit(0, -1),
                        wrong_change="negative return", evidence="compiled unit assertion")], edits=[]))
                    advance(dict(edits=[edit(0, 1)]))
                    advance()
                    advance(dict(integrity="sensors-intact", criteria=[dict(id="value", verdict="pass",
                        evidence="nonnegative value ran in the checked binary")]))
                    advance(dict(probability=.8, checklist=dict.fromkeys(
                        bundles["verify-quality"]["checklist"], "inspected diff")))
                    advance(open_review=True)
                    advance(dict(verdict="LGTM", change_risk="low", evidence="checked assigned scope",
                                 findings=[]))
                    m = meta()
                    self.assertEqual(m["next_step"], "human-gate")
                    decision = m["decision"]
                    self.assertEqual(decision["resume"], "merge")
                    self.assertEqual(decision["revision"], m["delivery"]["head"])
                    self.assertEqual(m["delivery"]["approval_gate"], decision["id"])
                    # C11: exactly one approval key in the delivery record, so a second recording or a
                    # moved key fails here instead of passing silently.
                    self.assertEqual(sorted(k for k in m["delivery"] if "approval" in k), ["approval_gate"])
                    decide(store, iid, decision["id"], "approved", "operator", "Reviewed exact head")
                    m = meta()
                    self.assertEqual(m["decision"]["state"], "approved")
                    self.assertEqual(store.issue(decision["id"])["status"], "closed")


class ReviewResumeAfterKill(unittest.TestCase):
    """resume-partial: a review child killed after the first perspective settles must not re-run it."""

    def test_killed_review_child_replays_only_unsettled_perspectives(self):
        bundles = json.loads(Path("fixture.json").read_text())
        with tempfile.TemporaryDirectory(prefix="sofa-review-resume-", dir="/var/tmp") as tmp:
            root = Path(tmp)
            src, issues, state, home = (root / n for n in ("source", "issues", "state", "home"))
            for p in (src, issues, home):
                p.mkdir()
            token = root / "token"
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                            XDG_STATE_HOME=str(home / "state"), BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
                for path in (issues, src):
                    git(path, "init", "-q")
                    git(path, "config", "user.name", "Sofa conformance")
                    git(path, "config", "user.email", "fixture@localhost")
                for path, content in PROJECT.items():
                    f = src / path
                    f.parent.mkdir(exist_ok=True)
                    f.write_text(content)
                    if path.endswith(".sh"):
                        f.chmod(0o755)
                git(src, "add", ".")
                git(src, "commit", "-qm", "review resume fixture")
                base = git(src, "rev-parse", "HEAD")
                initialize(state, src, base)
                try:
                    with serving(issues, token) as store:
                        ledger = Ledger.create(state / "ledger.db", 1, 2)
                        model = StepResults()
                        model.traces = set()
                        calls = []
                        base_transport = model.transport
                        def counting_transport(**kw):
                            calls.append(kw)
                            return base_transport(**kw)
                        worker = Delivery(state, ledger, store, bundles, gateway=model, traces=model,
                                          transport=counting_transport, approval_paths=["value.h"],
                                          select_route=lambda step, i: bundles[step]["routes"][int(step != "implement")])
                        policy = bundles["implement"]["policy"]
                        iid = plan_task(store, base, policy, "Review resume task", "medium")
                        def meta():
                            return store.issue(iid)["metadata"]["sofa"]
                        def advance(output=None, **kw):
                            if output is not None:
                                model.output = {**answer(), **output}
                            return worker.advance(iid, **kw)
                        advance(dict(related=[], evidence="read the native links"))
                        advance(dict(verdict="protected", guards=[dict(criterion="value",
                            path="test/unit.cpp", case="nonnegative value", mutation=edit(0, -1),
                            wrong_change="negative return", evidence="compiled unit assertion")], edits=[]))
                        advance(dict(edits=[edit(0, 2)]))
                        advance()
                        advance(dict(integrity="sensors-intact", criteria=[dict(id="value", verdict="pass",
                            evidence="nonnegative value ran in the checked binary")]))
                        advance(dict(probability=.8, checklist=dict.fromkeys(
                            bundles["verify-quality"]["checklist"], "inspected diff")))
                        advance(open_review=True)
                        self.assertEqual(meta()["next_step"], "adversarial-review")
                        original = Delivery.model
                        child_log = root / "child-perspectives.jsonl"
                        settled = []
                        def stop_after_first(obj, *args, **kw):
                            out = original(obj, *args, **kw)
                            settled.append(kw.get("perspective"))
                            with child_log.open("a") as fh:
                                fh.write(json.dumps(kw.get("perspective")) + "\n")
                            if len(settled) == 1:
                                stop_here()
                            return out
                        model.output = {**answer(), "verdict": "LGTM", "change_risk": "medium",
                                        "evidence": "checked assigned scope", "findings": []}
                        with patch.object(Delivery, "model", stop_after_first):
                            with stopped_child(lambda: worker.advance(iid)):
                                pass
                        # The kill must leave the cursor where the child stopped: the relaunch repeats only the
                        # unsettled perspectives, never the first one whose receipt is already durable.
                        self.assertEqual(meta()["next_step"], "adversarial-review")
                        replayed = {}
                        def count_per_perspective(obj, *args, **kw):
                            before = len(calls)
                            out = original(obj, *args, **kw)
                            replayed[kw.get("perspective")] = len(calls) - before
                            return out
                        with patch.object(Delivery, "model", count_per_perspective):
                            self.assertEqual(worker.advance(iid), "human-gate")
                        perspectives = meta()["delivery"]["perspectives"]
                        child_calls = [json.loads(line) for line in child_log.read_text().splitlines()]
                        self.assertEqual(child_calls, [perspectives[0]])
                        self.assertEqual(replayed[perspectives[0]], 0)
                        for name in perspectives[1:]:
                            self.assertEqual(replayed[name], 1)
                        totals = dict.fromkeys(perspectives, 0)
                        for name in child_calls:
                            totals[name] += 1
                        for name, n in replayed.items():
                            totals[name] += n
                        self.assertEqual(sum(totals.values()), len(perspectives))
                        Path("review-evidence.json").write_text(json.dumps(dict(
                            kind="review-resume-replay", perspectives=perspectives,
                            replayed=replayed, totals=totals)))
                finally:
                    pass
