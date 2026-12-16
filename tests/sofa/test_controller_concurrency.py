"""The local classifier (qwen/strata) is single-slot: a controller must not run two classification steps at once,
or they contend and each runs to its deadline instead of finishing. The classifier has its own worker slot, so a
classification turn does not consume a delivery slot. The module also covers the caps that profile resolution
sizes (the declared profile drives them, with no silent default) and the child env a started step receives
beside SOFA_CONFIG_PIN: its declared and its resolved profile."""

import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from sofa import controller


class ClassifierSlotTests(unittest.TestCase):
    def controller_with(self, *running):
        c = controller.Controller.__new__(controller.Controller)
        c.steps = {"p.classify": {"cursor": "classify"}, "p.classify-indirect": {"cursor": "classify-indirect"},
                   "p.design": {"cursor": "design"}, "p.implement": {"cursor": "implement"}}
        c.workers = {step: controller.Worker({"step": step, "issue": step}, 0, []) for step in running}
        c.classifier_max = 1
        return c

    def test_no_classification_running_means_none_in_flight(self):
        self.assertEqual(self.controller_with("p.design", "p.implement").classifiers_running(), 0)

    def test_a_running_classification_is_counted(self):
        for step in ("p.classify", "p.classify-indirect"):
            with self.subTest(step=step):
                self.assertEqual(self.controller_with(step).classifiers_running(), 1)

    def test_delivery_steps_do_not_count_against_the_classifier(self):
        self.assertEqual(self.controller_with("p.design", "p.implement").classifiers_running(), 0)


class OncePerPollProbeTests(unittest.TestCase):
    """C1-C3 guard: one non-claim ready() probe per eligible step, then that step's own claim.

    Each eligible step is probed with claim=False exactly once and claimed with claim=True exactly
    once; the claim carries the same step name as its probe, and the issue is registered under that
    step. Cross-step ordering is not pinned, because ordered_steps() decides it.
    """

    @staticmethod
    def _spec(worker):
        # Worker shapes vary across fixtures; locate the dict that carries the step name.
        # A real controller.Worker carries its step in a .info dict; the other shapes cover fixtures.
        shapes = (getattr(worker, "info", None), getattr(worker, "step", None), worker,
                  getattr(worker, "spec", None), getattr(worker, "worker", None))
        # Fall back to any dict the worker carries: a Worker that keeps its spec under another attribute
        # must still name its step rather than fail the C3 assertion with a shape error. vars() is not used
        # here: vars({}) raises TypeError ("vars() argument must have __dict__ attribute") for a worker
        # fixture that is a dict or a tuple, which would replace C3 with a shape error.
        shapes += tuple(value for value in (getattr(worker, "__dict__", None) or {}).values()
                        if isinstance(value, dict))
        for candidate in shapes:
            if isinstance(candidate, dict) and "step" in candidate:
                return candidate
        if isinstance(worker, (tuple, list)) and worker and isinstance(worker[0], dict) \
                and "step" in worker[0]:
            return worker[0]
        raise AssertionError(f"worker carries no step spec: {worker!r}")

    def test_one_non_claim_probe_per_step_per_advance(self):
        calls = []

        def probe(repo, env, steps, name, claim=False):
            # Exact signature of the fixture proven by AccountingTests
            # .test_two_items_plan_at_once_up_to_the_worker_count, so the capture cannot mismatch the
            # controller's call and turn a probe count into a TypeError.
            calls.append((name, bool(claim)))
            item = "item-" + str(name) if claim else "next"
            return [dict(id=item, title=str(name), labels=[])]

        steps = {"first": dict(queue="first", cursor="first", timeout_seconds=60),
                 "second": dict(queue="second", cursor="second", timeout_seconds=60)}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            with (mock.patch("sofa.controller.ready", side_effect=probe),
                  mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity"),
                  mock.patch("sofa.project_planner.health", return_value=("local", None, [], None)),
                  mock.patch("sofa.controller.subprocess.Popen")):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.advance()
        # C1: exactly one (name, False) probe and one (name, True) claim per eligible step, nothing
        # else. C2: each claim carries its own probe's step name and follows that probe; cross-step
        # order is not pinned. C3: the issue is registered under its own step.
        self.assertEqual(sorted(calls, key=lambda call: (str(call[0]), str(call[1]))),
                         [("first", False), ("first", True), ("second", False), ("second", True)])
        for name in ("first", "second"):
            with self.subTest(step=name):
                self.assertLess(calls.index((name, False)), calls.index((name, True)))
        self.assertEqual(
            {issue: self._spec(worker)["step"] for issue, worker in c.workers.items()},
            {"item-first": "first", "item-second": "second"})

    def test_a_shutdown_during_advance_stops_claiming_more_steps(self):
        # A force shutdown or graceful drain can arrive while advance() is between steps (slow Store
        # probes). It must stop dispatching instead of claiming every remaining eligible step first.
        for flag in ("draining", "force"):
            with self.subTest(flag=flag), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                root = Path(tmp).resolve()
                holder = {}
                calls = []

                def probe(repo, env, steps, name, claim=False):
                    calls.append((name, bool(claim)))
                    if claim:
                        setattr(holder["c"], flag, True)
                    return [dict(id="item-" + str(name), title=str(name), labels=[])]

                steps = {"first": dict(queue="first", cursor="first", timeout_seconds=60),
                         "second": dict(queue="second", cursor="second", timeout_seconds=60)}
                with (mock.patch("sofa.controller.ready", side_effect=probe),
                      mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                      mock.patch("sofa.controller.activity"),
                      mock.patch("sofa.project_planner.health", return_value=("local", None, [], None)),
                      mock.patch("sofa.controller.subprocess.Popen")):
                    c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3",
                                                     "SOFA_STEP_LOG_DIR": str(root)}, steps)
                    holder["c"] = c
                    c.advance()
                claims = [name for name, claim in calls if claim]
                self.assertEqual(len(claims), 1)
                self.assertEqual(calls, [(claims[0], False), (claims[0], True)])
                self.assertEqual(set(c.workers), {"item-" + claims[0]})


