"""Price-headroom regression guards for the operator's LiteLLM gateway catalog.

Written from the documented contract, not from current output:

- the verifier route (model_name ending in glm-5.3-flash) stays present in the
  installed catalog, keeps the openrouter z-ai/glm-5.3-flash route and no-fallback
  routing;
- its declared rate stays at or above the documented list price, so a
  reservation covers the list price, and its routing cap stays strictly above
  both the rate and the list price (x1e6 per million, compared with Decimal),
  so routing is capped but not blocked; cap above rate is only configured
  headroom and does not extend reservation coverage to the cap;
- the blocks this change must not touch (deepseek, strata, router_settings,
  litellm_settings) stay pinned to their documented values;
- the zero-price/`:free` extra-classifier rule in project_config stays intact.

The catalog is read through gateway_admin.installed_catalog so the catalog loader
itself stays under guard.
"""

import unittest
from decimal import Decimal

from sofa import project_config
from sofa.gateway_admin import installed_catalog

VERIFIER_SUFFIX = "glm-5.3-flash"
PER_MILLION = Decimal(1000000)
# The glm route's documented real list price, USD per million tokens.
LIST_PROMPT = Decimal("0.074")
LIST_COMPLETION = Decimal("0.24")


def glm_row(testcase):
    """The single verifier catalog entry; fail with the real condition when absent or ambiguous."""
    catalog = installed_catalog()
    rows = [r for r in catalog["model_list"] if r["model_name"].endswith(VERIFIER_SUFFIX)]
    if not rows:
        testcase.fail("glm-5.3-flash route not found in the installed catalog")
    if len(rows) > 1:
        names = ", ".join(r["model_name"] for r in rows)
        testcase.fail(f"ambiguous glm-5.3-flash suffix match: {len(rows)} entries: {names}; "
                      "resolve the catalog duplication")
    return rows[0]


class VerifierRoutePriceHeadroomTest(unittest.TestCase):

    def test_glm_route_is_present_in_catalog(self):
        row = glm_row(self)
        self.assertEqual(row["litellm_params"]["model"], "openrouter/z-ai/glm-5.3-flash")
        self.assertFalse(row["litellm_params"]["extra_body"]["provider"]["allow_fallbacks"])

    def test_glm_route_cap_is_strictly_above_declared_rate(self):
        row = glm_row(self)
        params = row["litellm_params"]
        cap = params["extra_body"]["provider"]["max_price"]
        prompt_cap = Decimal(str(cap["prompt"]))
        completion_cap = Decimal(str(cap["completion"]))
        prompt_rate = Decimal(str(params["input_cost_per_token"])) * PER_MILLION
        completion_rate = Decimal(str(params["output_cost_per_token"])) * PER_MILLION
        self.assertGreaterEqual(
            prompt_rate, LIST_PROMPT,
            f"prompt rate {prompt_rate}/M must stay at or above the documented list price {LIST_PROMPT}/M")
        self.assertGreaterEqual(
            completion_rate, LIST_COMPLETION,
            f"completion rate {completion_rate}/M must stay at or above the documented list price {LIST_COMPLETION}/M")
        self.assertGreater(
            prompt_cap, LIST_PROMPT,
            f"prompt cap {prompt_cap}/M must stay strictly above the documented list price {LIST_PROMPT}/M")
        self.assertGreater(
            completion_cap, LIST_COMPLETION,
            f"completion cap {completion_cap}/M must stay strictly above the documented list price {LIST_COMPLETION}/M")
        self.assertGreater(
            prompt_cap, prompt_rate,
            f"prompt cap {prompt_cap}/M must stay strictly above the declared rate {prompt_rate}/M")
        self.assertGreater(
            completion_cap, completion_rate,
            f"completion cap {completion_cap}/M must stay strictly above the declared rate {completion_rate}/M")


class DeepseekPriceRuleTest(unittest.TestCase):
    """The deepseek route's documented rule: declared rate == routing cap, both x1e6.

    Written from the documented contract (the catalog comment and the design
    rule), not from current output. Values may be re-derived by an operator
    confirmed change, but equality must hold on both sides afterwards, so a
    reservation never under-covers the settled cost.
    """

    def test_deepseek_declared_rate_equals_routing_cap(self):
        catalog = installed_catalog()
        rows = [r for r in catalog["model_list"] if r["model_name"] == "deepseek/deepseek-v4.1-flash-1017"]
        self.assertEqual(len(rows), 1, "exactly one deepseek catalog entry expected")
        params = rows[0]["litellm_params"]
        cap = params["extra_body"]["provider"]["max_price"]
        self.assertEqual(Decimal(str(params["input_cost_per_token"])) * PER_MILLION,
                         Decimal(str(cap["prompt"])),
                         "deepseek prompt cap must equal the declared input rate x1e6")
        self.assertEqual(Decimal(str(params["output_cost_per_token"])) * PER_MILLION,
                         Decimal(str(cap["completion"])),
                         "deepseek completion cap must equal the declared output rate x1e6")

    def test_stale_deepseek_list_price_claim_is_gone(self):
        text = project_config.local_file(
            project_config.SHARED / "config" / "gateway", "strata.yaml").read_text()
        self.assertNotIn("$0.045/$0.25", text,
                         "stale unverified deepseek list price claim must be removed or re-sourced")


