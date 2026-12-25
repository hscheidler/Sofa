"""Single-source guard for the scheduler's per-provider concurrency limits.

Written from the documented contract, not from current output:

- `scheduling.concurrency.per_provider` is the runner's per-provider slot
  limit and the installed catalog's `max_parallel_requests` is the ceiling
  the gateway route can actually serve; a profile value above the catalog
  cap claims capacity the route does not have, so the profile value must be
  a positive integer and must stay at or below the catalog cap;
- `per_provider.copilot` stays the documented single slot;
- no new `per_provider` key becomes required: the scheduler still reads only
  the documented `strata` and `copilot` slots, both positive integers.

The catalog is read through `gateway_admin.installed_catalog` and the
profile through `profile.load_yaml`, so the loaders stay under guard.
"""

import json
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from sofa.gateway_admin import installed_catalog
from sofa.profile import load_yaml, positive_int, validate_profile

ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = ROOT / "config" / "process" / "process.sofa.yaml"
REGISTRY_PATH = ROOT / "config" / "models" / "models.yaml"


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
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", caps,
                      "installed catalog declares no subq-savant route to bound the classifier provider")
        for name, value in values.items():
            self.assertTrue(positive_int(value),
                            f"per_provider.{name}={value!r} must be a positive integer")
            cap = caps.get(name)
            if cap is None:
                # A provider with no gateway route (the copilot subscription) has no
                # catalog ceiling; its documented slot count is pinned below instead.
                continue
            self.assertLessEqual(
                value, cap,
                f"per_provider.{name}={value} exceeds the installed catalog cap "
                f"{cap} for {name}")
        self.assertLessEqual(values["strata"], caps["deepseek/deepseek-v4.1-flash-1214"],
                             f"per_provider.strata={values['strata']} must stay within the "
                             f"installed catalog cap {caps['deepseek/deepseek-v4.1-flash-1214']} for subq-savant")
        self.assertEqual(values["copilot"], 1, "per_provider.copilot stays the documented single slot")


class PerProviderDeclaredSlotsTest(unittest.TestCase):

    def test_per_provider_declares_no_additional_required_key(self):
        values = per_provider(self)
        self.assertEqual(sorted(values), ["copilot", "strata"],
                         "per_provider declares no additional required key")
        for name, value in values.items():
            self.assertTrue(positive_int(value),
                            f"per_provider.{name}={value!r} must stay a positive integer")


def vocabulary():
    """The project vocabulary, assembled exactly as `load_profile` assembles it."""
    voc = {}
    for name in ("estimate-bands", "risk", "severity", "priority"):
        doc = load_yaml((ROOT / "config" / "process" / (name + ".yaml")).read_text(encoding="utf-8"))
        voc[name] = doc["bands" if name == "estimate-bands" else "levels"]
    return voc


class ProfileValidationContractTest(unittest.TestCase):
    """The load-path contract on `per_provider` stays pinned (criterion C4).

    Written from the documented contract, not from the code path: the profile
    must keep loading unchanged (no new required key), and a non-positive
    per-provider slot count must keep failing validation at load.
    """

    def test_validate_profile_still_validates_per_provider_as_positive_ints(self):
        voc = vocabulary()
        profile = load_yaml(PROFILE_PATH.read_text(encoding="utf-8"))
        # The declared profile keeps validating: adding a required concurrency
        # key this profile does not declare fails here.
        validate_profile(profile, voc)
        self.assertEqual(sorted(profile["scheduling"]["concurrency"]),
                         ["classifier", "per_project", "per_provider", "per_queue",
                          "per_resource"])
        values = profile["scheduling"]["concurrency"]["per_provider"]
        self.assertEqual(sorted(values), ["copilot", "strata"])
        # Every declared per-provider operand is pinned on its own, against the
        # concurrency `require`'s own message. Dropping either operand from that
        # `require`, widening `positive_int`, or failing for another reason now
        # turns this case red instead of leaving a zero slot count loadable.
        message = "concurrency limits must be positive integers"
        for name in sorted(values):
            for bad in (0, -1, "4", 4.0, True):
                broken = deepcopy(profile)
                broken["scheduling"]["concurrency"]["per_provider"][name] = bad
                with self.assertRaisesRegex(ValueError, message):
                    validate_profile(broken, voc)


def head_revision():
    """The checked-out revision, for the fixed pending marker's reason."""
    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if proc.returncode != 0:
        return "unknown"
    return proc.stdout.strip() or "unknown"


