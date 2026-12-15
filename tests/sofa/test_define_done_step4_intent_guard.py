"""Guard: define-done step 4 states the revision-pin caveat as recorded intent.

Carries criterion c2-skill-caveat (sofa-cb8742d58500b7f5513ce03de8d01dd2):
step 4 must tell an author that a sha pin records intent and that the pinned
check runs against the candidate tree until execution is wired - recorded,
not yet enforced, never validated. Added by protect-tests before the text
exists, so the presence case is red at head by design and goes green when
implement lands the sentences; the negative case is green at head.
"""

import unittest
from pathlib import Path

SKILL = (
    Path(__file__).resolve().parent.parent.parent
    / "config"
    / "skills"
    / "process"
    / "define-done"
    / "SKILL.md"
)


def _step4_text() -> str:
    lines = SKILL.read_text(encoding="utf-8").splitlines()
    start = next(
        i for i, line in enumerate(lines) if line.startswith("4. Make every criterion")
    )
    body = [lines[start]]
    for line in lines[start + 1 :]:
        if not line.strip() or line.startswith(("5. ", "6. ", "7. ", "8. ")):
            break
        body.append(line)
    return " ".join(" ".join(body).split())


class Step4RevisionPinIntentGuard(unittest.TestCase):
    def test_step4_states_the_revision_pin_records_intent_and_the_check_runs_against_the_candidate_tree_until_execution_is_wired(self) -> None:
        """Criterion c2-skill-caveat: the caveat sentences exist in step 4."""
        t4 = _step4_text()
        self.assertIn("revision", t4, "step 4 must speak of the revision pin")
        self.assertIn("intent", t4, "step 4 must state the sha pin records intent")
        self.assertIn(
            "candidate tree",
            t4,
            "step 4 must state the pinned check runs against the candidate tree",
        )
        pending = (
            "not yet executed" in t4
            or "not yet enforced" in t4
            or "until execution is wired" in t4
        )
        self.assertTrue(
            pending,
            "step 4 must state the caveat is recorded but not yet executed/enforced",
        )
        self.assertIn(
            "never validated",
            t4,
            "step 4 must state the pinned check is never validated by running the sha",
        )

    def test_step4_does_not_claim_the_pin_is_validated_or_enforced(self) -> None:
        """Decision contract: the author reads recorded-not-yet-enforced, never validated."""
        t4 = _step4_text()
        self.assertNotIn(
            "is validated",
            t4,
            "step 4 must not claim the pinned check is validated",
        )
        self.assertNotIn(
            "is enforced",
            t4,
            "step 4 must not claim the pinned check is enforced",
        )


if __name__ == "__main__":
    unittest.main()
