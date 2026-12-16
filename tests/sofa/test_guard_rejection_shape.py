"""guard_gaps names a rejection record it cannot read instead of dropping it from the gate's report."""
import unittest

from sofa.implement import guard_gaps


class MalformedGuardRejectionTests(unittest.TestCase):
    def test_a_rejection_record_that_is_not_an_object_is_named(self):
        # A guard the proof run refused is invisible to the gate when its record is skipped: the recorded
        # criterion then reads as proven while its mutation was never demonstrated.
        gaps = guard_gaps({"done_criteria": [{"id": "C4"}]}, [{"criterion": "C4"}], ["not-a-record"])
        self.assertEqual(len(gaps), 1)
        self.assertIn("guard rejection 1", gaps[0])
        self.assertIn("cannot be read", gaps[0])

    def test_a_readable_rejection_keeps_its_own_line(self):
        gaps = guard_gaps({"done_criteria": [{"id": "C4"}]}, [{"criterion": "C4"}],
                          [{"criterion": "C4", "case": "X.test_y", "reason": "stale-old"}])
        self.assertEqual(len(gaps), 1)
        self.assertIn("X.test_y", gaps[0])
        self.assertIn("stale-old", gaps[0])


if __name__ == "__main__":
    unittest.main()
