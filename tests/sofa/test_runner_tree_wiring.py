"""Regression guards for threading the read-only revision tree through runner validation.

Contract under guard (sofa-679a13a6f55b60f38ea987ba0748c82d): validate_step keeps an
optional ``tree=None`` keyword so every existing caller stays green, forwards that
tree to planning.checked_output, and still surfaces a planning refusal as ValueError
so the corrective loop re-asks it. The tree is the read-only snapshot source opened
in runner.dispatch, and it must reach the citation resolution checked_output runs, so
an answer citing a path absent at the base revision is refused instead of passing
silently (criterion C10).
"""

import json
import unittest
from unittest.mock import patch

from diwan import Refused

from sofa.runner import FIELDS, validate_step


PIN = {"step": "define-done", "policy": {"ranks": {}}}
ITEM = {"id": "sofa-fixture", "metadata": {"sofa": {}}}
BUNDLE = {"step": "define-done"}
CONTEXT = {}
# A define-done answer that already passes result()'s own shape check: validate_report
# demands complete retrospective and hand-over blocks before the tree wiring runs.
RETRO = {**dict.fromkeys(FIELDS["retrospective"], "none"), "cheaper": "unsure"}
HANDOVER = {**dict.fromkeys(FIELDS["handover"], "none")}
ANSWER = {"design": "Serve the existing read paths", "criteria": [],
          "retrospective": RETRO, "handover": HANDOVER}
TEXT = json.dumps(ANSWER)


class TreeWiringGuard(unittest.TestCase):
    def test_validate_step_callers_without_a_tree_stay_green(self):
        # C8 sensor: tree stays optional with a None default, so a caller passing the
        # five original arguments positionally keeps working. Fails if the kwarg is
        # added without its default and every existing caller raises TypeError.
        with patch("sofa.planning.checked_output", return_value={"design": "ok"}):
            out = validate_step(PIN, ITEM, BUNDLE, CONTEXT, TEXT)
        self.assertEqual(out, {"design": "ok"})

    def test_validate_step_still_surfaces_the_planning_refusal_as_valueerror(self):
        # C9 sensor: the tree threading must not move the contract check off the
        # ValueError path; the corrective loop re-asks only a ValueError refusal.
        with patch("sofa.planning.checked_output",
                   side_effect=Refused("missing text: design")) as checked:
            with self.assertRaisesRegex(ValueError, "missing text: design"):
                validate_step(PIN, ITEM, BUNDLE, CONTEXT, TEXT)
        self.assertEqual(checked.call_args.args, (PIN, ITEM, ANSWER, CONTEXT))

    def test_validate_step_forwards_the_tree_to_checked_output(self):
        # C10 sensor: the snapshot tree reaches checked_output, so the citations in a
        # planning answer are resolved against the base revision instead of being
        # silently skipped. Fails while validate_step drops the tree (4-arg call)
        # back at src/sofa/runner.py:374, the wiring before the tree was threaded.
        tree = "/source"
        with patch("sofa.planning.checked_output", return_value={"design": "ok"}) as checked:
            out = validate_step(PIN, ITEM, BUNDLE, CONTEXT, TEXT, tree=tree)
        self.assertEqual(out, {"design": "ok"})
        self.assertEqual(checked.call_args.args, (PIN, ITEM, ANSWER, CONTEXT))
        self.assertEqual(checked.call_args.kwargs.get("tree"), tree)


if __name__ == "__main__":
    unittest.main()
