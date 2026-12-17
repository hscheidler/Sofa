"""C4: prior findings and guard proofs keep the head they executed at."""

import unittest
from pathlib import Path

from sofa.delivery import review_result


def finding(head):
    base = dict(attribution="introduced", location="value.h:1", scenario="s",
                expected="e", observed="o", evidence="ev", impact="i",
                likelihood="once", severity="minor", disposition="fix",
                owner="task", fix="f")
    base.update({"evidence-strength": "static-reasoning",
                 "source-trust": "confirmed-in-code"})
    if head is not None:
        base["head"] = head
    return base


class ArtifactsCarryHeadTests(unittest.TestCase):
    """A head label rides every finding; nothing strips or rewrites it."""

    def test_aggregated_findings_keep_their_head_label(self):
        reports = {"review-behavior": dict(change_risk="medium", verdict="reject",
                                            evidence="checked assigned scope",
                                            findings=[finding("h1")])}
        verdict, rows = review_result(reports, ["review-behavior"])
        self.assertEqual(verdict, "reject")
        self.assertEqual([f["head"] for f in rows.values()], ["h1"])

    def test_an_unlabelled_finding_keeps_its_own_signature(self):
        reports = {"review-behavior": dict(change_risk="medium", verdict="reject",
                                            evidence="checked assigned scope",
                                            findings=[finding(None)])}
        verdict, rows = review_result(reports, ["review-behavior"])
        self.assertEqual(verdict, "reject")
        for row in rows.values():
            self.assertNotIn("head", row)

    def test_proof_and_finding_write_sites_stay_wired(self):
        text = Path("src/sofa/delivery.py").read_text(encoding="utf8")
        self.assertEqual(text.count('d["open_findings"] = findings'), 1)
        self.assertEqual(text.count('d["proofs"] = prove_guards'), 1)
