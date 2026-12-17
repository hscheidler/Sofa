"""Guards for the staleness-note bullet in the verify-done skill's step 5."""

import unittest
from pathlib import Path

VERIFY_DONE = (
    Path(__file__).resolve().parents[2]
    / "config"
    / "skills"
    / "process"
    / "verify-done"
    / "SKILL.md"
)


def step_five() -> str:
    """Return the step 5 numbered item with all of its sub-bullets."""
    text = VERIFY_DONE.read_text(encoding="utf-8")
    start = text.index("5. Verify each done criterion")
    end = text.index("\n6. For a defect", start)
    return text[start:end]


def step_five_bullets() -> list[str]:
    """Return step 5's sub-bullet blocks with wrapped lines joined."""
    blocks: list[str] = []
    for line in step_five().splitlines():
        if line.lstrip().startswith("- "):
            blocks.append(" ".join(line.split()))
        elif line.startswith("     ") and blocks:
            blocks[-1] += " " + " ".join(line.split())
    return blocks


class VerifyDoneStalenessBulletGuard(unittest.TestCase):
    """The staleness bullet scores on executed evidence and never flips a pass."""

    def test_step5_gains_a_staleness_bullet_scored_on_executed_evidence(
        self,
    ) -> None:
        hits = [
            bullet
            for bullet in step_five_bullets()
            if "stale" in bullet
            and "executed evidence" in bullet
            and "reported" in bullet
            and "never flips a pass to fail" in bullet
        ]
        self.assertTrue(
            hits,
            "verify-done step 5 must carry the staleness bullet: a flagged "
            "criterion is still scored on executed evidence, the staleness "
            "note is reported and never flips a pass to fail by itself",
        )


class VerifyDoneStepFivePinsStay(unittest.TestCase):
    """Adding the bullet must not rewrite step 5 or any other step."""

    def test_step5_keeps_the_four_existing_sub_bullets(self) -> None:
        text = " ".join(step_five().split())
        self.assertIn(
            "a criterion that names a unittest case is checked against the "
            "runner's",
            text,
        )
        self.assertIn("execute, is unverifiable: report it as such", text)
        self.assertIn("fast path) is not a sensor: say so", text)
        self.assertIn("score the criterion for the task it belongs to", text)
        self.assertIn(
            "a criterion the runner flags as stale is still scored on the "
            "executed evidence",
            text,
            "step 5 gains the staleness bullet; a reverted change fails here",
        )

    def test_steps_outside_five_keep_their_own_semantics(self) -> None:
        text = VERIFY_DONE.read_text(encoding="utf-8")
        for heading in (
            "1. Take the change from the workspace itself",
            "2. Check the sensors before the change",
            "3. Check the same for every other test",
            "4. Check the change stayed in scope",
            "6. For a defect",
            "7. Take the project's full checks",
            "8. Check the promises the design states",
            "9. Report what you could not check",
            "10. Emit per-criterion signals",
        ):
            self.assertIn(heading, text)
        joined = " ".join(text.split())
        self.assertEqual(
            joined.count("never flips a pass to fail"),
            1,
            "the staleness rule lives only in step 5",
        )
