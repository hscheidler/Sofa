"""Protection guard for the merge-conflict delivery step registration.

The merge-conflict change adds a ``merge-conflict`` entry to DELIVERY_CONTRACTS
(src/sofa/delivery.py) and to STEP_KEYS (src/sofa/implement.py). These cases pin
the promised registration: the contract exists, the runner's answer-shape lookup
resolves it, the documented outcome vocabulary is in the contract text, and the
unrelated steps stay untouched. A contract step without a STEP_KEYS entry makes
model_turn raise KeyError at dispatch, so the two registries must agree.
"""

import unittest

from sofa.delivery import DELIVERY_CONTRACTS
from sofa.implement import STEP_KEYS

UNTOUCHED_STEPS = ("related-tasks", "reproduce", "protect-tests", "implement",
                   "verify-done", "verify-quality", "adversarial-review")


class MergeConflictRegistrationGuard(unittest.TestCase):
    def test_merge_conflict_contract_and_step_key_are_registered_together(self):
        for step in UNTOUCHED_STEPS:
            with self.subTest(step=step):
                self.assertIn(step, DELIVERY_CONTRACTS)
                self.assertIn(step, STEP_KEYS)
        self.assertEqual(set(DELIVERY_CONTRACTS), set(STEP_KEYS))
        self.assertIn("merge-conflict", DELIVERY_CONTRACTS)
        self.assertIn("merge-conflict", STEP_KEYS)
        self.assertLessEqual({"outcome", "edits", "reason"},
                             set(STEP_KEYS["merge-conflict"]))
        for word in ("outcome", "resolved", "unresolvable", "edits", "reason"):
            self.assertIn(word, DELIVERY_CONTRACTS["merge-conflict"])

    def test_the_merge_conflict_step_is_declared_and_dispatchable(self):
        # A contract with no declared step is dead: `promote.merge` routes a conflict to a `merge-conflict`
        # step, so unless the profile declares it every conflicted item strands with a cursor no step can
        # claim. It must also be a model step, or the emitted step is never given a model to run.
        from sofa.implement import VALIDATE_MODEL
        from sofa.profile import ROOT, load_profile
        p, _versions = load_profile(ROOT, "sofa")
        proc, = [q for q in p["processes"] if q["name"] == "validate-and-merge"]
        graph = [s.strip() for s in proc["graph"].split("->")]
        self.assertIn("merge-conflict", graph)
        self.assertIn("merge-conflict", p["steps"])
        self.assertIn("merge-conflict", VALIDATE_MODEL)

    def test_the_dispatcher_accepts_every_validate_cursor(self):
        # `plan()` refuses a validate-and-merge cursor absent from VALIDATE_STEPS, while `promote.validate`
        # routes exactly REVIEW/MERGE/CONFLICT. A cursor in one set but not the other strands the step with
        # "unknown validation step" the moment the profile declares it, so the two must name the same steps.
        from sofa.implement import VALIDATE_STEPS
        from sofa.promote import CONFLICT, MERGE, REVIEW
        self.assertEqual(VALIDATE_STEPS, {REVIEW, MERGE, CONFLICT, "risk-audit"})
