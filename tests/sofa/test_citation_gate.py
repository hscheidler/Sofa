"""Regression guards for the citation gate on checked_output (sofa-149376b75bc2f7eb9c27fd8a39b1671c).

The gate: for the gated planning steps (define-done, plan-tasks) every citation
in the answer text must resolve against the base-revision snapshot tree passed
as the ``tree`` keyword. A gated step called without a tree fails closed with
the documented message. These cases pin that contract; the fixture tree seeds
the real src/sofa/planning.py, as the criteria record.
"""

import shutil
import subprocess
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
# A pin names the base revision the step runs against; only such a step owes the gate a snapshot.
BASE = "5351b3e883497b4089ef0f54fa14a188b35f5a7813e33fd6f8e93753826a94d1"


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
                    planning.checked_output({"step": step, "policy": {}, "base": BASE},
                                            _define_done_item() if step == "define-done" else _plan_item(),
                                            output, {})
                self.assertEqual(str(refused.exception), FAIL_CLOSED)

    # The refusal draws its line at a named base revision: a pin that names none is a lite caller with
    # nothing for a citation to be true about, so it keeps the pre-gate behaviour instead of refusing.
    def test_a_pin_that_names_no_base_revision_is_not_refused_for_a_missing_snapshot(self):
        design = "Add the gate to checked_output."
        output = planning.checked_output(
            {"step": "define-done", "policy": {}}, _define_done_item(),
            {"design": design, "criteria": [_criterion("C1", "src/sofa/planning.py")]}, {})
        self.assertEqual(output["design"], design)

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

    # The snapshot may already live on the pin or the step context, which is how the production caller
    # arms the gate without a new argument; neither lookup path had a case here, so a broken bound_tree
    # arm went unseen.
    def test_a_tree_bound_on_the_pin_arms_the_gate(self):
        tree, root = _seeded_tree()
        try:
            with self.assertRaises(Refused) as refused:
                planning.checked_output(
                    {"step": "define-done", "policy": {}, "tree": str(root)}, _define_done_item(),
                    {"design": "see src/absent.py:3",
                     "criteria": [_criterion("C1", "src/sofa/planning.py")]}, {})
            self.assertEqual(str(refused.exception),
                             "cited path absent at base revision: src/absent.py:3")
        finally:
            tree.cleanup()

    def test_a_tree_bound_on_the_context_arms_the_gate(self):
        tree, root = _seeded_tree()
        try:
            with self.assertRaises(Refused) as refused:
                planning.checked_output(
                    {"step": "plan-tasks", "policy": {}}, _plan_item(),
                    {"tasks": [_task(["docs/absent.md"])]}, {"tree": str(root)})
            self.assertEqual(str(refused.exception),
                             "cited path absent at base revision: docs/absent.md")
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


BASE_REVISION = "5351b3e883497b4089ef0f54fa14a188b35f5a7813e33fd6f8e93753826a94d1"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _base_source(path):
    """The file's text at the base revision, read from git, or "" when git cannot answer.

    The C9 check is a grep over the pre-change file, so the executed proof reads that revision
    out of git object storage rather than the candidate tree, where the gate now exists by
    design. A git that cannot answer makes the proof unexecutable, and an unexecuted proof is a
    failure here, never a pass.
    """
    try:
        done = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", BASE_REVISION + ":" + path],
            capture_output=True, text=True, check=False, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


class GapConfirmationTests(unittest.TestCase):
    """C9-gap-confirmed: at the base revision the gate is absent, not merely unbound.

    The criterion's check is ``grep -rn 'citations\|resolve(' src/sofa/planning.py`` before the
    change, and its expected result is no match. Running that grep on the candidate tree can only
    find the gate the change adds, so the executed proof reads the base revision instead and pins
    that the pre-change module carried neither the resolver import nor a call to it.
    """

    def test_c9_the_base_revision_planning_module_carries_no_citation_gate(self):
        base = _base_source("src/sofa/planning.py")
        self.assertTrue(base, "C9 check needs git to read src/sofa/planning.py at the base revision")
        self.assertNotIn("citations", base)
        self.assertNotIn("resolve(", base)
        # The candidate tree does carry the gate, so the two reads are different files: the absence
        # above is evidence about the base revision, not about this working tree.
        self.assertIn("from .citations import resolve",
                      Path(planning_module.__file__).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
