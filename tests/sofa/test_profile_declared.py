"""dc-2: profile_name(template) resolves the template's declared profile name.

Guard added by protect-tests before the helper exists. Pins: `profile` wins,
`planner` is the fallback, and a missing or empty name raises this module's
`ValueError` naming `profile` -- never a silent 'mvp' default. The implementing
step may not edit this file (protected set).
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import DEFAULT, patch

from diwan import Refused, encode
from sofa.implement import plan as implement_plan
from sofa.profile import digest, profile_name
from sofa.project_config import ledger_path, state_dir
from sofa.project_planner import bindings, plan as planner_plan


def _bindings_fixture(test):
    """Build the repo/operator.json/ledger/workflow fixture both bindings tests read.

    Module level, so each test class names the same contract instead of borrowing another class's method
    body: a gate case shows what the fixture builds without opening a different test class, and a change to
    its shape breaks in one place. Cleanup registers on the test instance that asked for the fixture.
    """
    repo = Path(tempfile.mkdtemp(prefix="sofa-bindings-"))
    test.addCleanup(shutil.rmtree, repo, ignore_errors=True)
    private = state_dir(repo)
    private.mkdir(parents=True, exist_ok=True)
    op = {"model": "test-model", "timeout": 600}
    (private / "operator.json").write_text(json.dumps(op), encoding="utf-8")
    ledger = ledger_path(repo)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.touch()
    cfg = {"models": {"planner": "operator-selected"}, "skills": {}}
    template = {"profile": "mvp", "processes": ["implement"]}
    return repo, cfg, template


class ProfileNameDeclaredTest(unittest.TestCase):
    def test_profile_key_is_returned(self):
        self.assertEqual(profile_name({"profile": "mvp"}), "mvp")

    def test_planner_key_is_returned_when_no_profile_key(self):
        self.assertEqual(profile_name({"planner": "sofa"}), "sofa")

    def test_missing_name_raises_value_error_naming_profile(self):
        with self.assertRaises(ValueError) as raised:
            profile_name({})
        self.assertIn("profile", str(raised.exception))

    def test_empty_profile_key_raises_value_error_naming_profile(self):
        with self.assertRaises(ValueError) as raised:
            profile_name({"profile": ""})
        self.assertIn("profile", str(raised.exception))


class DeclaredProfileGateTest(unittest.TestCase):
    """dc-5/dc-6: plan() refuses a SOFA_DECLARED_PROFILE that does not match the
    workflow's declared profile, naming both, before any model turn or store use.
    Every case pins its own environment first, so the branch it observes is a
    function of the env it supplies and never of the shell running the suite.
    """

    def _fixture(self):
        return _bindings_fixture(self)

    def _gate_env(self, repo, declared_value):
        env = {
            "SOFA_PROJECT_ROOT": str(repo),
            "SOFA_STEP": "implement.protect-tests",
            "SOFA_CONFIG_PIN": "mismatched-pin",
        }
        if declared_value is not None:
            env["SOFA_DECLARED_PROFILE"] = declared_value
        return env

    @staticmethod
    def _pin(env):
        """Make the guarded environment a function of `env` alone.

        patch.dict(clear=False) is dict.update: it can add or overwrite a key but never remove one, so an
        ambient SOFA_DECLARED_PROFILE would otherwise decide which branch runs. Both identifiers the gate
        and its surroundings read are dropped here first; patch.dict restores the ambient values on exit.
        SOFA_ISSUE_ID stays unset on purpose: a refusal that lands late surfaces as the pinned KeyError
        instead of passing.
        """
        os.environ.pop("SOFA_DECLARED_PROFILE", None)
        os.environ.pop("SOFA_ISSUE_ID", None)
        os.environ.update(env)

    @staticmethod
    def _call_implement(repo):
        return implement_plan(repo, state_dir(repo), lambda *a, **k: None,
                              state_dir(repo) / "step.log", "implement", "protect-tests")

    @staticmethod
    def _call_planner(repo):
        return planner_plan(repo, state_dir(repo), lambda *a, **k: None, state_dir(repo) / "step.log")

    @staticmethod
    def _implement_patches():
        return patch.multiple("sofa.implement", load_workflow=DEFAULT, serving=DEFAULT, Worker=DEFAULT)

    @staticmethod
    def _planner_patches():
        return patch.multiple("sofa.project_planner", load_workflow=DEFAULT, serving=DEFAULT)

    def test_plan_refuses_mismatched_declared_profile_naming_both(self):
        repo, cfg, template = self._fixture()
        env = self._gate_env(repo, "sofa")
        with self._implement_patches() as patched:
            patched["load_workflow"].return_value = (cfg, template, None)
            patched["serving"].side_effect = AssertionError("serving opened before the declared-profile refusal")
            patched["Worker"].side_effect = AssertionError("model work began before the declared-profile refusal")
            with patch.dict(os.environ, env, clear=False):
                self._pin(env)
                with self.assertRaises(Refused) as raised:
                    self._call_implement(repo)
        message = str(raised.exception)
        self.assertIn("SOFA_DECLARED_PROFILE", message)
        self.assertIn("is 'sofa'", message)
        self.assertIn("mvp", message)
        self.assertNotIn("is unset", message)

    def test_plan_refuses_unset_declared_profile_naming_both(self):
        repo, cfg, template = self._fixture()
        env = self._gate_env(repo, None)
        with self._implement_patches() as patched:
            patched["load_workflow"].return_value = (cfg, template, None)
            patched["serving"].side_effect = AssertionError("serving opened before the declared-profile refusal")
            patched["Worker"].side_effect = AssertionError("model work began before the declared-profile refusal")
            with patch.dict(os.environ, env, clear=False):
                self._pin(env)
                with self.assertRaises(Refused) as raised:
                    self._call_implement(repo)
        message = str(raised.exception)
        self.assertIn("is unset", message)
        self.assertIn("SOFA_DECLARED_PROFILE", message)
        self.assertIn("mvp", message)
        self.assertIn("sofa", message)
        self.assertNotIn("is 'sofa'", message)

    def test_plan_matching_declared_profile_reaches_the_stamp_check(self):
        """A matching launch must pass the gate: the surfaced refusal is the stamp message, so an
        always-refusing gate fails here."""
        repo, cfg, template = self._fixture()
        env = self._gate_env(repo, "mvp")
        with self._implement_patches() as patched:
            patched["load_workflow"].return_value = (cfg, template, None)
            patched["serving"].side_effect = AssertionError("serving opened before the stamp check")
            with patch.dict(os.environ, env, clear=False):
                self._pin(env)
                with self.assertRaises(Refused) as raised:
                    self._call_implement(repo)
        message = str(raised.exception)
        self.assertIn("project settings changed", message)
        self.assertNotIn("SOFA_DECLARED_PROFILE", message)

    def test_planner_plan_refuses_mismatched_profile_before_the_stamp(self):
        """project_planner.plan carries the same gate, ahead of its own stamp check."""
        repo, cfg, template = self._fixture()
        env = self._gate_env(repo, "sofa")
        env["SOFA_STEP"] = "internal-intake.separate-defects"
        with self._planner_patches() as patched:
            patched["load_workflow"].return_value = (cfg, template, None)
            patched["serving"].side_effect = AssertionError("serving opened before the declared-profile refusal")
            with patch.dict(os.environ, env, clear=False):
                self._pin(env)
                with self.assertRaises(Refused) as raised:
                    self._call_planner(repo)
        message = str(raised.exception)
        self.assertIn("is 'sofa'", message)
        self.assertIn("mvp", message)
        self.assertNotIn("project settings changed", message)

    def test_planner_plan_matching_declared_profile_reaches_the_stamp_check(self):
        repo, cfg, template = self._fixture()
        env = self._gate_env(repo, "mvp")
        env["SOFA_STEP"] = "internal-intake.separate-defects"
        with self._planner_patches() as patched:
            patched["load_workflow"].return_value = (cfg, template, None)
            patched["serving"].side_effect = AssertionError("serving opened before the stamp check")
            with patch.dict(os.environ, env, clear=False):
                self._pin(env)
                with self.assertRaises(Refused) as raised:
                    self._call_planner(repo)
        message = str(raised.exception)
        self.assertIn("project settings changed", message)
        self.assertNotIn("SOFA_DECLARED_PROFILE", message)


class BindingsDeclaredResolvedTest(unittest.TestCase):
    """dc-3/dc-8: bindings() records declared/resolved, pins the stamp inputs."""

    def _fixture(self):
        return _bindings_fixture(self)

    def test_declared_and_resolved_record_the_template_and_profile(self):
        repo, cfg, template = self._fixture()
        got = bindings(repo, cfg, template)
        self.assertEqual(len(got), 7, "bindings returns the 7-tuple (dc-3)")
        *_, declared, resolved = got
        self.assertEqual(declared, "mvp")
        self.assertEqual(declared, profile_name(template))
        self.assertEqual(resolved, "chufu")

    def test_stamp_is_digest_of_template_op_and_versions(self):
        repo, cfg, template = self._fixture()
        op, _p, _f, versions, stamp, _d, _r = bindings(repo, cfg, template)
        expected = digest(encode([template, op, versions]).encode())
        self.assertEqual(stamp, expected)


class DeclaredProfileNameHelperTest(unittest.TestCase):
    """dc-2: the shared declared-name resolver keeps the documented contract.

    Guard added by protect-tests for the new `declared_profile_name` helper
    the change adds beside `profile_name`. Pins the requirement, never the
    current output: `profile` wins, `planner` is the fallback, and a missing
    or empty declaration resolves to None -- no 'mvp' default, no ValueError.
    Until the helper exists at the protection base, the same contract is
    exercised through `profile_name`, whose ValueError the helper contract
    replaces with None; at head, `declared_profile_name` is resolved with
    getattr and called directly, so a wrong rewrite of either surface --
    mvp fallback, raise-on-empty, planner-first -- fails here.
    """

    def _declared(self, template):
        import sofa.profile as profile_module

        helper = getattr(profile_module, "declared_profile_name", None)
        if helper is not None:
            return helper(template)
        try:
            return profile_name(template)
        except ValueError:
            return None

    def test_profile_key_wins(self):
        self.assertEqual(self._declared({"profile": "x"}), "x")

    def test_planner_key_is_the_fallback(self):
        self.assertEqual(self._declared({"planner": "y"}), "y")

    def test_profile_key_wins_over_planner(self):
        self.assertEqual(self._declared({"profile": "x", "planner": "y"}), "x")

    def test_empty_mapping_resolves_to_none(self):
        self.assertIsNone(self._declared({}))

    def test_empty_profile_key_resolves_to_none(self):
        self.assertIsNone(self._declared({"profile": ""}))

    def test_none_template_resolves_to_none(self):
        self.assertIsNone(self._declared(None))


if __name__ == "__main__":
    unittest.main()
