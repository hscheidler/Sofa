"""Guards for the define-done contract's revision-pin caveat.

c1-contract-caveat: CONTRACTS["define-done"] must name the optional revision
pin (a 40-hex sha recorded with a criterion) and state that the pin is
recorded but not yet enforced by run_criteria.

c3-caveat-truthful: the caveat must match the realised system. run_criteria
(sofa/checks.py) never reads `revision`, so a criterion that carries a pin
still executes and its record keeps the seven-key shape without a
`revision` key; the caveat text must not claim the pin is enforced.
"""

import tempfile
import unittest
from pathlib import Path

from sofa import checks
from sofa.planning import CONTRACTS

RECORD_KEYS = {"id", "command", "exit", "output", "truncated", "status", "reason"}


def caveat_text():
    return " ".join(CONTRACTS["define-done"].split())


class DefineDoneRevisionCaveatTests(unittest.TestCase):
    def test_the_define_done_contract_names_the_revision_pin_and_its_enforcement_gap(self):
        """c1-contract-caveat: the contract names the pin and its enforcement gap."""
        t = caveat_text()
        self.assertIn("revision", t)
        self.assertTrue(
            "not yet enforced" in t or "not yet executed" in t,
            "define-done contract must state the revision pin is not yet "
            "enforced/executed by run_criteria",
        )


class CaveatTruthfulTests(unittest.TestCase):
    def test_run_criteria_ignores_the_pin_and_the_caveat_does_not_claim_enforcement(self):
        """c3-caveat-truthful: pin inert at execution, caveat matches the system."""
        with tempfile.TemporaryDirectory() as tree:
            records = checks.run_criteria(
                tree,
                [{"id": "p", "kind": "executable", "check": "true", "revision": "a" * 40}],
                timeout=5,
                budget=5,
            )
        self.assertEqual(records[0]["status"], "executed")
        self.assertEqual(records[0]["exit"], 0)
        self.assertEqual(set(records[0]), RECORD_KEYS)
        self.assertNotIn("revision", records[0])
        source = Path(checks.__file__).read_text(encoding="utf-8")
        self.assertNotIn("revision", source)   # grep -c revision src/sofa/checks.py == 0
        t = caveat_text()
        self.assertTrue(
            "not yet enforced" in t or "not yet executed" in t,
            "caveat must not claim the pin is enforced by run_criteria",
        )
