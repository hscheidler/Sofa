"""Price-headroom regression guards for the operator's LiteLLM gateway catalog.

Written from the documented contract, not from current output:

- the verifier route (model_name subquadratic/subq-savant-1.5) stays present in the
  installed catalog, routes to openrouter/subquadratic/subq-savant-1.5 and keeps
  no-fallback routing;
- its declared rate stays at or above the documented list price, so a
  reservation covers the list price, and its routing cap stays strictly above
  both the rate and the list price (x1e6 per million, compared with Decimal),
  so routing is capped but not blocked; cap above rate is only configured
  headroom and does not extend reservation coverage to the cap;
- the deepseek route (historical alias deepseek/deepseek-v4.1-flash-1214)
  routes to openrouter/deepseek/deepseek-v4.1-flash-1214; its declared rates and
  routing caps match the operator-confirmed list price for DeepSeek V4.1 Flash
  1214 ($0.034/$0.60 per M), with cap == rate x1e6 on both sides (Decimal), so a
  request priced above the cap is refused rather than settled at a rate the ledger
  did not reserve;
- the price_floors map stays declared (the admin floor guard reads it and early-returns
  when it is absent, so deleting the map would silence that guard), and every declared
  floor stays at or below the route's declared rate, with the deepseek entry either
  removed or re-pinned at the confirmed $0.034/$0.60 list, never the stale 0.045/0.25;
- the blocks this change must not touch (subquadratic/subq-savant-1.5, router_settings,
  litellm_settings) stay pinned to their documented values;
- the zero-price/`:free` extra-classifier rule in project_config stays intact.

The catalog is read through gateway_admin.installed_catalog so the catalog loader
itself stays under guard.
"""

import unittest
from decimal import Decimal

from sofa import project_config
from sofa.gateway_admin import installed_catalog

VERIFIER_SUFFIX = "subq-savant-1.5"
PER_MILLION = Decimal(1000000)
# The verifier route's documented real list price, USD per million tokens.
LIST_PROMPT = Decimal("0.05")
LIST_COMPLETION = Decimal("0.25")


def catalog_text():
    """The installed catalog's raw text, read through the same guard the loader uses."""
    return project_config.local_file(project_config.SHARED / "config" / "gateway", "strata.yaml").read_text()


def block_text(text, model_name):
    """`model_name`'s whole catalog block, comment and value lines alike.

    Scoped to one entry, so a stale claim in a neighbouring route is never read as
    this route's. Fails with the real condition when the block is missing or empty.
    """
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == f"- model_name: {model_name}"), None)
    if start is None:
        raise AssertionError(f"{model_name} block not found in the installed catalog")
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("  - model_name:") or lines[i].startswith("price_floors:")
                or lines[i].startswith("router_settings:")), len(lines))
    if end <= start + 1:
        raise AssertionError(f"{model_name} block is empty in the installed catalog")
    return "\n".join(lines[start:end])


def block_comments(text, model_name):
    """The comment lines inside `model_name`'s catalog block."""
    return "\n".join(line for line in block_text(text, model_name).splitlines()
                     if line.lstrip().startswith("#"))


def glm_row(testcase):
    """The single verifier catalog entry; fail with the real condition when absent or ambiguous."""
    catalog = installed_catalog()
    rows = [r for r in catalog["model_list"] if r["model_name"].endswith(VERIFIER_SUFFIX)]
    if not rows:
        testcase.fail("subq-savant-1.5 route not found in the installed catalog")
    if len(rows) > 1:
        names = ", ".join(r["model_name"] for r in rows)
        testcase.fail(f"ambiguous subq-savant-1.5 suffix match: {len(rows)} entries: {names}; "
                      "resolve the catalog duplication")
    return rows[0]


