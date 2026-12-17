"""Acceptance and protection sensors for the canonical finding-signature change (sofa-5ddd4eb2).

Red at the pinned revision ec605d1ebd397ae01a70dbe160280c94e6d79767
(ImportError: cannot import name 'review' from 'sofa'); green once
sofa.review.finding_signature and the delivery/promote wiring land. Each
class carries one done criterion:

- TestRestatedFindings  c1: three cause wordings of one defect share one
  canonical signature, collapse to one open finding, and keep a
  reviewed-responses trail on the kept finding.
- TestAlreadyAddressed  c2: a finding whose demanded guard is live at head is
  marked addressed and deduped, so route_review sees no open severity.
- TestDistinctDefects   c3 control: unrelated defects keep distinct
  signatures and stay open.
"""

import unittest

from sofa import review
from sofa.delivery import review_result
from sofa.promote import Promoter, finding_status

PERSPECTIVES = ["review-behavior"]


def finding(**overrides):
    record = {
        "attribution": "introduced",
        "location": "src/sofa/delivery.py:329",
        "scenario": "the same defect restated across review rounds",
        "expected": "restatements collapse to one canonical signature",
        "observed": "aggregated under one key",
        "evidence": "unit sensor",
        "impact": "indirect",
        "likelihood": "rare",
        "evidence-strength": "confirmed-by-check",
        "source-trust": "confirmed-in-code",
        "severity": "major",
        "disposition": "assessed",
        "status": "open",
        "owner": "implementer",
        "fix": "key restatements by the normalized canonical signature",
    }
    record.update(overrides)
    return record


def report_of(findings):
    return {"change_risk": "medium", "verdict": "reject", "evidence": "read the diff",
            "findings": list(findings)}


class TestRestatedFindings(unittest.TestCase):
    def test_three_cause_wordings_collapse_to_one_open_finding_with_trail(self):
        wordings = [
            finding(cause="Copy the cause from previous findings",
                    location="src/sofa/delivery.py:329-337"),
            finding(cause="copy   the cause from previous findings",
                    location="src/sofa/delivery.py:329"),
            finding(cause="COPY THE CAUSE FROM PREVIOUS FINDINGS",
                    location="src/sofa/delivery.py"),
        ]
        signatures = {review.finding_signature(item) for item in wordings}
        self.assertEqual(len(signatures), 1)
        verdict, collapsed = review_result({"review-behavior": report_of(wordings)}, PERSPECTIVES)
        self.assertEqual(verdict, "reject")
        self.assertEqual(len(collapsed), 1)
        kept = next(iter(collapsed.values()))
        self.assertEqual(finding_status(kept), "open")
        self.assertEqual(len(kept.get("reviewed_responses") or []), 3)


class TestAlreadyAddressed(unittest.TestCase):
    def test_a_finding_whose_demanded_guard_is_live_at_head_is_marked_addressed(self):
        worker = Promoter.__new__(Promoter)
        guards = [{"criterion": "c5", "case": "test_provided_signature_beats_a_64_hex_cause",
                   "path": "tests/sofa/test_delivery.py",
                   "mutation": {"path": "src/sofa/delivery.py", "old": "x", "new": "y"}}]
        demanded = finding(location="src/sofa/delivery.py:329-337",
                           scenario="the demanded precedence guard is already live at head",
                           expected="the finding lands in addressed, not open")
        marked = worker.mark_addressed_at_head(demanded, guards, "/unused", "HEAD0")
        self.assertEqual(finding_status(marked), "addressed")
        self.assertTrue(marked.get("deduped"))
        self.assertEqual(worker.route_review({"k": marked}, {"p": "LGTM"}), "accept")


class TestDistinctDefects(unittest.TestCase):
    def test_unrelated_defects_keep_distinct_signatures_and_stay_open(self):
        defects = [
            finding(cause="unchecked-protected-sensor",
                    location="src/sofa/delivery.py:329-337"),
            finding(cause="unchecked-protected-sensor",
                    location="src/sofa/promote.py:736-750"),
            finding(cause="review-convergence-counts-addressed-work",
                    location="src/sofa/delivery.py:329"),
        ]
        verdict, findings = review_result({"review-behavior": report_of(defects)}, PERSPECTIVES)
        self.assertEqual(verdict, "reject")
        self.assertEqual(len(findings), 3)
        self.assertTrue(all(finding_status(item) == "open" for item in findings.values()))


if __name__ == "__main__":
    unittest.main()
