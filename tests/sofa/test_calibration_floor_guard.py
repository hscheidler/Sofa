"""Regression guard for the c8-calibration checklist on booked max_input.

The checklist samples settled ledger rows (SELECT max_input,input FROM requests WHERE
state='settled') and requires max_input >= input for every row; the unit suite has no live
ledger, so the code-side sensor is the conservative bytes-per-token floor the booking divides
by. gateway.py documents 3 as the floor for code/JSON and warns a higher divisor undercounts
the window — exactly the undercount the calibration sample exists to measure. The floor stays
at the documented value until a calibration sample proves it wrong
(sofa-05d1863951d295581e8fb5a8b189a15b: no code change unless FLOOR proven too low).
"""

import unittest

from sofa.gateway import BYTES_PER_TOKEN, BYTES_PER_TOKEN_FLOOR, token_estimate


class CalibrationFloorGuardTests(unittest.TestCase):
    def test_the_documented_bytes_per_token_floor_stays_three(self):
        """c8-calibration: max_input >= real input tokens for every settled row."""
        self.assertEqual(BYTES_PER_TOKEN_FLOOR, 3)
        self.assertIs(BYTES_PER_TOKEN, BYTES_PER_TOKEN_FLOOR)
        # A literal, not just the symbol: token_estimate(10) == 4 fails for any divisor above 3,
        # so a loosened divisor cannot hide behind a re-pointed alias.
        self.assertEqual(token_estimate(10), 4)
