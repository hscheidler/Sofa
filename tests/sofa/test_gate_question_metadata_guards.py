"""Differential guards for gate question metadata.

Imports stay lazy: the protection base may lack implementation modules,
and collection must still reach each guard case.
"""

import importlib
import inspect
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class GateQuestionMetadataGuards(unittest.TestCase):
    def module(self, name):
        try:
            return importlib.import_module(name)
        except Exception as exc:
            self.fail("cannot import %s: %s" % (name, exc))

    def read(self, relative):
        try:
            return (ROOT / relative).read_text(encoding="utf-8")
        except Exception as exc:
            self.fail("cannot read %s: %s" % (relative, exc))

    def test_reproduction_gate_limit_differential(self):
        text = self.read("config/skills/process/route-work-item/SKILL.md")
        self.assertIn("performs the cited inspection itself", text)
        self.assertIn("only for a genuine scope question", text)
        self.assertIn("never ask a person to read cited lines", text)
        decisions = self.module("sofa.decisions")
        classify = getattr(decisions, "classify_question", None)
        self.assertIsNotNone(classify)
        self.assertEqual(classify("Approve: yes"), ("other", []))

    def test_c1_kind_cited_paths_differential(self):
        decisions = self.module("sofa.decisions")
        storage = self.module("sofa.storage")
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = storage.Store(repo)

            cited_item = store.create(title="cited", description="w", issue_type="chore",
                                      metadata={"sofa": {}})
            cited_record = store.issue(cited_item["id"])
            decisions.open_decision(
                store, cited_record, "run-1",
                "Read src/sofa/decisions.py:27 and src/sofa/report.py:285-290",
                {"owner": "operator", "gate_seconds": 3600},
                "ready-for-implementation", "worktree")
            cited = cited_record["metadata"]["sofa"]["decision"]
            self.assertEqual(cited.get("question_kind"), "source-inspection")
            self.assertEqual(cited.get("cited"),
                             ["src/sofa/decisions.py", "src/sofa/report.py"])

            scope_item = store.create(title="scope", description="w", issue_type="chore",
                                      metadata={"sofa": {}})
            scope_record = store.issue(scope_item["id"])
            decisions.open_decision(store, scope_record, "run-2", "Is this change in scope?",
                                     {"owner": "operator", "gate_seconds": 3600},
                                     "ready-for-implementation", "worktree")
            scope = scope_record["metadata"]["sofa"]["decision"]
            self.assertEqual(scope.get("question_kind"), "scope")
            self.assertEqual(scope.get("cited"), [])

    def test_c1_step_field_differential(self):
        planning = self.module("sofa.planning")
        decisions = self.module("sofa.decisions")
        gate_step = getattr(planning, "gate_step", None)
        self.assertIsNotNone(gate_step)
        self.assertEqual(gate_step("plan-tasks"), "plan-tasks")
        self.assertEqual(gate_step(None), "unknown")

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "in_progress", "assignee": "sofa", "labels": [],
                    "title": "t", "description": "d",
                    "metadata": {"sofa": {"next_step": "separate-defects"}}}
            store = mock.Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            store.history.return_value = []
            store.list.return_value = []
            store.links.return_value = []
            pin = {"step": "separate-defects", "queue": "internal-issues", "next": "dedupe",
                   "process": "internal-intake", "version": "v1",
                   "policy": {"class_queues": {}, "entry_steps": {}}}
            out = {"work_class": "defect", "disposition": "clarification-needed",
                   "evidence": "scope unclear", "handover": {"next": "Is this in scope?"}}
            try:
                with mock.patch.object(decisions, "open_decision") as open_gate:
                    planning.project(store, "sofa-x", "run-1", "sofa", "trace-1", pin, out)
            except Exception as exc:
                self.fail("planning gate projection errored: %s" % exc)
            self.assertIsNotNone(open_gate.call_args)
            self.assertEqual(open_gate.call_args.kwargs.get("step"), "separate-defects")

    def test_gate_cause_legacy_default_differential(self):
        decisions = self.module("sofa.decisions")
        promote = self.module("sofa.promote")
        parameters = inspect.signature(decisions.open_decision).parameters
        self.assertIn("step", parameters)
        self.assertEqual(parameters["step"].default, "unknown")

        previous = {"decision": "rework", "open": {"a": {"severity": "minor"}}}
        open_findings = {"a": {"severity": "minor"}, "b": {"severity": "major"},
                         "c": {"severity": "critical"}}
        converge = getattr(promote.Promoter, "review_convergence", None)
        self.assertIsNotNone(converge)
        reason, _survived = converge(previous, open_findings)
        self.assertIsInstance(reason, str)
        self.assertIn("grew from 1 to 3", reason)
        self.assertIn("new critical finding", reason)

        promoter = object.__new__(promote.Promoter)
        promoter.op = {"owner": "operator"}
        promoter.store = object()
        promoter.project_validate = lambda *args, **kwargs: "human-gate"
        task = {"id": "sofa-1", "metadata": {"sofa": {}}}
        with mock.patch.object(promote, "open_decision") as open_gate:
            promoter.open_gate(task, task["metadata"]["sofa"],
                               "Review needs a human decision", "run-1")
        self.assertIsNotNone(open_gate.call_args)
        self.assertEqual(open_gate.call_args.kwargs.get("step"), "adversarial-review")

    @staticmethod
    def waiting(iid, **decision):
        return {"id": iid, "status": "open", "labels": ["sofa:waiting"],
                "metadata": {"sofa": {"decision": dict(state="waiting", **decision)}}}

    def build_over(self, issues):
        report = self.module("sofa.report")

        class Store:
            def list(self, **kw):
                return issues

            def ready(self, **kw):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            try:
                data = report.build(Store(), Path(tmp) / "ledger.db", tmp, "sofa")
            except Exception as exc:
                self.fail("report.build errored: %s" % exc)
        return data, report

    def test_c2_source_inspection_count_differential(self):
        issues = [self.waiting("a", question_kind="source-inspection"),
                  self.waiting("b", question_kind="source-inspection"),
                  self.waiting("c", question_kind="scope")]
        data, report = self.build_over(issues)
        self.assertEqual(data["internal"].get("human_gates_by_kind"),
                         {"source-inspection": 2, "scope": 1})
        self.assertIn("source-inspection=2", report.render(data))

    def test_c2_per_step_counts_differential(self):
        issues = [self.waiting("a", step="separate-defects"),
                  self.waiting("b", step="separate-defects"),
                  self.waiting("c", step="adversarial-review")]
        data, report = self.build_over(issues)
        self.assertEqual(data["internal"].get("human_gates_by_step"),
                         {"separate-defects": 2, "adversarial-review": 1})
        text = report.render(data)
        self.assertIn("separate-defects=2", text)
        self.assertIn("adversarial-review=1", text)

    def test_gate_cause_counts_total_differential(self):
        issues = [self.waiting("a", question_kind="source-inspection"),
                  self.waiting("b", question_kind="other")]
        data, report = self.build_over(issues)
        by_cause = data["internal"].get("human_gates_by_kind")
        self.assertEqual(by_cause, {"source-inspection": 1, "other": 1})
        self.assertEqual(sum(by_cause.values()), data["internal"]["human_gate"])
        self.assertEqual(data["internal"]["human_gate"], len(issues))
        text = report.render(data)
        self.assertIn("source-inspection=1", text)
        self.assertIn("other=1", text)


if __name__ == "__main__":
    unittest.main()