class VerifierRoutePriceHeadroomTest(unittest.TestCase):

    def test_subq_savant_route_is_present_in_catalog(self):
        row = glm_row(self)
        self.assertEqual(row["litellm_params"]["model"], "openrouter/subquadratic/subq-savant-1.5")
        self.assertFalse(row["litellm_params"]["extra_body"]["provider"]["allow_fallbacks"])

    def test_subq_savant_route_cap_is_strictly_above_declared_rate(self):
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
        rows = [r for r in catalog["model_list"] if r["model_name"] == "deepseek/deepseek-v4.1-flash-1214"]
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

    def test_deepseek_comment_states_the_applied_rule(self):
        comments = block_comments(catalog_text(), "deepseek/deepseek-v4.1-flash-1214").lower()
        self.assertIn("x1e6", comments,
                      "the deepseek comment must state the applied rule: declared rate x1e6 equals the routing cap")
        self.assertIn("operator-confirmed", comments,
                      "the deepseek comment must cite the operator-confirmed list price")
        self.assertNotIn("equal to the routing cap", comments,
                         "one route's comment may not call its rate equal to a cap the numbers do not match")


class StrataCommentRuleTest(unittest.TestCase):
    """SubQ Savant's declared rate sits below its routing cap, so its comment must say headroom, not equality."""

    def test_subq_savant_comment_does_not_claim_cap_equals_a_different_rate(self):
        comments = block_comments(catalog_text(), "subquadratic/subq-savant-1.5").lower()
        self.assertIn("headroom", comments,
                      "strata's rate (0.05/0.25 per million) is below its cap (0.06/0.30); say headroom")
        self.assertNotIn("equal to the routing cap", comments,
                         "strata's rate is 0.05/0.25 per million but its cap is 0.06/0.30, so no equality claim")


