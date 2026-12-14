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
