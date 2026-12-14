"""Acceptance guards for the possibly-absent sofa/task-* branch hint in the research prompt.

Contract (task sofa-8a9ea1e7fb21829d6d4de639a6f02177, criteria c1/c8/c9): the prompt builder
must not promise the item's branch "is available as origin/<branch>" unconditionally. It must
describe the branch as present only if the remote ref exists, tell the model to verify with
`git rev-parse --verify --quiet origin/<branch>` before diffing, and treat an absent ref as
outside this sandbox — its absence is not a question for a human.
"""

import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_GATEWAY = (_ROOT / "src" / "sofa" / "gateway.py").read_text(encoding="utf-8")
_RUNNER = (_ROOT / "src" / "sofa" / "runner.py").read_text(encoding="utf-8")


class TestResearchBranchAgreement(unittest.TestCase):
    """c1/c8/c9: prompt describes the item branch as possibly absent, with a verify instruction."""

    def test_possibly_absent_branch_has_verify_instruction(self):
        """c1: a rev-parse --verify instruction is present; the unconditional promise is gone."""
        self.assertIn("rev-parse --verify", _GATEWAY)
        self.assertNotIn("is available as origin/<branch>", _GATEWAY)
        self.assertNotIn("is available as origin/<branch>", _RUNNER)

    def test_branch_presence_is_described_as_conditional(self):
        """c8: the branch is described as present only if the remote ref exists."""
        self.assertIn("only if", _GATEWAY)
        self.assertIn("rev-parse --verify", _GATEWAY)
        self.assertNotIn("is available as origin/<branch>", _GATEWAY)

    def test_absent_branch_is_not_a_human_question(self):
        """c9: an absent ref is outside this sandbox, not a question for a human."""
        self.assertIn("outside this sandbox", _GATEWAY)
        self.assertIn("not a question for a human", _GATEWAY)
