"""Fail-closed citation-gate regression sensors.

Restores the report's broken reproduction sensor (criterion C1-original-repro):
the original file died with an AttributeError ('PosixPath' object has no
attribute 'split') and was absent from the tree. Both cases assert the
documented contract, never the current output.

CitationGateFailClosedRepro carries C1-original-repro: a gated step with a
bound snapshot refuses a design that cites a path the snapshot does not
contain, so a refused citation never reaches a gate as if it had been checked.

StrictWiringGuard carries C9-gate-composes-strict: the gate verifies through
citations.resolve in strict mode, so a citation the snapshot cannot verify is
refused instead of silently skipped. The stub mirrors the documented strict
contract: non-strict verification degrades an unverifiable source to a skip,
strict mode surfaces it. The wrong change this catches is a call site that
verifies without strict mode and passes the unchecked citation.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa.planning import citation_gate


class CitationGateFailClosedRepro(unittest.TestCase):
    def test_missing_cited_path_refuses(self):
        with tempfile.TemporaryDirectory() as root:
            design = "Design: see src/sofa/absent_module.py:1-2 for the contract."
            with self.assertRaises(Refused) as refused:
                citation_gate(Path(root), [design])
        self.assertIn("src/sofa/absent_module.py", str(refused.exception))


class StrictWiringGuard(unittest.TestCase):
    def test_gate_refuses_what_only_strict_verification_surfaces(self):
        def verifier(tree, value, strict=False):
            return "cannot verify: " + value if strict else ""

        with mock.patch("sofa.citations.resolve", side_effect=verifier):
            with self.assertRaises(
                Refused,
                msg="gate passed a citation the verifier cannot check; "
                "the call site does not request strict verification",
            ):
                citation_gate(object(), ["src/sofa/planning.py:1-2"])


if __name__ == "__main__":
    unittest.main()
