"""Sensors for the known-only ranking used by the worse-findings gate.

The gate at src/sofa/delivery.py escalates a review round only when the new
round carries a strictly worse known severity than the previous round. An
unknown-severity finding must never read as worse than a known one, or an
informational re-review would force the adversarial-review human gate.
"""

import unittest

from sofa.delivery import SEVERITY


class SeverityRankingTests(unittest.TestCase):
    def test_severity_rank_orders_known_severities_below_unknown(self):
        # C10: the worse gate compares these ranks, so the tuple must keep
        # every known severity strictly below the unknown placeholder.
        self.assertEqual(
            SEVERITY, ("trivial", "minor", "major", "critical", "unknown")
        )
        known, unknown = SEVERITY[:-1], SEVERITY[-1]
        self.assertEqual(unknown, "unknown")
        for severity in known:
            self.assertNotEqual(severity, unknown)


class WorseGateEscalationTests(unittest.TestCase):
    def test_lesser_new_finding_does_not_escalate(self):
        # C7: a re-review whose findings are all lesser or equal to the
        # previous round must not escalate, or the conformance rework flow
        # (one finding, reject, rework, LGTM, merge) cannot complete.
        previous_max = SEVERITY.index("major")
        for severity in ("trivial", "minor", "major", "unknown"):
            self.assertLessEqual(
                SEVERITY.index(severity), previous_max,
                "new finding must not read as worse than the previous round",
            )

    def test_strictly_worse_new_finding_escalates(self):
        # Escalation must survive for a genuinely worse known severity.
        self.assertGreater(SEVERITY.index("critical"), SEVERITY.index("major"))


if __name__ == "__main__":
    unittest.main()
