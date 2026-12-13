"""Boundary guards for the transient branch of the cause decision module.

Task sofa-cba2f84e94dbc4cd2747a331605e4936. The protected acceptance file
``tests/sofa/test_failure_policy.py`` pins the transient happy path; this file
pins the branch it cannot cover. With no readable profile retry delay there is
nothing to back ``action='retry'``, so ``decide`` must park for human review,
naming the missing or unreadable delay, instead of returning
``delay_seconds=None``.
"""

import unittest


def load_decide():
    from sofa.failure_policy import decide

    return decide


class TransientMissingDelayBoundary(unittest.TestCase):
    """A transient failure without a readable profile delay parks."""

    def assert_parked_naming_delay(self, decision):
        self.assertEqual(decision["cause"], "transient")
        self.assertEqual(decision["action"], "park")
        self.assertEqual(decision["queue"], "sofa:q-failed-work")
        self.assertIn("delay", decision["park_reason"])
        self.assertIsNone(decision["delay_seconds"])
        self.assertIsNone(decision["model_override"])
        self.assertIsNone(decision["budget_boost"])

    def test_transient_without_retry_parks_naming_the_delay(self):
        decide = load_decide()
        self.assert_parked_naming_delay(decide(error_class="transient"))

    def test_transient_with_missing_or_empty_delays_parks_naming_the_delay(self):
        decide = load_decide()
        self.assert_parked_naming_delay(
            decide(error_class="transient", retry={"max": 3})
        )
        self.assert_parked_naming_delay(
            decide(error_class="transient", retry={"max": 3, "delays": []})
        )

    def test_transient_with_unreadable_delay_parks_naming_the_delay(self):
        decide = load_decide()
        for bad in ("abc", "-5s", "0", "60", True, 60.5, -1):
            with self.subTest(delay=bad):
                self.assert_parked_naming_delay(
                    decide(error_class="transient", retry={"max": 3, "delays": [bad]})
                )


if __name__ == "__main__":
    unittest.main()
