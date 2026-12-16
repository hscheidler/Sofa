"""Protection guards for the review-growth change (task sofa-fdf0f68a15a70ddd4d84bf8608c6a052).

Every case here is green against the unchanged code, must stay green after the
change lands, and fails under the wrong change named in its guard record:

- c3  the full-suite sensor still fails on a review_convergence regression
- c7  the comparison operand is the previous ``open`` set, not all findings
- c8  a finding that survives the limit still escalates
- c9  a first review never escalates
- c10 a non-rework previous never escalates
- c11 positional call and the ``(reason, survived)`` return shape
- c12 the docstring states the genuinely-new and survived rules
- c14 per-signature survived accounting: no restatement dedupe

Plus the SEVERITY rank pin for the src/sofa/promote.py:49 touchpoint. The
new-behaviour criteria (minor-only growth stays silent, a new major escalates,
the reason names the severity, the ``prior=`` keyword) stay with the
reproduction module tests/sofa/test_review_convergence_growth.py, red before
the fix and green after it, and with the rewritten cases in
tests/sofa/test_promote.py that the change itself lands.
"""
import inspect
import unittest

from sofa.promote import Promoter, SEVERITY


def finding(severity, attribution="introduced"):
    return {"attribution": attribution, "location": "l", "scenario": "s", "expected": "e", "observed": "o",
            "evidence": "ev", "impact": "i", "likelihood": "regular", "evidence-strength": "confirmed-by-check",
            "source-trust": "confirmed-in-code", "severity": severity, "disposition": "assessed",
            "owner": "vscode", "fix": "f"}


class ReviewConvergenceGuardTests(unittest.TestCase):
    def test_a_finding_that_survives_the_limit_escalates(self):
        # c3, c8: survived >= limit still escalates, and the limit stays 2.
        previous = {"decision": "rework", "findings": {"a": finding("minor")}, "survived": {"a": 1}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("minor")})
        self.assertIn("survived 2 rework rounds", reason)

    def test_a_first_review_never_escalates(self):
        # c9: empty previous returns (None, {}); the early return stays.
        self.assertEqual(Promoter.review_convergence({}, {"a": finding("minor")}), (None, {}))

    def test_a_non_rework_previous_does_not_escalate(self):
        # c10: a polish previous is not a rework; nothing escalates and nothing survives.
        previous = {"decision": "polish", "findings": {"a": finding("minor")}}
        self.assertEqual(Promoter.review_convergence(previous, {"a": finding("minor")}), (None, {}))

    def test_the_open_set_is_the_operand_not_all_findings(self):
        # c7: one open finding before, two open after -> "grew from 1 to 2", even though
        # the previous round carried three findings in total.
        previous = {"decision": "rework", "open": {"a": finding("major")},
                    "findings": {"a": finding("major"), "b": finding("minor"), "c": finding("minor")}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("major"), "b": finding("major")})
        self.assertIn("grew from 1 to 2", reason)

    def test_positional_call_returns_a_reason_survived_pair(self):
        # c11: the call site at src/sofa/promote.py:148 stays positional; the return keeps
        # its (reason, survived) shape.
        previous = {"decision": "rework", "findings": {"a": finding("minor")}}
        reason, survived = Promoter.review_convergence(previous, {"a": finding("minor")})
        self.assertIsNone(reason)
        self.assertEqual(survived, {"a": 1})

    def test_each_open_finding_keeps_its_own_survived_signature(self):
        # c14: survived counts per signature; no restatement dedupe merges keys
        # (sofa-9b06dca, sofa-qhltwxwbnkh5zwey).
        previous = {"decision": "rework", "open": {"a": finding("major"), "b": finding("minor")}}
        reason, survived = Promoter.review_convergence(previous, {"a": finding("major"), "b": finding("minor")})
        self.assertIsNone(reason)
        self.assertEqual(survived, {"a": 1, "b": 1})

    def test_the_docstring_states_genuinely_new_and_survived(self):
        # c12: the docstring keeps the real rule; a count-only claim is the wrong change.
        doc = " ".join((inspect.getdoc(Promoter.review_convergence) or "").split())
        self.assertIn("survived", doc)
        self.assertIn("genuinely new", doc)

    def test_severity_rank_order_is_pinned(self):
        # Touchpoint src/sofa/promote.py:49: newcomer comparison ranks by SEVERITY order.
        self.assertLess(SEVERITY.index("trivial"), SEVERITY.index("minor"))
        self.assertLess(SEVERITY.index("minor"), SEVERITY.index("major"))
        self.assertLess(SEVERITY.index("major"), SEVERITY.index("critical"))
        self.assertLess(SEVERITY.index("critical"), SEVERITY.index("unknown"))


if __name__ == "__main__":
    unittest.main()
