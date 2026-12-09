import json
import unittest
from unittest.mock import Mock

from sofa.decisions import classification_report, validate_task
from sofa.ledger import Refused
from sofa.planning import assessment, checked_output, plan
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

    def test_rollback_can_only_raise_risk(self):
        for ordinary, rollback, expected in (("low", "readily-reversible", "low"), ("low", "coordinated", "high"),
                                             ("low", "one-way", "extreme"), ("extreme", "readily-reversible", "extreme")):
            with self.subTest(ordinary=ordinary, rollback=rollback):
                a = assessment(self.policy, "enhancement", {**self.base, "change_risk": ordinary,
                                                           "reversibility": rollback})
                self.assertEqual(a["change_risk"], expected)

    def test_a_diagnostic_coverage_answer_may_omit_tasks(self):
        pin = {"step": "diagnostic-coverage", "policy": self.policy}
        item = {"metadata": {"sofa": {"reproduction": {"diagnostic_gaps": []}, "diagnostics": []}}}
        out = checked_output(pin, item, {}, {})
        self.assertEqual(out["tasks"], [])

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

    def test_report_sorts_localized_labels_without_persisting_display_values(self):
        raw = [dict(scope_changes_cost=True, question="Export local or shared records?"),
               dict(performance_only=True), dict(priority="unknown")]
        scored = [assessment(self.policy, "enhancement", self.base | extra) for extra in raw]
        self.assertEqual((scored[0]["disposition"], scored[0]["cost_band"], scored[0]["priority"]),
                         ("clarification-needed", "unknown", "high"))
        store = Mock()
        store.native.return_value = json.dumps([{"id": str(i), "metadata": {"sofa": {
            "assessment": a, "work_class": "enhancement"}}} for i, a in enumerate(reversed(scored))])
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