class DeepseekRoutePriceHeadroomTest(unittest.TestCase):
    """The deepseek route, re-pointed to DeepSeek V4.1 Flash 1214.

    Written from the documented contract: the operator-confirmed list price for
    DeepSeek V4.1 Flash 1214 is $0.034/$0.60 per million tokens. The rate and cap
    floor pins assert that confirmed list, not the current numbers; the alias test
    pins the configured floats per criterion C4.
    """

    DEEPSEEK = "deepseek/deepseek-v4.1-flash-1214"
    LIST_PROMPT = Decimal("0.034")
    LIST_COMPLETION = Decimal("0.60")

    def deepseek_row(self):
        catalog = installed_catalog()
        rows = [r for r in catalog["model_list"] if r["model_name"] == self.DEEPSEEK]
        self.assertEqual(len(rows), 1, "exactly one deepseek catalog entry expected")
        return rows[0]["litellm_params"]

    def test_deepseek_route_is_present_with_provider_pins(self):
        params = self.deepseek_row()
        self.assertEqual(params["model"], "openrouter/deepseek/deepseek-v4.1-flash-1214")
        provider = params["extra_body"]["provider"]
        self.assertFalse(provider["allow_fallbacks"])
        self.assertEqual(params["max_parallel_requests"], 8)

    def test_deepseek_declared_rate_stays_at_or_above_confirmed_list_price(self):
        params = self.deepseek_row()
        prompt_rate = Decimal(str(params["input_cost_per_token"])) * PER_MILLION
        completion_rate = Decimal(str(params["output_cost_per_token"])) * PER_MILLION
        self.assertGreaterEqual(
            prompt_rate, self.LIST_PROMPT,
            f"deepseek prompt rate {prompt_rate}/M must stay at or above the "
            f"operator-confirmed list price {self.LIST_PROMPT}/M")
        self.assertGreaterEqual(
            completion_rate, self.LIST_COMPLETION,
            f"deepseek completion rate {completion_rate}/M must stay at or above the "
            f"operator-confirmed list price {self.LIST_COMPLETION}/M")

    def test_deepseek_cap_stays_at_or_above_confirmed_list_price(self):
        params = self.deepseek_row()
        cap = params["extra_body"]["provider"]["max_price"]
        prompt_cap = Decimal(str(cap["prompt"]))
        completion_cap = Decimal(str(cap["completion"]))
        self.assertGreaterEqual(
            prompt_cap, self.LIST_PROMPT,
            f"deepseek prompt cap {prompt_cap}/M must stay at or above the "
            f"confirmed list price {self.LIST_PROMPT}/M")
        self.assertGreaterEqual(
            completion_cap, self.LIST_COMPLETION,
            f"deepseek completion cap {completion_cap}/M must stay at or above the "
            f"confirmed list price {self.LIST_COMPLETION}/M")

    def test_openrouter_rates_alias_returns_the_configured_deepseek_floats(self):
        # Executed surface, not text: the loader must return the configured
        # floats for the deepseek planner route.
        rates = project_config.openrouter_rates()
        self.assertIn(self.DEEPSEEK, rates)
        input_rate, output_rate = rates[self.DEEPSEEK]
        self.assertEqual(Decimal(str(input_rate)) * PER_MILLION, Decimal("0.034"))
        self.assertEqual(Decimal(str(output_rate)) * PER_MILLION, Decimal("0.60"))

    def test_deepseek_block_comments_carry_the_confirmed_list_and_rule(self):
        comments = block_comments(catalog_text(), self.DEEPSEEK).lower()
        self.assertIn("x1e6", comments,
                      "the deepseek comment must state the applied rule: declared rate x1e6 equals the routing cap")
        self.assertIn("$0.034/$0.60", comments,
                      "the deepseek comment must cite the operator-confirmed list price $0.034/$0.60 per M")
        self.assertIn("operator-confirmed", comments,
                      "the deepseek comment must cite the operator-confirmed list price")
        self.assertNotIn("0.045", comments, "stale unverified deepseek list price must not survive in the block")
        self.assertNotIn("0.25", comments, "stale unverified deepseek list price must not survive in the block")

    def test_deepseek_block_carries_the_confirmed_list_and_no_stale_figure(self):
        # The whole block, not only its comments: a stale figure pasted into a value line
        # under-covers the same way a stale comment does, so the absence check is scoped to
        # the entry's text and cannot be satisfied by a neighbouring route.
        block = block_text(catalog_text(), self.DEEPSEEK)
        for stale in ("0.045", "0.25"):
            self.assertNotIn(stale, block,
                             f"stale unverified deepseek list price {stale} must not survive in the block")
        self.assertIn("0.034", block, "the deepseek block must cite the confirmed prompt list price 0.034/M")
        self.assertIn("0.60", block, "the deepseek block must cite the confirmed completion list price 0.60/M")
        self.assertIn("operator-confirmed", block,
                      "the deepseek block must state that rate and cap match the operator-confirmed list")

    def test_module_docstring_names_the_confirmed_list_and_the_route(self):
        doc = __doc__ or ""
        self.assertIn("$0.034/$0.60", doc,
                      "module docstring must state the confirmed list price the deepseek pins assert")
        self.assertNotIn("(deepseek, strata", doc,
                         "module docstring must stop listing deepseek among the untouched blocks")


