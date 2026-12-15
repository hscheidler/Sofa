"""The local classifier (qwen/strata) is single-slot: a controller must not run two classification steps at once,
or they contend and each runs to its deadline instead of finishing. The classifier has its own worker slot, so a
classification turn does not consume a delivery slot."""

import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
