import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sofa.decisions import classification_report, validate_task
from diwan import Refused
import sofa.planning as planning_module
from sofa.planning import assessment, checked_output, criteria, plan, plannable
from sofa.profile import load_profile


class PlanningRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile, _ = load_profile()
        cls.policy = {"ranks": cls.profile["classification"]["report_ranks"], "severity": {},
                      "diagnostic_limit": 1}
        cls.base = dict(impact="prospective-benefit", likelihood="not-applicable", severity="not-applicable",
                        change_risk="low", reversibility="readily-reversible", cost_band="s", priority="high",
                        source_trust="reported-only", evidence_strength="static-reasoning", disposition="assessed",
                        value="Requested export", basis="One private entry point", rollback="Remove opt-in option",
                        scope_changes_cost=False, performance_only=False, measurement=None)

    def test_a_keyword_may_carry_a_rationale_after_it(self):
        a = assessment(self.policy, "enhancement", {**self.base,
                                                    "severity": "not-applicable - no deviation to rate",
                                                    "change_risk": "low - one private file",
                                                    "impact": "prospective-benefit: enables scheduling"})
        self.assertEqual((a["severity"], a["change_risk"], a["impact"]),
                         ("not-applicable", "low", "prospective-benefit"))
        with self.assertRaisesRegex(Refused, "invalid classification: severity"):
            assessment(self.policy, "enhancement", {**self.base, "severity": "severe"})

    def test_an_unrated_severity_normalises_so_assessed_work_is_plannable(self):
        # A non-defect takes the not-applicable sentinel (severity rates a defect). A defect keeps the
        # classification's own disposition: the model reasons the severity instead of opening a human gate.
        a = assessment(self.policy, "enhancement", {**self.base, "severity": "unknown"})
        self.assertEqual(a["severity"], "not-applicable")
        self.assertTrue(plannable(a))
        d = assessment(self.policy, "defect", {**self.base, "severity": "unknown"})
        self.assertEqual((d["disposition"], d["severity"]), ("assessed", "unknown"))

    def test_scope_changes_cost_does_not_force_human_clarification(self):
        a = assessment(self.policy, "enhancement",
                       {**self.base, "scope_changes_cost": True, "cost_band": "m",
                        "change_risk": "medium", "question": "Dataclass or TypedDict?"})
        self.assertEqual((a["disposition"], a["cost_band"], a["change_risk"]),
                         ("assessed", "m", "medium"))
        self.assertTrue(plannable(a))

    def test_classification_must_reason_instead_of_asking_the_operator(self):
        pin = {"step": "classify", "policy": self.policy}
        item = {"metadata": {"sofa": {"work_class": "enhancement"}}}
        asked = {**self.base, "disposition": "clarification-needed", "question": "Which variant?"}
        with self.assertRaisesRegex(Refused, "resolve facts and internal tradeoffs itself"):
            checked_output(pin, item, {"assessment": asked}, {})
        evidence = {**self.base, "disposition": "evidence-needed", "question": "Read the test"}
        with self.assertRaisesRegex(Refused, "resolve facts and internal tradeoffs itself"):
            checked_output(pin, item, {"assessment": evidence}, {})
        incomplete = {**self.base, "priority": "unknown"}
        with self.assertRaisesRegex(Refused, "complete ratings"):
            checked_output(pin, item, {"assessment": incomplete}, {})
        accepted = checked_output(pin, item, {"assessment": self.base}, {})
        self.assertEqual(accepted["assessment"]["disposition"], "assessed")

    def test_rollback_can_only_raise_risk(self):
        for ordinary, rollback, expected in (("low", "readily-reversible", "low"), ("low", "coordinated", "high"),
                                             ("low", "one-way", "extreme"), ("extreme", "readily-reversible", "extreme")):
            with self.subTest(ordinary=ordinary, rollback=rollback):
                a = assessment(self.policy, "enhancement", {**self.base, "change_risk": ordinary,
                                                           "reversibility": rollback})
                self.assertEqual(a["change_risk"], expected)

    def test_dedupe_evidence_may_arrive_as_a_list_of_strings(self):
        # A reasoning model often pluralizes evidence; a real comparison must not be refused on its shape.
        ctx = {"candidates": [{"id": "twin"}], "_shown": {"twin"}}
        out = checked_output({"step": "dedupe", "policy": {}}, {"metadata": {"sofa": {}}},
                             {"decision": "unique", "evidence": ["not the same work", "  ", "different deliverable"]}, ctx)
        self.assertEqual(out["evidence"], "not the same work\ndifferent deliverable")
        with self.assertRaisesRegex(Refused, "comparison evidence"):
            checked_output({"step": "dedupe", "policy": {}}, {"metadata": {"sofa": {}}},
                           {"decision": "unique", "evidence": ["  ", ""]}, ctx)

    def test_understand_problem_may_state_the_problem_as_an_object(self):
        # The skill asks for the observed-versus-expected facets; a model returns them as an object, not one string.
        out = checked_output({"step": "understand-problem", "policy": {}}, {"metadata": {"sofa": {}}},
                             {"problem": {"statement": "reports are hand-joined", "gap": "no single view"}}, {})
        self.assertEqual(out["problem"], "statement: reports are hand-joined\ngap: no single view")
        with self.assertRaisesRegex(Refused, "problem statement"):
            checked_output({"step": "understand-problem", "policy": {}}, {"metadata": {"sofa": {}}},
                           {"problem": {"statement": "  "}}, {})

    def test_design_may_arrive_as_an_object(self):
        out = checked_output({"step": "design", "policy": {}}, {"metadata": {"sofa": {}}},
                             {"design": {"chosen": ["serve the existing read paths", "no new store"],
                                         "rejected": "a daemon"}}, {})
        self.assertEqual(out["design"],
                         "chosen: serve the existing read paths\nchosen: no new store\nrejected: a daemon")

    def test_a_define_done_artifact_matches_the_sensor_through_an_annotation(self):
        # The criterion artifact and the reproduction sensor name the same file, but a model appends a line
        # suffix or a trailing note to the artifact; the sensor check compares them as paths, so an annotated
        # artifact is not refused "missing regression sensor" for the wrong reason.
        # The citation gate reads each cited path against the snapshot the step is given, so the fixture
        # seeds the artifact file (and the second artifact the refusal case names) with enough lines for
        # the :12 range the accepted case cites. Contents beyond the line count do not matter here.
        with tempfile.TemporaryDirectory() as tree:
            for rel in ("tests/sofa/test_x.py", "tests/sofa/test_other.py"):
                seeded = Path(tree) / rel
                seeded.parent.mkdir(parents=True, exist_ok=True)
                seeded.write_text("\n" * 20, encoding="utf-8")

            def review(artifact):
                m = {"assessment": self.base, "reproduction": {"test_ref": "tests/sofa/test_x.py"}}
                return checked_output({"step": "define-done", "policy": self.policy},
                                      {"metadata": {"sofa": m}},
                                      {"design": "d", "criteria": [
                                          {"id": "C1", "kind": "executable", "check": "run it",
                                           "expected": "green", "artifact": artifact}]}, {},
                                      tree=tree)
            review("tests/sofa/test_x.py (present after the change; absent before)")
            review("tests/sofa/test_x.py:12")
            # Inside the seeded snapshot: the refusal case cites tests/sofa/test_other.py, and the citation
            # gate runs before the sensor check. Outside the tree that path is absent and the gate would
            # refuse "cited path absent" instead of the missing-sensor refusal this case pins.
            with self.assertRaisesRegex(Refused, "missing regression sensor"):
                review("tests/sofa/test_other.py")

    def test_a_paraphrased_diagnostic_gap_binds_to_the_recorded_text(self):
        gap = "sofa status does not surface the model route per step"
        m = {"reproduction": {"diagnostic_gaps": [gap]}, "diagnostics": []}
        task = {"title": "Surface the route", "description": "Emit it",
                "gap": "The status does not surface the model route per step.",
                "criteria": [{"id": "c1", "kind": "executable", "check": "status names the route",
                              "expected": "the route is printed", "artifact": "sofa status"}],
                "assessment": {**self.base, "impact": "indirect"}}
        out = checked_output({"step": "diagnostic-coverage", "policy": self.policy},
                             {"metadata": {"sofa": m}}, {"tasks": [task]}, {})
        self.assertEqual(out["tasks"][0]["gap"], gap)   # bound to the recorded text, not rejected on wording
        with self.assertRaisesRegex(Refused, "unrelated"):
            checked_output({"step": "diagnostic-coverage", "policy": self.policy},
                           {"metadata": {"sofa": m}}, {"tasks": [{**task, "gap": "something else entirely"}]}, {})

    def test_a_proposal_that_quotes_and_extends_a_gap_still_binds(self):
        gap = "no log field names the routed provider"
        m = {"reproduction": {"diagnostic_gaps": [gap]}, "diagnostics": []}
        task = {"title": "Name the provider", "description": "Emit it",
                "gap": "The logs should record a field naming the routed provider, with the provider and model.",
                "criteria": [{"id": "c1", "kind": "executable", "check": "a log line names the provider",
                              "expected": "the provider is printed", "artifact": "step log"}],
                "assessment": {**self.base, "impact": "indirect"}}
        out = checked_output({"step": "diagnostic-coverage", "policy": self.policy},
                             {"metadata": {"sofa": m}}, {"tasks": [task]}, {})
        self.assertEqual(out["tasks"][0]["gap"], gap)   # the elaboration still covers the recorded gap

    def test_maintenance_and_diagnostic_assessments_fix_impact_to_indirect(self):
        from sofa.runner import answer_schema
        ranks = {"ranks": self.profile["classification"]["report_ranks"]}
        indirect = answer_schema({"step": "classify-indirect", "policy": ranks})["properties"]["assessment"]
        self.assertEqual(indirect["properties"]["impact"]["enum"], ["indirect"])
        nxt = answer_schema({"step": "diagnostic-coverage", "policy": ranks})
        nested = nxt["properties"]["tasks"]["items"]["properties"]["assessment"]["properties"]["impact"]
        self.assertEqual(nested["enum"], ["indirect"])
        ordinary = answer_schema({"step": "classify", "policy": ranks})["properties"]["assessment"]
        self.assertGreater(len(ordinary["properties"]["impact"]["enum"]), 1)

    def test_an_unreproducible_defect_records_diagnostic_gaps_without_forcing_tasks(self):
        # A diagnostic gap is a file-memory observation unless an obvious cheap fix was explicitly proposed;
        # an unreproducible item may close with zero operations tasks.
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "metadata": {"sofa": {"next_step": "diagnostic-coverage",
                                          "reproduction": {"diagnostic_gaps": ["no provider field in logs"],
                                                           "reason": "the new test passes"}}}}
            store = Mock(workspace=Path(tmp))
            store.issue.return_value = item
            pin = {"step": "diagnostic-coverage", "queue": "unreproducible-defects",
                   "next": "closed-unsuccessful", "process": "unreproducible", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            with patch.object(planning, "child_task") as create, patch("sofa.decisions.release_task"):
                planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, {"tasks": []})
            self.assertEqual(create.call_count, 0)
            self.assertEqual(item["metadata"]["sofa"]["diagnostics"], [])
            store.memory_put.assert_called_once()
            key, note = store.memory_put.call_args.args
            self.assertTrue(key.startswith("source-file--"))
            self.assertIn("no provider field in logs", note)
            store.close.assert_called_once_with("sofa-x", "Not reproduced: the new test passes")

    def test_the_answer_schema_declares_the_new_planning_step_keys(self):
        from sofa.runner import answer_schema
        schema = answer_schema({"step": "diagnostic-coverage",
                                "policy": {"ranks": self.profile["classification"]["report_ranks"]}})
        props = schema["properties"]
        self.assertIn("tasks", props)
        self.assertEqual(set(props["tasks"]["items"]["required"]),
                         {"title", "description", "gap", "criteria", "assessment"})
        self.assertIn("tasks", schema["required"])
        blame = answer_schema({"step": "bisect-blame", "policy": {"ranks": {}}})["properties"]
        self.assertEqual({"decision", "evidence"}, set(blame) & {"decision", "evidence"})

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_an_unreproducible_item_closes_without_forcing_a_diagnostic_task(self):
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "metadata": {"sofa": {"next_step": "diagnostic-coverage",
                                          "reproduction": {"diagnostic_gaps": ["no provider field"],
                                                           "reason": "the new test passes"}}}}
            store = Mock(workspace=Path(tmp))
            store.issue.return_value = item
            pin = {"step": "diagnostic-coverage", "queue": "unreproducible-defects",
                   "next": "closed-unsuccessful", "process": "unreproducible", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            with patch.object(planning, "child_task") as create, patch("sofa.decisions.release_task"):
                planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, {"tasks": []})
            self.assertEqual(create.call_count, 0)
            self.assertEqual(item["metadata"]["sofa"]["diagnostics"], [])
            store.memory_put.assert_called_once()
            # The close reason lives only on the close event (schema `close_reason`), never duplicated in metadata.
            store.close.assert_called_once_with("sofa-x", "Not reproduced: the new test passes")

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_class_other_closes_with_its_classification_reason_not_dedupe_evidence(self):
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "metadata": {"sofa": {"next_step": "dedupe", "work_class": "other", "disposition": "assessed",
                                          "evidence": "metadata edit of a closed task, not code behavior"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.return_value = item
            pin = {"step": "dedupe", "queue": "internal-issues", "next": "closed",
                   "process": "internal-intake", "version": "v1",
                   "policy": {**self.policy, "class_queues": {"other": "closed-with-reason"}, "entry_steps": {}}}
            planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin,
                             {"decision": "unique", "evidence": "Candidates checked: sofa-a, sofa-b", "compared": ["a"]})
            store.close.assert_called_once()
            reason = store.close.call_args.args[1]
            self.assertTrue(reason.startswith("Other work class: "), reason)
            self.assertIn("metadata edit of a closed task", reason)
            self.assertNotIn("Candidates checked", reason)

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_design_verdict_on_enhancement_opens_one_gate_and_routes_to_the_human_gate(self):
        # A2: an enhancement whose design answer carries the not-intended-design verdict asks the operator
        # through one open decision and waits at the human gate; the design text itself is still recorded.
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [], "title": "Gate\nthe design verdict", "description": "d",
                    "metadata": {"sofa": {"next_step": "design", "work_class": "enhancement"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            pin = {"step": "design", "queue": "internal-enhancements", "next": "define-done",
                   "process": "enhancement", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            with patch("sofa.decisions.open_decision") as open_gate:
                planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin,
                                 {"design": "Serve the read paths", "design_verdict": "not-intended-design"})
            open_gate.assert_called_once()
            args = open_gate.call_args.args
            question, resume = args[3], args[6]
            self.assertIn("sofa-x", question)
            self.assertIn("Gate the design verdict", question)
            self.assertIn("not-intended-design", question)
            self.assertEqual(resume, "design")
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "human-gate")
            self.assertEqual(m["design"], "Serve the read paths")
            self.assertEqual(m["step_runs"], ["trace-1"])
            self.assertNotIn("park_reason", m)
            store.close.assert_not_called()
            update = store.update.call_args
            self.assertIn("sofa:waiting", update.kwargs["add"])
            self.assertNotIn("sofa:q-failed-work", update.kwargs["add"])

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_the_design_verdict_question_is_one_line_with_no_stray_space(self):
        # An untitled item contributes no title prefix, so the question must read "Design for <id>: ..." with
        # no stray space; and the verdict is collapsed like the title, so an answer carrying whitespace
        # cannot break the one-line gate question. Both are properties of the question the projection asks.
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [], "title": "",
                    "description": "d",
                    "metadata": {"sofa": {"next_step": "design", "work_class": "enhancement"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            pin = {"step": "design", "queue": "internal-enhancements", "next": "define-done",
                   "process": "enhancement", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            with patch("sofa.decisions.open_decision") as open_gate:
                planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin,
                                 {"design": "Serve the read paths",
                                  "design_verdict": "not-intended-\n  design"})
            question = open_gate.call_args.args[3]
            self.assertTrue(question.startswith("Design for sofa-x: the design answer returned "), question)
            self.assertNotIn("\n", question)
            self.assertIn("returned not-intended- design.", question)

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_the_design_verdict_gate_opens_once_with_a_design_resume(self):
        # A3 (gate half): the gate carries resume="design", so an approval resumes the design step, and the
        # gate is opened once. The answering half runs in the sandbox conformance case, against a real store.
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            # The double carries the fields a real tracker record has (type, priority, labels), so the
            # projection reads the same shape it reads in production.
            item = {"id": "sofa-x", "type": "issue", "status": "in_progress", "assignee": "sofa",
                    "priority": 2, "labels": ["sofa:waiting"], "title": "t", "description": "d",
                    "metadata": {"sofa": {"next_step": "design", "work_class": "enhancement"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            store.history.return_value = []
            store.list.return_value = []
            store.links.return_value = []
            pin = {"step": "design", "queue": "internal-enhancements", "next": "define-done",
                   "process": "enhancement", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            asked = []

            def ask(store_, item_, run, question, policy, queue, resume, *, step):
                # Mirror the persisted gate shape (type, title, unanswered answer) so the assertions below read
                # the fields a real gate carries, not only the ones the projection sets.
                gate = {"id": "gate-1", "type": "decision", "title": question, "question": question,
                        "state": "open", "answer": None, "resume": resume, "queue": queue, "run": run,
                        "owner": "operator", "policy": policy,
                        "deadline": "2099-01-01T00:00:00+00:00"}
                item_["metadata"]["sofa"]["decision"] = gate
                asked.append(gate)
                return gate

            with patch("sofa.decisions.open_decision", side_effect=ask):
                planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin,
                                 {"design": "Serve the read paths", "design_verdict": "not-intended-design"})
            self.assertEqual(len(asked), 1)                  # the gate is asked once, not twice
            self.assertEqual(asked[0]["resume"], "design")   # an approval resumes the design step
            self.assertEqual(asked[0]["state"], "open")
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "human-gate")
            self.assertNotIn("decisions", m)                 # nothing answered yet: the open gate is the record
            self.assertEqual(m["decision"]["id"], "gate-1")  # one resumable gate, keyed for decide
            # A3's answering half is the sandbox conformance case (tests/sofa/planning_conformance.py:175+),
            # which runs decide against a real store. decide resolves the gate as a native tracker record, so
            # a Mock store refused it ("missing native manual gate"); asserting that here tested the double.

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_a_repeated_design_verdict_after_overrule_parks(self):
        # A4: after the operator overruled the verdict (an approved decision is recorded), the same verdict
        # repeated by the model is a question asked again: park visibly instead of opening a third gate.
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [], "title": "t", "description": "d",
                    "metadata": {"sofa": {"next_step": "design", "work_class": "enhancement"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            pin = {"step": "design", "queue": "internal-enhancements", "next": "define-done",
                   "process": "enhancement", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            out = {"design": "Serve the read paths", "design_verdict": "not-intended-design"}
            with patch("sofa.decisions.open_decision") as open_gate:
                planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, out)
                asked = open_gate.call_args.args[3]
                item["metadata"]["sofa"]["decisions"] = [
                    {"state": "approved", "question": asked, "answer": "Approved: ship it as designed."}]
                planning.project(store, "sofa-x", "run-2", "sofa", "trace-2", pin, out)
            self.assertEqual(open_gate.call_count, 1)          # the repeat never opens another gate
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "parked")
            self.assertIn("repeated an answered question", m["park_reason"])

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_a_design_verdict_on_non_enhancement_work_does_not_gate(self):
        # A5: the verdict question is an enhancement-only route; a defect or refactoring item keeps the
        # process's normal continuation, with no decision and no waiting label.
        from sofa import planning
        for cls, queue in (("defect", "internal-defects"), ("refactoring", "refactoring")):
            with self.subTest(work_class=cls):
                with tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp) / ".sofa").mkdir()
                    item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                            "title": "t", "description": "d",
                            "metadata": {"sofa": {"next_step": "design", "work_class": cls}}}
                    store = Mock(workspace=Path(tmp))
                    store.issue.side_effect = lambda iid: item
                    pin = {"step": "design", "queue": queue, "next": "define-done",
                           "process": "enhancement", "version": "v1",
                           "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
                    with patch("sofa.decisions.open_decision") as open_gate:
                        planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin,
                                         {"design": "d", "design_verdict": "not-intended-design"})
                    open_gate.assert_not_called()
                    m = item["metadata"]["sofa"]
                    self.assertEqual(m["next_step"], "define-done")
                    self.assertNotIn("park_reason", m)
                    update = store.update.call_args
                    self.assertNotIn("sofa:waiting", update.kwargs["add"])
                    self.assertNotIn("sofa:q-failed-work", update.kwargs["add"])

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_the_conformance_deny_park_reason_pin_is_intact(self):
        # R1 invariant: the sandbox conformance case keeps pinning the deny-park reason exactly. If this pin
        # moves or is weakened, the conformance sensor for "Restore not rehearsed" is unenforceable.
        source = (Path(__file__).resolve().parent / "planning_conformance.py").read_text(encoding="utf-8")
        self.assertIn(
            'self.assertEqual(store.issue(denied)["metadata"]["sofa"]["park_reason"], "Restore not rehearsed")',
            source)

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_the_design_verdict_block_and_sandbox_case_stay_pinned(self):
        # The sandbox conformance block runs only under m13_sandbox; these source pins fail in the executed
        # suite when its discriminator or the projection's park/question text drifts.
        here = Path(__file__).resolve()
        conformance = (here.parent / "planning_conformance.py").read_text(encoding="utf-8")
        planning_source = (here.parents[2] / "src/sofa/planning.py").read_text(encoding="utf-8")
        self.assertIn(
            'park = "design repeated an answered question without applying the answer: " + question',
            planning_source)
        self.assertIn(
            'f"returned {verdict}. Approve to continue with this design, or deny to have "',
            planning_source)
        self.assertIn(
            'self.assertNotIn("sofa:q-failed-work", store.issue(feature_verdict)["labels"])',
            conformance)
        # The unexecuted block's gate order and deny handling are the parts a later sandbox red would have to
        # localize; pin them here so a drift fails this executed case first.
        self.assertIn(
            'decide(store, high2, gate2["id"], "approved", "operator", "Approved fixture rollback")',
            conformance)
        # The deny half must not ride a near-identical verdict: the repeat guard parks a re-asked question
        # (A4's executed case), so the deny half uses a fresh item and the same-verdict rerun pins the park.
        self.assertIn('feature_deny = intake(deny_line, "enhancement")', conformance)
        self.assertIn('self.assertEqual(m3["next_step"], "parked")', conformance)
        self.assertIn('self.assertIn("repeated an answered question", m3["park_reason"])', conformance)
        self.assertNotIn("different-not-intended-design", conformance)
        # One verdict literal for the whole block: a second, different verdict after the approval is exactly
        # what the repeat guard parks, so adding one disjoints the deny half from the guard. Counting the
        # literal catches that mutation whatever token it uses, not only the token an earlier attempt tried.
        self.assertEqual(conformance.count('"design_verdict":'), 1)
        # A parked projection records no resumable gate, so the block must not read m3["decision"]: a mutation
        # that restores a deny decide on the parked item is refused as a replay of the answered gate.
        self.assertNotIn('m3["decision"]', conformance)
        self.assertIn(
            'self.assertIn("Revise the design", (m4.get("operator_answer"), m4.get("park_reason")))',
            conformance)
        # The deny leg and the recovery leg each import a TODO line. They must pick different lines: a second
        # import of one line strands that leg on an existing item instead of a fresh one, so the deny half
        # could never open its gate. Pinned here because m13_sandbox is the only runner of the block.
        self.assertIn('if line not in (10, 11, 32, 38, 86, 145, 979, deny_line)', conformance)
        self.assertIn('prefix = (" " + named) if named else ""', planning_source)
        # The verdict is model output on a one-line question, so the design branch bounds it before the
        # question is built. Reverting that bound alone leaves the rest of the block intact and reds here.
        self.assertIn("verdict = verdict[:120]", planning_source)
        # Pin the CALL, not only the park text: the previous guard proof stayed green when the design
        # branch's repeat check was disabled, because the park string survived as dead code. This contiguous
        # fragment runs from the rendered question through the guard condition, so mutating that condition
        # (if False, a dropped restates, a reworded ask) reds this case instead of passing it.
        self.assertIn('f"it revised.")\n'
                      '            answered = approved_questions(m)\n'
                      '            if answered and restates(question, answered):\n', planning_source)

    def test_a_repeated_question_is_detected(self):
        from sofa.planning import restates
        answered = ["Does the added test pin the current message, or the destination wording?"]
        self.assertTrue(restates("does the added test pin the current message or the destination wording?", answered))
        self.assertTrue(restates("Does the added test pin the current message, or the destination wording? "
                                 "Plus which command name?", answered))
        self.assertFalse(restates("which cost band does this carry?", answered))

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_a_repeated_classification_question_parks_instead_of_regating(self):
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            answered = "Does the added test pin the current message, or the destination wording?"
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "priority": 2, "title": "t", "description": "d",
                    "metadata": {"sofa": {"next_step": "classify", "assessment": dict(self.base),
                                          "decisions": [{"state": "approved", "question": answered,
                                                         "answer": "Pin the current message."}]}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            pin = {"step": "classify", "queue": "internal-enhancements", "next": "define-done",
                   "process": "enhancement", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            repeated = {**self.base, "disposition": "clarification-needed", "cost_band": "unknown",
                        "question": "does the added test pin the current message or the destination wording?"}
            planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, {"assessment": repeated})
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "parked")
            self.assertIn("repeated an answered question", m["park_reason"])

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_a_classification_question_retries_with_a_referee_instead_of_gating_the_operator(self):
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "priority": 2, "title": "t", "description": "d",
                    "metadata": {"sofa": {"next_step": "classify"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            pin = {"step": "classify", "queue": "internal-enhancements", "next": "define-done",
                   "process": "enhancement", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            asked = {**self.base, "disposition": "clarification-needed", "cost_band": "unknown",
                     "question": "Dataclass or TypedDict?"}
            planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, {"assessment": asked})
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "classify")
            self.assertEqual(m["classification_referee_rounds"], 1)
            self.assertEqual(m["classification_referee_question"], "Dataclass or TypedDict?")
            self.assertNotIn("decision", m)
            self.assertNotIn("sofa:waiting", store.update.call_args.kwargs["add"])
            # A referee that still cannot settle after bounded passes parks for review, never asks again.
            for attempt in (2, 3):
                planning.project(store, "sofa-x", f"run-{attempt}", "sofa", f"trace-{attempt}", pin,
                                 {"assessment": asked})
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "parked")
            self.assertIn("classification referee could not settle", m["park_reason"])

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_a_dedupe_question_retries_with_a_referee_instead_of_gating_the_operator(self):
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "priority": 2, "title": "t", "description": "d",
                    "metadata": {"sofa": {"next_step": "dedupe", "work_class": "enhancement"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            pin = {"step": "dedupe", "queue": "internal-issues", "next": "dedupe",
                   "process": "internal-intake", "version": "v1",
                   "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
            out = {"decision": "unresolved", "evidence": "same component, unclear ownership",
                   "compared": [], "question": "Does the other fix require changing the API?"}
            planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, out)
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "dedupe")
            self.assertEqual(m["classification_referee_rounds"], 1)
            self.assertEqual(m["classification_referee_question"], "Does the other fix require changing the API?")
            self.assertEqual(m["classification_referee_resume"], "dedupe")
            self.assertNotIn("decision", m)
            self.assertNotIn("sofa:waiting", store.update.call_args.kwargs["add"])
            for attempt in (2, 3):
                planning.project(store, "sofa-x", f"run-{attempt}", "sofa", f"trace-{attempt}", pin, out)
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "parked")
            self.assertIn("dedupe referee could not settle", m["park_reason"])

    def test_a_diagnostic_coverage_answer_may_omit_tasks(self):
        pin = {"step": "diagnostic-coverage", "policy": self.policy}
        item = {"metadata": {"sofa": {"reproduction": {"diagnostic_gaps": []}, "diagnostics": []}}}
        out = checked_output(pin, item, {}, {})
        self.assertEqual(out["tasks"], [])

    def test_an_assess_finding_result_is_accepted_and_preserves_fields(self):
        # An imported-ktlo item starts at assess-finding: the planner must accept that planning step instead of
        # refusing it as unknown, and keep the finding-record contract fields for the classify-indirect step.
        pin = {"step": "assess-finding", "policy": self.policy}
        raw = {"impact": "indirect", "likelihood": "rare", "evidence_strength": "confirmed-by-check",
               "source-trust": "confirmed-in-code", "disposition": "assessed",
               "check": {"command": "grep legacy_signature src", "where": "project suite"},
               "risk": {"impact": "indirect", "likelihood": "rare"}}
        out = checked_output(pin, {"metadata": {"sofa": {}}}, dict(raw), {})
        self.assertEqual(out["impact"], "indirect")
        self.assertEqual(out["evidence-strength"], "confirmed-by-check")
        self.assertEqual(out["source-trust"], "confirmed-in-code")
        self.assertEqual(out["check"], "command: grep legacy_signature src\nwhere: project suite")
        self.assertEqual(out["risk"], "impact: indirect\nlikelihood: rare")
        with self.assertRaisesRegex(Refused, "finding check"):
            checked_output(pin, {"metadata": {"sofa": {}}},
                           {k: v for k, v in raw.items() if k != "check"}, {})

    def test_the_assess_finding_answer_schema_requires_the_finding_fields(self):
        from sofa.runner import answer_schema
        schema = answer_schema({"step": "assess-finding", "policy": {"ranks": {}}})
        required = set(schema["required"])
        self.assertGreaterEqual(required, {"impact", "likelihood", "evidence-strength", "source-trust",
                                           "disposition", "check", "risk"})

    def test_every_model_step_has_a_contract(self):
        from sofa.delivery import DELIVERY_CONTRACTS
        from sofa.planning import CONTRACTS
        for name in ("mvp", "sofa"):
            profile, _ = load_profile(name=name)
            missing = [n for n, s in profile["steps"].items()
                       if s.get("mechanism") == "model" and n not in CONTRACTS and n not in DELIVERY_CONTRACTS
                       and n != "separate-defects"]
            self.assertEqual(missing, [], f"{name}: model steps with no contract")

    def test_an_assessment_may_omit_the_evidence_fields_without_holding_the_item(self):
        lean = {k: v for k, v in self.base.items()
                if k not in ("rollback", "performance_only", "scope_changes_cost")}
        a = assessment(self.policy, "enhancement", lean)
        self.assertEqual(a["rollback"], "none")
        self.assertFalse(a["performance_only"])
        self.assertFalse(a["scope_changes_cost"])
        self.assertEqual(assessment(self.policy, "enhancement", self.base | {"rollback": None})["rollback"], "none")

    def test_a_missing_or_none_question_means_no_question(self):
        # A model that has no question either omits the field or writes the "none" placeholder the report blocks
        # use for a blank free-text field; the two are the same thing and neither is a real question. Both
        # normalize to empty, so the projection supplies its own evidence question instead of gating on "none".
        asked = {**self.base, "disposition": "clarification-needed", "cost_band": "unknown"}
        self.assertEqual(assessment(self.policy, "enhancement", asked)["question"], "")
        self.assertEqual(assessment(self.policy, "enhancement", asked | {"question": "none"})["question"], "")
        self.assertEqual(assessment(self.policy, "enhancement", asked | {"question": "  NONE "})["question"], "")
        self.assertEqual(assessment(self.policy, "enhancement",
                                    asked | {"question": " Export shared or local? "})["question"],
                         "Export shared or local?")

    def test_an_assessment_accepts_a_list_value_and_basis(self):
        # The classifier naturally writes the value and its evidence as a list; flatten it like the other
        # free-text fields, but still refuse a genuinely empty one.
        a = assessment(self.policy, "enhancement",
                       self.base | {"value": ["the value"], "basis": ["first reason", "second reason"]})
        self.assertEqual(a["value"], "the value")
        self.assertEqual(a["basis"], "first reason\nsecond reason")
        with self.assertRaises(Refused):
            assessment(self.policy, "enhancement", self.base | {"basis": []})

    def test_report_sorts_localized_labels_without_persisting_display_values(self):
        raw = [dict(scope_changes_cost=True, question="Export local or shared records?"),
               dict(performance_only=True), dict(priority="unknown")]
        scored = [assessment(self.policy, "enhancement", self.base | extra) for extra in raw]
        self.assertEqual((scored[0]["disposition"], scored[0]["cost_band"], scored[0]["priority"]),
                         ("assessed", "s", "high"))
        store = Mock()
        store.list.return_value = [{"id": str(i), "metadata": {"sofa": {
            "assessment": a, "work_class": "enhancement"}}} for i, a in enumerate(reversed(scored))]
        rendered = classification_report(store, self.profile, "priority",
                                         {"priority": {"backlog": "AAA", "unknown": "BBB", "high": "ZZZ"}})
        self.assertEqual([r["labels"]["priority"] for r in rendered], ["1-ZZZ", "4-AAA", "8-BBB"])
        with self.assertRaises(Refused):
            assessment(self.policy, "enhancement", self.base | {"priority": "not-applicable"})
        with self.assertRaisesRegex(Refused, "independently evidenced value"):
            checked_output({"step": "classify", "policy": self.policy},
                           {"metadata": {"sofa": {"work_class": "enhancement"}}},
                           {"assessment": self.base | {"performance_only": True}},
                           {"observation": {"independent_value": "The operator currently cannot measure throughput"}})
        pin = {"step": "classify", "policy": self.policy}
        item = {"metadata": {"sofa": {"work_class": "enhancement"}}}
        claim = self.base | {"performance_only": True, "measurement": "bench-7"}
        self.assertEqual(checked_output(pin, item, {"assessment": claim}, {})["assessment"]["priority"], "backlog")
        measured = {"workload": "1000 large records", "metric": "write latency", "result": "31 ms vs 7 ms",
                    "reference": "bench-7"}
        self.assertEqual(checked_output(pin, item, {"assessment": claim},
                         {"observation": {"measurement": measured}})["assessment"]["priority"], "high")

    def test_a_classification_returned_flat_is_wrapped_under_assessment(self):
        # The local classifier sometimes writes the assessment fields at the top level; lift them under
        # `assessment` rather than refusing the whole classification.
        pin = {"step": "classify", "policy": self.policy}
        item = {"metadata": {"sofa": {"work_class": "enhancement"}}}
        out = checked_output(pin, item, dict(self.base), {})
        self.assertEqual(out["assessment"]["priority"], "high")
        self.assertNotIn("priority", out)          # the flattened keys are lifted off the root
        self.assertNotIn("impact", out)

    def test_child_task_keeps_criteria_on_the_work_order_without_acceptance_chores(self):
        # A task is one complete work order. Acceptance criteria stay in its done_criteria metadata instead of
        # being duplicated into tracker chores and validates links.
        from sofa.storage import Store
        from sofa.planning import child_task, edges
        with tempfile.TemporaryDirectory() as workspace:
            store = Store(workspace)
            criterion = {"id": "c1", "kind": "executable", "check": "run the sensor",
                         "expected": "exit 0", "artifact": "tests/x.py"}
            assessment = dict(self.base, priority="normal")
            parent = store.create(
                title="Parent work item", issue_type="chore",
                metadata={"sofa": {"source": {"revision": "base-rev"},
                                   "work_class": "defect", "assessment": assessment}})
            pin = {"version": "v1", "policy": {"ranks": {"priority": {"normal": 2}}}}
            t = {"key": "work", "title": "Complete work order", "description": "Implement it end to end",
                 "criteria": ["c1"], "touchpoints": ["src/sofa/planning.py"], "depends_on": []}
            tid = child_task(store, parent, "run-1", pin, t, criteria([criterion]), assessment,
                             diagnostic=False)
            records = store.list()
            self.assertEqual([r["id"] for r in records
                              if (r.get("external_ref") or "").startswith("sofa:criterion:")
                              or str(r.get("title") or "").startswith("Acceptance:")], [])
            task = store.issue(tid)
            self.assertEqual(task["metadata"]["sofa"]["done_criteria"], [criterion])
            links = edges(store, tid)
            self.assertIn((parent["id"], "parent-child"), links)
            self.assertFalse([k for _, k in links if k == "validates"])

            # The task is valid without linked sensor chores: its criteria come straight from the issue definition.
            store.update(parent["id"], metadata={"sofa": {
                "source": {"revision": "base-rev"}, "work_class": "defect", "assessment": assessment,
                "planned_tasks": [tid], "plan": [t], "done_criteria": [criterion]}})
            m = dict(task["metadata"]["sofa"], released_by="run-1", approval_required=False)
            store.update(tid, metadata={"sofa": m})
            task = {**store.issue(tid), "issue_type": "task"}
            validate_task(store, task)

    def test_refuse_unsupported_reproduction_unbounded_diagnostics_and_incomplete_plan(self):
        item = {"metadata": {"sofa": {}}}
        with self.assertRaisesRegex(Refused, "contradicted"):
            checked_output({"step": "reproduce", "policy": self.policy}, item, {"status": "reproduced"},
                           {"observation": {"status": "not-in-current-build"}})
        with self.assertRaisesRegex(Refused, "diagnostic task limit"):
            checked_output({"step": "diagnostic-coverage", "policy": self.policy}, item, {"tasks": [{}, {}]}, {})
        task = dict(key="A", title="A", description="Change the loader", criteria=["c1"],
                    touchpoints=["loader"], depends_on=[])
        with self.assertRaisesRegex(Refused, "uncovered"):
            plan([task], {"c1": {}, "c2": {}})
        with self.assertRaisesRegex(Refused, "overlapping"):
            plan([task, {**task, "key": "B"}], {"c1": {}})
        with self.assertRaisesRegex(Refused, "forward/cyclic"):
            plan([{**task, "depends_on": ["A"]}], {"c1": {}})
        with self.assertRaisesRegex(Refused, "not a released"):
            validate_task(Mock(), {"issue_type": "task", "metadata": {"sofa": {"schema_version": 1}}})

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_c3_projection_of_the_same_finding_is_idempotent(self):
        # c3-projection-dedup: one issue per distinct finding in
        # internal-enhancements; a new trace over the same finding bumps
        # seen_count once and duplicates no id; replaying the same trace
        # creates nothing new.
        from sofa.storage import Store, StoreError
        finding = {"kind": "retrospective", "step": "plan-tasks", "key": "read-twice",
                   "title": "Read the same file twice in one sitting",
                   "body": "The plan named a file the tree does not have.",
                   "evidence": "retro of the plan step", "count": 1}
        pin = {"step": "scan-retrospectives", "queue": "internal-enhancements",
               "next": "compare-actual-to-estimate", "process": "self-improvement",
               "version": "v1",
               "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
        out = {"findings": [dict(finding)]}
        fid = planning_module.derived("sofa-self-improvement", "finding",
                                      [finding["kind"], finding["key"]])
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            (Path(tmp) / ".sofa").mkdir(exist_ok=True)
            parent = store.create(title="Scan retrospectives", issue_type="chore",
                                  metadata={"sofa": {"next_step": "scan-retrospectives"}})
            claim = {"status": "in_progress", "assignee": "sofa"}
            store.update(parent["id"], set=dict(claim))
            planning_module.project(store, parent["id"], "run-1", "sofa", "trace-1", pin, out)
            try:
                stored = store.issue(fid)
            except StoreError:
                self.fail("projection created no issue for finding " + fid)
            self.assertIn("sofa:q-internal-enhancements", stored["labels"])
            meta = stored["metadata"]["sofa"]
            for key in ("producer", "finding_kind", "step", "finding_key",
                        "first_run", "last_run", "watermark", "seen_count"):
                self.assertIn(key, meta, key)
            first_seen = meta["seen_count"]
            store.update(parent["id"], set=dict(claim))
            planning_module.project(store, parent["id"], "run-2", "sofa", "trace-2", pin, out)
            self.assertEqual(store.issue(fid)["metadata"]["sofa"]["seen_count"], first_seen + 1)
            self.assertEqual({r["id"] for r in store.list()}, {parent["id"], fid})
            planning_module.project(store, parent["id"], "run-1", "sofa", "trace-1", pin, out)
            self.assertEqual(store.issue(fid)["metadata"]["sofa"]["seen_count"], first_seen + 1)
            self.assertEqual({r["id"] for r in store.list()}, {parent["id"], fid})

    def test_c6_self_improvement_planning_steps_have_registered_contracts(self):
        # c6-planning-contract: self-improvement is a planning process;
        # scan-retrospectives and compare-actual-to-estimate carry contracts
        # over the shared finding shape, and checked_output validates it
        # instead of refusing the steps as "not a planning step".
        self.assertIn("self-improvement", planning_module.PLANNING_PROCESSES)
        for name in ("scan-retrospectives", "compare-actual-to-estimate"):
            self.assertIn(name, planning_module.CONTRACTS, name)
        item = {"metadata": {"sofa": {}}}
        finding = {"kind": "retrospective", "step": "plan-tasks", "key": "read-twice",
                   "title": "Read the same file twice in one sitting",
                   "body": "The plan named a file the tree does not have.",
                   "evidence": "retro of the plan step", "count": 1}
        for step in ("scan-retrospectives", "compare-actual-to-estimate"):
            pin = {"step": step, "policy": self.policy}
            out = checked_output(pin, item, {"findings": [dict(finding)]}, {})
            self.assertEqual([f["key"] for f in out["findings"]], ["read-twice"])
            with self.assertRaises(Refused):
                checked_output(pin, item, {"findings": [{}]}, {})
            with self.assertRaises(Refused):
                checked_output(pin, item, {"findings": "retrospective"}, {})

    def test_c6_finding_shape_guards_are_pinned(self):
        # One leg per failure guarantee of the shared finding shape: the configured limit (an explicit zero
        # included), a non-integer limit, a non-object entry, the count, the default count, and both bounds.
        item = {"metadata": {"sofa": {}}}
        finding = {"kind": "retrospective", "step": "plan-tasks", "key": "read-twice",
                   "title": "Read the same file twice in one sitting",
                   "body": "The plan named a file the tree does not have.",
                   "evidence": "retro of the plan step", "count": 1}

        def check(payload, **policy):
            pin = {"step": "scan-retrospectives", "policy": {**self.policy, **policy}}
            return checked_output(pin, item, payload, {})

        self.assertEqual(check({"findings": []}, finding_limit=0)["findings"], [])
        with self.assertRaisesRegex(Refused, "finding limit"):
            check({"findings": [dict(finding)]}, finding_limit=0)
        self.assertEqual(len(check({"findings": [dict(finding)]}, finding_limit=1)["findings"]), 1)
        with self.assertRaisesRegex(Refused, "finding limit"):
            check({"findings": [dict(finding, key="a"), dict(finding, key="b")]}, finding_limit=1)
        for bad in ("3", True, -1, 2.5):
            with self.assertRaisesRegex(Refused, "invalid finding limit"):
                check({"findings": [dict(finding)]}, finding_limit=bad)
        with self.assertRaisesRegex(Refused, "finding must be an object"):
            check({"findings": ["retrospective"]})
        for bad in (0, -1, True, "x"):
            with self.assertRaisesRegex(Refused, "invalid finding count"):
                check({"findings": [dict(finding, count=bad)]})
        lean = {k: v for k, v in finding.items() if k != "count"}
        self.assertEqual(check({"findings": [dict(lean)]})["findings"][0]["count"], 1)
        bounded = check({"findings": [dict(finding, title="  a  " * 100, body="b" * 5000)]})["findings"][0]
        self.assertEqual(len(bounded["title"]), 120)
        self.assertTrue(bounded["title"].startswith("a a a"))
        self.assertEqual(len(bounded["body"]), 1000)

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_c3_projection_failure_arms_keep_filed_once_semantics(self):
        # The branch's failure arms: a create fault that is not the store's "already exists" answer fails the
        # step instead of reading as a repeat, a persist fault on the update arm surfaces, and the finding
        # filed before either failure stays filed exactly once.
        from sofa.storage import Store, StoreError
        finding = {"kind": "retrospective", "step": "plan-tasks", "key": "keep", "title": "First finding",
                   "body": "The first finding body.", "evidence": "retro one", "count": 1}
        pin = {"step": "scan-retrospectives", "queue": "internal-enhancements",
               "next": "compare-actual-to-estimate", "process": "self-improvement", "version": "v1",
               "policy": {**self.policy, "class_queues": {}, "entry_steps": {}}}
        fid = planning_module.derived("sofa-self-improvement", "finding", [finding["kind"], finding["key"]])
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            (Path(tmp) / ".sofa").mkdir(exist_ok=True)
            parent = store.create(title="Scan retrospectives", issue_type="chore",
                                  metadata={"sofa": {"next_step": "scan-retrospectives"}})
            claim = {"status": "in_progress", "assignee": "sofa"}
            store.update(parent["id"], set=dict(claim))
            with patch.object(Store, "create", side_effect=StoreError("disk full")):
                with self.assertRaisesRegex(StoreError, "disk full"):
                    planning_module.project(store, parent["id"], "run-1", "sofa", "trace-1", pin,
                                            {"findings": [dict(finding)]})
            self.assertNotIn(fid, [r["id"] for r in store.list()])
            self.assertNotIn("step_runs", store.issue(parent["id"])["metadata"]["sofa"])
            planning_module.project(store, parent["id"], "run-2", "sofa", "trace-2", pin,
                                    {"findings": [dict(finding)]})
            meta = store.issue(fid)["metadata"]["sofa"]
            self.assertEqual(meta["finding_evidence"], "retro one")
            self.assertEqual(meta["seen_count"], 1)
            store.update(parent["id"], set=dict(claim))
            with patch.object(planning_module, "persist", side_effect=StoreError("write fault")):
                with self.assertRaisesRegex(StoreError, "write fault"):
                    planning_module.project(store, parent["id"], "run-3", "sofa", "trace-3", pin,
                                            {"findings": [dict(finding)]})
            self.assertEqual([r["id"] for r in store.list()].count(fid), 1)


class CitationGateTests(unittest.TestCase):
    """The citation gate on checked_output (sofa-149376b75bc2f7eb9c27fd8a39b1671c).

    For the gated planning steps (define-done, plan-tasks) every citation in the answer text must
    resolve against the base-revision snapshot handed to the step as the ``tree`` keyword; a gated step
    with no tree fails closed with the documented message instead of passing unchecked. The seeded tree
    holds the real src/sofa/planning.py, so the accepted case cites a line that exists there and the
    refused cases cite the same line and an absent artifact and touchpoint.
    """

    ASSESSMENT = {"disposition": "assessed", "cost_band": "s", "change_risk": "low",
                  "priority": "normal", "severity": "minor"}
    FAIL_CLOSED = "citation gate needs the base-revision snapshot"
    # A pin names the base revision the step runs against; only such a step owes the gate a snapshot.
    BASE = "19f8318a72c7c050a07fba2169229ad1efb4577b"

    def _seeded_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "src" / "sofa").mkdir(parents=True)
        shutil.copy(Path(planning_module.__file__), root / "src" / "sofa" / "planning.py")
        return root

    def _empty_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    @staticmethod
    def _criterion(cid, artifact):
        return {"id": cid, "kind": "executable", "check": "run the recorded check",
                "expected": "the recorded expectation holds", "artifact": artifact}

    def _define_done_item(self):
        return {"id": "sofa-citation-gate",
                "metadata": {"sofa": {"assessment": dict(self.ASSESSMENT)}}}

    def _plan_item(self):
        return {"id": "sofa-citation-gate",
                "metadata": {"sofa": {"assessment": dict(self.ASSESSMENT),
                                      "done_criteria": [self._criterion("C1", "planning module")]}}}

    @staticmethod
    def _task(touchpoints):
        return {"key": "A", "title": "Wire the gate", "description": "Scan the answer text",
                "criteria": ["C1"], "touchpoints": list(touchpoints), "depends_on": []}

    def test_a_gated_step_called_without_a_tree_refuses_with_the_documented_message(self):
        for step, item, output in (
            ("define-done", self._define_done_item(),
             {"design": "see src/sofa/planning.py:418",
              "criteria": [self._criterion("C1", "planning module")]}),
            ("plan-tasks", self._plan_item(), {"tasks": [self._task(["docs/absent.md"])]}),
        ):
            with self.subTest(step=step):
                with self.assertRaises(Refused) as refused:
                    checked_output({"step": step, "policy": {}, "base": self.BASE}, item, output, {})
                self.assertEqual(str(refused.exception), self.FAIL_CLOSED)

    def test_a_design_citation_resolving_against_the_seeded_tree_is_accepted_with_text_unchanged(self):
        root = self._seeded_tree()
        design = "see src/sofa/planning.py:418"
        output = checked_output({"step": "define-done", "policy": {}}, self._define_done_item(),
                                {"design": design,
                                 "criteria": [self._criterion("C1", "planning module")]},
                                {}, tree=str(root))
        self.assertEqual(output["design"], design)

    def test_a_design_citing_a_path_absent_from_the_snapshot_is_refused_naming_the_path(self):
        root = self._empty_tree()
        with self.assertRaises(Refused) as refused:
            checked_output({"step": "define-done", "policy": {}}, self._define_done_item(),
                           {"design": "see src/sofa/planning.py:418",
                            "criteria": [self._criterion("C1", "planning module")]},
                           {}, tree=str(root))
        self.assertEqual(str(refused.exception),
                         "cited path absent at base revision: src/sofa/planning.py:418")

    def test_a_criterion_artifact_absent_from_the_snapshot_is_refused(self):
        root = self._seeded_tree()
        with self.assertRaises(Refused) as refused:
            checked_output({"step": "define-done", "policy": {}}, self._define_done_item(),
                           {"design": "see src/sofa/planning.py:418",
                            "criteria": [self._criterion("C1", "src/absent.py")]},
                           {}, tree=str(root))
        self.assertEqual(str(refused.exception),
                         "cited path absent at base revision: src/absent.py")

    def test_a_plan_task_touchpoint_absent_from_the_snapshot_is_refused(self):
        root = self._seeded_tree()
        with self.assertRaises(Refused) as refused:
            checked_output({"step": "plan-tasks", "policy": {}}, self._plan_item(),
                           {"tasks": [self._task(["docs/absent.md"])]}, {}, tree=str(root))
        self.assertEqual(str(refused.exception),
                         "cited path absent at base revision: docs/absent.md")


class GateStepTests(unittest.TestCase):
    def test_planning_and_release_gates_record_step(self):
        from sofa import planning

        release_pin = {"step": "plan-tasks"}
        gate_step = getattr(planning, "gate_step", None)
        self.assertIsNotNone(gate_step)
        self.assertEqual(gate_step(release_pin["step"]), "plan-tasks")

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "title": "t", "description": "d",
                    "metadata": {"sofa": {"next_step": "separate-defects"}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            store.history.return_value = []
            store.list.return_value = []
            store.links.return_value = []
            pin = {"step": "separate-defects", "queue": "internal-issues", "next": "dedupe",
                   "process": "internal-intake", "version": "v1",
                   "policy": {"class_queues": {}, "entry_steps": {}}}
            out = {"work_class": "defect", "disposition": "clarification-needed",
                   "evidence": "scope unclear", "handover": {"next": "Is this in scope?"}}
            with patch("sofa.decisions.open_decision") as open_gate:
                planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, out)
            self.assertEqual(open_gate.call_args.kwargs.get("step"), "separate-defects")
