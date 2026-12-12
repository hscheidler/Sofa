"""The local classifier (qwen/strata) is single-slot: a controller must not run two classification steps at once,
or they contend and each runs to its deadline instead of finishing. The classifier has its own worker slot, so a
classification turn does not consume a delivery slot."""

import os
import tempfile
import unittest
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

    def test_one_non_claim_probe_per_step_per_advance(self):
        calls = []

        def probe(repo, env, steps, name, claim=False):
            calls.append((name, claim))
            if claim:
                return [dict(id="item-" + name, title=name, labels=[])]
            return [dict(id="next", title=name, labels=[])]
        steps = {"first": dict(command=["true"]), "second": dict(command=["true"])}
        with tempfile.TemporaryDirectory() as tmp:
            with (mock.patch("sofa.controller.ready", side_effect=probe),
                  mock.patch("sofa.controller.new_step_log",
                             return_value=os.path.join(tmp, "planner.jsonl")),
                  mock.patch("sofa.controller.activity"),
                  mock.patch("sofa.project_planner.health", return_value=("local", None, [], None)),
                  mock.patch("sofa.controller.subprocess.Popen")):
                c = controller.Controller(tmp, {"SOFA_MAX_WORKERS": "3", "SOFA_STEP_LOG_DIR": tmp}, steps)
                c.advance()
        self.assertEqual(
            calls, [("first", False), ("first", True), ("second", False), ("second", True)])
        self.assertEqual(
            {issue: worker["step"] for issue, worker in c.workers.items()},
            {"item-first": "first", "item-second": "second"})


if __name__ == "__main__":
    unittest.main()
