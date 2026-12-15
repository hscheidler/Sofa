"""Close reasons must be reported by what they are, not by the words they happen to contain.

Two defects this guards against: a work item's close reason that merely mentions the word "duplicate" was
reported as a duplicate (the report matched a substring of free text), and a gate record - a decision, not
work - would be reported by the operator's answer text rather than by the decision. The report must key a
duplicate off `metadata.sofa.duplicate_of`, and a gate off its decision state.
"""

import unittest

from sofa.report import outcome


def issue(**kw):
    base = {"id": "sofa-x", "type": "chore", "status": "closed", "title": "t", "labels": [],
            "metadata": {"sofa": {}}}
    base.update(kw)
    return base


class OutcomeTests(unittest.TestCase):
    def test_duplicate_is_keyed_off_the_marker_not_the_words(self):
        self.assertEqual(outcome(issue(metadata={"sofa": {"duplicate_of": "sofa-o"}})), "duplicate")

    def test_a_reason_that_leads_with_duplicate_is_a_duplicate(self):
        # A manual or legacy close that names the original in its reason, with no marker, is still a duplicate.
        self.assertEqual(outcome(issue(close_reason="duplicate: already filed as sofa-o")), "duplicate")

    def test_a_reason_that_only_mentions_duplicate_is_not(self):
        # The word in prose must not reclassify the item: it is its own reason text.
        got = outcome(issue(close_reason="resolved by the dedupe step; no duplicate remained"))
        self.assertNotEqual(got, "duplicate")

    def test_a_gate_is_reported_by_its_decision(self):
        gate = issue(type="gate", metadata={"sofa": {"state": "approved"}})
        self.assertEqual(outcome(gate), "gate-approved")

    def test_a_gate_answer_containing_duplicate_is_not_a_duplicate(self):
        gate = issue(type="gate", close_reason="duplicate: this looks like a duplicate of sofa-o",
                     metadata={"sofa": {"state": "denied"}})
        self.assertEqual(outcome(gate), "gate-denied")

    def test_an_unknown_gate_state_is_still_a_gate(self):
        self.assertEqual(outcome(issue(type="gate", metadata={"sofa": {}})), "gate-closed")

    def test_the_named_categories_still_work(self):
        self.assertEqual(outcome(issue(close_reason="planned tasks completed")), "done")
        self.assertEqual(outcome(issue(close_reason="already present in main")), "superseded")


if __name__ == "__main__":
    unittest.main()
