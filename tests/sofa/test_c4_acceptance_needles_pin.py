"""C4 companion pin: the conformance C4 acceptance needles stay intact.

The compiled conformance fixture is not collected by the unit command, so this
pins the acceptance assertions as file text: a candidate that deletes or
weakens them fails here at every check-build instead of silently at review.
"""

import unittest
from pathlib import Path

NEEDLES = (
    'self.assertEqual([f["head"] for f in meta()["delivery"]["open_findings"].values()],',
    'self.assertEqual({f["head"] for f in stored["review"]["findings"].values()},',
    'self.assertEqual({p["head"] for p in meta()["delivery"]["proofs"]}, {base})',
    'self.assertEqual({f["head"] for f in rework["previous_findings"].values()},',
)


class ConformanceNeedlesPin(unittest.TestCase):
    """The C4 acceptance assertions in the conformance fixture are not optional."""

    def test_the_conformance_c4_acceptance_needles_stay_intact(self):
        text = Path("tests/sofa/delivery_conformance.py").read_text(encoding="utf8")
        missing = [needle for needle in NEEDLES if needle not in text]
        self.assertEqual(missing, [], "conformance C4 acceptance assertions removed: " + str(missing))
