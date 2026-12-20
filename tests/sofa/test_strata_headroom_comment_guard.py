"""Guard for the corrected strata headroom comment (criterion c7).

The strata rate comment once claimed the declared rate was 'Equal to the
routing cap below'; rate (0.024/0.144 USD-per-M) and cap (0.03/0.18) are
different numbers and the cap is strict headroom. This guard pins the
documented relationship, not the operator's exact sentence.
"""

import re
import unittest
from decimal import Decimal
from pathlib import Path

STRATA_PATH = Path(__file__).resolve().parents[2] / "config" / "gateway" / "strata.yaml"


class StrataHeadroomCommentGuard(unittest.TestCase):
    def test_strata_comment_keeps_rate_below_cap_with_no_equality_claim(self):
        text = STRATA_PATH.read_text(encoding="utf-8")
        # The stale equality claim must stay gone (criterion c7 grep condition).
        self.assertNotIn("Equal to the routing cap", text)
        # The comment names the declared rate and converts it to USD-per-M.
        self.assertIn("2.4e-8", text)
        self.assertIn("1.44e-7", text)
        self.assertIn("0.024", text)
        self.assertIn("0.144", text)
        self.assertIn("headroom", text)
        # The cited list price equals the declared rate via Decimal(str())*1e6,
        # not a float x1e6 approximation.
        rate_prompt = Decimal(str(re.search(r"input_cost_per_token: (\S+)", text).group(1))) * 10 ** 6
        rate_completion = Decimal(str(re.search(r"output_cost_per_token: (\S+)", text).group(1))) * 10 ** 6
        self.assertEqual(rate_prompt, Decimal("0.024"))
        self.assertEqual(rate_completion, Decimal("0.144"))
        # The strata block's cap sits strictly above the rate on both sides.
        cap = re.search(r"max_price: \{prompt: ([\d.]+), completion: ([\d.]+)\}", text)
        self.assertIsNotNone(cap)
        self.assertGreater(Decimal(cap.group(1)), rate_prompt)
        self.assertGreater(Decimal(cap.group(2)), rate_completion)
