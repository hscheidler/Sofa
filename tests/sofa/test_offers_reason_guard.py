"""C4 guard: offers blocker reasons name why prerequisites hold."""
import tempfile
import unittest
from pathlib import Path

from sofa import decisions
from sofa.storage import Store


class OffersReasonGuardTests(unittest.TestCase):
    def dependent(self, store, prereq_id, title):
        dependent = store.create(
            title=title,
            description="d",
            issue_type="task",
            labels=["sofa:q-ready-for-implementation"],
            metadata={"sofa": {"next_step": "implement", "parent": "sofa-entry"}},
        )
        store.link(dependent["id"], prereq_id, "blocks")
        return dependent

    def test_c4_offers_reason_names_prerequisite_and_state(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        (repo / ".sofa").mkdir()
        store = Store(repo)

        parked = store.create(
            title="parked prereq",
            description="d",
            issue_type="task",
            metadata={
                "sofa": {
                    "next_step": "parked",
                    "park_reason": "Correction limit 2 reached",
                }
            },
        )
        held = store.create(
            title="held prereq",
            description="d",
            issue_type="task",
            labels=["sofa:needs-inspection"],
        )
        d_parked = self.dependent(store, parked["id"], "dep parked")
        d_held = self.dependent(store, held["id"], "dep held")

        blockers = decisions.offers(store)["blockers"]
        reasons = {b["item"]: b["reason"] for b in blockers}
        self.assertTrue(blockers)
        for blocker in blockers:
            self.assertEqual(set(blocker), {"item", "reason"})
        self.assertIn(d_parked["id"], reasons)
        self.assertIn(d_held["id"], reasons)

        parked_reason = reasons[d_parked["id"]]
        self.assertNotEqual(parked_reason, [parked["id"]])
        self.assertIn(parked["id"], str(parked_reason))
        self.assertIn("Correction limit 2 reached", str(parked_reason))

        held_reason = reasons[d_held["id"]]
        self.assertNotEqual(held_reason, [held["id"]])
        self.assertIn(held["id"], str(held_reason))
        self.assertIn("held", str(held_reason))


if __name__ == "__main__":
    unittest.main()
