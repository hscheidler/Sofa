"""C4 unit guard: stored findings and guard proofs keep the head they executed at.

Fails on any tree whose src/sofa/delivery.py is reverted to the protection
base: the labelling helper imported below does not exist there, so collection
fails before any case runs.
"""

import unittest
from pathlib import Path

from sofa.delivery import UNKNOWN_HEAD, labelled


class StoredHeadLabelContract(unittest.TestCase):
    """A stored row reads as its own recorded head, unknown if it predates the label."""

    def test_unlabelled_rows_read_unknown_and_labelled_rows_keep_their_own_head(self):
        stored = {"later": {"severity": "minor", "disposition": "fix", "head": "abc1234"},
                  "older": {"severity": "major", "disposition": "fix"}}
        out = labelled(stored)
        self.assertEqual(out["later"]["head"], "abc1234")
        self.assertEqual(out["older"]["head"], UNKNOWN_HEAD)
        self.assertNotEqual(out["older"]["head"], out["later"]["head"])

    def test_labelling_leaves_the_stored_rows_themselves_unmarked(self):
        stored = {"older": {"severity": "major", "disposition": "fix"}}
        labelled(stored)
        self.assertNotIn("head", stored["older"])

    def test_the_review_and_proof_write_sites_carry_the_label(self):
        text = Path("src/sofa/delivery.py").read_text(encoding="utf8")
        self.assertIn('d["open_findings"] = labelled(d["open_findings"])', text)
        self.assertIn("dict(f, head=head)", text)
        self.assertIn("head=head", text)
