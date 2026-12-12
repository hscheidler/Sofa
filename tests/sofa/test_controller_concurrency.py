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
    """C1-C3 guard: one non-claim ready() probe per eligible step, then that step's own claim."""

    @staticmethod
    def _spec(worker):
        # Worker shapes vary across fixtures; locate the dict that carries the step name.
        for candidate in (worker, worker[0] if isinstance(worker, tuple) else None,
                          getattr(worker, "worker", None), getattr(worker, "spec", None)):
            if isinstance(candidate, dict) and "step" in candidate:
                return candidate
        raise AssertionError(f"worker carries no step spec: {worker!r}")

    def test_one_non_claim_probe_per_step_per_advance(self):
        calls = []

        def probe(*args, **kwargs):
            # Signature-permissive on purpose: the capture works whether the controller passes
            # ready(repo, env, steps, name, claim) positionally or by keyword.
            name = kwargs.get("name", args[3] if len(args) > 3 else None)
            claim = kwargs.get("claim", args[4] if len(args) > 4 else False)
            calls.append((name, bool(claim)))
            # The same item for the probe and the claim: a controller that cross-checks its probe result
            # against the claimed item still sees one eligible step, so C1 measures probe count only.
            return [dict(id="item-" + str(name), title=str(name), labels=[])]
        # Queue steps with the fixture shape proven green by AccountingTests
        # .test_two_items_plan_at_once_up_to_the_worker_count: same five patches, same env, one claim per
        # eligible step per advance. Two prior command-step fixture iterations still errored inside the
        # command launch path (str tmp TypeError, missing timeout_seconds, residual error at 422c84e0),
        # so the guard rides the proven probe/claim path instead of a third guess.
        steps = {"first": dict(queue="first", cursor="first", timeout_seconds=60),
                 "second": dict(queue="second", cursor="second", timeout_seconds=60)}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            worker_proc = mock.MagicMock()
            worker_proc.pid = 4242
            worker_proc.returncode = None
            worker_proc.poll.return_value = None  # a just-launched worker is running, not already exited
            with (mock.patch("sofa.controller.ready", side_effect=probe),
                  mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity"),
                  mock.patch("sofa.project_planner.health", return_value=("local", None, [], None)),
                  mock.patch("sofa.controller.subprocess.Popen", return_value=worker_proc)):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3", "SOFA_STEP_LOG_DIR": str(root)},
                                          steps)
                c.advance()
        # C1: exactly one (name, False) probe per eligible step. C2: each claim belongs to its own
        # probe's step and follows it; cross-step order is not pinned. C3: the issue is registered
        # under its own step.
        self.assertEqual(len(calls), 4, calls)
        for name in ("first", "second"):
            with self.subTest(step=name):
                self.assertEqual(calls.count((name, False)), 1)
                self.assertEqual(calls.count((name, True)), 1)
                self.assertLess(calls.index((name, False)), calls.index((name, True)))
        self.assertEqual(
            {issue: self._spec(worker)["step"] for issue, worker in c.workers.items()},
            {"item-first": "first", "item-second": "second"})


if __name__ == "__main__":
    unittest.main()
