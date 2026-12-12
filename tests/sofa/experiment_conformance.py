"""Bounded M1.6 fixture: one offered source through intake, review, a real gate and local acceptance."""

import json
import os
import secrets
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from store_conformance import serving
from delivery_conformance import PROJECT, edit
from tests.sofa.planning_conformance import StepResults, rating
from sofa.backup import init_store
from sofa.candidate_checks import git, initialize
from sofa.decisions import decide
from sofa.delivery import Delivery
from sofa.experiment import Experiment, followup, read_point, summarize
from sofa.intake import proposals, sha256
from diwan import Ledger, Refused
from sofa.recovery import Recovery
from test_runner import answer


class ExperimentCase(unittest.TestCase):
    def test_run_and_replay(self):
        bindings = json.loads(Path("fixture.json").read_bytes())
        bundles = bindings["delivery"]
        with tempfile.TemporaryDirectory(prefix="sofa-m16-", dir="/var/tmp") as tmp:
            root = Path(tmp)
            home, issues, src, prepared, state = [root/n for n in ("home", "issues", "source", "prepared", "state")]
            for p in (home, src, prepared):
                p.mkdir()
            token = root/"client-token"
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home/".config"),
                            BD_NON_INTERACTIVE="1", DO_NOT_TRACK="1"):
                git(src, "init", "-q")
                for path, content in {**PROJECT, "TODO.md": "# Fixture\n- Keep value nonnegative\n"}.items():
                    f = src/path
                    f.parent.mkdir(exist_ok=True)
                    f.write_text(content)
                    if path.endswith(".sh"):
                        f.chmod(0o755)
                git(src, "add", ".")
                git(src, "-c", "user.name=Fixture", "-c", "user.email=fixture@localhost", "commit", "-qm", "base")
                base = git(src, "rev-parse", "HEAD")
                # Working bytes, not the committed bytes, are the offer.
                with (src/"TODO.md").open("a") as f:
                    f.write("  Use the compiled contract.\n")
                snapshot = (src/"TODO.md").read_bytes()
                source, = [r["id"] for r in proposals(snapshot, base)]
                (prepared/"TODO.md").write_bytes(snapshot)
                (prepared/"manifest.json").write_text(json.dumps(dict(kind="fixture", status="prepared-not-started",
                    blockers=[], limits=bindings["limits"], base=base, offered=[source], todo_sha256=sha256(snapshot),
                    profile_version=bundles["implement"]["version"])))
                # Operator layout: instance is separate from its source checkout.
                instance = root/"instance"
                instance.mkdir()
                state, issues = instance/"state", instance/"issues"
                initialize(state, src, base)
                init_store(issues, "sofa")
                try:
                    with serving(issues, token) as store:
                        db = state/"ledger.db"
                        ledger = Ledger.create(db, 1, 2)
                        model = StepResults()
                        model.traces = set()
                        worker = Delivery(state, ledger, store, bundles, gateway=model, traces=model,
                            transport=model.transport, approval_paths=["value.h"],
                            select_route=lambda step, i: bundles[step]["routes"][int(step == "implement")])
                        control = Recovery.from_profile(worker)
                        exp = Experiment(control, bindings["planner"], src)
                        first = exp.start(prepared, owner="operator")
                        self.assertEqual((first["unfinished"], first["usage"]["iterations"]), ([source], 0))
                        def turn(data=None, **kw):
                            model.output = {**answer(), **(data or {})}
                            return exp.turn(**kw)
                        turn()
                        turn(dict(decision="unique"))
                        turn(dict(assessment=rating("enhancement", "low")))
                        turn(dict(design="Test nonnegative result", criteria=[dict(id="value", kind="executable",
                                  check="run nonnegative value", artifact="test/unit.cpp", expected="nonnegative result")]))
                        turn(dict(tasks=[dict(key="first", title="value", description="Keep value nonnegative",
                                  depends_on=[], criteria=["value"], touchpoints=["value.h"])]))
                        iid, = store.issue(source)["metadata"]["sofa"]["planned_tasks"]
                        turn()  # Native claim.
                        turn(dict(related=[], evidence="Read native links"))
                        turn(dict(verdict="protected", guards=[dict(criterion="value", path="test/unit.cpp",
                                  case="nonnegative value", wrong_change="return negative", mutation=edit(0, -1),
                                  evidence="compiled assertion")], edits=[]))
                        turn(dict(edits=[edit(0, 2)]))
                        turn()  # Build and complete unit inventory.
                        turn(dict(integrity="sensors-intact", criteria=[dict(id="value", verdict="pass", evidence="unit")]))
                        turn(dict(probability=.8, checklist=dict.fromkeys(bundles["verify-quality"]["checklist"], "inspected")))
                        self.assertEqual(turn()["waiting_for_review_judgement"], iid)
                        turn(review=lambda _: True)
                        gated = turn(dict(verdict="LGTM", change_risk="low", evidence="checked scope", findings=[]))
                        self.assertIn(iid, gated["blocked"])
                        self.assertIsNone(gated["stop_reason"])
                        exp = Experiment(control, bindings["planner"], src)
                        with self.assertRaisesRegex(Refused, "already started"):
                            exp.start(prepared, owner="operator")
                        ledger.hold("capacity", {"blocked": [iid]})
                        self.assertIsNone(turn()["stopped_at"])
                        ledger.unhold("capacity", "operator")
                        decision = store.issue(iid)["metadata"]["sofa"]["decision"]
                        decide(store, iid, decision["id"], "approved", "operator", "Reviewed pinned fixture")
                        done = turn()
                        self.assertEqual((done["stop_reason"], done["accepted_merges"], done["peak_work_in_progress"]),
                                         ("backlog-complete", 1, 1))
                        self.assertEqual(done["started_at"], first["started_at"])
                        self.assertEqual(turn(), done)
                        self.assertEqual(done["quality"]["reviewed_rounds"], 1)
                        self.assertGreater(done["usage"]["input_tokens"], 0)
                        self.assertEqual(done["usage"]["iterations"], len(model.traces))
                        head = done["accepted"][iid]
                        later = root/"followup"
                        git(root, "clone", "-q", "--no-checkout", str(state/"repo.git"), str(later))
                        git(later, "fetch", "-q", "origin", "refs/sofa/experiment")
                        git(later, "checkout", "-q", "--detach", head)
                        git(later, "-c", "user.name=Fixture", "-c", "user.email=fixture@localhost", "revert", "--no-edit", head)
                        revert = git(later, "rev-parse", "HEAD")
                        for _ in range(2):
                            followup(db, iid, head, "revert", "isolated fixture follow-up commit: " + revert, "operator")
                        point = read_point(db)
                        self.assertEqual(len(point["followups"]), 1)
                        later_report = summarize(point)
                        self.assertEqual((later_report["stopped_at"], later_report["accepted"], later_report["usage"]),
                                         (done["stopped_at"], done["accepted"], done["usage"]))
                        self.assertEqual(later_report["quality"]["cohorts"]["without_corrections"]["recorded_reverts"], 1)
                        Path("experiment-evidence.json").write_text(json.dumps(point))
                        point["items"][iid]["merge_check"]["checks"][-1]["selection"] = "filtered"
                        with self.assertRaisesRegex(Refused, "candidate checks"):
                            summarize(point)
                finally:
                    subprocess.run(["bd", "--sandbox", "dolt", "stop"], cwd=issues, check=True)
