"""A delivery cursor label must agree with the recorded ``next_step`` before dispatch: a stale or missing cursor
makes the controller claim the wrong step, and the worker refuses it as a lost claim and holds the item after
burning retries."""

import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller

DELIVERY = ("worktree", "related-tasks", "protect-tests", "implement", "check-build", "verify-done")
STEPS = {f"implement.{s}": {"delivery": True, "queue": "ready-for-implementation", "cursor": s} for s in DELIVERY}
STEPS["implement.referee"] = {"delivery": True, "queue": "ready-for-implementation", "cursor": "referee"}
STEPS["implement.worktree"]["first"] = True
STEPS["validate-and-merge.adversarial-review"] = {"delivery": True, "queue": "pull-request",
                                                  "cursor": "adversarial-review"}
STEPS["internal-intake.dedupe"] = {"queue": "internal-issues", "cursor": "dedupe"}


def reconcile(rows, steps=STEPS):
    """Call reconcile_cursors with a stubbed store: ``list`` returns the rows, ``update`` is recorded."""
    updated = []
    events = []
    listed = []

    class FakeStore:
        def __init__(self, _repo):
            pass

        def list(self, **kw):
            listed.append(kw)
            return rows

        def update(self, item, *, remove=(), add=(), **kw):
            updated.append({"item": item, "remove": list(remove), "add": list(add)})

    with patch.object(controller, "_store", lambda r: FakeStore(r)), \
            patch.object(controller, "activity",
                         lambda event, **fields: events.append(dict(event=event, **fields))):
        fixed = controller.reconcile_cursors(Path("/nonexistent"), {}, steps)
    return fixed, updated, events, listed


def row(labels, next_step):
    return {"id": "x", "labels": labels, "metadata": {"sofa": {"next_step": next_step}}}


READY = "sofa:q-ready-for-implementation"


class CursorReconcileTest(unittest.TestCase):
    def test_a_stale_cursor_beside_the_recorded_one_is_dropped(self):
        fixed, updated, events, _ = reconcile(
            [row([READY, "sofa:next-check-build", "sofa:next-protect-tests"], "protect-tests")])
        self.assertEqual(fixed, 1)
        self.assertIn("sofa:next-check-build", updated[0]["remove"])        # stale cursor dropped
        self.assertNotIn("sofa:next-protect-tests", updated[0]["remove"])  # recorded cursor kept
        self.assertEqual([e["event"] for e in events], ["cursor.reconciled"])

    def test_a_cursor_that_mismatches_the_record_is_replaced(self):
        fixed, updated, _events, _ = reconcile([row([READY, "sofa:next-verify-done"], "check-build")])
        self.assertEqual(fixed, 1)
        self.assertIn("sofa:next-verify-done", updated[0]["remove"])   # dropped
        self.assertIn("sofa:next-check-build", updated[0]["add"])       # added

    def test_a_missing_cursor_for_a_later_step_is_added(self):
        fixed, updated, _events, _ = reconcile([row([READY], "protect-tests")])
        self.assertEqual(fixed, 1)
        self.assertIn("sofa:next-protect-tests", updated[0]["add"])

    def test_a_fresh_task_at_the_first_step_is_left_alone(self):
        fixed, updated, _events, _ = reconcile([row([READY], "worktree")])
        self.assertEqual((fixed, updated), (0, []))

    def test_an_open_task_with_no_queue_labels_is_requeued_from_next_step(self):
        fixed, updated, events, _ = reconcile([row([], "referee")])
        self.assertEqual(fixed, 1)
        self.assertIn("sofa:q-ready-for-implementation", updated[0]["add"])
        self.assertIn("sofa:next-referee", updated[0]["add"])
        self.assertEqual(events[0]["event"], "cursor.reconciled")
        self.assertEqual(events[0]["next_step"], "referee")

    def test_operator_waiting_and_parked_tasks_are_not_requeued(self):
        fixed, updated, _events, _ = reconcile([
            {"id": "waiting", "labels": ["sofa:waiting"], "metadata": {"sofa": {"next_step": "referee"}}},
            {"id": "held", "labels": ["sofa:needs-inspection"],
             "metadata": {"sofa": {"next_step": "referee"}}},
            {"id": "parked", "labels": ["sofa:q-failed-work"],
             "metadata": {"sofa": {"next_step": "referee"}}},
        ])
        self.assertEqual((fixed, updated), (0, []))

    def test_a_stale_cursor_on_a_first_step_task_is_dropped(self):
        fixed, updated, _events, _ = reconcile([row([READY, "sofa:next-worktree"], "worktree")])
        self.assertEqual(fixed, 1)
        self.assertIn("sofa:next-worktree", updated[0]["remove"])

    def test_a_consistent_cursor_is_left_alone(self):
        fixed, updated, _events, _ = reconcile([row([READY, "sofa:next-protect-tests"], "protect-tests")])
        self.assertEqual((fixed, updated), (0, []))

    def test_a_parked_item_loses_its_delivery_cursor(self):
        fixed, updated, _events, _ = reconcile([row(["sofa:next-check-build"], "parked")])
        self.assertEqual(fixed, 1)
        self.assertIn("sofa:next-check-build", updated[0]["remove"])

    def test_a_planning_cursor_is_not_a_delivery_cursor(self):
        fixed, updated, _events, _ = reconcile([row(["sofa:next-dedupe"], "dedupe")])
        self.assertEqual((fixed, updated), (0, []))

    def test_without_delivery_steps_nothing_is_read_or_written(self):
        fixed, updated, _events, listed = reconcile([], steps={"internal-intake.dedupe": STEPS["internal-intake.dedupe"]})
        self.assertEqual((fixed, updated, listed), (0, [], []))


