"""dc-10 guards for the worker env profiles and the profile resolution swap.

These cases twin the guards in tests/sofa/test_controller_concurrency.py, a declared
touchpoint of this task. That file's WorkerEnvProfileTests fixture was ExitStack-repaired
under the round-1 referee exception (its original form tripped a Python parse hazard:
parenthesized context managers followed by an out-of-parens ``as`` binds ``as`` to a
tuple) and runs green at head, 866/866, mutation-proved for dc-10. This file stays as a
second, independent dc-10 sensor - belt and braces, not a substitute. Both cases fail
for the named wrong change and pass on the unchanged tree.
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
        def probe(repo, env, steps, name, claim=False):
            return [dict(id="item-" + name, title=name, labels=[])]

        steps = {"p.implement": dict(command=["/usr/bin/true"], timeout_seconds=60, stamp="pin-123",
                                     declared_profile="mvp", resolved_profile="sofa"),
                 "p.verify": dict(command=["/usr/bin/true"], timeout_seconds=60, stamp="pin-456")}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            with ExitStack() as stack:
                stack.enter_context(mock.patch("sofa.controller.ready", side_effect=probe))
                stack.enter_context(mock.patch("sofa.controller.new_step_log",
                                               return_value=root / "planner.jsonl"))
                stack.enter_context(mock.patch("sofa.controller.activity"))
                popen = stack.enter_context(mock.patch("sofa.controller.subprocess.Popen"))
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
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


if __name__ == "__main__":
    unittest.main()
