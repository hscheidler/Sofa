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
from sofa.project import file_issue
from sofa.project_config import ledger_path, state_dir
from sofa.project_planner import bindings, plan as planner_plan
from sofa.promote import Promoter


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
    The helper symbol is imported inside the test body, so the runner's
    differential proof fails at the protection base -- the helper does not
    exist there yet and every case here is a pending red -- and passes at
    head, where each case pins the contract directly.
    """

    def _declared(self, template):
        from sofa.profile import declared_profile_name

        return declared_profile_name(template)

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


class FileIssueProfileRefusalTest(unittest.TestCase):
    """dc-7 at src/sofa/project.py:77 (file_issue): no silent mvp default.

    Wrong change caught: a template declaring neither `profile` nor `planner`
    silently resolving to "mvp" instead of being refused. Pins the documented
    contract -- ValueError naming `profile`, before any profile is loaded --
    not the output the code happens to produce today.
    """

    def test_file_issue_refuses_a_profile_less_template_naming_profile(self):
        with patch("sofa.project_config.load_workflow") as load_workflow:
            load_workflow.return_value = (None, {"processes": []}, None)
            with patch("sofa.profile.load_profile") as load_profile:
                load_profile.side_effect = AssertionError(
                    "load_profile ran for a profile-less workflow")
                with self.assertRaises(ValueError) as raised:
                    file_issue(Path("repo"), {}, "title", "body")
        self.assertIn("profile", str(raised.exception))


class FileFollowupProfileRefusalTest(unittest.TestCase):
    """dc-7 at src/sofa/promote.py:225 (file_followup): no silent mvp default.

    Wrong change caught: the follow-up's trusted source path resolved from
    "mvp" when the workflow declares no profile. Pins the ValueError refusal
    naming `profile`, raised before any profile is loaded.
    """

    def test_file_followup_refuses_a_profile_less_template_naming_profile(self):
        finding = {"severity": "minor", "location": "a.py:1", "scenario": "s"}

        class _Self:
            repo = Path("repo")

        with patch("sofa.project_config.load_workflow") as load_workflow:
            load_workflow.return_value = (None, {"processes": []}, None)
            with patch("sofa.profile.load_profile") as load_profile:
                load_profile.side_effect = AssertionError(
                    "load_profile ran for a profile-less workflow")
                with self.assertRaises(ValueError) as raised:
                    Promoter.file_followup(_Self(), {"id": "t"}, {"impl": {}}, "k", finding)
        self.assertIn("profile", str(raised.exception))


class NoSilentMvpDefaultTest(unittest.TestCase):
    """dc-7: the silent `or "mvp"` default is gone from the touched modules.

    Wrong change caught: re-adding the fallback in controller.py, project.py
    or promote.py, so an undeclared profile resolves to "mvp" silently. This
    is the executable form of the criterion's grep over the same three files;
    the report branch at src/sofa/project.py:172 has no callable seam, so
    this scan is its sensor.
    """

    _PACKAGES = Path(__file__).resolve().parents[2] / "src" / "sofa"

    def test_no_silent_mvp_default_remains_in_the_touched_modules(self):
        offenders = []
        for name in ("controller.py", "project.py", "promote.py"):
            text = (self._PACKAGES / name).read_text(encoding="utf-8")
            if 'or "mvp"' in text:
                offenders.append(name)
        self.assertEqual(offenders, [],
                         "silent mvp default remains in: " + ", ".join(offenders))


class DeclaredNameIsNotTheProfileProjectTest(unittest.TestCase):
    """dc-11: the only mismatch rule is declared-name vs env recomputation.

    A workflow may declare `mvp` while that profile's project is `chufu`; that
    divergence is legitimate and no call site refuses it (decision
    sofa-jvxga37z2lmggg3e). Wrong change caught: project.declared_profile (or a
    caller) loading the profile and comparing the declared name with
    profile['project'], refusing the divergence.
    """

    def test_declared_name_is_returned_without_loading_a_profile(self):
        # Imported inside the case, not at module scope: at the protection base the helper does not
        # exist yet, so the case itself must fail (red) instead of the module failing to import and
        # the differential reading as no sensor.
        from sofa.project import declared_profile
        with patch("sofa.profile.load_profile") as load_profile:
            load_profile.side_effect = AssertionError(
                "profile project must not decide the declared name")
            self.assertEqual(declared_profile({"profile": "mvp"}), "mvp")
            self.assertEqual(declared_profile({"planner": "sofa"}), "sofa")


class ScheduledReviewProfileRefusalTest(unittest.TestCase):
    """dc-7 at src/sofa/controller.py (scheduled-review branch): refused by name, never silently skipped.

    Wrong change caught: normalizing a malformed or profile-less template to {} and returning before
    profile_name, which disables scheduled reviews with no diagnostic - or firing the review under
    Chufu's bindings from a silent mvp default. Pins the refusal reaching review.schedule_failed.
    """

    def _run_branch(self, template):
        from sofa.controller import Controller
        controller = object.__new__(Controller)
        controller.repo = Path("repo")
        events = []
        with patch("sofa.project_config.load_workflow") as load_workflow:
            load_workflow.return_value = (None, template, None)
            with patch("sofa.profile.load_profile") as load_profile:
                load_profile.side_effect = AssertionError(
                    "load_profile ran for a template with no usable profile")
                with patch("sofa.controller.activity",
                           side_effect=lambda event, **fields: events.append((event, fields))):
                    controller.maybe_fire_scheduled_reviews(None)
        return events

    def test_profile_less_template_is_logged_as_a_named_refusal(self):
        events = self._run_branch({"processes": ["improvement-review"]})
        self.assertEqual([event for event, _ in events], ["review.schedule_failed"])
        self.assertIn("profile", events[0][1]["error"])

    def test_non_mapping_template_is_logged_rather_than_skipped(self):
        events = self._run_branch(["improvement-review"])
        self.assertEqual([event for event, _ in events], ["review.schedule_failed"])
        self.assertIn("profile", events[0][1]["error"])


class InlineDeclaredNameScan(unittest.TestCase):
    """dc-3 executable form: no inline declared-name expression survives in src.

    Guard added by protect-tests. Wrong change caught: a declared-name call
    site keeping or reintroducing its own inline
    `template.get("profile") or template.get("planner")` rule instead of
    importing profile.py's declared_profile_name -- a second declared-name
    rule that can drift from the shared resolver. The shared helper spells the
    same reads through `declared.get(...)`, so only a second inline rule
    matches this literal.
    """

    _PACKAGES = Path(__file__).resolve().parents[2] / "src" / "sofa"

    def test_no_inline_declared_name_expression_survives_in_src(self):
        offenders = []
        for path in sorted(self._PACKAGES.glob("*.py")):
            if 'template.get("profile") or template.get("planner")' in path.read_text(encoding="utf-8"):
                offenders.append(path.name)
        self.assertEqual(offenders, [],
                         "inline declared-name expression survives in: " + ", ".join(offenders))


class KeylessTemplateResolutionTest(unittest.TestCase):
    """dc-6: a keyless workflow template resolves through the shared resolver
    at the declared-name call sites, keeping each site's documented absence
    handling.

    Guard added by protect-tests before the change exists. Wrong change caught:
    a declared-name call site that keeps (or reintroduces) its own inline
    declared-name rule, so the site's keyless-template handling stops following
    declared_profile_name's contract -- `profile` wins, `planner` falls back,
    a keyless template resolves to None -- and can drift from it.

    Every leg keeps the absence handling the refactor must preserve: the
    controller degrades dispatch to (1, 1), `sofa file` refuses naming
    `profile` (the refusal itself stays pinned by FileIssueProfileRefusalTest;
    this leg adds the routing claim, not a duplicate), the read-only dashboard
    view degrades to the directory name, and the follow-up filing refuses
    naming `profile` (ditto FileFollowupProfileRefusalTest). The report branch
    has no callable seam; the inline scan above is its sensor.

    At the protection base the controller's own copy answers the controller
    leg and never consults the helper, so this case reads red; at head every
    leg consults sofa.profile.declared_profile_name and reads green.
    """

    def test_keyless_template_routes_every_call_site_through_the_helper(self):
        import sofa.profile as profile_module
        from sofa.controller import concurrency_limits
        from sofa.project import dashboard_context, file_issue
        from sofa.promote import Promoter

        original = profile_module.declared_profile_name
        seen = []

        def spying_helper(template):
            seen.append(template)
            return original(template)

        repo = Path("keyless-sites")
        finding = {"severity": "minor", "location": "a.py:1", "scenario": "s"}

        class _Self:
            repo = Path("keyless-sites")

        with (
            patch("sofa.profile.declared_profile_name", side_effect=spying_helper),
            patch("sofa.controller.declared_profile_name", side_effect=spying_helper, create=True),
            patch("sofa.project_config.load_workflow", return_value=({}, {}, {})),
        ):
            before = len(seen)
            self.assertEqual(concurrency_limits(repo), (1, 1))
            self.assertGreaterEqual(
                len(seen), before + 1,
                "concurrency_limits resolved the declared name without the shared "
                "declared_profile_name resolver")
            with self.assertRaises(ValueError) as raised:
                file_issue(repo, {}, "title", "body")
            self.assertIn("profile", str(raised.exception))
            view = dashboard_context(repo)
            self.assertEqual(view[0], {"name": "keyless-sites"})
            with self.assertRaises(ValueError) as followup:
                Promoter.file_followup(_Self(), {"id": "t"}, {"impl": {}}, "k", finding)
            self.assertIn("profile", str(followup.exception))
        self.assertGreaterEqual(len(seen), 4)


if __name__ == "__main__":
    unittest.main()
