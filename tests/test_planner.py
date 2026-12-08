"""The classification model override: a local flat-rate classifier for the classification steps only."""
import unittest

from sofa.project_planner import classifier_op

OP = {"model": "deepseek/deepseek-v4.1-flash-1017", "input_usd_per_token": 2e-8, "output_usd_per_token": 2e-7,
      "classifier_model": "strata", "classifier_input_usd_per_token": 0, "classifier_output_usd_per_token": 0}


class ClassifierOpTests(unittest.TestCase):
    def test_classification_steps_use_the_local_classifier_at_zero_cost(self):
        for step in ("separate-defects", "classify", "classify-indirect"):
            got = classifier_op(OP, step)
            self.assertEqual(got["model"], "strata")
            self.assertEqual((got["input_usd_per_token"], got["output_usd_per_token"]), (0, 0))

    def test_other_steps_keep_the_planner(self):
        for step in ("dedupe", "define-done", "plan-tasks", "understand-problem", "scope-check"):
            self.assertEqual(classifier_op(OP, step)["model"], OP["model"])

    def test_no_classifier_configured_leaves_the_op_unchanged(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017"}
        self.assertEqual(classifier_op(op, "separate-defects")["model"], op["model"])


if __name__ == "__main__":
    unittest.main()