class ProfileResolutionTests(unittest.TestCase):
    """dc-10 sensors for concurrency_limits' profile resolution.

    Guards the profile_name swap at the concurrency_limits call site
    (src/sofa/controller.py): the declared profile keeps driving the worker
    caps (chufu's "mvp", sofa-native's "sofa"), the planner fallback still
    resolves when no profile is declared, an explicit profile outranks the
    planner, and a template declaring neither falls through the try/except
    to (1, 1) without resolving any profile.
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


class WorkerEnvProfileTests(unittest.TestCase):
    """dc-10 sensors for the advance() worker env (src/sofa/controller.py:748-755).

    The child env must carry the spec's declared/resolved profile beside
    SOFA_CONFIG_PIN, sourced from the spec, with empty-string defaults when
    the spec omits them. No pre-existing case inspects Popen's env, so any
    edit on those lines used to ship silently.
    """

    def test_the_worker_env_carries_declared_and_resolved_profiles_from_the_spec(self):
        def probe(repo, env, steps, name, claim=False):
            return [dict(id="item-" + name, title=name, labels=[])]

        # A step spec carries the workflow's `type`/`next` fields too: step_selector and the
        # workflow validator read them, and a spec missing one turns this env assertion into
        # a KeyError from unrelated code instead of a result about the env.
        steps = {"p.implement": dict(type="task", command=["/usr/bin/true"], timeout_seconds=60, next=None,
                                     stamp="pin-123", declared_profile="mvp", resolved_profile="sofa"),
                 "p.verify": dict(type="task", command=["/usr/bin/true"], timeout_seconds=60, next=None,
                                  stamp="pin-456")}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            with ExitStack() as stack:
                stack.enter_context(mock.patch("sofa.controller.ready", side_effect=probe))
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
                c.advance()
        first, second = (call.kwargs["env"] for call in popen.call_args_list)
        self.assertEqual(first["SOFA_CONFIG_PIN"], "pin-123")
        self.assertEqual(first["SOFA_DECLARED_PROFILE"], "mvp")
        self.assertEqual(first["SOFA_RESOLVED_PROFILE"], "sofa")
        self.assertEqual(second["SOFA_DECLARED_PROFILE"], "")
        self.assertEqual(second["SOFA_RESOLVED_PROFILE"], "")
        self.assertEqual(second["SOFA_CONFIG_PIN"], "pin-456")


if __name__ == "__main__":
    unittest.main()
