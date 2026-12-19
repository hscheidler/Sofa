"""Boundary guards for the accept wiring this change touches (c8 must-hold pins).

The change makes Delivery.accept require d["criterion_records"]["head"] == head,
forward the executed criterion records into check_verification, and keep the
unbound-verification-receipt equality loop comparing the reply's model fields
only. The acceptance class for the new wiring lands with the implementation and
is red before it; these guards pin the two promises that already hold at this
revision and must survive it:

* the candidate need keeps refusing a candidate whose stored verify-done reply
  was made against another head, and keeps gating that reply through
  check_verification, under the existing refusal message;
* the receipt equality loop compares the stored run output against the model
  fields of the reply and nothing else.

Each needle is a promised fact of the change, not a snapshot of current output:
deleting or widening it is exactly the wrong change the guard names, and the
mutation recorded beside the guard is an exact preimage of this revision, so
the runner flips the case red in a scratch tree and reverts it.
"""

import inspect
import re
import unittest

from sofa.delivery import Delivery


def accept_text():
    return re.sub(r"\s+", " ", inspect.getsource(Delivery.accept))


class CandidateNeedBinding(unittest.TestCase):
    """c8 must hold: missing or stale evidence is still refused by the existing need."""

    def test_candidate_need_binds_the_stored_verification_to_this_head(self):
        text = accept_text()
        self.assertIn('d["verification"]["head"] == head', text,
                      "accept must keep refusing a candidate whose stored verify-done reply was "
                      "made against another head; dropping that clause while wiring the criterion "
                      "records head check accepts candidates verified against another revision")
        self.assertIn('check_verification(d["verification"], criteria(m["done_criteria"])',
                      text,
                      "accept must keep gating the candidate on check_verification of the stored "
                      "reply, so the records the change forwards are judged by the same gate")

    def test_candidate_need_keeps_the_existing_refusal_message(self):
        self.assertIn("missing independent verification, protected sensor or LGTM on this candidate",
                      accept_text(),
                      "missing or stale evidence must still be refused by the existing need message")


class ReceiptEqualityWidth(unittest.TestCase):
    """The unbound-verification-receipt equality stays model-field-only."""

    def test_receipt_equality_compares_the_reply_model_fields_only(self):
        needle = ('all(output.get(k) == v for k, v in json.loads(r["output"]).items()), '
                  '"unbound verification receipt")')
        self.assertEqual(accept_text().count(re.sub(r"\s+", " ", needle)), 1,
                         "the receipt equality loop must compare the stored run output against the "
                         "reply's model fields only; widening it to criterion records or other "
                         "stored state refuses genuinely bound receipts")