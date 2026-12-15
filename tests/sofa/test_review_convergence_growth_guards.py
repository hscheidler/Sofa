"""Protection guards for the review-growth change (task sofa-fdf0f68a15a70ddd4d84bf8608c6a052).

Every case is green against the unchanged code, must stay green after the change
lands, and fails under the wrong change named in its guard record:

- the escalation route stays reachable; a new major newcomer still escalates
- the comparison operand stays the previous ``open`` set, not all findings
- a first review and a non-rework previous never escalate
- a finding that survives the limit still escalates; the limit stays 2
- the positional call keeps the ``(reason, survived)`` shape
- the docstring keeps the genuinely-new and survived rules
- each restated finding keeps its own survived entry (no restatement dedupe)

The new-behaviour criteria (minor-only growth stays silent, a new major
escalates, the reason names the severity, the ``prior=`` keyword) stay with the
reproduction module tests/sofa/test_review_convergence_growth.py and the
rewritten cases in tests/sofa/test_promote.py that the change itself lands;
they are red before the fix, so they cannot be protect-time guards.
"""
import inspect
import unittest

from sofa.promote import Promoter, SEVERITY


def finding(severity, attribution="introduced"):
    return {"attribution": attribution, "location": "l", "scenario": "s", "expected": "e",
            "observed": "o", "evidence": "ev", "impact": "i", "likelihood": "regular",
            "evidence-strength": "confirmed-by-check", "source-trust": "confirmed-in-code",
            "severity": severity, "disposition": "assessed", "owner": "vscode", "fix": "f"}


class ReviewConvergenceGrowthGuardTests(unittest.TestCase):
    def test_a_new_major_newcomer_still_escalates(self):
        previous = {"decision": "rework", "open": {"a": finding("major")}}
        reason, _survived = Promoter.review_convergence(
            previous, {"a": finding("major"), "b": finding("major")})
        self.assertIn("grew from 1 to 2", reason)

    def test_the_previous_open_set_stays_the_operand(self):
        previous = {"decision": "rework", "open": {"a": finding("major")},
                    "findings": {"a": finding("major"), "b": finding("minor"),
                                 "c": finding("minor")}}
        reason, _survived = Promoter.review_convergence(
            previous, {"a": finding("major"), "b": finding("major")})
        self.assertIn("grew from 1 to 2", reason)

    def test_a_first_review_never_escalates(self):
        self.assertEqual(Promoter.review_convergence({}, {"a": finding("minor")}), (None, {}))

    def test_a_non_rework_previous_does_not_escalate(self):
        previous = {"decision": "polish", "findings": {"a": finding("minor")}}
        self.assertEqual(Promoter.review_convergence(previous, {"a": finding("minor")}),
                         (None, {}))

    def test_a_finding_surviving_the_limit_still_escalates(self):
        previous = {"decision": "rework", "findings": {"a": finding("minor")},
                    "survived": {"a": 1}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("minor")})
        self.assertIn("survived 2 rework rounds", reason)

    def test_a_positional_call_keeps_the_reason_survived_shape(self):
        previous = {"decision": "rework", "findings": {"a": finding("minor")}}
        reason, survived = Promoter.review_convergence(previous, {"a": finding("minor")})
        self.assertIsNone(reason)
        self.assertEqual(survived, {"a": 1})

    def test_each_restatement_keeps_its_own_survived_entry(self):
        previous = {"decision": "rework", "open": {"a": finding("major"), "b": finding("minor")}}
        reason, survived = Promoter.review_convergence(
            previous, {"a": finding("major"), "b": finding("minor")})
        self.assertIsNone(reason)
        self.assertEqual(survived, {"a": 1, "b": 1})

    def test_the_docstring_states_genuinely_new_and_survived(self):
        doc = " ".join((inspect.getdoc(Promoter.review_convergence) or "").split())
        self.assertIn("genuinely new", doc)
        self.assertIn("survived", doc)

    def test_the_escalation_entry_point_stays_callable_with_limit_two(self):
        self.assertTrue(callable(Promoter.review_convergence))
        parameters = inspect.signature(Promoter.review_convergence).parameters
        self.assertEqual(parameters["limit"].default, 2)

    def test_the_severity_rank_orders_trivial_before_unknown(self):
        self.assertEqual(SEVERITY, ("trivial", "minor", "major", "critical", "unknown"))


if __name__ == "__main__":
    unittest.main()
