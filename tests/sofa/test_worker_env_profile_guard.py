"""dc-10 guards for the worker env profiles and the profile resolution swap.

These cases duplicate the dc-10 guards in tests/sofa/test_controller_concurrency.py,
a declared touchpoint of this task. Both copies pass at head: that file's worker-env
fixture is ExitStack-repaired and green, and the executed mutation proofs (a swapped
SOFA_DECLARED_PROFILE/SOFA_RESOLVED_PROFILE spec key; a restored silent ``or "mvp"``
fallback) were run against the concurrency-file cases, so those cases are the authority.
This file is kept as a second, independent dc-10 sensor, so a later edit to either file
cannot silently drop the coverage; no mutation proof has been run against this copy
alone. Deleting this file is safe once the runner confirms no guard inventory pins its
cases.
"""

import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from sofa import controller


class WorkerEnvProfileGuardTests(unittest.TestCase):
    """dc-10: the advance() child env must carry the spec's declared/resolved profile.

    Wrong changes caught: dropping either env entry, swapping the spec keys they read,
    or replacing the spec-sourced values with constants on the touched env lines in
    src/sofa/controller.py (the worker env dict beside SOFA_CONFIG_PIN).
    """

    def test_the_worker_env_carries_declared_and_resolved_profiles_from_the_spec(self):
        # A step spec carries the workflow's `type`/`next` fields too: step_selector and the
        # workflow validator read them, and a spec missing one turns this env assertion into
        # a KeyError from unrelated code instead of a result about the env.
        steps = {"p.implement": dict(type="task", command=["/usr/bin/true"], timeout_seconds=60, next=None,
                                     stamp="pin-123", declared_profile="mvp", resolved_profile="sofa"),
                 "p.verify": dict(type="task", command=["/usr/bin/true"], timeout_seconds=60, next=None,
                                  stamp="pin-456")}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            # advance() claims from the Store snapshot it reads (store.ready_from), never from the
            # module-level ready() probe: a patched probe claims nothing, Popen is never called, and
            # the env unpack below fails on an empty result instead of asserting about the env. One
            # real open item per step, labelled with that step, is what starts both workers here.
            store = controller._store(root)
            for name in steps:
                store.create(id="item-" + name, title=name, issue_type="task",
                             labels=[controller.PREFIX + name])
            with ExitStack() as stack:
                stack.enter_context(mock.patch("sofa.controller.new_step_log",
                                               return_value=root / "planner.jsonl"))
                stack.enter_context(mock.patch("sofa.controller.activity"))
                # Neither the ledger nor the provider budget is this case's subject: a real one
                # reads project state this fixture does not have, and a fault there would mask
                # the env dict this case exists to pin.
                ledger = stack.enter_context(mock.patch("sofa.controller.Ledger"))
                ledger.return_value.paused_reason.return_value = None
                ledger.return_value.clear_reconciled_pause.return_value = False
                stack.enter_context(mock.patch("sofa.provider_budget.from_gateway",
                                               side_effect=OSError("no gateway in this fixture")))
                popen = stack.enter_context(mock.patch("sofa.controller.subprocess.Popen"))
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.decisions_at = c.reviews_at = c.cursor_at = float("inf")
                c.advance()
        first, second = (call.kwargs["env"] for call in popen.call_args_list)
        self.assertEqual(first["SOFA_CONFIG_PIN"], "pin-123")
        self.assertEqual(first["SOFA_DECLARED_PROFILE"], "mvp")
        self.assertEqual(first["SOFA_RESOLVED_PROFILE"], "sofa")
        self.assertEqual(second["SOFA_DECLARED_PROFILE"], "")
        self.assertEqual(second["SOFA_RESOLVED_PROFILE"], "")
        self.assertEqual(second["SOFA_CONFIG_PIN"], "pin-456")


class ProfileResolutionGuardTests(unittest.TestCase):
    """dc-10: concurrency_limits resolves the declared profile, not a silent default.

    Wrong changes caught: reintroducing the `or \"mvp\"` fallback for a bare template,
    dropping the planner hop, or letting the planner override an explicit profile at
    the concurrency_limits call site (src/sofa/controller.py:127).
    """

    def test_concurrency_limits_resolves_the_declared_profile(self):
        seen = []

        def load_profile(name=None):
            seen.append(name)
            return {"scheduling": {"concurrency": {"per_project": 4, "classifier": 2}}}, {}

        def limits(template):
            with (mock.patch("sofa.project_config.load_workflow",
                             return_value=({}, template, {})),
                  mock.patch("sofa.profile.load_profile", side_effect=load_profile)):
                return controller.concurrency_limits(Path("/project"))

        self.assertEqual(limits({"profile": "mvp"}), (4, 2))
        self.assertEqual(limits({"planner": "chufu-planner"}), (4, 2))
        self.assertEqual(limits({"profile": "mvp", "planner": "chufu-planner"}), (4, 2))
        self.assertEqual(seen, ["mvp", "chufu-planner", "mvp"])
        seen.clear()
        self.assertEqual(limits({}), (1, 1))   # a bare template is refused, not defaulted
        self.assertEqual(seen, [])


class CallSiteUsesTheRuleTests(unittest.TestCase):
    """dc-10: concurrency_limits must take the profile name from profile_name.

    Wrong change caught: inlining the template-to-profile-name rule at the
    concurrency_limits call site again (the ``template.get("profile") or
    template.get("planner") or "mvp"`` expression its docstring names). That
    inline copy is the drift the dc-10 contract forbids: the name that sizes the
    workers and the declared/resolved profile stamped onto step specs would come
    from two different rules. Patching profile_name to a sentinel makes a call
    site that bypasses the helper fail here even though the caps stay correct.
    """

    def test_concurrency_limits_takes_the_name_from_the_named_rule(self):
        seen = []
        sentinel = "declared-elsewhere"

        def load_profile(name=None):
            seen.append(name)
            return {"scheduling": {"concurrency": {"per_project": 3, "classifier": 1}}}, {}

        template = {"profile": "ignored-when-the-rule-answers"}
        with (mock.patch("sofa.project_config.load_workflow",
                         return_value=({}, template, {})),
              mock.patch("sofa.controller.profile_name", return_value=sentinel) as rule,
              mock.patch("sofa.profile.load_profile", side_effect=load_profile)):
            self.assertEqual(controller.concurrency_limits(Path("/project")), (3, 1))
        rule.assert_called_once_with(template)
        self.assertEqual(seen, [sentinel])


if __name__ == "__main__":
    unittest.main()