class PriceFloorsMapGuardTest(unittest.TestCase):
    """The price_floors map stays declared so the admin floor guard cannot be silenced.

    Written from the admin contract and the referee directive (sofa-ylcpqdhbe7q5nfr2
    round), not from current output: build_config ignores the map (it reads
    model_list/router_settings/litellm_settings only), so the map's whole job is to
    record the documented list price and keep the admin floor guard non-vacuous.
    That guard early-returns when the map is absent, so deleting the map would
    silence it silently; this guard makes that deletion red instead.
    """

    def test_price_floors_map_stays_declared_and_the_glm_floor_stays_at_or_below_the_declared_rate(self):
        catalog = installed_catalog()
        floors = catalog.get("price_floors")
        self.assertIsNotNone(
            floors,
            "price_floors must stay declared in the catalog: the admin floor guard "
            "early-returns when it is absent, so deleting the map would silence the "
            "floor<=rate check instead of guarding anything")
        self.assertEqual(
            floors.get("subquadratic/subq-savant-1.5"), {"prompt": 0.05, "completion": 0.25},
            "the verifier route's documented list price floor must match Subquadratic: SubQ Savant 1.5")
        rows = {r["model_name"]: r["litellm_params"] for r in catalog["model_list"]}
        for name, floor in floors.items():
            self.assertIn(name, rows, f"price floor declared for unknown route {name}")
            self.assertLessEqual(
                Decimal(str(floor["prompt"])),
                Decimal(str(rows[name]["input_cost_per_token"])) * PER_MILLION,
                f"{name} prompt floor must stay at or below the declared rate, so the reservation covers the settled cost")
            self.assertLessEqual(
                Decimal(str(floor["completion"])),
                Decimal(str(rows[name]["output_cost_per_token"])) * PER_MILLION,
                f"{name} completion floor must stay at or below the declared rate, so the reservation covers the settled cost")
        restored = floors.get("deepseek/deepseek-v4.1-flash-1214")
        if restored is not None:
            self.assertEqual(
                restored, {"prompt": 0.034, "completion": 0.60},
                "a re-pinned deepseek floor must equal the operator-confirmed list price "
                "for DeepSeek V4.1 Flash 1214; the stale unsourced 0.045/0.25 figure under-covers")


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
        strata = rows["subquadratic/subq-savant-1.5"]["litellm_params"]
        # `strata` is now a hosted openrouter route (moved off the operator's local qwen host), so the
        # single-slot cap and the upstream request_timeout no longer apply.
        self.assertEqual(strata["model"], "openrouter/subquadratic/subq-savant-1.5")
        self.assertEqual(strata["max_parallel_requests"], 8)
        self.assertNotIn("request_timeout", strata)
        # Strata's declared rates and routing cap are pinned as a pair, so a silent edit to either side of
        # the route is caught here (test_strata_price_pin_guard.py pins the same numbers on their own).
        self.assertEqual(strata["input_cost_per_token"], 5.0e-8)
        self.assertEqual(strata["output_cost_per_token"], 2.5e-7)
        strata_provider = strata["extra_body"]["provider"]
        self.assertFalse(strata_provider["allow_fallbacks"])
        self.assertEqual(strata_provider["max_price"], {"prompt": 0.06, "completion": 0.30})
        # Strata's rate sits BELOW its cap (deepseek's equality rule does not apply here): both sides are
        # compared x1e6 with Decimal, so a cap that falls to or under the declared rate goes red instead of
        # passing as headroom, and the rate x1e6 must still equal the cited list price.
        self.assertEqual(Decimal(str(strata["input_cost_per_token"])) * PER_MILLION, Decimal("0.05"),
                         "strata input rate x1e6 must equal the cited list price 0.05 per million")
        self.assertEqual(Decimal(str(strata["output_cost_per_token"])) * PER_MILLION, Decimal("0.25"),
                         "strata output rate x1e6 must equal the cited list price 0.25 per million")
        self.assertGreater(Decimal(str(strata_provider["max_price"]["prompt"])),
                           Decimal(str(strata["input_cost_per_token"])) * PER_MILLION,
                           "strata prompt cap 0.06/M must stay strictly above the declared rate 0.05/M")
        self.assertGreater(Decimal(str(strata_provider["max_price"]["completion"])),
                           Decimal(str(strata["output_cost_per_token"])) * PER_MILLION,
                           "strata completion cap 0.30/M must stay strictly above the declared rate 0.25/M")
        self.assertNotIn("equal to the routing cap", block_comments(catalog_text(), "subquadratic/subq-savant-1.5").lower(),
                         "strata's rate is 0.05/0.25 per million, below its 0.06/0.30 cap; say headroom")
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
                {"planner": "deepseek/deepseek-v4.1-flash-1214",
                 "providers": {"openrouter": ["lab/free-model:free"]},
                 "classifiers": ["lab/free-model:free"]})
            self.assertEqual(allowed, {"lab/free-model:free": "free"})
            for name in ("lab/priced-model:free", "lab/unpaid-model"):
                with self.assertRaises(ValueError):
                    project_config.classifier_deployments(
                        {"planner": "deepseek/deepseek-v4.1-flash-1214",
                         "providers": {"openrouter": [name]},
                         "classifiers": [name]})
        finally:
            project_config.gateway_rows = original
