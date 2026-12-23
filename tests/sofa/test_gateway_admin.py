"""The machine-level LiteLLM gateway: binding, catalog-derived config, and safe (idempotent) writes."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa import gateway_admin as gw


class ConfigTests(unittest.TestCase):
    def test_config_rebases_only_the_local_routes_onto_local_base(self):
        config = gw.build_config({"local_base": "http://host.docker.internal:8080/v1"})
        base = {r["model_name"]: r["litellm_params"] for r in config["model_list"]}
        # `strata` (the classification route) is now a hosted openrouter route too, so it is not rebased onto the
        # local base; a local `openai/` route would be. The one shipped catalog now has no local route.
        self.assertEqual(base["strata"]["model"], "openrouter/subquadratic/subq-savant-1.5")
        self.assertNotIn("api_base", base["strata"])
        self.assertEqual(base["deepseek/deepseek-v4.1-flash-1017"]["model"],
                         "openrouter/deepseek/deepseek-v4.1-flash-1214")
        self.assertNotIn("api_base", base["deepseek/deepseek-v4.1-flash-1017"])
        self.assertEqual(base["z-ai/glm-5.3-flash"]["model"],
                         "openrouter/subquadratic/subq-savant-1.5")

    def test_write_config_is_idempotent_and_refuses_drift(self):
        config = gw.build_config({})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "litellm.yaml"
            self.assertTrue(gw.write_config(path, config))
            self.assertFalse(gw.write_config(path, config))
            with self.assertRaises(Refused):
                gw.write_config(path, {**config, "litellm_settings": {"cache": True}})
            self.assertTrue(gw.write_config(path, {**config, "litellm_settings": {"cache": True}}, force=True))

    def test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates(self):
        # Done criterion C6 / revision 0b0c9357 invariant. The catalog may declare `price_floors`, but
        # build_config keeps returning only the documented keys (it reads model_list, router_settings and
        # litellm_settings only), the model_list row bodies stay unchanged, and every declared floor stays
        # at or below the route's declared ledger rate, so a reservation never under-covers the settled cost.
        config = gw.build_config({})
        self.assertEqual(set(config), {"model_list", "general_settings", "router_settings", "litellm_settings"})
        self.assertNotIn("price_floors", config)
        self.assertEqual([row["model_name"] for row in config["model_list"]],
                         ["strata", "deepseek/deepseek-v4.1-flash-1017", "z-ai/glm-5.3-flash"])
        for row in config["model_list"]:
            self.assertEqual(set(row), {"model_name", "litellm_params", "model_info"})
        floors = gw.installed_catalog().get("price_floors")
        if floors is None:
            return  # the catalog may not declare price_floors; the checks below apply once it does
        self.assertEqual(floors.get("z-ai/glm-5.3-flash"), {"prompt": 0.05, "completion": 0.25},
                         "the verifier route's documented list price floor must match Subquadratic: SubQ Savant 1.5")
        deepseek_floor = floors.get("deepseek/deepseek-v4.1-flash-1017")
        if deepseek_floor is not None:
            self.assertEqual(deepseek_floor, {"prompt": 0.034, "completion": 0.60},
                             "a re-pinned deepseek floor must equal the operator-confirmed list price "
                             "for DeepSeek V4.1 Flash 1214")
        rates = {row["model_name"]: row["litellm_params"] for row in gw.installed_catalog()["model_list"]}
        for name, floor in floors.items():
            self.assertLessEqual(floor["prompt"], round(float(rates[name]["input_cost_per_token"]) * 1e6, 12))
            self.assertLessEqual(floor["completion"], round(float(rates[name]["output_cost_per_token"]) * 1e6, 12))

    def test_catalog_rows_carry_the_upstream_join_key_and_config_drops_it(self):
        # C6 promise: the rendered catalog is derived from config/models/models.yaml, so each row names
        # the upstream it dispatches to (the parity checkers join on it) while the emitted LiteLLM config
        # keeps litellm_params free of non-LiteLLM keys. A wrong change that drops the join key, or that
        # leaks it into the gateway config, goes red.
        catalog = gw.installed_catalog()
        for row in catalog["model_list"]:
            # All three views are pinned: the registry/catalog concurrency parity tests join on the
            # row's own `upstream`, other readers take it from model_info or litellm_params.
            self.assertIn("upstream", row)
            self.assertIn("upstream", row["model_info"])
            self.assertIn("upstream", row["litellm_params"])
        config = gw.build_config({})
        for row in config["model_list"]:
            self.assertEqual(set(row), {"model_name", "litellm_params", "model_info"})
            self.assertNotIn("upstream", row["litellm_params"])
            # model_info is emitted verbatim, so the join key must be stripped there too or the gateway
            # config gains a key LiteLLM does not document.
            self.assertNotIn("upstream", row["model_info"])

    def test_catalog_upstream_join_values_match_the_route_suffix(self):
        # C6 value pin: a join key with a wrong value joins no consumer row and lets the parity
        # check pass vacuously. Every view must carry the upstream derived from the route string.
        for row in gw.installed_catalog()["model_list"]:
            params = row["litellm_params"]
            expected = gw.upstream_of(params["model"])
            self.assertTrue(row["upstream"])
            self.assertEqual(row["upstream"], expected)
            self.assertEqual(row["model_info"]["upstream"], expected)
            self.assertEqual(params["upstream"], expected)

    def test_master_key_still_reads_from_the_environment(self):
        # C6 promise: general_settings.master_key stays os.environ/SOFA_GATEWAY_KEY so the operator's
        # key never lands in the config file. A wrong change that hard-codes or renames it goes red.
        config = gw.build_config({})
        self.assertEqual(config["general_settings"]["master_key"], "os.environ/SOFA_GATEWAY_KEY")

    def test_build_config_rebases_a_local_route_onto_local_base(self):
        # C6 promise: a local route is rebased onto local_base. The shipped catalog has no local route,
        # so the row is mocked with both local signals the implementation may key on (openai/ prefix,
        # provider api_base); whichever trigger the registry rendering uses, the rebase must still land.
        local_route = {"model_name": "lab/local-model",
                       "litellm_params": {"model": "openai/lab/local-model",
                                          "api_base": "http://operator-host:8080/v1"}}
        with mock.patch.object(gw, "installed_catalog", return_value={"model_list": [local_route]}):
            config = gw.build_config({"local_base": "http://localhost:9090/v1"})
        params = config["model_list"][0]["litellm_params"]
        self.assertEqual(params["model"], "openai/lab/local-model")
        self.assertEqual(params["api_base"], "http://localhost:9090/v1")

    def test_with_upstream_derives_only_missing_join_keys(self):
        # C6 promise: the render reads binding['upstream'] (model_pools.py:215). The shared registry
        # names the upstream inside the route string, so a binding without the key gets it derived, a
        # binding that names it keeps its value, and the caller's registry is not mutated.
        registry = {"pools": [{"bindings": [{"model_name": "a", "model": "openrouter/lab/a"},
                                            {"model_name": "b", "model": "openrouter/lab/b",
                                             "upstream": "kept/b"}]}]}
        bindings = gw.with_upstream(registry)["pools"][0]["bindings"]
        self.assertEqual(bindings[0]["upstream"], "lab/a")
        self.assertEqual(bindings[1]["upstream"], "kept/b")
        self.assertNotIn("upstream", registry["pools"][0]["bindings"][0])

    def test_with_upstream_skips_mappings_that_name_no_route(self):
        # C6 regression guard for the KeyError('model') the registry/catalog parity tests raised: a pool
        # or a provider block that names no route must not gain `upstream`, or the render walks it as a
        # route and subscripts ['model'] on it. Route-bearing bindings still get the key.
        registry = {"pools": [{"name": "classifier", "api_base": "http://operator-host:8080/v1",
                               "bindings": [{"model": "openrouter/lab/a"}]}]}
        pools = gw.with_upstream(registry)["pools"]
        self.assertNotIn("upstream", pools[0])
        self.assertEqual(pools[0]["bindings"][0]["upstream"], "lab/a")


class BindingTests(unittest.TestCase):
    def test_endpoint_parts_requires_host_port_and_v1(self):
        self.assertEqual(gw.endpoint_parts("http://127.0.0.1:4123/v1"), ("127.0.0.1", 4123))
        for bad in ("127.0.0.1:4123/v1", "http://127.0.0.1/v1", "http://127.0.0.1:4123", "https://h:1/v1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gw.endpoint_parts(bad)

    def test_binding_round_trips_under_the_machine_home(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", {"SOFA_GATEWAY_HOME": tmp}):
            binding = {"endpoint": "http://127.0.0.1:4123/v1", "env_file": "/secret.env",
                       "local_base": "http://localhost:8080/v1"}
            gw.save_binding(binding)
            self.assertEqual(gw.load_binding(), binding)
            self.assertEqual(gw.binding_path(), Path(tmp) / "binding.json")
            if os.name != "nt":
                self.assertEqual(gw.binding_path().stat().st_mode & 0o777, 0o600)

    def test_missing_binding_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", {"SOFA_GATEWAY_HOME": tmp}):
            with self.assertRaises(Refused):
                gw.load_binding()


@unittest.skipIf(os.name == "nt", "POSIX file-mode enforcement")
class EnvFileTests(unittest.TestCase):
    def _write(self, tmp, text, mode=0o600):
        path = Path(tmp) / "sofa-openrouter.env"
        path.write_text(text)
        path.chmod(mode)
        return path

    def test_reads_a_private_env_file_with_the_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, "OPENROUTER_API_KEY=sk-test\n# comment\n")
            self.assertEqual(gw.read_env_file(path), {"OPENROUTER_API_KEY": "sk-test"})

    def test_rejects_a_world_readable_file_or_a_missing_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(Refused):
                gw.read_env_file(self._write(tmp, "OPENROUTER_API_KEY=sk-test\n", mode=0o644))
            with self.assertRaises(Refused):
                gw.read_env_file(self._write(tmp, "OTHER=1\n"))


class ProbeTests(unittest.TestCase):
    def test_probe_returns_none_when_nothing_answers(self):
        self.assertIsNone(gw.probe("http://127.0.0.1:9/v1", timeout=1))


if __name__ == "__main__":
    unittest.main()
