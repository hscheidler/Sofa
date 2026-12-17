"""c16-requirement-pin: the requirements prose this task cites keeps its
contract text. docs/design/requirements.md lines 456, 457, 458 and 467 are
the operator-confirmed anchors for the implemented failure causes, the waste
rule, the provider backoff/failed-work split and operator visibility. The
needles are the documented contract sentences themselves, so a rewording,
weakening or deletion of any of them fails here before the mapping recorded
for verify-done goes stale."""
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
        docs/design/requirements.md, and the document keeps at least 467
        lines so the cited anchor line numbers stay addressable. Red for a
        wrong change that rewords, weakens or deletes one of the pinned
        requirement sentences."""
        text = REQUIREMENTS.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertGreaterEqual(
            len(lines), 467,
            "requirements.md shrank below the cited anchor line 467")
        for needle in NEEDLES:
            with self.subTest(needle=needle[:60]):
                self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
