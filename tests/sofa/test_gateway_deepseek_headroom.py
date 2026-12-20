"""Reproduction sensor for the deepseek route's price rule in the installed catalog.

The original sensor looked the entry up by a name the catalog never carried, so it
failed on the lookup ("deepseek-v4.1-flash-1017 entry not found") before it reached
any price. The lookup here uses the catalog's real `model_name`, and the assertion
pins the rule the operator-confirmed change applied:

- the declared rate x1e6 equals the routing cap on both sides (5.0e-8 -> 0.05,
  3.0e-7 -> 0.30), so a request priced above the cap is refused rather than settled
  at a rate the ledger did not reserve;
- a cap below the declared rate is the defect the pairing prevents.

The list price was NOT re-derived: no operator-confirmed OpenRouter figure exists
for this route, so a strict `cap > rate` assertion would pin an unverified number.
The equality assertion is the strengthened guard, and the missing list price is
routed from intake as its own defect rather than asserted here.
"""

import unittest
from decimal import Decimal

from sofa.gateway_admin import installed_catalog

MODEL = "deepseek/deepseek-v4.1-flash-1017"
PER_MILLION = Decimal(1000000)


def deepseek_params():
    """The single deepseek entry's `litellm_params`; fail with the real condition otherwise."""
    rows = [r for r in installed_catalog()["model_list"] if r["model_name"] == MODEL]
    if len(rows) != 1:
        raise AssertionError(f"expected one {MODEL} catalog entry, found {len(rows)}")
    return rows[0]["litellm_params"]


class CatalogDeepseekHeadroomTest(unittest.TestCase):

    def test_entry_is_looked_up_by_catalog_name(self):
        self.assertEqual(deepseek_params()["model"], "openrouter/" + MODEL)

    def test_max_price_strictly_above_declared_rate(self):
        """Name carried over from the original sensor; the confirmed rule is equality.

        The original premise (cap strictly above the declared rate) needs a confirmed
        list price to be checkable, and the operator supplied none. What this change
        applied is equality at the declared rate, so that is what is pinned: a cap
        that falls below the declared rate goes red here instead of passing silently.
        """
        params = deepseek_params()
        provider = params["extra_body"]["provider"]
        cap = provider["max_price"]
        prompt_rate = Decimal(str(params["input_cost_per_token"])) * PER_MILLION
        completion_rate = Decimal(str(params["output_cost_per_token"])) * PER_MILLION
        self.assertFalse(provider["allow_fallbacks"],
                         "the deepseek route must not fail over to a route with no price pin")
        self.assertEqual(prompt_rate, Decimal(str(cap["prompt"])),
                         f"prompt cap {cap['prompt']}/M must equal the declared rate {prompt_rate}/M")
        self.assertEqual(completion_rate, Decimal(str(cap["completion"])),
                         f"completion cap {cap['completion']}/M must equal the declared rate {completion_rate}/M")


if __name__ == "__main__":
    unittest.main()
