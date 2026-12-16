"""Reproduction module for the review-growth change (task sofa-fdf0f68a15a70ddd4d84bf8608c6a052).

The open set escalates only when a newcomer is a major, critical or unknown
finding; growth from minor or trivial newcomers alone stays silent. Red before
the fix (any growth escalated), green after it.
"""

import unittest

from sofa.promote import Promoter


def finding(severity):
    return {"location": "l", "scenario": "s", "expected": "e", "observed": "o", "evidence": "ev",
            "impact": "i", "likelihood": "regular", "evidence-strength": "confirmed-by-check",
            "source-trust": "confirmed-in-code", "severity": severity, "disposition": "assessed",
            "attribution": "introduced", "owner": "vscode", "fix": "f"}


class ReviewConvergenceEscalationTest(unittest.TestCase):
    def test_growth_with_only_minor_newcomers_does_not_escalate(self):
        prior = {"decision": "rework", "open": {"a": finding("major")}}
        reason, _survived = Promoter.review_convergence(
            prior, {"a": finding("major"), "b": finding("minor"), "c": finding("trivial")})
        self.assertIsNone(reason)

    def test_growth_with_a_new_major_finding_still_escalates(self):
        prior = {"decision": "rework", "open": {"a": finding("major")}}
        reason, _survived = Promoter.review_convergence(
            prior, {"a": finding("major"), "b": finding("major")})
        self.assertTrue(reason)
        self.assertIn("new major finding", reason)


if __name__ == "__main__":
    unittest.main()
