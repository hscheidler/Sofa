"""Single-source guard for the scheduler's per-provider concurrency limits.

Written from the documented contract, not from current output:

- `scheduling.concurrency.per_provider` is the runner's per-provider slot
  limit and the installed catalog's `max_parallel_requests` is the ceiling
  the gateway route can actually serve; a profile value above the catalog
  cap claims capacity the route does not have, so the profile value must be
  a positive integer and must stay at or below the catalog cap;
- `per_provider.copilot` stays the documented single slot;
- `validate_profile` keeps validating every concurrency limit as a positive
  integer, and no new `per_provider` key becomes required.

The catalog is read through `gateway_admin.installed_catalog` and the
profile through `profile.load_yaml`, so the loaders stay under guard.
"""

import unittest
from pathlib import Path

from sofa.gateway_admin import installed_catalog
from sofa.profile import load_yaml, load_profile, positive_int

ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = ROOT / "config" / "process" / "process.sofa.yaml"


def per_provider(testcase):
    profile = load_yaml(PROFILE_PATH.read_text(encoding="utf-8"))
    values = profile["scheduling"]["concurrency"]["per_provider"]
    testcase.assertIsInstance(values, dict, "scheduling.concurrency.per_provider missing")
    return values


def catalog_caps(testcase):
    catalog = installed_catalog()
    caps = {}
    for row in catalog["model_list"]:
        cap = row["litellm_params"].get("max_parallel_requests")
        if cap is not None:
            testcase.assertTrue(positive_int(cap),
                                f"catalog route {row['model_name']} cap {cap!r} must be a positive int")
            caps[row["model_name"]] = cap
    testcase.assertTrue(caps, "installed catalog declares no max_parallel_requests cap")
    return caps


class PerProviderSingleSourceTest(unittest.TestCase):

    def test_per_provider_stays_within_catalog_max_parallel_requests(self):
        values = per_provider(self)
        caps = catalog_caps(self)
        for name, value in values.items():
            self.assertTrue(positive_int(value),
                            f"per_provider.{name}={value!r} must be a positive integer")
            self.assertIn(name, caps,
                          f"per_provider.{name} has no installed catalog route to bound it")
            self.assertLessEqual(
                value, caps[name],
                f"per_provider.{name}={value} exceeds the installed catalog cap "
                f"{caps[name]} for {name}")
        self.assertLessEqual(values["strata"], caps["strata"],
                             "per_provider.strata must stay within the strata catalog cap")
        self.assertEqual(values["copilot"], 1, "per_provider.copilot stays the documented single slot")


class ProfileValidationContractTest(unittest.TestCase):

    def test_validate_profile_still_validates_per_provider_as_positive_ints(self):
        profile, _ = load_profile(root=ROOT, name="sofa")
        concurrency = profile["scheduling"]["concurrency"]
        self.assertEqual(sorted(concurrency["per_provider"]), ["copilot", "strata"],
                         "per_provider declares no additional required key")
        for name in ("strata", "copilot"):
            self.assertTrue(positive_int(concurrency["per_provider"][name]),
                            f"per_provider.{name} must stay a positive integer")
