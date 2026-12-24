"""Protected guards for the model-pool registry seam.

These cases are the regression sensors for the model-pool seam task. They
pin the done criteria C1-C3 before the seam exists: they are red today
(seam and registry absent) and the implementing step must make them green
without editing them. They belong to the protected set verify-done audits.
"""

import pathlib
import unittest

import sofa.model_pools as model_pools

REGISTRY = (
    pathlib.Path(__file__).resolve().parents[2]
    / "config" / "models" / "models.yaml"
)
DEEPSEEK_ID = "deepseek/deepseek-v4.1-flash-1214"
MISTRAL_ID = "mistralai/mistral-5-flash"
REQUIRED_POOLS = ("classification", "decision", "implementation", "verification")
ERROR_NEEDLE = "config/models/models.yaml"


class SeamSurfaceTests(unittest.TestCase):
    """C1: the module exposes the documented provider-derivation functions."""

    def test_the_seam_exposes_the_documented_functions(self):
        for name in (
            "load",
            "validate",
            "providers",
            "local_ids",
            "upstream",
            "resolve",
            "litellm_catalog",
        ):
            with self.subTest(function=name):
                self.assertTrue(callable(getattr(model_pools, name, None)), name)


class RegistryDocumentTests(unittest.TestCase):
    """C2: the shipped registry document satisfies the documented rules."""

    def test_the_shipped_registry_validates(self):
        doc = model_pools.load(REGISTRY)
        model_pools.validate(doc)  # the shipped document must validate
        self.assertEqual(set(doc["pools"]), set(REQUIRED_POOLS))
        for pool, members in doc["pools"].items():
            self.assertTrue(members, f"pool {pool} is empty")
            for member in members:
                self.assertIn(member, doc["models"], f"{pool}: {member}")
        for model_id, model in doc["models"].items():
            self.assertIn(model["provider"], doc["providers"], model_id)
        # a document that loses a pool must fail validation
        broken = model_pools.load(REGISTRY)
        broken["pools"].pop("verification")
        with self.assertRaises(ValueError):
            model_pools.validate(broken)


class TwoProvidersOnePoolTests(unittest.TestCase):
    """C3: a local+hosted pool resolves members, defaults and errors."""

    @classmethod
    def setUpClass(cls):
        cls.doc = model_pools.load(REGISTRY)
        cls.classification = cls.doc["pools"]["classification"]

    def test_two_providers_one_pool(self):
        doc = self.doc
        self.assertIn(DEEPSEEK_ID, self.classification)
        self.assertIn(MISTRAL_ID, doc["pools"]["verification"])
        # the hosted member resolves through its declared provider
        record = model_pools.resolve(doc, "verification", MISTRAL_ID)
        provider = doc["models"][MISTRAL_ID]["provider"]
        self.assertEqual(provider, "openrouter")
        self.assertEqual(record["provider"], provider)
        self.assertEqual(record["base"], doc["providers"][provider]["base_url"])
        self.assertTrue(record["upstream"], record)
        # no member returns the pool default (first member)
        first = self.classification[0]
        self.assertEqual(
            model_pools.resolve(doc, "classification"),
            model_pools.resolve(doc, "classification", first),
        )
        # unknown pool and unknown member name the registry document
        with self.assertRaises(ValueError) as pool_error:
            model_pools.resolve(doc, "no-such-pool")
        self.assertIn(ERROR_NEEDLE, str(pool_error.exception))
        with self.assertRaises(ValueError) as member_error:
            model_pools.resolve(doc, "classification", "no-such-member")
        self.assertIn(ERROR_NEEDLE, str(member_error.exception))
