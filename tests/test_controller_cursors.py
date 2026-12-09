"""A stale delivery cursor label must be reconciled to the recorded ``next_step`` before dispatch, so the
controller does not claim a step the worker refuses as a lost claim and hold the item after burning retries."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller

DELIVERY = ("worktree", "related-tasks", "protect-tests", "implement", "check-build", "verify-done")
STEPS = {f"implement.{s}": {"delivery": True, "cursor": s} for s in DELIVERY}
STEPS["implement.adversarial-review"] = {"delivery": True, "cursor": "adversarial-review"}
STEPS["internal-intake.dedupe"] = {"queue": "internal-issues", "cursor": "dedupe"}


def reconcile(rows, steps=STEPS):
    """Call reconcile_cursors with a stubbed bd: ``list`` returns the rows, ``update`` is recorded."""
    updated = []
    events = []
    listed = []

    def fake_bd(_repo, _env, *args):
        if args and args[0] == "list":
            listed.append(args)
            return json.dumps(rows)
        updated.append(args)
        return "[]"

    with patch.object(controller, "bd", fake_bd), \
            patch.object(controller, "activity", lambda event, **fields: events.append(dict(event=event, **fields))):
        fixed = controller.reconcile_cursors(Path("/nonexistent"), {}, steps)
    return fixed, updated, events, listed


def row(labels, next_step):
    return {"id": "x", "labels": labels, "metadata": {"sofa": {"next_step": next_step}}}


class CursorReconcileTest(unittest.TestCase):
    def test_a_stale_cursor_beside_the_recorded_one_is_dropped(self):
        fixed, updated, events, _ = reconcile(
            [row(["sofa:next-check-build", "sofa:next-protect-tests"], "protect-tests")])
        self.assertEqual(fixed, 1)
        argv = updated[0]
        self.assertIn("--remove-label", argv)
        self.assertIn("sofa:next-check-build", argv)
        self.assertNotIn("sofa:next-protect-tests", argv)          # the recorded cursor is kept
        self.assertEqual([e["event"] for e in events], ["cursor.reconciled"])

    def test_a_cursor_that_mismatches_the_record_is_replaced(self):
        fixed, updated, _events, _ = reconcile([row(["sofa:next-verify-done"], "check-build")])
        self.assertEqual(fixed, 1)
        argv = updated[0]
        self.assertIn("sofa:next-verify-done", argv)               # dropped, as a remove value
        self.assertIn("--add-label", argv)
        self.assertIn("sofa:next-check-build", argv)

    def test_a_consistent_cursor_is_left_alone(self):
        fixed, updated, _events, _ = reconcile([row(["sofa:next-protect-tests"], "protect-tests")])
        self.assertEqual((fixed, updated), (0, []))

    def test_a_held_item_with_no_delivery_cursor_is_untouched(self):
        fixed, updated, _events, _ = reconcile([row(["sofa:needs-inspection"], "protect-tests")])
        self.assertEqual((fixed, updated), (0, []))

    def test_a_parked_item_loses_its_delivery_cursor(self):
        fixed, updated, _events, _ = reconcile([row(["sofa:next-check-build"], "parked")])
        self.assertEqual(fixed, 1)
        self.assertIn("sofa:next-check-build", updated[0])

    def test_a_planning_cursor_is_not_a_delivery_cursor(self):
        fixed, updated, _events, _ = reconcile([row(["sofa:next-dedupe"], "dedupe")])
        self.assertEqual((fixed, updated), (0, []))

    def test_without_delivery_steps_nothing_is_read_or_written(self):
        fixed, updated, _events, listed = reconcile([], steps={"internal-intake.dedupe": STEPS["internal-intake.dedupe"]})
        self.assertEqual((fixed, updated, listed), (0, [], []))


if __name__ == "__main__":
    unittest.main()
