"""The read-only status report: dead-end classification and rendering."""
import unittest

from sofa.report import outcome, render


class ReportTests(unittest.TestCase):
    def test_outcome_classifies_dead_ends(self):
        self.assertEqual(outcome({"metadata": {"sofa": {"duplicate_of": "x"}}}), "duplicate")
        self.assertEqual(outcome({"metadata": {"sofa": {"closure_reason": "Not reproduced: no scenario"}}}),
                         "not reproducible")
        self.assertEqual(outcome({"metadata": {"sofa": {"closure_reason": "context only"}}}), "closed with reason")
        self.assertEqual(outcome({"metadata": {"sofa": {}}}), "closed")

    def test_render_includes_headline_counts(self):
        data = dict(beads=5, entries=3, tasks=2, entries_by_class={"enhancement": 2}, entries_by_step={"planned": 3},
                    dead_ends={"duplicate": 1}, ready_for_implementation=4, human_gate=1, implemented=0,
                    ledger={"runs": {"done": 7}, "requests": 9, "spent_pico_usd": 1_500_000_000_000})
        text = render(data)
        self.assertIn("beads 5   entries 3   generated tasks 2", text)
        self.assertIn("ready for implementation: 4", text)
        self.assertIn("waiting at a human gate:  1", text)
        self.assertIn("spend $1.5000", text)


if __name__ == "__main__":
    unittest.main()
