"""Contract guards for route_parallel_caps(): catalog alias concurrency caps (C3).

The guard reads the caps over a patched `gateway_rows()` so it never depends on the
operator's installed catalog. Promises pinned here, one per done-criterion clause:

- the cap is the catalog row's `litellm_params.max_parallel_requests`
- a listed alias without that key caps at the floor 1
- an alias the catalog does not list stays out of the map, so the caller's
  `caps.get(alias, 1)` fallback yields 1
- an unreadable catalog degrades to {} so the caller can record
  route.cap_unavailable instead of failing the tick
"""

import unittest
from unittest import mock

from sofa import project_config


def _row(alias, cap=None):
    "One catalog model_list row for `alias`, advertising `cap` when given, in LiteLLM's real shape."
    params = {"model": "openrouter/" + alias}
    if cap is not None:
        params["max_parallel_requests"] = cap
    return {"model_name": alias, "litellm_params": params}


class RouteParallelCapsTest(unittest.TestCase):
    """route_parallel_caps() over a patched gateway_rows() (done criterion C3)."""

    def test_cap_is_sourced_from_litellm_params(self):
        "A catalog alias advertising max_parallel_requests 8 caps at 8."
        rows = [_row("alpha", cap=8)]
        with mock.patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertEqual(project_config.route_parallel_caps(), {"alpha": 8})

    def test_row_without_the_cap_key_defaults_to_one(self):
        "A listed alias without max_parallel_requests caps at the floor 1; a row with no alias is skipped."
        rows = [_row("beta"), {"litellm_params": {"model": "openrouter/orphan"}}]
        with mock.patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertEqual(project_config.route_parallel_caps(), {"beta": 1})

    def test_alias_absent_from_the_catalog_falls_back_to_one(self):
        "An unlisted alias is absent from the map, so the caller's caps.get(alias, 1) fallback yields 1."
        rows = [_row("alpha", cap=8)]
        with mock.patch.object(project_config, "gateway_rows", return_value=rows):
            caps = project_config.route_parallel_caps()
        self.assertNotIn("gamma", caps)
        self.assertEqual(caps.get("gamma", 1), 1)

    def test_unreadable_catalog_returns_an_empty_map(self):
        "An unreadable catalog degrades to {} instead of raising out of route_parallel_caps()."
        with mock.patch.object(project_config, "gateway_rows",
                               side_effect=ValueError("unreadable catalog")):
            self.assertEqual(project_config.route_parallel_caps(), {})

    def test_non_positive_or_non_numeric_cap_sits_at_the_floor(self):
        "A cap of 0, a negative cap and a non-numeric cap sit at the floor 1; a positive cap is untouched."
        rows = [_row("alpha", cap=0), _row("beta", cap=-3), _row("gamma", cap="n/a"),
                _row("delta", cap=8)]
        with mock.patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertEqual(project_config.route_parallel_caps(),
                             {"alpha": 1, "beta": 1, "gamma": 1, "delta": 8})

    def test_non_representable_cap_sits_at_the_floor_per_row(self):
        "An infinite cap (YAML `.inf`) floors that alias at 1 and leaves the other aliases intact."
        rows = [_row("alpha", cap=float("inf")), _row("beta", cap=float("-inf")),
                _row("delta", cap=8)]
        with mock.patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertEqual(project_config.route_parallel_caps(),
                             {"alpha": 1, "beta": 1, "delta": 8})

    def test_catalog_payload_that_is_not_a_list_degrades_to_an_empty_map(self):
        "A parsed-but-degenerate model_list (null, scalar, string, mapping) degrades to {} instead of raising."
        for payload in (None, 3, "model_list", {"model_name": "alpha"}):
            with self.subTest(payload=payload):
                with mock.patch.object(project_config, "gateway_rows", return_value=payload):
                    self.assertEqual(project_config.route_parallel_caps(), {})

    def test_parser_error_outside_the_oserror_valueerror_family_degrades_to_empty(self):
        "The reader's parser failure type is outside (OSError, ValueError), so the boundary must still return {}."
        class _CatalogParseError(Exception):
            "Stands in for the YAML parser's own error type raised behind gateway_rows()."

        with mock.patch.object(project_config, "gateway_rows",
                               side_effect=_CatalogParseError("bad indentation in strata.yaml")):
            self.assertEqual(project_config.route_parallel_caps(), {})

    def test_rows_without_a_mapping_or_params_are_skipped(self):
        "A non-mapping row and a row whose litellm_params is not a mapping are skipped, not raised on."
        rows = ["not-a-row", {"litellm_params": "not-a-mapping"}, _row("alpha", cap=8)]
        with mock.patch.object(project_config, "gateway_rows", return_value=rows):
            self.assertEqual(project_config.route_parallel_caps(), {"alpha": 8})
