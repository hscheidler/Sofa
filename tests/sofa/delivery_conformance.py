"""An offline, compiled fixture with real native task claims, manual gates, receipts, Git and local checks."""

import json
import os
import secrets
import subprocess
import tempfile
import unittest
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
#include <cstring>
#include <fstream>
#include <string>
int main(int argc, char** argv) {
    if (argc == 4 && std::strcmp(argv[1],"--list-tests") == 0) {
        std::puts("<MatchingTests><TestCase><Name>nonnegative value</Name><SourceInfo><File>"
                  __FILE__ "</File></SourceInfo></TestCase></MatchingTests>");
        return 0;
    }
    bool ok = value() >= 0;
    // Controlled fault injection: this value fails only in the runner's merge-check mount.
    std::ifstream mounts("/proc/self/mountinfo");
    for (std::string line; std::getline(mounts,line);)
        if (line.find("/merge-") != std::string::npos && value() == 1) ok = false;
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
                            BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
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
                def bd(*args):
                    subprocess.run(["bd", "--sandbox", *args], cwd=issues, check=True, stdout=subprocess.DEVNULL)
                bd("init", "--proxied-server", "--proxied-server-idle-timeout", "0", "--non-interactive",
                   "--skip-hooks", "--skip-agents", "-p", "sofa")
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
                        advance("adversarial-review", dict(verdict="reject", change_risk="medium",
                                                           evidence="missing guard", findings=[finding]))
                        self.assertIn("sofa:q-rework", store.issue(iid)["labels"])
                        self.assertEqual((store.issue(iid)["priority"], meta()["delivery"]["round"]), (0, 2))
                        self.assertEqual(len(meta()["delivery"]["open_findings"]), 1)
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
                        self.assertEqual(advance("adversarial-review", lgtm), "human-gate")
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
                    bd("dolt", "stop")
