"""Guards for the concurrency values the classifier comment block cites.

config/process/process.sofa.yaml:425-427 is rewritten comment-only so it
names tests/sofa/test_gateway_deepseek_headroom.py as the guard for the
classifier route cap 8 and the profile per_provider strata 4. These cases
pin what must not change while that comment is rewritten.
"""

import unittest
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[2] / "config" / "process" / "process.sofa.yaml"


class SchedulerConcurrencyValueGuard(unittest.TestCase):
    """A comment-only rewrite must not move the values the comment cites."""

    def test_per_provider_stays_strata_four_copilot_one(self) -> None:
        text = PROFILE.read_text(encoding="utf-8")
        self.assertEqual(
            text.count("    per_provider: { strata: 4, copilot: 1 }"),
            1,
            "per_provider must stay { strata: 4, copilot: 1 }: the comment "
            "rewrite is comment-only",
        )

    def test_classifier_slot_count_stays_four(self) -> None:
        text = PROFILE.read_text(encoding="utf-8")
        self.assertEqual(text.count("\n    classifier: 4\n"), 1)

    def test_classifier_comment_block_stays_comment_only(self) -> None:
        text = PROFILE.read_text(encoding="utf-8")
        marker = "  concurrency:\n"
        head, sep, tail = text.partition(marker)
        self.assertTrue(sep, "the scheduling concurrency block must stay present")
        lines = head.split("\n")
        while lines and not lines[-1]:
            lines.pop()
        block = lines[-5:]
        self.assertEqual(len(block), 5)
        for line in block:
            self.assertTrue(
                line.startswith("  #"),
                f"the classifier comment lines must stay comments, got: {line!r}",
            )
        self.assertIn("    classifier: 4\n", tail)

    def test_classifier_comment_cites_the_guard_file(self) -> None:
        text = PROFILE.read_text(encoding="utf-8")
        self.assertIn(
            "tests/sofa/test_gateway_deepseek_headroom.py",
            text,
            "the classifier comment must name the guard test by file name",
        )
        self.assertNotIn(
            "(gateway max_parallel_requests 8)",
            text,
            "the stale gateway attribution must stay replaced by the guard reference",
        )


if __name__ == "__main__":
    unittest.main()
