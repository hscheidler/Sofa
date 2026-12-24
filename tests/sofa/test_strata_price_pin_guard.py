"""Strata rate/cap pin guards for the operator's LiteLLM gateway catalog.

Written from the documented contract (the mistral-5-flash block's comments in
config/gateway/strata.yaml), not from current output:

- the declared rates stay 8.4e-8 / 2.4e-7 USD per token, i.e. 0.084 / 0.24
  per million tokens (x1e6, LiteLLM's convention), which equals the cited
  list price;
- the routing cap stays 0.10 / 0.30 per million tokens, strictly above the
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
CITED_PROMPT = Decimal("0.084")
CITED_COMPLETION = Decimal("0.24")


class StrataRatePinGuardTest(unittest.TestCase):
    """Numeric pins for the mistral-5-flash route's declared rates and routing cap."""

    def strata_params(self):
        catalog = installed_catalog()
        rows = {r["model_name"]: r for r in catalog["model_list"]}
        return rows["mistralai/mistral-5-flash"]["litellm_params"]

    def test_strata_input_rate_is_pinned(self):
        self.assertEqual(self.strata_params()["input_cost_per_token"], 8.4e-8,
                         "strata declared input rate must stay 8.4e-8 USD/token (0.084 per million)")

    def test_strata_output_rate_is_pinned(self):
        self.assertEqual(self.strata_params()["output_cost_per_token"], 2.4e-7,
                         "strata declared output rate must stay 2.4e-7 USD/token (0.24 per million)")

    def test_strata_input_cap_is_pinned(self):
        cap = self.strata_params()["extra_body"]["provider"]["max_price"]
        self.assertEqual(cap["prompt"], 0.10,
                         "strata routing prompt cap must stay 0.10 USD per million tokens")

    def test_strata_output_cap_is_pinned(self):
        cap = self.strata_params()["extra_body"]["provider"]["max_price"]
        self.assertEqual(cap["completion"], 0.30,
                         "strata routing completion cap must stay 0.30 USD per million tokens")

    def test_rate_below_cap_headroom_is_asserted_numerically(self):
        params = self.strata_params()
        cap = params["extra_body"]["provider"]["max_price"]
        prompt_rate = Decimal(str(params["input_cost_per_token"])) * PER_MILLION
        completion_rate = Decimal(str(params["output_cost_per_token"])) * PER_MILLION
        self.assertEqual(prompt_rate, CITED_PROMPT,
                         "strata input rate x1e6 must equal the cited list price (0.084 per million)")
        self.assertEqual(completion_rate, CITED_COMPLETION,
                         "strata output rate x1e6 must equal the cited list price (0.24 per million)")
        self.assertLess(prompt_rate, Decimal(str(cap["prompt"])),
                        "strata prompt cap must stay strictly above the declared rate (headroom)")
        self.assertLess(completion_rate, Decimal(str(cap["completion"])),
                        "strata completion cap must stay strictly above the declared rate (headroom)")
