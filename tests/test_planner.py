"""The classification model override: a local flat-rate classifier for the classification steps only."""
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import project_planner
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


class HealthLabelTests(unittest.TestCase):
    """The step is claimed, health-checked and (so) labelled with the model that will actually run it."""

    def health(self, step, op):
        with patch.object(project_planner, "state_dir", lambda repo: Path("/state")), \
                patch.object(project_planner, "read_json", lambda path: op), \
                patch.object(project_planner, "local_file", lambda folder, name: Path("/state") / name), \
                patch.object(project_planner, "select_model", lambda private, operator, slot: operator), \
                patch.object(project_planner, "check_model", lambda op: None), \
                patch.object(project_planner, "check_research", lambda op: None), \
                patch.object(project_planner, "ledger_status", lambda repo: (None, None, None)):
            return project_planner.health(Path("/repo"), step=step)

    def test_a_classification_step_is_health_checked_and_labelled_with_the_classifier(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "classifier_model": "strata",
              "classifier_input_usd_per_token": 0, "classifier_output_usd_per_token": 0}
        for step in ("separate-defects", "classify", "classify-indirect"):
            with self.subTest(step=step):
                self.assertEqual(self.health(step, op)[0], "strata")

    def test_a_non_classification_step_keeps_the_planner(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "classifier_model": "strata"}
        self.assertEqual(self.health("dedupe", op)[0], "deepseek/deepseek-v4.1-flash-1017")

    def test_without_a_classifier_the_planner_is_kept(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017"}
        self.assertEqual(self.health("classify", op)[0], "deepseek/deepseek-v4.1-flash-1017")


if __name__ == "__main__":
    unittest.main()
