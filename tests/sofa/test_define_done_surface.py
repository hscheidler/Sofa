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

    def test_executable_criterion_that_does_not_run_the_new_subcommand_is_refused(self):
        # A shell command that never names the registered subcommand does not run the new surface: the
        # token-naming condition is the half that makes "runs it" true, so pin it against regression.
        with self.assertRaises(Refused) as refused:
            _define_done(_criterion("executable", "python -m pytest -q tests/sofa/test_project.py"))
        self.assertEqual(str(refused.exception),
                         "new subcommand needs an executable criterion that runs it")

    def test_executable_criterion_with_a_prose_check_is_refused(self):
        # kind=executable alone does not make a claim executable: a prose check naming the token never runs
        # under checks._is_shell_command, so the surface is never executed. Pin that clause of the guard.
        with self.assertRaises(Refused) as refused:
            _define_done(_criterion("executable", "the list subcommand is wired into the parser"))
        self.assertEqual(str(refused.exception),
                         "new subcommand needs an executable criterion that runs it")

    def test_mention_of_an_existing_command_does_not_arm_the_guard(self):
        # A design that references an existing command in prose registers no new subcommand, so it must
        # pass through with checklist criteria: refusing it would cost a rework round and point the fix
        # at a surface that does not exist.
        design = "Make the report renderer sort rows stably; the sofa report command output order changes."
        item = {"id": "sofa-surface-guard", "metadata": {"sofa": {"assessment": dict(ASSESSMENT)}}}
        pin = {"step": "define-done", "policy": {}}
        output = planning.checked_output(pin, item, {
            "design": design,
            "criteria": [_criterion("checklist", "the report rows are sorted stably")]}, {})
        self.assertEqual(output["design"], design)


if __name__ == "__main__":
    unittest.main()
