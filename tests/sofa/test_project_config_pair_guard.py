"""Reproduction sensor for the answered ledger/operator-binding pair at `sofa init`.

One answered soft/hard pair sizes the fresh ledger and records the operator
binding, so the two cannot disagree: a ledger without its binding is refused
before any write, the binding-without-ledger refusal keeps its reviewed text,
the carried pair still reaches the prompts on a rerun, and a fresh init sizes
the ledger from the answered amounts. The pair-guard cases below pin which
refusal fires for each ledger/binding pair, so an over-broad edit to one
branch cannot silence the other.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Ledger

from sofa import project_config

SOFT, HARD = 25.0, 50.0
BASE = "http://127.0.0.1:9/v1"
MODEL = "test-model"
TIMING = {MODEL: {"timeout": 120, "final_answer_reserve_seconds": 20}}
CARRIED = {"base": BASE,
           "pools": {"implementation": [MODEL], "verification": [MODEL],
                     "classification": [MODEL], "decision": [MODEL]},
           "soft_limit_usd": 10.0, "hard_limit_usd": 99.0, "timeout": 77}


class InitializeConfigLedgerBindingPairTest(unittest.TestCase):
    ANSWERS = (("static model", BASE), ("model number", "1"),
               ("decision owner", "operator"), ("Step timeout", "120"),
               ("final answer", "20"), ("Soft budget", "25"),
               ("Hard budget", "50"), ("Save these settings", "yes"))

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        tmp = Path(holder.name)
        self.repo = tmp / "repo"
        self.folder = self.repo / ".sofa"
        self.folder.mkdir(parents=True)
        workflows = tmp / "workflows"
        models = tmp / "models"
        workflows.mkdir()
        models.mkdir()
        (workflows / "chufu-intake.json").write_text("{}\n")
        (models / "planner-timing.json").write_text(json.dumps(TIMING))
        self.seen_prompts = []
        patches = [
            mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(tmp / "state")}),
            mock.patch.object(project_config, "WORKFLOWS", workflows),
            mock.patch.object(project_config, "MODELS", models),
            mock.patch.object(project_config.shutil, "which",
                              return_value="/usr/bin/opencode"),
            mock.patch("sofa.profile.load_profile"),
            mock.patch.object(project_config, "model_inventory",
                              return_value={MODEL: {"id": MODEL}}),
            mock.patch.object(project_config, "prompt", self._prompt),
            # The carried pair is derived from pools through project_config.bound_models, and a pool
            # naming an alias the registry no longer lists is refused (c10-stale-binding-refused), so a
            # carried binding must name an alias this fixture's registry lists.
            mock.patch.object(project_config, "registry_aliases", return_value={MODEL}),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.private = project_config.state_dir(self.repo)
        self.private.mkdir(parents=True)
        self.db = project_config.ledger_path(self.repo)
        self.operator = self.private / "operator.json"
        self.project_json = self.folder / "project.json"

    def _prompt(self, label, default):
        self.seen_prompts.append((label, default))
        for needle, answer in self.ANSWERS:
            if needle in label:
                return answer
        raise AssertionError(f"unexpected prompt: {label}")

    def _run(self):
        return project_config.initialize_config(self.repo, "chufu")

    def test_refuses_ledger_without_operator_binding(self):
        Ledger.create(self.db, SOFT, HARD)
        before = self.db.read_bytes()
        with self.assertRaises(ValueError) as caught:
            self._run()
        message = str(caught.exception)
        self.assertIn("ledger exists but operator binding is missing", message)
        self.assertIn(str(self.db), message)
        self.assertIn("rerun sofa init", message)
        self.assertFalse(self.operator.exists())
        self.assertFalse(self.project_json.exists())
        self.assertEqual(self.db.read_bytes(), before)

    def test_existing_refusal_text_and_carried_pair_are_pinned(self):
        self.operator.write_text(json.dumps(CARRIED))
        with self.assertRaises(ValueError) as caught:
            self._run()
        self.assertEqual(
            str(caught.exception),
            "operator binding exists but ledger is missing; restore it before running")
        self.assertFalse(self.db.exists())
        defaults = dict(self.seen_prompts)
        self.assertEqual(defaults["Step timeout in seconds"], 77)
        self.assertEqual(defaults["Soft budget limit in USD (warn when exceeded)"],
                         10.0)
        self.assertEqual(defaults["Hard budget limit in USD (stop before spend)"],
                         99.0)

    def test_fresh_init_creates_ledger_sized_from_the_answered_pair(self):
        self.assertEqual(self.db, self.repo / ".sofa" / "ledger.db")
        with mock.patch("diwan.Ledger.create") as create:
            path = self._run()
        create.assert_called_once_with(self.db, SOFT, HARD)
        self.assertEqual(path, self.project_json)
        self.assertTrue(self.operator.is_file())
        self.assertTrue(self.project_json.is_file())


class GuardTests(InitializeConfigLedgerBindingPairTest):
    """c1/c2/c3 pair-guard cases: which refusal fires for each ledger/binding pair.

    c1-both-present-rerun-succeeds: both present completes and leaves the pool
    untouched. c2-binding-absent-ledger-present-succeeds: the binding-side refusal
    (src/sofa/project_config.py:516-518) must not fire when the binding is absent;
    the ledger-side mirror refusal (src/sofa/project_config.py:523-526) is what
    fires, per the reviewed pair contract this module pins.
    c3-ledger-missing-binding-present-refuses: the reviewed refusal text for a
    binding without a ledger.
    """

    def test_both_present_init_completes(self):
        """c1-both-present-rerun-succeeds: with the ledger and the operator binding
        both present, a rerun completes: initialize_config returns the project.json
        path, both files exist afterwards and the existing pool is left untouched;
        neither pair refusal fires."""
        Ledger.create(self.db, SOFT, HARD)
        self.operator.write_text(json.dumps(CARRIED))
        before = self.db.read_bytes()
        path = self._run()
        self.assertEqual(path, self.project_json)
        self.assertTrue(self.operator.is_file())
        self.assertTrue(self.project_json.is_file())
        self.assertEqual(self.db.read_bytes(), before)

    def test_ledger_present_without_binding_completes(self):
        """c2-binding-absent-ledger-present-succeeds: with the ledger present and no
        operator binding, the binding-side refusal (src/sofa/project_config.py:516-518)
        must not fire; the ledger-side mirror refusal does, naming the ledger file and
        the rerun way out, and neither a binding nor project.json is written."""
        Ledger.create(self.db, SOFT, HARD)
        before = self.db.read_bytes()
        with self.assertRaises(ValueError) as caught:
            self._run()
        message = str(caught.exception)
        self.assertNotIn("operator binding exists but ledger is missing", message)
        self.assertIn("ledger exists but operator binding is missing", message)
        self.assertIn(str(self.db), message)
        self.assertIn("rerun sofa init", message)
        self.assertFalse(self.operator.exists())
        self.assertFalse(self.project_json.exists())
        self.assertEqual(self.db.read_bytes(), before)

    def test_ledger_missing_with_binding_refuses(self):
        """c3-ledger-missing-binding-present-refuses: with the operator binding
        present and the ledger missing, init refuses before any write with the
        reviewed text (src/sofa/project_config.py:516-518)."""
        self.operator.write_text(json.dumps(CARRIED))
        with self.assertRaises(ValueError) as caught:
            self._run()
        self.assertEqual(
            str(caught.exception),
            "operator binding exists but ledger is missing; restore it before running")
        self.assertFalse(self.db.exists())
        self.assertFalse(self.project_json.exists())


class PoolsBindingAcceptance(InitializeConfigLedgerBindingPairTest):
    """Acceptance cases for the pools binding (sofa-170cdd330137f5a4eb48602c9d47877d, C10).

    The binding `sofa init` writes names pools - implementation, verification,
    classification and decision, member ids or null - and no longer carries the
    model/verifier_model/classifier_model alias keys; an empty pool is refused
    naming the registry file; a stale alias binding is refused with the rerun
    way out. These cases fail until the change lands; they are the sensors the
    implementation step is measured against.
    """

    def test_operator_json_names_pools_and_drops_alias_keys(self):
        """c10-pools-written: the fresh-init binding carries pools with all four
        roles (member ids or null) and no model/verifier_model/classifier_model
        alias keys, and the answered pair still sizes the ledger."""
        with mock.patch("diwan.Ledger.create") as create:
            self._run()
        create.assert_called_once_with(self.db, SOFT, HARD)
        binding = json.loads(self.operator.read_text())
        pools = binding["pools"]
        for role in ("implementation", "verification", "classification", "decision"):
            self.assertIn(role, pools)
            members = pools[role]
            self.assertTrue(
                members is None
                or (isinstance(members, list) and all(isinstance(m, str) for m in members)),
                f"pools.{role} must be null or a list of member ids")
        for alias_key in ("model", "verifier_model", "classifier_model"):
            self.assertNotIn(alias_key, binding)

    def test_empty_pool_is_refused_naming_the_registry_file(self):
        """c10-empty-pool-refused: an empty pool is refused with
        `config/models/models.yaml: pools.<name> is empty`."""
        with self.assertRaises(ValueError) as caught:
            project_config.project_models(self.repo, {
                "planner": "strata",
                "pools": {"classification": ["strata"], "verification": ["z-ai/glm-5.3-flash"],
                          "implementation": ["deepseek/deepseek-v4.1-flash-1017"], "decision": []},
            })
        self.assertIn("config/models/models.yaml: pools.decision is empty", str(caught.exception))

    def test_stale_alias_binding_is_refused_with_rerun_init(self):
        """c10-stale-binding-refused: a previous operator.json whose pools name
        an alias the registry no longer lists is refused before any write with
        the rerun way out."""
        Ledger.create(self.db, SOFT, HARD)
        self.operator.write_text(json.dumps(dict(
            CARRIED, pools={"implementation": [MODEL], "verification": ["retired-alias"],
                            "classification": [MODEL], "decision": [MODEL]})))
        before = self.db.read_bytes()
        with self.assertRaises(ValueError) as caught:
            self._run()
        self.assertIn("rerun sofa init", str(caught.exception))
        self.assertFalse(self.project_json.exists())
        self.assertEqual(self.db.read_bytes(), before)

    def test_single_model_branch_writes_verification_null(self):
        """c10-pools-written (single-model branch): the binding `sofa init` writes
        for a local deployment names `verification` null and fills the other three
        roles with the chosen alias, so a reader reports the verifier unbound
        instead of naming the implementer twice."""
        self._run()
        pools = json.loads(self.operator.read_text())["pools"]
        self.assertIsNone(pools["verification"])
        for role in ("implementation", "classification", "decision"):
            self.assertEqual(pools[role], [MODEL])

    def test_registry_absent_selection_refused_before_any_write(self):
        """c10-stale-binding-refused (accept side): an empty alias set comes from a
        failed read, so the refusal names the unreadable registry and its repair,
        not an alias the file never listed, before any write lands."""
        with mock.patch.object(project_config, "registry_aliases", return_value=set()), \
                mock.patch.object(project_config, "registry_degraded", return_value=True):
            with self.assertRaises(ValueError) as caught:
                self._run()
        message = str(caught.exception)
        self.assertIn("config/models/models.yaml could not be read; no alias can be checked", message)
        self.assertIn("pools.implementation: " + MODEL, message)
        self.assertIn("restore config/models/models.yaml", message)
        self.assertIn("rerun sofa init", message)
        self.assertNotIn("does not list", message)
        self.assertFalse(self.operator.exists())
        self.assertFalse(self.project_json.exists())
        self.assertFalse(self.db.exists())


class SelectionRefusalAttribution(unittest.TestCase):
    """The selection refusal names a degraded read, never an unlisted alias."""

    def test_catalog_fallback_omitting_member_names_the_read_failure(self):
        with mock.patch.object(project_config, "registry_degraded", return_value=True):
            with self.assertRaises(ValueError) as caught:
                project_config._refuse_unregistered_member(
                    "implementation", MODEL, {"catalog-alias"}, strict=True)
        message = str(caught.exception)
        self.assertIn("config/models/models.yaml could not be read, so pool membership cannot be checked", message)
        self.assertIn("pools.implementation: " + MODEL, message)
        self.assertIn("restore config/models/models.yaml", message)
        self.assertNotIn("choose a registered alias", message)

    def test_readable_registry_omitting_member_keeps_the_choice_text(self):
        with mock.patch.object(project_config, "registry_degraded", return_value=False):
            with self.assertRaises(ValueError) as caught:
                project_config._refuse_unregistered_member(
                    "implementation", MODEL, {"catalog-alias"}, strict=True)
        message = str(caught.exception)
        self.assertIn("does not list " + MODEL, message)
        self.assertIn("choose a registered alias", message)


class LegacyBindingCarry(InitializeConfigLedgerBindingPairTest):
    """A pre-pools operator.json still carries its answered defaults into a rerun.

    The base revision wrote model/verifier_model/classifier_model and no pools block. Reading only
    pools re-prompts with planner-timing defaults and drops the operator's own answers without a word.
    """

    def test_legacy_alias_binding_still_carries_its_defaults(self):
        self.operator.write_text(json.dumps({"base": BASE, "model": MODEL, "soft_limit_usd": 10.0,
                                             "hard_limit_usd": 99.0, "timeout": 77}))
        with self.assertRaises(ValueError):
            self._run()
        defaults = dict(self.seen_prompts)
        self.assertEqual(defaults["Step timeout in seconds"], 77)
        self.assertEqual(defaults["Soft budget limit in USD (warn when exceeded)"], 10.0)
        self.assertEqual(defaults["Hard budget limit in USD (stop before spend)"], 99.0)


class BoundModelsOrder(unittest.TestCase):
    def test_first_pool_member_is_the_active_alias(self):
        binding = {"pools": {"implementation": [MODEL, "second-alias"],
                             "verification": None, "classification": [MODEL],
                             "decision": [MODEL, "second-alias"]}}
        derived = project_config.bound_models(binding)
        self.assertEqual(derived["model"], MODEL)
        self.assertIsNone(derived["verifier_model"])
        self.assertEqual(derived["classifier_model"], MODEL)


class RegistrySourcing(unittest.TestCase):
    """The real registry readers, not a mock of them (no other case runs their bodies)."""

    def test_registry_aliases_prefer_the_registry_then_degrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "models.yaml").write_text("schema_version: 1\nmodels:\n  only-registry:\n    provider: strata\n")
            with mock.patch.object(project_config, "MODELS", folder):
                self.assertEqual(project_config.registry_aliases(), {"only-registry"})
            (folder / "models.yaml").unlink()
            with mock.patch.object(project_config, "MODELS", folder), \
                    mock.patch.object(project_config, "gateway_rows",
                                      return_value=[{"model_name": "catalog-alias"}]):
                self.assertEqual(project_config.registry_aliases(), {"catalog-alias"})

    def test_registry_rates_win_over_the_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "models.yaml").write_text(
                "models:\n  alias-a:\n    input_rate: 1.0\n    output_rate: 2.0\n")
            with mock.patch.object(project_config, "MODELS", folder), \
                    mock.patch.object(project_config, "openrouter_rates",
                                      return_value={"alias-a": (9.0, 9.0), "alias-b": (3.0, 4.0)}):
                self.assertEqual(project_config.registry_rates(),
                                 {"alias-a": (1.0, 2.0), "alias-b": (3.0, 4.0)})

    def test_both_registry_and_catalog_unreadable_fails_closed(self):
        """A registry read and a catalog read that both fail yield the empty set,
        which the stale check turns into a refusal: an unreadable registry is never
        read as 'no member is stale'."""
        missing = OSError("missing")
        with mock.patch.object(project_config, "registry_document", side_effect=missing), \
                mock.patch.object(project_config, "gateway_rows", side_effect=missing):
            self.assertEqual(project_config.registry_aliases(), set())
            with self.assertRaises(ValueError) as caught:
                project_config._refuse_stale_binding(
                    {"pools": {"implementation": ["retired-alias"]}}, Path("/state/operator.json"))
        self.assertIn("retired-alias", str(caught.exception))
        self.assertIn("rerun sofa init", str(caught.exception))


class RegistryRateInWrittenBinding(unittest.TestCase):
    """The rate `sofa init` writes is the registry entry's, not the catalog map's.

    The catalog map is patched to a different value for the same alias, so a
    regression to catalog-only sourcing changes the written number instead of
    passing the `> 0` threshold the profile-side cases check.
    """

    def test_written_rate_is_the_registry_entry_rate(self):
        gateway = "http://127.0.0.1:4123/v1"
        implementer, verifier, classifier = "reg/impl", "reg/ver", "reg/cls"
        answers = {"Operator gateway base": gateway,
                   "Implementer model": implementer,
                   "Verifier model": verifier,
                   "Local classifier model": classifier,
                   "Human decision owner": "owner",
                   "Step timeout": "120",
                   "final answer": "20",
                   "Soft budget": "20",
                   "Hard budget": "25",
                   "Save these settings": "yes"}
        registry = {"models": {implementer: {"input_rate": 0.000001, "output_rate": 0.000002},
                               verifier: {"input_rate": 0.000003, "output_rate": 0.000004},
                               classifier: {"input_rate": 0.0, "output_rate": 0.0}}}
        inventory = {name: {"id": name} for name in (implementer, verifier, classifier)}

        def answer(label, default):
            for needle, value in answers.items():
                if needle in label:
                    return value
            raise AssertionError(f"unexpected prompt: {label}")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()
            workflows, models = root / "workflows", root / "models"
            workflows.mkdir()
            models.mkdir()
            (workflows / "sofa-native.json").write_text("{}\n")
            (models / "planner-timing.json").write_text("{}\n")
            with mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(home / "state")}), \
                    mock.patch.object(project_config, "WORKFLOWS", workflows), \
                    mock.patch.object(project_config, "MODELS", models), \
                    mock.patch.object(project_config.shutil, "which", return_value="/usr/bin/opencode"), \
                    mock.patch("sofa.profile.load_profile"), \
                    mock.patch.object(project_config, "model_inventory", return_value=inventory), \
                    mock.patch.object(project_config, "registry_document", return_value=registry), \
                    mock.patch.object(project_config, "registry_aliases", return_value=set(inventory)), \
                    mock.patch.object(project_config, "gateway_rows",
                                      return_value=[{"model_name": n} for n in inventory]), \
                    mock.patch.object(project_config, "openrouter_rates",
                                      return_value={implementer: (9.0, 9.0), verifier: (9.0, 9.0)}), \
                    mock.patch.object(project_config, "prompt", side_effect=answer):
                project_config.initialize_config(repo, "sofa")
            operator, = (home / "state").glob("sofa/projects/*/operator.json")
            written = json.loads(operator.read_text())
        self.assertEqual((written["input_usd_per_token"], written["output_usd_per_token"]),
                         (0.000001, 0.000002))
        self.assertNotEqual(written["input_usd_per_token"], 9.0)


class PoolLocalModelsSeam(unittest.TestCase):
    """Executed seam check for the chufu delivery-freeze input (C10 touchpoint)."""

    def test_registry_local_ids_are_the_freeze_input(self):
        from sofa import chufu
        with mock.patch.object(chufu, "registry_document", return_value={"models": {}}) as doc, \
                mock.patch.object(chufu.model_pools, "local_ids", return_value=["strata"]) as ids:
            self.assertEqual(chufu.pool_local_models(), ["strata"])
        doc.assert_called_once_with()
        ids.assert_called_once_with({"models": {}})

    def test_unreadable_registry_degrades_to_none(self):
        from sofa import chufu
        with mock.patch.object(chufu, "registry_document", side_effect=OSError("missing")):
            self.assertIsNone(chufu.pool_local_models())


class PlannerProvidersSeam(unittest.TestCase):
    """Executed seam check for the controller health provider map (C10 touchpoint)."""

    def test_registered_providers_come_from_the_model_registry(self):
        from sofa import controller
        declared = {"openrouter": ["a"], "strata": ["strata"]}
        with mock.patch.object(controller, "registry_document", return_value={"models": {}}) as doc, \
                mock.patch.object(controller.model_pools, "providers", return_value=declared):
            self.assertEqual(controller.planner_providers(), declared)
        doc.assert_called_once_with()

    def test_unreadable_registry_reports_no_map_instead_of_raising(self):
        from sofa import controller
        with mock.patch.object(controller, "registry_document", side_effect=ValueError("bad")), \
                mock.patch.object(controller, "activity"):
            self.assertEqual(controller.planner_providers(), {})


class TouchpointSourcePins(unittest.TestCase):
    """Source pins for the two touchpoints outside project_config.py (C10).

    controller.py builds the planner health's registered providers from
    model_pools.providers(doc), not the gateway strata row, and chufu.py gives
    freeze_delivery model_pools.local_ids(doc) instead of the single implementer
    alias. No behavior harness for either layer is collectable from this task's
    permitted test file, so these pins detect the pattern, not the call.
    """

    def test_controller_reports_registered_providers_from_model_pools(self):
        import sofa.controller as controller
        source = Path(controller.__file__).read_text()
        self.assertIn("model_pools.providers", source)
        self.assertNotIn('gateway_providers().get("strata")', source)

    def test_chufu_freezes_delivery_with_pool_local_models(self):
        import sofa.chufu as chufu
        source = Path(chufu.__file__).read_text()
        self.assertIn("model_pools.local_ids", source)
        self.assertNotIn("local_models=[a.implementer]", source)


class LocalBranchStaleCheck(unittest.TestCase):
    """The rerun stale check mirrors the write-side local-branch rule (c10)."""

    def _binding(self, verification):
        return {"base": "http://127.0.0.1:8080/v1",
                "pools": {"implementation": ["local-alias"], "verification": verification,
                          "classification": ["local-alias"], "decision": ["local-alias"]}}

    def test_single_model_binding_passes_when_registry_omits_the_served_alias(self):
        binding = self._binding(None)
        with mock.patch.object(project_config, "registry_aliases", return_value={"other-alias"}):
            project_config._refuse_stale_binding(binding, Path("/state/operator.json"))

    def test_single_model_binding_fails_closed_on_an_empty_registry(self):
        binding = self._binding(None)
        with mock.patch.object(project_config, "registry_aliases", return_value=set()):
            with self.assertRaises(ValueError) as caught:
                project_config._refuse_stale_binding(binding, Path("/state/operator.json"))
        self.assertIn("restore config/models/models.yaml", str(caught.exception))
        self.assertIn("rerun sofa init", str(caught.exception))

    def test_hosted_binding_still_refuses_an_unregistered_member(self):
        binding = self._binding([MODEL])
        with mock.patch.object(project_config, "registry_aliases", return_value={"other-alias"}):
            with self.assertRaises(ValueError) as caught:
                project_config._refuse_stale_binding(binding, Path("/state/operator.json"))
        self.assertIn("does not list", str(caught.exception))


class MalformedRegistryDegrade(unittest.TestCase):
    """A malformed registry is part of the read-error family the readers degrade on."""

    def test_malformed_registry_bytes_fall_back_to_the_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "models.yaml").write_text("models: [unclosed\n")
            with mock.patch.object(project_config, "MODELS", folder), \
                    mock.patch.object(project_config, "gateway_rows",
                                      return_value=[{"model_name": "catalog-alias"}]):
                self.assertEqual(project_config.registry_aliases(), {"catalog-alias"})


class ChufuRegistryFallbackDiagnostic(unittest.TestCase):
    def test_unreadable_registry_names_the_fallback(self):
        import contextlib
        import io
        from sofa import chufu
        buffer = io.StringIO()
        with mock.patch.object(chufu, "registry_document", side_effect=OSError("missing")), \
                contextlib.redirect_stderr(buffer):
            self.assertIsNone(chufu.pool_local_models())
        self.assertIn("chufu.registry_unavailable", buffer.getvalue())


class MalformedRegistryThroughTheRealLoader(unittest.TestCase):
    """Malformed registry bytes degrade every reader, through the real loader.

    project_config carries no yaml import (tests/sofa/test_mypy_config_guard.py pins the import
    lines), so registry_document translates the parser's own class into REGISTRY_READ_ERRORS at its
    single read site. This case feeds real malformed bytes through that site and checks the chufu
    and controller seams too, not only registry_aliases.
    """

    def test_malformed_document_degrades_every_reader(self):
        from sofa import chufu, controller
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "models.yaml").write_text("models: [unclosed\n")
            with mock.patch.object(project_config, "MODELS", folder), \
                    mock.patch.object(controller, "activity"), \
                    mock.patch.object(project_config, "gateway_rows",
                                      return_value=[{"model_name": "catalog-alias"}]):
                self.assertEqual(project_config.registry_aliases(), {"catalog-alias"})
                self.assertIsNone(chufu.pool_local_models())
                self.assertEqual(controller.planner_providers(), {})


class CatalogFallbackDegradedStaleCheck(unittest.TestCase):
    """The catalog-fallback degraded leg refuses with repair text, never delete."""

    def test_hosted_binding_missing_from_catalog_fallback_names_read_failure(self):
        binding = {"base": "http://127.0.0.1:8080/v1",
                   "pools": {"implementation": ["retired-alias"],
                             "verification": [MODEL],
                             "classification": [MODEL],
                             "decision": [MODEL]}}
        with mock.patch.object(project_config, "registry_document",
                               side_effect=OSError("missing")), \
                mock.patch.object(project_config, "gateway_rows",
                                  return_value=[{"model_name": "catalog-alias"}]):
            with self.assertRaises(ValueError) as caught:
                project_config._refuse_stale_binding(binding, Path("/state/operator.json"))
        message = str(caught.exception)
        self.assertIn("config/models/models.yaml could not be read", message)
        self.assertIn("restore config/models/models.yaml", message)
        self.assertIn("rerun sofa init", message)
        self.assertNotIn("delete", message.lower())
        self.assertIn("implementation: retired-alias", message)
