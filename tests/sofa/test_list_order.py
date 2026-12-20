"""Guards for the claim-ordered queue surface (criterion C3).

`build_queue` and `Store.ready_ordered` do not exist at the protection base, so
nothing here is imported at module level: every case resolves the new symbols
inside the test body. Importing this module at base must stay clean (the full
suite imports every registered test module), while each case still fails on its
own at the reverted base and passes once the implementation lands.

The cases pin the controller claim order, not the code's current output: step
order first, then the Store._order key (priority, started-issue, age,
attempts, id) within a step, matching ``Store.claim_ready_from``.
"""

import tempfile
import unittest
from unittest import mock

from sofa.storage import Store


def _fake_selector(steps, name):
    """Isolate the ordering contract from controller label plumbing.

    Returns the (labels, excluded, type) selector shape build_queue consumes,
    one queue label per step name, so the cases do not depend on the real
    controller.step_selector mapping.
    """
    return (("sofa:q-" + name,),), (), None


class _QueueBase(unittest.TestCase):
    def _store(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        return Store(self._tmp.name)

    def _task(self, store, title, priority, labels):
        return store.create(title=title, labels=list(labels), priority=priority)


class SameStepPriorityOrder(_QueueBase):
    def test_same_step_priority_zero_precedes_priority_two_in_build_queue(self):
        from sofa.tasklist import build_queue

        store = self._store()
        # Priority-2 is created FIRST so record arrival order contradicts the claim key: a queue that
        # returns ready rows without applying _order yields [high, low] and fails the assertion below.
        high = self._task(store, "high prio created first", 2, ("sofa:q-alpha",))
        low = self._task(store, "low prio created second", 0, ("sofa:q-alpha",))
        with mock.patch("sofa.controller.step_selector", _fake_selector, create=True), \
                mock.patch("sofa.tasklist.step_selector", _fake_selector, create=True):
            rows = build_queue(store, ["alpha"])
        self.assertEqual([row["id"] for row in rows], [low["id"], high["id"]])


class StepFirstOrder(_QueueBase):
    def test_step_order_beats_priority_across_steps_in_build_queue(self):
        from sofa.tasklist import build_queue

        store = self._store()
        first_step = self._task(store, "first step low prio", 2, ("sofa:q-alpha",))
        second_step = self._task(store, "second step high prio", 0, ("sofa:q-beta",))
        with mock.patch("sofa.controller.step_selector", _fake_selector, create=True), \
                mock.patch("sofa.tasklist.step_selector", _fake_selector, create=True):
            rows = build_queue(store, ["alpha", "beta"])
        self.assertEqual([row["id"] for row in rows], [first_step["id"], second_step["id"]])


class StoreReadyOrderedMatchesClaimOrder(_QueueBase):
    def test_ready_ordered_matches_ready_from_and_priority_key(self):
        store = self._store()
        # Priority-2 created first: only an implementation that applies the claim key returns [low, high],
        # so dropping _order (a ready_from passthrough) flips this case red instead of matching by luck.
        high = self._task(store, "high prio created first", 2, ("sofa:q-alpha",))
        low = self._task(store, "low prio created second", 0, ("sofa:q-alpha",))
        records = store.records()
        labels = ("sofa:q-alpha",)
        ready_ordered = getattr(Store, "ready_ordered", None)
        if ready_ordered is None:
            self.fail("Store.ready_ordered is absent at this revision (protection base)")
        ordered = [row["id"] for row in ready_ordered(store, records, labels=labels)]
        self.assertEqual(ordered, [low["id"], high["id"]])
        # Row set, not arrival order: ready_from is the filter, ready_ordered adds the claim key.
        self.assertEqual(sorted(ordered),
                         sorted(row["id"] for row in store.ready_from(records, labels=labels)))
        claimed = store.claim_ready_from(records, "guard-actor", labels=labels)
        self.assertEqual(claimed["id"], low["id"])


if __name__ == "__main__":
    unittest.main()
