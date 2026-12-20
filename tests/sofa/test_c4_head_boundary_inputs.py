"""C4 boundary guard: a stored head that is not a usable revision reads as unknown.

Complements tests/sofa/test_c4_stored_head_labels.py without editing it. A blank,
padded or non-text stored head, and a stored row that is not a mapping, must never
be read as the candidate head this round is reviewing, and a stored container that
is not a mapping is refused by name instead of silently hiding every prior finding
from the next rework round.
"""

import unittest

from diwan import Refused
from sofa.delivery import UNKNOWN_HEAD, labelled, stored_head


class StoredHeadBoundaryInputs(unittest.TestCase):
    """Malformed persisted labels fail closed and leave the stored rows unmarked."""

    def test_a_blank_head_reads_unknown(self):
        out = labelled({"row": {"severity": "minor", "head": "   "}})
        self.assertEqual(out["row"]["head"], UNKNOWN_HEAD)

    def test_a_padded_head_reads_the_revision_it_names(self):
        out = labelled({"row": {"severity": "minor", "head": "  abc1234\n"}})
        self.assertEqual(out["row"]["head"], "abc1234")
        self.assertNotEqual(out["row"]["head"], UNKNOWN_HEAD)

    def test_a_non_text_head_reads_unknown(self):
        for bad in (None, 17, ["abc1234"], {"revision": "abc1234"}):
            with self.subTest(head=bad):
                self.assertEqual(stored_head({"head": bad}), UNKNOWN_HEAD)

    def test_a_row_that_is_not_a_mapping_keeps_its_key_and_reads_unknown(self):
        out = labelled({"broken": "truncated record", "ok": {"severity": "minor", "head": "abc1234"}})
        self.assertEqual(out["broken"], {"head": UNKNOWN_HEAD})
        self.assertEqual(out["ok"]["head"], "abc1234")

    def test_labelling_never_mutates_the_stored_rows_or_container(self):
        row = {"severity": "major"}
        stored = {"older": row, "broken": "truncated record"}
        labelled(stored)
        self.assertNotIn("head", row)
        self.assertEqual(stored, {"older": row, "broken": "truncated record"})

    def test_a_container_that_is_not_a_mapping_is_refused_by_name(self):
        for bad in (None, [], "rows", 7):
            with self.subTest(container=bad):
                with self.assertRaisesRegex(Refused, "stored findings are not a mapping"):
                    labelled(bad)
