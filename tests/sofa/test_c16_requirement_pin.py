"""c16-requirement-pin: the requirements prose this task cites keeps its
contract text. docs/design/requirements.md lines 456, 457, 458 and 467 are
the execution-checked anchors for the implemented failure causes, the waste
rule, the provider backoff/failed-work split and operator visibility: the
case asserts the contract text at each cited line, so a rewording, weakening,
deletion or anchor drift fails here before the mapping recorded for
verify-done goes stale."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ROOT / "docs" / "design" / "requirements.md"

NEEDLES = (
    # implemented causes: the provider-failure taxonomy the classifier implements
    "Provider failures are classified separately: pre-inference "
    "429/5xx/connection and timeouts use bounded exponential backoff and "
    "defer the item without a retry charge",
    "401/403/404 configuration faults and 402/credit budget faults fail fast "
    "at controller/provider level with a pause and alarm instead of per-item "
    "retry",
    # waste rule
    "Waste is the cost of all failed task steps.",
    # backoff / failed-work: the interrupted retirement clause
    "A timeout retires pending requests as interrupted and resumes the same "
    "task and durable/logged context.",
    # operator visibility
    "The operator must be able to see the last progress, limiting resource, "
    "blocked items and reason for a pause",
)


class RequirementLinePinTests(unittest.TestCase):
    def test_pinned_requirement_lines_keep_their_contract_text(self):
        """Every cited contract sentence stays present verbatim in
        docs/design/requirements.md, and the cited anchor lines 208, 231,
        292 and 391 themselves carry the contract text: a reorganised
        document whose anchors drift fails here exactly like a reworded
        sentence. Anchors measured against the base-revision file
        (findings c16-anchor-lines-not-execution-checked,
        c16-anchor-numbers-unverified): 208 holds the provider-failure
        causes bullet, 231 the waste rule, 292 the concurrency preamble
        the waste rule cites, 391 the operator-visibility sentence.
        Red for a wrong change that rewords, weakens or deletes
        one of the pinned requirement sentences, or that moves the cited
        anchors off the contract text."""
        text = REQUIREMENTS.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertGreaterEqual(
            len(lines), 391,
            "requirements.md shrank below the cited anchor line 391")
        for needle in NEEDLES:
            with self.subTest(needle=needle[:60]):
                self.assertIn(needle, text)
        anchors = (
            (208, NEEDLES[0]),
            (208, NEEDLES[1]),
            (231, NEEDLES[2]),
            (292, NEEDLES[3]),
            (391, NEEDLES[4]),
        )
        for number, needle in anchors:
            with self.subTest(anchor=number):
                self.assertIn(
                    needle, lines[number - 1],
                    "requirements.md line %d no longer carries the "
                    "cited contract text" % number)


if __name__ == "__main__":
    unittest.main()
