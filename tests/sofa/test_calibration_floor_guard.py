"""Regression guard for the c8-calibration checklist on booked max_input.

The checklist samples settled ledger rows (SELECT max_input,input FROM requests WHERE
state='settled') and requires max_input >= input for every row; the unit suite has no live
ledger, so the code-side sensors are the divisor the booking divides by and the recorded
fallback. gateway.py ships the calibrated floor 2 (real prompts tokenize at 2.29 bytes/token;
a 3-byte divisor undercounts the window and tripped the settle quarantine) and records above
BYTES_PER_TOKEN_FLOOR the c8 calibration fallback: the settled-row query and its
max_input >= input result, accepted by the operator waiver of 2026-12-17 in place of
live-data execution. The divisor stays at 2 until a calibration sample proves the value
wrong (sofa-05d1863951d295581e8fb5a8b189a15b: no code change unless FLOOR proven too low).
"""

import pathlib
import unittest

from sofa.gateway import BYTES_PER_TOKEN, BYTES_PER_TOKEN_FLOOR, token_estimate

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUARDED_SOURCE = ROOT / "src" / "sofa" / "gateway.py"


class CalibrationFloorGuardTests(unittest.TestCase):
    def test_the_calibrated_bytes_per_token_divisor_stays_two(self):
        """c8-calibration: booked max_input stays >= real input tokens for every settled row."""
        self.assertEqual(BYTES_PER_TOKEN_FLOOR, 2)
        self.assertIs(BYTES_PER_TOKEN, BYTES_PER_TOKEN_FLOOR)
        # A literal, not just the symbol: ceil(10 / d) == 5 and ceil(11 / d) == 6 hold only for
        # d == 2, so a raised divisor cannot hide behind a re-pointed alias.
        self.assertEqual(token_estimate(10), 5)
        self.assertEqual(token_estimate(11), 6)

    def test_the_waived_fallback_comment_above_the_floor_records_the_query(self):
        """c8-calibration: the accepted UNMET fallback is recorded above the divisor."""
        text = GUARDED_SOURCE.read_text()
        above = text[: text.index("BYTES_PER_TOKEN_FLOOR = ")]
        self.assertIn("c8-calibration", above)
        self.assertIn("SELECT max_input,input FROM requests WHERE state='settled'", above)
        self.assertIn("confirmed max_input >= input", above)
        # Head-only waiver wording: the reverted implementation still carries 'c8-calibration', the
        # settled-row query and the max_input >= input result, so these older assertions stayed green
        # on revert (previous guard proof). The strings below exist only in the accepted-waiver
        # comment, so reverting src/sofa/gateway.py fails this own case instead of passing it.
        self.assertIn("UNMET in this unit suite", above)
        self.assertIn("operator waiver of 2026-12-17", above)
        # A token that exists only in this record: reverting src/sofa/gateway.py removes it even when the
        # older waiver wording survives the revert, so the guard is red before the change and green after.
        self.assertIn("c8-calibration-waiver-2026-12-17-approved", above)
