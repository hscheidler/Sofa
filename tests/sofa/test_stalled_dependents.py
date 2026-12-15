"""Acceptance guards for stalled-dependent attribution (criteria C1, C2, C3, C9).

Red until the implement step lands the storage helper and the report section.
Each case pins the documented contract, not current behaviour:
- C1: a dependent withheld by a parked prerequisite (metadata.sofa.next_step=parked)
  is listed in data['stalled'] with state 'parked'; render shows both ids.
- C2: a dependent withheld by a held prerequisite (label sofa:needs-inspection)
  is listed with state 'held'.
- C3: internal['stalled'] equals the number of dependents whose every open
  blocks prerequisite is parked or held, equals len(data['stalled']), and the
  rendered STALLED DEPENDENTS line shows the count.
- C9: the report's failed-work count and the stalled attribution agree on the
  same parked predicate (label sofa:q-failed-work OR next_step=parked).
"""
import tempfile
import unittest
from pathlib import Path

from sofa import report
from sofa.storage import Store


class StalledDependentsTests(unittest.TestCase):
    def store(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        (repo / ".sofa").mkdir()
        return repo, Store(repo)

    def build(self, repo, store):
        return report.build(store, repo / "ledger.db", str(repo), "sofa")

    def dependent(self, store, prereq_id, title="dependent task"):
        return store.create(title=title, description="d", issue_type="task",
                            labels=["sofa:q-ready-for-implementation"],
                            metadata={"sofa": {"next_step": "implement", "parent": "sofa-entry"}}), None and None or store.create(
            title=title, description="d", issue_type="task",
            labels=["sofa:q-ready-for-implementation"])

    def test_parked_prerequisite_names_dependent(self):
        repo, store = self.store()
        prereq = store.create(title="parked prereq", description="d", issue_type="task",
                              metadata={"sofa": {"next_step": "parked",
                                                 "park_reason": "Correction limit 2 reached"}})
        dependent = store.create(title="dependent task", description="d", issue_type="task",
                                 labels=["sofa:q-ready-for-implementation"],
                                 metadata={"sofa": {"next_step": "implement", "parent": "sofa-entry"}})
        store.link(dependent["id"], prereq["id"], "blocks")
        data = self.build(repo, store)
        entries = [e for e in data["stalled"] if e["dependent"] == dependent["id"]]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["prerequisite"], prereq["id"])
        self.assertEqual(entries[0]["state"], "parked")
        self.assertIn("Correction limit 2 reached", entries[0]["reason"])
        text = report.render(data)
        self.assertIn(prereq["id"], text)
        self.assertIn(dependent["id"], text)
        self.assertIn("parked", text)

    def test_held_prerequisite_names_dependent(self):
        repo, store = self.store()
        prereq = store.create(title="held prereq", description="d", issue_type="task",
                              labels=["sofa:needs-inspection"])
        dependent = store.create(title="dependent task", description="d", issue_type="task",
                                 labels=["sofa:q-ready-for-implementation"],
                                 metadata={"sofa": {"next_step": "implement", "parent": "sofa-entry"}})
        store.link(dependent["id"], prereq["id"], "blocks")
        data = self.build(repo, store)
        entries = [e for e in data["stalled"] if e["dependent"] == dependent["id"]]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["prerequisite"], prereq["id"])
        self.assertEqual(entries[0]["state"], "held")
        self.assertEqual(entries[0]["reason"], "held")
        text = report.render(data)
        self.assertIn(prereq["id"], text)
        self.assertIn(dependent["id"], text)

    def test_cascade_count_matches_stalled_dependents(self):
        repo, store = self.store()
        parked = store.create(title="parked prereq", description="d", issue_type="task",
                              metadata={"sofa": {"next_step": "parked", "park_reason": "stuck"}})
        held = store.create(title="held prereq", description="d", issue_type="task",
                            labels=["sofa:needs-inspection"])
        plain = store.create(title="plain open prereq", description="d", issue_type="task")
        d_parked = store.create(title="dep parked", description="d", issue_type="task",
                                labels=["sofa:q-ready-for-implementation"])
        store.link(d_parked["id"], parked["id"], "blocks")
        d_held = store.create(title="dep held", description="d", issue_type="task",
                              labels=["sofa:q-ready-for-implementation"])
        store.link(d_held["id"], held["id"], "blocks")
        d_both = store.create(title="dep both", description="d", issue_type="task",
                              labels=["sofa:q-ready-for-implementation"])
        store.link(d_both["id"], parked["id"], "blocks")
        store.link(d_both["id"], held["id"], "blocks")
        d_plain = store.create(title="dep plain", description="d", issue_type="task",
                               labels=["sofa:q-ready-for-implementation"])
        store.link(d_plain["id"], plain["id"], "blocks")
        data = self.build(repo, store)
        stalled = data["stalled"]
        dependents = {e["dependent"] for e in stalled}
        self.assertEqual(dependents, {d_parked["id"], d_held["id"], d_both["id"]})
        self.assertNotIn(d_plain["id"], dependents)
        self.assertEqual(data["internal"]["stalled"], 3)
        self.assertEqual(data["internal"]["stalled"], len(stalled))
        text = report.render(data)
        self.assertIn("STALLED DEPENDENTS (3)", text)
        self.assertIn(d_plain["id"], text) is None or self.assertNotIn("dep plain waits", text)

    def test_failed_work_count_agrees_with_stalled_attribution(self):
        repo, store = self.store()
        prereq = store.create(title="parked prereq", description="d", issue_type="task",
                              metadata={"sofa": {"next_step": "parked", "park_reason": "stuck"}})
        dependent = store.create(title="dependent task", description="d", issue_type="task",
                                 labels=["sofa:q-ready-for-implementation"])
        store.link(dependent["id"], prereq["id"], "blocks")
        data = self.build(repo, store)
        self.assertEqual(data["internal"]["failed_work"], 1)
        self.assertEqual([p["id"] for p in data["parked"]], [prereq["id"]])
        entries = [e for e in data["stalled"] if e["dependent"] == dependent["id"]]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["state"], "parked")


if __name__ == "__main__":
    unittest.main()
