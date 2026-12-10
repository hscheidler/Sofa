"""The local classifier (qwen/strata) is single-slot: a controller must not run two classification steps at once,
or they contend and each runs to its deadline instead of finishing."""

import unittest

from sofa import controller


class ClassifierSlotTests(unittest.TestCase):
    def controller_with(self, *running):
        c = controller.Controller.__new__(controller.Controller)
        c.steps = {"p.classify": {"cursor": "classify"}, "p.classify-indirect": {"cursor": "classify-indirect"},
                   "p.design": {"cursor": "design"}, "p.implement": {"cursor": "implement"}}
        c.workers = {step: controller.Worker({"step": step, "issue": step}, 0, []) for step in running}
        return c

    def test_no_classification_running_leaves_the_slot_free(self):
        self.assertTrue(self.controller_with("p.design", "p.implement").classifier_slot_free())

    def test_a_running_classification_holds_the_slot(self):
        for step in ("p.classify", "p.classify-indirect"):
            with self.subTest(step=step):
                self.assertFalse(self.controller_with(step).classifier_slot_free())


if __name__ == "__main__":
    unittest.main()