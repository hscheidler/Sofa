"""Strata rate/cap pin guards for the operator's LiteLLM gateway catalog.

Written from the documented contract (the strata block's comments in
config/gateway/strata.yaml), not from current output:

- the declared rates stay 2.4e-8 / 1.44e-7 USD per token, i.e. 0.024 / 0.144
  per million tokens (x1e6, LiteLLM's convention), which equals the cited
  list price;
- the routing cap stays 0.03 / 0.18 per million tokens, strictly above the
  declared rate, so routing is capped but not blocked; cap above rate is
  configured headroom only and does not extend reservation coverage to the
  cap.

The catalog is read through gateway_admin.installed_catalog so the catalog
loader itself stays under guard.
"""

import unittest
from decimal import Decimal

from sofa.gateway_admin import installed_catalog

PER_MILLION = Decimal(1000000)
CITED_PROMPT = Decimal("0.024")
CITED_COMPLETION = Decimal("0.144")


class StrataRatePinGuardTest(unittest.TestCase):
    """Numeric pins for the strata route's declared rates and routing cap."""

    def strata_params(self):
        catalog = installed_catalog()
        rows = {r["model_name"]: r for r in catalog["model_list"]}
        return rows["strata"]["litellm_params"]

    def test_strata_input_rate_is_pinned(self):
        self.assertEqual(self.strata_params()["input_cost_per_token"], 2.4e-8,
                         "strata declared input rate must stay 2.4e-8 USD/token (0.024 per million)")

    def test_strata_output_rate_is_pinned(self):
        self.assertEqual(self.strata_params()["output_cost_per_token"], 1.44e-7,
                         "strata declared output rate must stay 1.44e-7 USD/token (0.144 per million)")

    def test_strata_input_cap_is_pinned(self):
        cap = self.strata_params()["extra_body"]["provider"]["max_price"]
        self.assertEqual(cap["prompt"], 0.03,
                         "strata routing prompt cap must stay 0.03 USD per million tokens")

    def test_strata_output_cap_is_pinned(self):
        cap = self.strata_params()["extra_body"]["provider"]["max_price"]
        self.assertEqual(cap["completion"], 0.18,
                         "strata routing completion cap must stay 0.18 USD per million tokens")

    def test_rate_below_cap_headroom_is_asserted_numerically(self):
        params = self.strata_params()
        cap = params["extra_body"]["provider"]["max_price"]
        prompt_rate = Decimal(str(params["input_cost_per_token"])) * PER_MILLION
        completion_rate = Decimal(str(params["output_cost_per_token"])) * PER_MILLION
        self.assertEqual(prompt_rate, CITED_PROMPT,
                         "strata input rate x1e6 must equal the cited list price (0.024 per million)")
        self.assertEqual(completion_rate, CITED_COMPLETION,
                         "strata output rate x1e6 must equal the cited list price (0.144 per million)")
        self.assertLess(prompt_rate, Decimal(str(cap["prompt"])),
                        "strata prompt cap must stay strictly above the declared rate (headroom)")
        self.assertLess(completion_rate, Decimal(str(cap["completion"])),
                        "strata completion cap must stay strictly above the declared rate (headroom)")
