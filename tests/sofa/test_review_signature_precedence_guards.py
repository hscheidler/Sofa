"""Regression guards for the canonical finding-signature change (sofa-5ddd4eb2).

Every case is green against the unchanged code and must stay green after
sofa.review.finding_signature lands; each case goes red under the wrong
change named in its guard record. Carries done criterion c5: the
delivery.py:329-337 keying precedence (provided 64-hex signature, then
64-hex cause, then canonical digest) survives the move into sofa.review.
"""

import unittest

from sofa.delivery import review_result

PERSPECTIVES = ["review-behavior"]


def finding(**overrides):
    record = {
        "attribution": "introduced",
        "location": "src/sofa/delivery.py:329",
        "scenario": "one finding aggregated across surfaces",
        "expected": "delivery.py:329-337 keying precedence is kept",
        "observed": "aggregated under the precedence key",
        "evidence": "unit guard",
        "impact": "indirect",
        "likelihood": "rare",
        "evidence-strength": "confirmed-by-check",
        "source-trust": "confirmed-in-code",
        "severity": "major",
        "disposition": "assessed",
        "status": "open",
        "owner": "implementer",
        "fix": "keep provided-signature precedence through finding_signature",
    }
    record.update(overrides)
    return record


class ProvidedSignaturePrecedence(unittest.TestCase):
    def _merged(self, record):
        report = {"change_risk": "medium", "verdict": "reject", "evidence": "read the diff",
                  "findings": [record]}
        verdict, findings = review_result({"review-behavior": report}, PERSPECTIVES)
        self.assertEqual(verdict, "reject")
        return list(findings)

    def test_provided_signature_beats_a_64_hex_cause(self):
        # Reading the cause before the provided signature re-keys on "b"*64: red.
        self.assertEqual(self._merged(finding(signature="a" * 64, cause="b" * 64)), ["a" * 64])

    def test_the_provided_signature_is_kept_byte_exact(self):
        # Re-digesting or normalizing the provided signature instead of echoing it is the
        # wrong change; the key must stay the stored signature string itself.
        self.assertEqual(self._merged(finding(signature="a" * 64)), ["a" * 64])

    def test_a_64_hex_cause_still_keys_without_a_provided_signature(self):
        # Dropping the 64-hex cause for the canonical digest re-keys this finding: red.
        self.assertEqual(self._merged(finding(cause="b" * 64)), ["b" * 64])


if __name__ == "__main__":
    unittest.main()