class LedgerRateSourceTest(unittest.TestCase):
    """Ledger cost accounting reads both declared cost fields (read-only boundary)."""

    def test_openrouter_rates_read_both_declared_cost_fields(self):
        row = {"model_name": "lab/route",
               "litellm_params": {"model": "openrouter/lab/route",
                                  "input_cost_per_token": 2.0e-8,
                                  "output_cost_per_token": 3.0e-8}}
        local = {"model_name": "local/route", "litellm_params": {"model": "openai/local/route"}}
        original = project_config.gateway_rows
        project_config.gateway_rows = lambda: [row, local]
        try:
            self.assertEqual(project_config.openrouter_rates(), {"lab/route": (2.0e-8, 3.0e-8)})
        finally:
            project_config.gateway_rows = original


class CatalogBoundaryGuardTest(unittest.TestCase):

    def test_untouched_blocks_stay_pinned(self):
        catalog = installed_catalog()
        rows = {r["model_name"]: r for r in catalog["model_list"]}
        deepseek = rows["deepseek/deepseek-v4.1-flash-1017"]["litellm_params"]
        self.assertEqual(deepseek["model"], "openrouter/deepseek/deepseek-v4.1-flash-1017")
        self.assertEqual(deepseek["input_cost_per_token"], 5.0e-8)
        self.assertEqual(deepseek["output_cost_per_token"], 3.0e-7)
        self.assertEqual(deepseek["max_parallel_requests"], 8)
        deepseek_provider = deepseek["extra_body"]["provider"]
        self.assertFalse(deepseek_provider["allow_fallbacks"])
        self.assertEqual(deepseek_provider["max_price"], {"prompt": 0.05, "completion": 0.30})
        strata = rows["strata"]["litellm_params"]
        # `strata` is now a hosted openrouter route (moved off the operator's local qwen host), so the
        # single-slot cap and the upstream request_timeout no longer apply.
        self.assertEqual(strata["model"], "openrouter/qwen/qwen4-35b-a3b")
        self.assertEqual(strata["max_parallel_requests"], 8)
        self.assertNotIn("request_timeout", strata)
        self.assertEqual(catalog["router_settings"], {"num_retries": 0, "fallbacks": []})
        self.assertEqual(catalog["litellm_settings"], {"num_retries": 0, "cache": False})

    def test_zero_price_classifier_rule_stays_intact(self):
        free = {"model_name": "lab/free-model:free",
                "litellm_params": {"model": "openrouter/lab/free-model:free",
                                   "extra_body": {"provider": {"allow_fallbacks": False,
                                                               "max_price": {"prompt": 0, "completion": 0}}}},
                "model_info": {"id": "free"}}
        priced = {"model_name": "lab/priced-model:free",
                  "litellm_params": {"model": "openrouter/lab/priced-model:free",
                                     "extra_body": {"provider": {"allow_fallbacks": False,
                                                                 "max_price": {"prompt": 0.05, "completion": 0}}}},
                  "model_info": {"id": "priced"}}
        unpaid = {"model_name": "lab/unpaid-model",
                  "litellm_params": {"model": "openrouter/lab/unpaid-model",
                                     "extra_body": {"provider": {"allow_fallbacks": False,
                                                                 "max_price": {"prompt": 0, "completion": 0}}}},
                  "model_info": {"id": "unpaid"}}
        original = project_config.gateway_rows
        project_config.gateway_rows = lambda: [free, priced, unpaid]
        try:
            allowed = project_config.classifier_deployments(
                {"planner": "deepseek/deepseek-v4.1-flash-1017",
                 "providers": {"openrouter": ["lab/free-model:free"]},
                 "classifiers": ["lab/free-model:free"]})
            self.assertEqual(allowed, {"lab/free-model:free": "free"})
            for name in ("lab/priced-model:free", "lab/unpaid-model"):
                with self.assertRaises(ValueError):
                    project_config.classifier_deployments(
                        {"planner": "deepseek/deepseek-v4.1-flash-1017",
                         "providers": {"openrouter": [name]},
                         "classifiers": [name]})
        finally:
            project_config.gateway_rows = original
