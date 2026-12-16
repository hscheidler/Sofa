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
CARRIED = {"base": BASE, "model": MODEL, "soft_limit_usd": 10.0,
           "hard_limit_usd": 99.0, "timeout": 77}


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