class ReconcileTimerTest(unittest.TestCase):
    """The run also reconciles cursors on a slow timer, so a runtime requeue (or crash) self-heals without a
    relaunch — the launch path only reconciles once."""

    def _controller(self, cursor_at):
        c = controller.Controller.__new__(controller.Controller)
        c.repo = Path("/nonexistent")
        c.env = {}
        c.steps = {}
        c.cursor_at = cursor_at
        return c

    def test_it_reconciles_when_due_and_paces_the_next_pass(self):
        import time
        calls = []
        c = self._controller(time.monotonic() + 1000)   # not due yet
        with patch.object(controller, "reconcile_cursors", lambda *a, **k: calls.append(1) or 0), \
                patch.object(controller, "activity"):
            c.maybe_reconcile_cursors()
            self.assertEqual(calls, [])                 # not due: nothing scanned
            c.cursor_at = 0
            c.maybe_reconcile_cursors()
            self.assertEqual(len(calls), 1)             # due: reconciled once
            self.assertGreater(c.cursor_at, time.monotonic())
            c.maybe_reconcile_cursors()
            self.assertEqual(len(calls), 1)             # paced: not again immediately


class DecisionsTickTimerTest(unittest.TestCase):
    """The controller runs decisions.tick on a timer so gate expiry and decision replay self-heal without a
    relaunch; the experiment loop and decisions CLI are not the only dispatchers."""

    def _controller(self, decisions_at):
        c = controller.Controller.__new__(controller.Controller)
        c.repo = Path("/nonexistent")
        c.decisions_at = decisions_at
        return c

    def test_it_ticks_decisions_when_due_and_paces_the_next_pass(self):
        import time
        from sofa import decisions
        calls, events = [], []
        c = self._controller(time.monotonic() + 1000)   # not due yet
        with patch.object(decisions, "tick", lambda store: calls.append(store) or []), \
                patch.object(controller, "_store", lambda repo: "store"), \
                patch.object(controller, "activity",
                             lambda event, **fields: events.append((event, fields))):
            c.maybe_tick_decisions()
            self.assertEqual(calls, [])                 # not due: nothing scanned
            c.decisions_at = 0
            with patch.object(decisions, "tick", lambda store: calls.append(store) or [{"state": "approved"}]):
                c.maybe_tick_decisions()
            self.assertEqual(calls, ["store"])
            self.assertGreater(c.decisions_at, time.monotonic())
            self.assertEqual(events[0][0], "decisions.ticked")
            c.maybe_tick_decisions()
            self.assertEqual(len(calls), 1)             # paced: not again immediately


if __name__ == "__main__":
    unittest.main()
