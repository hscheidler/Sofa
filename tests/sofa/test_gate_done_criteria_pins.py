"""Guards for task sofa-4bef28cb79acce8d5e2a2be7b4f6640b (final gate, criteria c10/c12).

c12 promises the done-criteria persistence in src/sofa/planning.py stays untouched:
the RUNNER_OWNED exclusion (so persisted criteria never re-enter the planning-input
digest) and the define-done projection branch that writes design + done_criteria onto
the item. The suite carried no case naming either site; these pins carry the promise.
"""

import unittest

from sofa import planning


SAMPLE_CRITERIA = [
    {"id": "c10", "kind": "executable", "check": "python -m ruff check .",
     "expected": "exit zero", "artifact": "config/process/process.sofa.yaml"},
]


class GateDoneCriteriaPersistencePins(unittest.TestCase):
    def test_done_criteria_stays_runner_owned_metadata(self):
        # done_criteria is written by the runner's own projection, so it must stay
        # outside planning_input(); dropping the key from RUNNER_OWNED would fold
        # persisted criteria back into the planning-input digest.
        self.assertIn("done_criteria", planning.RUNNER_OWNED)
        self.assertIn("design", planning.RUNNER_OWNED)
        meta = {"title": "gate task", "design": "d", "done_criteria": SAMPLE_CRITERIA,
                "step_runs": ["run-1"]}
        projected = planning.planning_input(meta)
        self.assertNotIn("done_criteria", projected)
        self.assertNotIn("design", projected)
        self.assertIn("title", projected)

    def test_settled_define_done_output_persists_design_and_criteria(self):
        # The define-done branch of _project_classify persists the settled design and
        # criteria onto the item metadata; dropping done_criteria from that update
        # silently loses the stored criteria for plan-tasks and verify-done.
        m = {}
        out = {"design": "the chosen approach", "criteria": SAMPLE_CRITERIA}
        question, _resume, reason, park, q, nxt = planning._project_classify(
            m, out, "ready-for-implementation", "plan-tasks", "define-done",
            None, {"id": "sofa-gate-probe"}, "run-1", {}, {"approval_gates": []})
        self.assertEqual(m.get("design"), "the chosen approach")
        self.assertEqual(m.get("done_criteria"), SAMPLE_CRITERIA)
        self.assertIsNone(question)
        self.assertIsNone(reason)
        self.assertIsNone(park)
        self.assertEqual(q, "ready-for-implementation")
        self.assertEqual(nxt, "plan-tasks")


if __name__ == "__main__":
    unittest.main()
