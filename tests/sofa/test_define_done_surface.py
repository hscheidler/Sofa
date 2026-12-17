"""C4 guard: a define-done answer whose design adds a caller-visible CLI subcommand
carries at least one executable criterion that actually runs it.

A checklist-only criterion (or a --help-only one, which never executes the
surface) must be refused with 'new subcommand needs an executable criterion
that runs it', and the documented executable check form
``PYTHONPATH=src python -m sofa.project list`` must be accepted.
"""

import tempfile
import unittest
from pathlib import Path

from diwan import Refused

from sofa import planning


# Minimal plannable assessment so checked_output reaches the define-done branch.
ASSESSMENT = {"disposition": "assessed", "cost_band": "s", "change_risk": "low",
              "priority": "normal", "severity": "minor"}

DESIGN = ("Add a list subcommand: project registers it with add_parser(\"list\") so "
          "sofa list becomes a caller-visible surface.")


def _snapshot():
    """A base-revision snapshot holding the paths this file's criteria cite.

    The citation gate resolves every cited path against the snapshot the step is given, so the fixture
    seeds the artifact (src/sofa/project.py) and the pytest target (tests/sofa/test_project.py) the
    criteria name. Contents do not matter: a bare path token claims existence only.
    """
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    for rel in ("src/sofa/project.py", "tests/sofa/test_project.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return tmp, root


def _define_done(criterion, root):
    item = {"id": "sofa-surface-guard", "metadata": {"sofa": {"assessment": dict(ASSESSMENT)}}}
    pin = {"step": "define-done", "policy": {}}
    return planning.checked_output(pin, item, {"design": DESIGN, "criteria": [criterion]}, {},
                                   tree=str(root))


def _criterion(kind, check):
    return {"id": "C4", "kind": kind, "check": check,
            "expected": "the list subcommand runs", "artifact": "src/sofa/project.py"}


class DefineDoneSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tree, cls.root = _snapshot()

    @classmethod
    def tearDownClass(cls):
        cls._tree.cleanup()

    def test_checklist_only_and_help_only_criterion_for_new_subcommand_list_is_refused(self):
        for kind, check in (("checklist", "the list subcommand is wired into the parser"),
                            ("executable", "sofa list --help prints the subcommand usage")):
            with self.assertRaises(Refused) as refused:
                _define_done(_criterion(kind, check), self.root)
            self.assertEqual(str(refused.exception),
                             "new subcommand needs an executable criterion that runs it")

    def test_documented_executable_criterion_for_new_subcommand_list_is_accepted(self):
        output = _define_done(_criterion("executable", "PYTHONPATH=src python -m sofa.project list"),
                              self.root)
        self.assertEqual(output["criteria"][0]["check"], "PYTHONPATH=src python -m sofa.project list")

    def test_executable_criterion_that_does_not_run_the_new_subcommand_is_refused(self):
        # A shell command that never names the registered subcommand does not run the new surface: the
        # token-naming condition is the half that makes "runs it" true, so pin it against regression.
        with self.assertRaises(Refused) as refused:
            _define_done(_criterion("executable", "python -m pytest -q tests/sofa/test_project.py"),
                         self.root)
        self.assertEqual(str(refused.exception),
                         "new subcommand needs an executable criterion that runs it")

    def test_executable_criterion_with_a_prose_check_is_refused(self):
        # kind=executable alone does not make a claim executable: a prose check naming the token never runs
        # under checks._is_shell_command, so the surface is never executed. Pin that clause of the guard.
        with self.assertRaises(Refused) as refused:
            _define_done(_criterion("executable", "the list subcommand is wired into the parser"),
                         self.root)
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
            "criteria": [_criterion("checklist", "the report rows are sorted stably")]}, {},
            tree=str(self.root))
        self.assertEqual(output["design"], design)

    def test_a_gated_step_called_without_a_snapshot_refuses_with_the_documented_message(self):
        # The class fixture always binds a tree, so it hides the fail-closed half of the gate: with no
        # base-revision snapshot bound anywhere, define-done must refuse instead of handing an unchecked
        # design to the gate (C0-unwired; also pinned in tests/sofa/test_planning.py).
        item = {"id": "sofa-surface-guard", "metadata": {"sofa": {"assessment": dict(ASSESSMENT)}}}
        # The pin names the base revision the step runs against, so the gate owes it that revision's
        # snapshot and refuses when none is bound (the pre-gate skip would hand over an unchecked design).
        pin = {"step": "define-done", "policy": {},
               "base": "19f8318a72c7c050a07fba2169229ad1efb4577b"}
        with self.assertRaises(Refused) as refused:
            planning.checked_output(pin, item, {
                "design": DESIGN,
                "criteria": [_criterion("executable", "PYTHONPATH=src python -m sofa.project list")]}, {})
        self.assertEqual(str(refused.exception), "citation gate needs the base-revision snapshot")


if __name__ == "__main__":
    unittest.main()
