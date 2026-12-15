"""Pin the hold label the controller and the store's park path must share."""

import unittest


class HoldLabelParityTests(unittest.TestCase):
    def test_the_controller_hold_label_is_the_store_park_label(self):
        from sofa.controller import HOLD

        self.assertEqual(HOLD, "sofa:needs-inspection")
