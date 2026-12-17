"""D1 guard: the protect-tests contract states the head-preimage contract.

The change rewrites the protect-tests sentence in ``DELIVERY_CONTRACTS``
(src/sofa/delivery.py) so it states that a mutation's old is an exact preimage
of the merged head (or a new-file edit), that the permitted set is the task's
declared touchpoints plus the new-test allowance, and that a stale preimage
returns as a correction, not a skip. The needles pin the documented
requirement, not the current output, so this case is red until implement lands
the sentence. The implement contract and the shared EDIT text are a promised
boundary: they stay unchanged, and the declared mutation edits them to prove it.
"""
import unittest

from sofa.delivery import DELIVERY_CONTRACTS, EDIT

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
        # Promised boundary: implement contract and EDIT text stay byte-identical.
        self.assertEqual(EDIT, UNCHANGED_EDIT)
        self.assertEqual(
            DELIVERY_CONTRACTS["implement"],
            "Implement only the linked criteria in the permitted files. Return nonempty edits. "
            "Edits may be empty when the reply carries per-criterion acknowledgement with "
            "file:line evidence that head already satisfies the linked criterion. " + EDIT,
        )


if __name__ == "__main__":
    unittest.main()