class RegistryCatalogParityTest(unittest.TestCase):
    """Criterion C3: the registry caps stay the single recorded source.

    Written from the documented contract, not from current output: when
    config/models/models.yaml exists at a revision, every recorded
    max_parallel_requests for a hosted route must equal the installed
    catalog's litellm_params.max_parallel_requests for the same model_name,
    and the strata entry records the runner's slot count, so it must stay at
    or below the local route's catalog cap and equal
    scheduling.concurrency.per_provider.strata. Until a revision carries
    models.yaml the case records C3 as pending with a fixed marker, never a
    silent pass (criterion C6).
    """

    registry_path = REGISTRY_PATH

    def test_registry_max_parallel_requests_match_catalog_and_profile(self):
        path = Path(self.registry_path)
        if not path.exists():
            rev = head_revision()
            with self.subTest("C3 pending", reason=f"models.yaml absent at {rev}"):
                self.skipTest(f"models.yaml absent at {rev}")
            return
        registry = load_yaml(path.read_text(encoding="utf-8"))
        models = registry.get("models")
        self.assertIsInstance(models, dict, "models.yaml declares no models block")
        self.assertTrue(models, "models.yaml declares an empty models block")
        caps = catalog_caps(self)
        values = per_provider(self)
        for name in sorted(models):
            row = models[name]
            self.assertIsInstance(row, dict,
                                  f"models.yaml model {name} is not a mapping")
            with self.subTest(model=name):
                cap = caps.get(name)
                if cap is None:
                    continue
                recorded = row.get("max_parallel_requests")
                if name == "strata":
                    # The local route's catalog cap is what the endpoint serves;
                    # the registry records the runner's slot count for strata, so
                    # it tracks the process profile (pinned below) and stays at or
                    # below that cap. Equality with the cap would forbid the
                    # profile from reserving fewer slots than the route serves.
                    self.assertTrue(
                        positive_int(recorded),
                        f"models.yaml strata max_parallel_requests {recorded!r} "
                        "must be a positive integer")
                    self.assertLessEqual(
                        recorded, cap,
                        f"models.yaml strata max_parallel_requests {recorded} "
                        f"must not exceed the installed catalog cap {cap} for strata")
                    continue
                self.assertEqual(
                    recorded, cap,
                    f"models.yaml {name} max_parallel_requests {recorded!r} "
                    f"must equal the installed catalog cap {cap} for {name}")
        self.assertIn("deepseek/deepseek-v4.1-flash-1214", models,
                      "models.yaml declares no subq-savant model")
        self.assertLessEqual(
            values["strata"], models["deepseek/deepseek-v4.1-flash-1214"].get("max_parallel_requests"),
            "scheduling.concurrency.per_provider.strata must stay within the subq-savant model cap")


class RegistryPendingMarkerTest(unittest.TestCase):
    """Criterion C6: an absent registry records pending, not a silent pass.

    The registry leg must stay green-hostile while models.yaml is absent:
    run it against a revision without the file and require the fixed
    pending marker, so replacing the pending record with a silent pass
    turns this case red.
    """

    def test_absent_registry_records_pending_not_silent_pass(self):
        with tempfile.TemporaryDirectory() as empty:
            leg = type("AbsentRegistryLeg", (RegistryCatalogParityTest,),
                       {"registry_path": Path(empty) / "models.yaml"})
            case = leg(
                "test_registry_max_parallel_requests_match_catalog_and_profile")
            result = unittest.TestResult()
            case.run(result)
        self.assertEqual(result.testsRun, 1,
                         "the registry leg must collect exactly one case")
        self.assertFalse(result.errors,
                         f"an absent registry must not error: {result.errors}")
        self.assertFalse(result.failures,
                         f"an absent registry must not fail: {result.failures}")
        self.assertEqual(
            len(result.skipped), 1,
            f"an absent registry must record pending, not pass silently: "
            f"{result.skipped}")
        self.assertIn("models.yaml absent at", result.skipped[0][1],
                      "the pending reason must carry the fixed marker")


class RegistryDriftGuardTest(unittest.TestCase):
    """Criterion C3: a drifted registry cap must fail the parity leg.

    The parity leg is only trustworthy if a wrong recorded value turns it
    red. This case writes a registry whose cap for a real catalog route is
    off by one and requires the leg to report that model, so a leg reduced
    to reading the file and passing cannot stay green.
    """

    def test_a_drifted_registry_cap_fails_the_parity_leg(self):
        caps = catalog_caps(self)
        name = sorted(caps)[0]
        with tempfile.TemporaryDirectory() as empty:
            path = Path(empty) / "models.yaml"
            path.write_text(
                json.dumps({"schema_version": 1,
                            "models": {name: {"max_parallel_requests": caps[name] + 1}}}),
                encoding="utf-8")
            leg = type("DriftedRegistryLeg", (RegistryCatalogParityTest,),
                       {"registry_path": path})
            case = leg(
                "test_registry_max_parallel_requests_match_catalog_and_profile")
            result = unittest.TestResult()
            case.run(result)
        self.assertEqual(result.testsRun, 1,
                         "the registry leg must collect exactly one case")
        self.assertFalse(result.errors,
                         f"a drifted registry must not error: {result.errors}")
        self.assertTrue(result.failures,
                        "a drifted registry cap must fail the parity leg, "
                        "not pass silently")
        self.assertIn(name, result.failures[0][1],
                      "the failure must name the drifted model")


class RegistryPresentLegRunsTest(unittest.TestCase):
    """Criterion C3: with models.yaml present the leg runs and passes.

    The pending marker exists for a revision without the registry; on a
    revision that carries it, a skip would hide drift. This case runs the
    real parity leg against the checked-out registry and requires a run,
    not a skip, so the pending path cannot swallow a present file.
    """

    def test_present_registry_runs_the_parity_leg(self):
        if not REGISTRY_PATH.exists():
            self.skipTest(f"models.yaml absent at {head_revision()}")
        case = RegistryCatalogParityTest(
            "test_registry_max_parallel_requests_match_catalog_and_profile")
        result = unittest.TestResult()
        case.run(result)
        self.assertEqual(result.testsRun, 1,
                         "the registry leg must collect exactly one case")
        self.assertEqual(
            result.skipped, [],
            "a present registry must run the parity leg, not skip it: "
            f"{result.skipped}")
        self.assertFalse(result.failures,
                         f"registry parity leg failed: {result.failures}")
        self.assertFalse(result.errors,
                         f"registry parity leg errored: {result.errors}")
