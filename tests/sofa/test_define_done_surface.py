"""C4 guard: a define-done answer whose design adds a caller-visible CLI subcommand
carries at least one executable criterion that actually runs it.

A checklist-only criterion (or a --help-only one, which never executes the
surface) must be refused with 'new subcommand needs an executable criterion
that runs it', and the documented executable check form
``PYTHONPATH=src python -m sofa.project list`` must be accepted.
"""

import unittest

from diwan import Refused

from sofa import planning


# Minimal plannable assessment so checked_output reaches the define-done branch.
ASSESSMENT = {"disposition": "assessed", "cost_band": "s", "change_risk": "low",
              "priority": "normal", "severity": "minor"}

DESIGN = ("Add a list subcommand: project registers it with add_parser(\"list\") so "
          "sofa list becomes a caller-visible surface.")


def _define_done(criterion):
    item = {"id": "sofa-surface-guard", "metadata": {"sofa": {"assessment": dict(ASSESSMENT)}}}
    pin = {"step": "define-done", "policy": {}}
    return planning.checked_output(pin, item, {"design": DESIGN, "criteria": [criterion]}, {})


def _criterion(kind, check):
    return {"id": "C4", "kind": kind, "check": check,
            "expected": "the list subcommand runs", "artifact": "src/sofa/project.py"}


class DefineDoneSurfaceTests(unittest.TestCase):
    def test_checklist_only_and_help_only_criterion_for_new_subcommand_list_is_refused(self):
        for kind, check in (("checklist", "the list subcommand is wired into the parser"),
                            ("executable", "sofa list --help prints the subcommand usage")):
            with self.assertRaises(Refused) as refused:
                _define_done(_criterion(kind, check))
            self.assertEqual(str(refused.exception),
                             "new subcommand needs an executable criterion that runs it")

    def test_documented_executable_criterion_for_new_subcommand_list_is_accepted(self):
        output = _define_done(_criterion("executable", "PYTHONPATH=src python -m sofa.project list"))
        self.assertEqual(output["criteria"][0]["check"], "PYTHONPATH=src python -m sofa.project list")


if __name__ == "__main__":
    unittest.main()
