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

from sofa import decisions, report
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
        """A ready-queue task that waits on `prereq_id`, so a stall is attributable to that prerequisite."""
        dependent = store.create(title=title, description="d", issue_type="task",
                                 labels=["sofa:q-ready-for-implementation"],
                                 metadata={"sofa": {"next_step": "implement", "parent": "sofa-entry"}})
        store.link(dependent["id"], prereq_id, "blocks")
        return dependent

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
        # `or []` keeps a missing section an assertion failure on this case, not a KeyError error: the guard must
        # fail on its own evidence, or the red proof cannot tell this case from an unrelated breakage.
        entries = [e for e in (data.get("stalled") or []) if e["dependent"] == dependent["id"]]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["prerequisite"], prereq["id"])
        self.assertEqual(entries[0]["state"], "parked")
        self.assertIn("Correction limit 2 reached", entries[0]["reason"])
        text = report.render(data)
        self.assertIn(prereq["id"], text)
        self.assertIn(dependent["id"], text)
        self.assertIn("parked", text)

    def test_parked_prerequisite_without_a_reason_uses_the_documented_fallback(self):
        # The reason arm has two paths: a recorded park_reason, and the documented fallback. A fixture that always
        # records one leaves the fallback unexecuted, so a regressed fallback renders an empty reason and every
        # other guard still passes.
        repo, store = self.store()
        prereq = store.create(title="parked prereq", description="d", issue_type="task",
                              metadata={"sofa": {"next_step": "parked"}})
        dependent = self.dependent(store, prereq["id"])
        data = self.build(repo, store)
        entries = [e for e in (data.get("stalled") or []) if e["dependent"] == dependent["id"]]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["prerequisite"], prereq["id"])
        self.assertEqual(entries[0]["state"], "parked")
        self.assertEqual(entries[0]["reason"], "parked without a recorded reason")
        text = report.render(data)
        self.assertIn(prereq["id"], text)
        self.assertIn(dependent["id"], text)
        self.assertIn("parked without a recorded reason", text)

    def test_held_prerequisite_names_dependent(self):
        repo, store = self.store()
        prereq = store.create(title="held prereq", description="d", issue_type="task",
                              labels=["sofa:needs-inspection"])
        dependent = store.create(title="dependent task", description="d", issue_type="task",
                                 labels=["sofa:q-ready-for-implementation"],
                                 metadata={"sofa": {"next_step": "implement", "parent": "sofa-entry"}})
        store.link(dependent["id"], prereq["id"], "blocks")
        data = self.build(repo, store)
        entries = [e for e in (data.get("stalled") or []) if e["dependent"] == dependent["id"]]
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
        stalled = data.get("stalled") or []
        dependents = {e["dependent"] for e in stalled}
        self.assertEqual(dependents, {d_parked["id"], d_held["id"], d_both["id"]})
        self.assertNotIn(d_plain["id"], dependents)
        self.assertEqual(data["internal"].get("stalled"), 3)
        self.assertEqual(data["internal"].get("stalled"), len(stalled))
        text = report.render(data)
        self.assertIn("STALLED DEPENDENTS (3)", text)
        self.assertNotIn(d_plain["id"], text)

    def test_offers_reason_names_parked_prerequisite(self):
        # C4: the offers blockers entry for a ready-queue dependent withheld by an open blocks prerequisite must
        # cite the prerequisite id and its park_reason (or 'held') through the shared stalled reason, not a bare
        # sorted id list: the bare list names the prerequisite but not why it still holds the dependent. Both
        # reason arms run here, so a regressed 'held' fallback cannot hide behind the parked arm.
        _, store = self.store()
        parked = store.create(title="parked prereq", description="d", issue_type="task",
                              metadata={"sofa": {"next_step": "parked", "park_reason": "Correction limit 2 reached"}})
        held = store.create(title="held prereq", description="d", issue_type="task",
                            labels=["sofa:needs-inspection"])
        d_parked = self.dependent(store, parked["id"], title="dep parked")
        d_held = self.dependent(store, held["id"], title="dep held")
        reasons = {b["item"]: b["reason"] for b in decisions.offers(store)["blockers"]}
        self.assertNotEqual(reasons[d_parked["id"]], [parked["id"]])
        self.assertIn(parked["id"], str(reasons[d_parked["id"]]))
        self.assertIn("Correction limit 2 reached", str(reasons[d_parked["id"]]))
        self.assertNotEqual(reasons[d_held["id"]], [held["id"]])
        self.assertIn(held["id"], str(reasons[d_held["id"]]))
        self.assertIn("held", str(reasons[d_held["id"]]))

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
        entries = [e for e in (data.get("stalled") or []) if e["dependent"] == dependent["id"]]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["state"], "parked")

    def test_a_closed_prerequisite_does_not_unstall_a_held_one(self):
        # prerequisite_state's closed arm is what keeps a satisfied prerequisite out of `outstanding`: without it a
        # closed row falls through to 'open', the mixed dependent is silently dropped from the section, and the
        # operator loses the attribution for the one prerequisite that still holds it.
        repo, store = self.store()
        closed = store.create(title="closed prereq", description="d", issue_type="task")
        held = store.create(title="held prereq", description="d", issue_type="task",
                            labels=["sofa:needs-inspection"])
        dependent = self.dependent(store, closed["id"])
        store.link(dependent["id"], held["id"], "blocks")
        store.close(closed["id"], "done")
        data = self.build(repo, store)
        entries = [e for e in (data.get("stalled") or []) if e["dependent"] == dependent["id"]]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["prerequisite"], held["id"])
        self.assertEqual(entries[0]["state"], "held")
        self.assertEqual(entries[0]["reason"], "held")
        self.assertEqual(data["internal"].get("stalled"), 1)
        text = report.render(data)
        self.assertIn("STALLED DEPENDENTS (1)", text)
        self.assertIn(held["id"], text)
        self.assertIn(dependent["id"], text)


if __name__ == "__main__":
    unittest.main()
