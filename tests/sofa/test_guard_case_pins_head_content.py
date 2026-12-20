"""D1 guard: the protect-tests contract states the head-preimage contract.

The change rewrites the protect-tests sentence in ``DELIVERY_CONTRACTS``
(src/sofa/delivery.py) so it states that a mutation's old is an exact preimage
of the merged head (or a new-file edit), that the permitted set is the task's
declared touchpoints plus the new-test allowance, and that a stale preimage
returns as a correction, not a skip. The needles pin the documented
requirement, not the current output, so this case is red until implement lands
the sentence. The shared EDIT text stays a promised boundary; the implement
contract is pinned to the documented editless-acknowledgement and scope_expansion
wording.
"""
import unittest

from diwan import Refused
from sofa.delivery import DELIVERY_CONTRACTS, EDIT, acknowledgement

CONTRACT_NEEDLES = (
    "differential proof",
    "optional",
    "new-test allowance",
    "declared touchpoints",
    "stale preimage",
    "falls back",
)

UNCHANGED_EDIT = ("edits is an array of {path,old,new}: to change a file that already exists, "
                  "give a non-empty old that matches that file exactly once; use an empty old "
                  "only to create a file that does not yet exist.")


class ProtectContractHeadContentGuard(unittest.TestCase):
    def test_d1_protect_tests_contract_states_the_head_preimage_contract(self):
        sentence = DELIVERY_CONTRACTS["protect-tests"]
        for needle in CONTRACT_NEEDLES:
            with self.subTest(needle=needle):
                self.assertIn(needle, sentence)
        # Promised boundary: the shared EDIT text stays byte-identical; the implement contract
        # pins the documented editless-acknowledgement and scope_expansion guidance.
        self.assertEqual(EDIT, UNCHANGED_EDIT)
        self.assertEqual(
            DELIVERY_CONTRACTS["implement"],
            "Implement the linked criteria in the permitted files. Return edits when changes are needed. "
            "Edits may be empty or omitted when the reply carries per-criterion acknowledgement with "
            "head evidence (path plus symbol or content excerpt, or file:line as a hint) that head "
            "already satisfies the linked criteria; do not invent edits to fill the response. Declare "
            "any needed path outside the permitted files in scope_expansion: an array of {path, reason} "
            "objects. Line numbers in inputs are hints only; locate code by path, symbol or content. "
            + EDIT,
        )
        self.assertIn("scope_expansion", DELIVERY_CONTRACTS["protect-tests"])
        self.assertNotIn("Return nonempty edits", DELIVERY_CONTRACTS["implement"])


class EmptyEditsAcknowledgementGuard(unittest.TestCase):
    """The no-op allowance is conditional: it needs a citation a reader can resolve in head.

    src/sofa/delivery.py accepts an empty implement reply only when the reply acknowledges every
    linked criterion with head file evidence. These cases pin both halves: a citable acknowledgement
    (with or without a line hint, including a stale line) passes, and a missing, incomplete or
    unresolvable path is refused, so an unverified no-op never reaches the checks as though work had
    landed.
    """

    HEAD = {"src/sofa/delivery.py": 520, "tests/sofa/test_guard_case_pins_head_content.py": 90}
    DEFINED = {"C5": {"artifact": "tests/sofa/test_guard_case_pins_head_content.py"}}

    def test_empty_edits_with_a_citable_acknowledgement_are_accepted(self):
        reply = {"edits": [], "acknowledgement": [{"id": "C5", "evidence": "src/sofa/delivery.py:49"}]}
        self.assertEqual(acknowledgement(reply, self.DEFINED, self.HEAD.get),
                         {"C5": "src/sofa/delivery.py:49"})

    def test_empty_edits_without_an_acknowledgement_are_refused(self):
        with self.assertRaises(Refused):
            acknowledgement({"edits": []}, self.DEFINED, self.HEAD.get)

    def test_acknowledgement_missing_a_criterion_is_refused(self):
        reply = {"edits": [], "acknowledgement": [{"id": "C5", "evidence": "src/sofa/delivery.py:49"}]}
        with self.assertRaises(Refused):
            acknowledgement(reply, {"C5": {}, "C6": {}}, self.HEAD.get)

    def test_acknowledgement_accepts_path_without_line_and_stale_line_hint(self):
        for where in ("src/sofa/delivery.py", "src/sofa/delivery.py:9000"):
            with self.subTest(evidence=where):
                reply = {"edits": [], "acknowledgement": [{"id": "C5", "evidence": where}]}
                self.assertEqual(acknowledgement(reply, self.DEFINED, self.HEAD.get),
                                 {"C5": where})

    def test_acknowledgement_citing_missing_path_is_refused(self):
        for where in ("src/sofa/missing.py:3", "src/sofa/missing.py"):
            with self.subTest(evidence=where):
                reply = {"edits": [], "acknowledgement": [{"id": "C5", "evidence": where}]}
                with self.assertRaises(Refused):
                    acknowledgement(reply, self.DEFINED, self.HEAD.get)


if __name__ == "__main__":
    unittest.main()
