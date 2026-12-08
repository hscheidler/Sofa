"""The read-only status report: output classification, failure class and queue-structured rendering."""
import unittest

from sofa.report import failure_class, outcome, render


class ReportTests(unittest.TestCase):
    def test_outcome_classifies_outputs(self):
        self.assertEqual(outcome({"metadata": {"sofa": {"duplicate_of": "x"}}}), "duplicate")
        self.assertEqual(outcome({"metadata": {"sofa": {"closure_reason": "Not reproduced: no scenario"}}}),
                         "not reproducible")
        self.assertEqual(outcome({"metadata": {"sofa": {"closure_reason": "context only"}}}), "closed with reason")

    def test_failure_class_separates_transient_from_fatal(self):
        self.assertEqual(failure_class("HTTPError: HTTP Error 429: Too Many Requests"), "transient")
        self.assertEqual(failure_class(
            "NotDispatched: gateway rate-limited the request (HTTP 429); no inference"), "transient")
        self.assertEqual(failure_class("Refused: claim or source changed"), "fatal")
        self.assertEqual(failure_class("KeyError: 'operations'"), "fatal")

    def test_render_structures_queues_and_cost(self):
        data = dict(
            project="sofa", date="12/7/2026",
            beads=9, incoming=5, backlog=4, completed=1, tasks=4, input_queues={"enhancement": 3},
            internal=dict(ready_for_implementation=2, human_gate=1, reproduce=1, in_progress=0),
            outputs={"duplicate": 1},
            failed=dict(transient=7, fatal=3, fatal_causes=[{"cause": "claim or source changed", "count": 3}]),
            ledger=dict(runs={"done": 8, "failed": 10}, requests=11, spent_pico_usd=2_000_000_000_000,
                        cost=[dict(provider="strata", model="deepseek/x", requests=11, tokens=1000,
                                   pico_usd=2_000_000_000_000)]))
        text = render(data)
        self.assertIn("SOFA REPORT for sofa, 12/7/2026", text)
        self.assertIn("incoming 5   backlog 4   completed 1   generated tasks 4", text)
        self.assertIn("transient (retry waste) 7   fatal (needs attention) 3", text)
        self.assertIn("3× claim or source changed", text)
        self.assertIn("Provider", text)
        self.assertIn("strata", text)
        self.assertIn("Total", text)          # the total is a row in the table, not a separate line
        self.assertIn("$2.0000", text)


if __name__ == "__main__":
    unittest.main()
