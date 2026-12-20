"""Guards that the cause-based finding dedup key stays documented on all three surfaces.

C6 pins the agreement between the adversarial-review delivery contract, the review-coordinator
skill and the process definition: the dedup key is attribution + location + cause, and `cause` is
the reviewer-declared stable token a restated finding copies from `previous_findings`.
"""

import unittest
from pathlib import Path

from sofa.delivery import DELIVERY_CONTRACTS


ROOT = Path(__file__).resolve().parents[2]


class ReviewCauseContract(unittest.TestCase):
    def test_contracts_and_docs_agree_on_cause_key(self):
        contract = DELIVERY_CONTRACTS["adversarial-review"]
        self.assertIn("records with cause,attribution,location,scenario,expected,observed,", contract)
        self.assertIn("Copy the `cause` from previous_findings", contract)
        self.assertIn("a new cause is only for a problem the previous round did not report", contract)

        skill = (ROOT / "config" / "skills" / "review" / "review-change-coordinator" / "SKILL.md").read_text(encoding="utf8")
        self.assertIn("Deduplicate by `cause`, not by", skill)
        self.assertIn("copy the `cause` from the previous finding", skill)
        self.assertIn("A new `cause` is only for a problem the previous round did not report", skill)

        doc = (ROOT / "docs" / "design" / "process-definition.md").read_text(encoding="utf8")
        self.assertIn("`signature` | `attribution` + `location` + `cause`", doc)
        self.assertIn("a restated finding copies the previous round's `cause` from `previous_findings`", doc)


if __name__ == "__main__":
    unittest.main()
