"""The reviewer's verdict must agree with its severity-classified open findings.

The host trusts the reviewer verdict (reject -> rework, LGTM -> merge/accept); it does not override it.
Inconsistent replies are refused at parse time so the model is re-asked in-context instead.
"""

import json
import unittest

from sofa.runner import result


def finding(severity, status="open", attribution="introduced"):
    return {"attribution": attribution, "location": "a.py:1", "scenario": "s", "expected": "e",
            "observed": "o", "evidence": "ev", "impact": "i", "likelihood": "rare",
            "evidence-strength": "confirmed-by-check", "source-trust": "confirmed-in-code",
            "severity": severity, "disposition": "assessed", "status": status,
            "owner": "implementer", "fix": "f"}


class ReviewVerdictContract(unittest.TestCase):
    bundle = {"step": "adversarial-review", "delivery": True}

    def parse(self, verdict, findings):
        body = json.dumps({"verdict": verdict, "change_risk": "low", "evidence": "checked",
                           "findings": findings})
        return result(body, self.bundle)

    def test_reject_requires_an_open_blocking_finding(self):
        for findings in ([], [finding("minor")], [finding("trivial")],
                         [finding("minor", status="addressed")],
                         [finding("major", status="addressed")],
                         [finding("major", attribution="pre-existing-unrelated")]):
            with self.subTest(findings=findings), self.assertRaisesRegex(ValueError, "reject requires"):
                self.parse("reject", findings)

    def test_reject_with_major_or_unknown_is_valid(self):
        self.assertEqual(self.parse("reject", [finding("major")])["verdict"], "reject")
        self.assertEqual(self.parse("reject", [finding("unknown")])["verdict"], "reject")

    def test_lgtm_rejects_blocking_open_findings_but_allows_minor(self):
        with self.assertRaisesRegex(ValueError, "LGTM conflicts"):
            self.parse("LGTM", [finding("major")])
        self.assertEqual(self.parse("LGTM", [finding("minor")])["verdict"], "LGTM")
        self.assertEqual(self.parse("LGTM", [])["verdict"], "LGTM")

    def test_blocked_is_allowed_when_evidence_is_unavailable(self):
        self.assertEqual(self.parse("blocked", [])["verdict"], "blocked")


if __name__ == "__main__":
    unittest.main()
