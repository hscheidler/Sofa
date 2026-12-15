"""Guards for the model-pool derivations the seam documents.

Companion to tests/sofa/test_model_pools.py (protected, unedited): that file
pins load/validate/resolve; this one executes providers, local_ids, upstream
and litellm_catalog, and pins the refusals those functions rely on. A bad
registry must fail with config/models/models.yaml named, not at the first
metered request.
"""

import pathlib
import tempfile
import unittest

import sofa.model_pools as model_pools

REGISTRY = (
    pathlib.Path(__file__).resolve().parents[2]
    / "config" / "models" / "models.yaml"
)
DEEPSEEK_ID = "deepseek/deepseek-v4.1-flash-1017"
STRATA_ID = "strata"
ERROR_NEEDLE = "config/models/models.yaml"


def load_doc():
    return model_pools.load(REGISTRY)


class ProvidersTests(unittest.TestCase):
    """The provider derivations resolve against the shipped registry."""

    def test_providers_returns_the_declared_tables(self):
        table = model_pools.providers(load_doc())
        self.assertEqual(set(table), {"strata", "openrouter"})
        self.assertEqual(table["strata"]["kind"], "local")
        self.assertEqual(table["openrouter"]["kind"], "hosted")

    def test_local_ids_lists_local_models_in_registry_order(self):
        self.assertEqual(model_pools.local_ids(load_doc()), [STRATA_ID])

    def test_upstream_maps_every_declared_model(self):
        doc = load_doc()
        mapping = model_pools.upstream(doc)
        self.assertEqual(set(mapping), set(doc["models"]))
        for model_id, name in mapping.items():
            self.assertIsInstance(name, str, model_id)
            self.assertTrue(name, model_id)
        self.assertEqual(mapping[DEEPSEEK_ID], doc["models"][DEEPSEEK_ID]["upstream"])


class ResolveDefaultsTests(unittest.TestCase):
    def test_a_local_default_reports_unpinned_values_as_none(self):
        record = model_pools.resolve(load_doc(), "classification")
        self.assertEqual(record["model"], STRATA_ID)
        for key in (
            "base",
            "key_ref",
            "input_rate",
            "output_rate",
            "max_price",
            "context_tokens",
        ):
            self.assertTrue(
                record[key] is None, f"{key} unpinned, got {record[key]!r}"
            )


class LitellmCatalogTests(unittest.TestCase):
    """The catalog carries a reference, never a secret, and no guessed base."""

    def test_hosted_binding_carries_endpoint_and_env_reference(self):
        doc = load_doc()
        binding = model_pools.resolve(doc, "classification", DEEPSEEK_ID)
        entry = model_pools.litellm_catalog(binding)
        params = entry["litellm_params"]
        self.assertEqual(entry["model_name"], DEEPSEEK_ID)
        self.assertEqual(params["model"], binding["upstream"])
        self.assertEqual(params["api_base"], "https://openrouter.ai/api/v1")
        self.assertEqual(params["api_key"], "os.environ/OPENROUTER_API_KEY")

    def test_local_binding_omits_endpoint_and_key(self):
        params = model_pools.litellm_catalog(
            model_pools.resolve(load_doc(), "classification")
        )["litellm_params"]
        self.assertNotIn("api_base", params)
        self.assertNotIn("api_key", params)

    def test_a_key_ref_outside_the_scheme_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            model_pools.litellm_catalog(
                {"model": STRATA_ID, "upstream": STRATA_ID, "key_ref": "OPENROUTER_API_KEY"}
            )
        self.assertIn(ERROR_NEEDLE, str(caught.exception))


class RegistryRefusalTests(unittest.TestCase):
    """Every documented refusal names config/models/models.yaml."""

    def assert_refused(self, doc):
        with self.assertRaises(ValueError) as caught:
            model_pools.validate(doc)
        self.assertIn(ERROR_NEEDLE, str(caught.exception))

    def test_undeclared_pool_member_is_refused(self):
        doc = load_doc()
        doc["pools"]["classification"].append("no-such-model")
        self.assert_refused(doc)

    def test_non_string_pool_member_is_refused(self):
        doc = load_doc()
        doc["pools"]["classification"].append(["strata"])
        self.assert_refused(doc)

    def test_unknown_model_provider_is_refused(self):
        doc = load_doc()
        doc["models"][DEEPSEEK_ID]["provider"] = "no-such-provider"
        self.assert_refused(doc)

    def test_empty_upstream_is_refused(self):
        doc = load_doc()
        doc["models"][DEEPSEEK_ID]["upstream"] = ""
        self.assert_refused(doc)

    def test_non_numeric_rate_is_refused(self):
        doc = load_doc()
        doc["models"][DEEPSEEK_ID]["input_rate"] = "cheap"
        self.assert_refused(doc)

    def test_bool_parallel_requests_is_refused(self):
        doc = load_doc()
        doc["models"][DEEPSEEK_ID]["max_parallel_requests"] = True
        self.assert_refused(doc)

    def test_non_mapping_provider_is_refused(self):
        doc = load_doc()
        doc["providers"]["strata"] = None
        self.assert_refused(doc)

    def test_unknown_provider_kind_is_refused(self):
        doc = load_doc()
        doc["providers"]["openrouter"]["kind"] = "hsted"
        self.assert_refused(doc)

    def test_hosted_provider_without_base_url_is_refused(self):
        doc = load_doc()
        doc["providers"]["openrouter"]["base_url"] = None
        self.assert_refused(doc)

    def test_hosted_provider_with_bare_key_ref_is_refused(self):
        doc = load_doc()
        doc["providers"]["openrouter"]["key_ref"] = "OPENROUTER_API_KEY"
        self.assert_refused(doc)

    def test_local_provider_with_a_key_ref_is_refused(self):
        doc = load_doc()
        doc["providers"]["strata"]["key_ref"] = "env:STRATA_KEY"
        self.assert_refused(doc)


class LoadRefusalTests(unittest.TestCase):
    def test_malformed_yaml_names_the_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = pathlib.Path(tmp) / "models.yaml"
            bad.write_text("providers: [\n", encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                model_pools.load(bad)
        self.assertIn(ERROR_NEEDLE, str(caught.exception))
