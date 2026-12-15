"""Regression guards for the citation gate on checked_output (sofa-149376b75bc2f7eb9c27fd8a39b1671c).

The gate: for the gated planning steps (define-done, plan-tasks) every citation
in the answer text must resolve against the base-revision snapshot tree passed
as the ``tree`` keyword. A gated step called without a tree fails closed with
the documented message. These cases pin that contract; the fixture tree seeds
the real src/sofa/planning.py, as the criteria record.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from diwan import Refused

import sofa.planning as planning_module
from sofa import planning


# Minimal plannable assessment so checked_output reaches the gated branches.
ASSESSMENT = {"disposition": "assessed", "cost_band": "s", "change_risk": "low",
              "priority": "normal", "severity": "minor"}

FAIL_CLOSED = "citation gate needs the base-revision snapshot"


def _seeded_tree():
    """A snapshot directory holding src/sofa/planning.py, copied from the tree."""
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "src" / "sofa").mkdir(parents=True)
    shutil.copy(Path(planning_module.__file__), root / "src" / "sofa" / "planning.py")
    return tmp, root


def _empty_tree():
    tmp = tempfile.TemporaryDirectory()
    return tmp, Path(tmp.name)


def _criterion(cid, artifact):
    return {"id": cid, "kind": "executable", "check": "run the recorded check",
            "expected": "the recorded expectation holds", "artifact": artifact}


def _define_done_item():
    return {"id": "sofa-citation-gate",
            "metadata": {"sofa": {"assessment": dict(ASSESSMENT)}}}


def _plan_item():
    return {"id": "sofa-citation-gate",
            "metadata": {"sofa": {"assessment": dict(ASSESSMENT),
                                  "done_criteria": [_criterion("C1", "planning module")]}}}


def _task(touchpoints):
    return {"key": "A", "title": "Wire the gate", "description": "Scan the answer text",
            "criteria": ["C1"], "touchpoints": list(touchpoints), "depends_on": []}


class CitationGateTests(unittest.TestCase):
    def test_a_gated_step_called_without_a_tree_refuses_with_the_documented_message(self):
        for step, output in (
            ("define-done", {"design": "see src/sofa/planning.py:418",
                             "criteria": [_criterion("C1", "planning module")]}),
            ("plan-tasks", {"tasks": [_task(["docs/absent.md"])]}),
        ):
            with self.subTest(step=step):
                with self.assertRaises(Refused) as refused:
                    planning.checked_output({"step": step, "policy": {}},
                                            _define_done_item() if step == "define-done" else _plan_item(),
                                            output, {})
                self.assertEqual(str(refused.exception), FAIL_CLOSED)

    def test_a_design_citation_resolving_against_the_seeded_tree_is_accepted_with_text_unchanged(self):
        tree, root = _seeded_tree()
        try:
            design = "see src/sofa/planning.py:418"
            output = planning.checked_output(
                {"step": "define-done", "policy": {}}, _define_done_item(),
                {"design": design, "criteria": [_criterion("C1", "planning module")]},
                {}, tree=str(root))
            self.assertEqual(output["design"], design)
        finally:
            tree.cleanup()

    def test_a_design_citing_a_path_absent_from_the_snapshot_is_refused_naming_the_path(self):
        tree, root = _empty_tree()
        try:
            with self.assertRaises(Refused) as refused:
                planning.checked_output(
                    {"step": "define-done", "policy": {}}, _define_done_item(),
                    {"design": "see src/sofa/planning.py:418",
                     "criteria": [_criterion("C1", "planning module")]},
                    {}, tree=str(root))
            self.assertEqual(str(refused.exception),
                             "cited path absent at base revision: src/sofa/planning.py:418")
        finally:
            tree.cleanup()

    def test_a_criterion_artifact_absent_from_the_snapshot_is_refused(self):
        tree, root = _seeded_tree()
        try:
            with self.assertRaises(Refused) as refused:
                planning.checked_output(
                    {"step": "define-done", "policy": {}}, _define_done_item(),
                    {"design": "see src/sofa/planning.py:418",
                     "criteria": [_criterion("C1", "src/absent.py")]},
                    {}, tree=str(root))
            self.assertEqual(str(refused.exception),
                             "cited path absent at base revision: src/absent.py")
        finally:
            tree.cleanup()

    def test_a_plan_task_touchpoint_absent_from_the_snapshot_is_refused(self):
        tree, root = _seeded_tree()
        try:
            with self.assertRaises(Refused) as refused:
                planning.checked_output(
                    {"step": "plan-tasks", "policy": {}}, _plan_item(),
                    {"tasks": [_task(["docs/absent.md"])]}, {}, tree=str(root))
            self.assertEqual(str(refused.exception),
                             "cited path absent at base revision: docs/absent.md")
        finally:
            tree.cleanup()

    # checked_output scans design, criterion texts and task texts in separate calls, so a case that
    # leaves the other scans clean pins one scan on its own: removing that scan cannot stay invisible.
    def test_a_criterion_artifact_is_refused_when_the_design_cites_nothing(self):
        tree, root = _seeded_tree()
        try:
            with self.assertRaises(Refused) as refused:
                planning.checked_output(
                    {"step": "define-done", "policy": {}}, _define_done_item(),
                    {"design": "Add the gate to checked_output.",
                     "criteria": [_criterion("C1", "src/absent.py")]},
                    {}, tree=str(root))
            self.assertEqual(str(refused.exception),
                             "cited path absent at base revision: src/absent.py")
        finally:
            tree.cleanup()

    def test_a_design_with_no_citation_and_an_existing_artifact_is_accepted(self):
        tree, root = _seeded_tree()
        try:
            design = "Add the gate to checked_output."
            output = planning.checked_output(
                {"step": "define-done", "policy": {}}, _define_done_item(),
                {"design": design, "criteria": [_criterion("C1", "src/sofa/planning.py")]},
                {}, tree=str(root))
            self.assertEqual(output["design"], design)
        finally:
            tree.cleanup()

    def test_a_plan_task_title_is_refused_when_its_touchpoints_are_clean(self):
        tree, root = _seeded_tree()
        try:
            task = dict(_task(["src/sofa/planning.py"]), title="Wire the gate in docs/absent.md")
            with self.assertRaises(Refused) as refused:
                planning.checked_output(
                    {"step": "plan-tasks", "policy": {}}, _plan_item(),
                    {"tasks": [task]}, {}, tree=str(root))
            self.assertEqual(str(refused.exception),
                             "cited path absent at base revision: docs/absent.md")
        finally:
            tree.cleanup()

    def test_a_plan_task_plan_whose_touchpoints_exist_is_accepted(self):
        tree, root = _seeded_tree()
        try:
            output = planning.checked_output(
                {"step": "plan-tasks", "policy": {}}, _plan_item(),
                {"tasks": [_task(["src/sofa/planning.py"])]}, {}, tree=str(root))
            self.assertEqual(output["tasks"][0]["touchpoints"], ["src/sofa/planning.py"])
        finally:
            tree.cleanup()


if __name__ == "__main__":
    unittest.main()
