"""Regression guards for the planning stage-helper extraction.

The change moves ``project``'s step-branch ladder (with the reversal-question
block) into module-level helpers ``_project_classify``, ``_project_dedupe_close``
and ``_project_dedupe_keep``, leaving ``project`` as orchestration only, with no
behavior change.

Every case here fails at the protection base - where the new helpers do not
exist and ``project`` still carries the ladder inline - and passes at head, so a
wrong change (a re-inlined or oversized body, a branch dropped during the move,
a duplicated dedupe copy, a helper hidden inside ``project`` out of the reach of
the conformance patch seams) turns the suite red instead of passing silently.
"""

import ast
import unittest
from pathlib import Path

import sofa.planning as planning_module

SOURCE = Path(planning_module.__file__).read_text(encoding="utf-8")
SOURCE_LINES = SOURCE.splitlines()

# Criterion C3: ``project`` is orchestration only (<= 35 non-blank lines) and
# every stage helper is a module-level function with a stated budget. The
# dedupe and dispatch helpers keep the 45-line bound; ``_project_classify``
# holds the whole verbatim step-branch ladder C3 tells the implement step to
# move, so its budget is the ladder's own size, not 45: a branch left inline in
# ``project`` still fails here, and so does a re-inlined copy of the dedupe
# branch. A missing name means the helper was left inline in ``project`` or
# nested inside it, where the conformance patch seams can no longer reach it.
LINE_BUDGETS = {"project": 35,
                "_project_classify": 260,
                "_project_dedupe_close": 45,
                "_project_dedupe_keep": 45,
                "_project_dispatch": 45,
                "_project_finish": 45}

# Criterion C2: the ladder moves verbatim. One entry per step branch plus a
# literal from the write that branch persists; dropping a branch, reordering a
# persisted write or rewording a park/reversal reason during the move fails
# here even where no behavioral test drives that branch.
LADDER_FRAGMENTS = (
    ("separate-defects", 'm.update(work_class=out["work_class"], disposition=out["disposition"], evidence=out["evidence"])'),
    ("dedupe", 'm["dedupe"] = {k: out[k] for k in ("decision", "evidence", "compared")}'),
    ("reproduce", 'm["reproduction"] = out["reproduction"]'),
    ("reproduce route", '"unreproducible-defects", "diagnostic-coverage"'),
    ("bisect-blame", 'm["blame"] = out'),
    ("assess-finding", 'm["finding"] = out'),
    ("diagnostic-coverage", 'tasks = out.get("tasks") or []'),
    ("diagnostic-coverage gap record", "record_diagnostic_gaps"),
    ("classify", 'a = m["assessment"] = out["assessment"]'),
    ("classify fast-track", "fast_track_criteria"),
    ("define-done", 'm.update(design=out["design"], done_criteria=out["criteria"])'),
    ("understand-problem", 'm["problem"] = out["problem"]'),
    ("scope-check", 'm["scope_check"] = {k: out[k] for k in ("in_scope", "reason")}'),
    ("design verdict", "design_verdict"),
    ("design repeat park", "repeated an answered question"),
    ("plan-tasks", 'm["plan"] = out["tasks"]'),
    ("plan-tasks route", 'nxt = "planned"'),
    ("approval gate", "approval_gates"),
    ("design revision digest", "design_revisions"),
    ("reversal question", "reopened_after_close(store, iid)"),
    ("reversal accepted note", '" | Reversal accepted: "'),
    ("question initialiser", "question, resume, reason, park"),
)


def _module_functions():
    tree = ast.parse(SOURCE, filename=str(planning_module.__file__))
    return {node.name: node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _segment(name):
    node = _module_functions().get(name)
    if node is None:
        return None
    return "\n".join(SOURCE_LINES[node.lineno - 1:node.end_lineno])


def _nonblank_lines(node):
    return sum(1 for line in SOURCE_LINES[node.lineno - 1:node.end_lineno] if line.strip())


class StageHelperExtractionGuards(unittest.TestCase):
    def test_project_stays_orchestration_only_and_helpers_fit_the_line_budget(self):
        functions = _module_functions()
        for name, budget in LINE_BUDGETS.items():
            node = functions.get(name)
            self.assertIsNotNone(
                node,
                f"{name} is not a module-level function in sofa/planning.py: "
                "wrong change - the stage extraction was left inline or nested, "
                "so project() is no longer orchestration-only and the conformance "
                "patch seams cannot reach the helper")
            size = _nonblank_lines(node)
            self.assertLessEqual(
                size, budget,
                f"{name} holds {size} non-blank lines, over the {budget}-line "
                "stage budget: wrong change - code that belongs in a sibling "
                "stage helper stayed inline")

    def test_the_classify_ladder_keeps_every_step_branch(self):
        segment = _segment("_project_classify")
        self.assertIsNotNone(
            segment,
            "no module-level _project_classify: wrong change - the step-branch "
            "ladder was left inline in project() instead of being extracted")
        for step, fragment in LADDER_FRAGMENTS:
            with self.subTest(step=step):
                self.assertIn(
                    fragment, segment,
                    f"the {step} branch lost its persisted write during the "
                    "ladder extraction: a wrong change would silently drop the "
                    "metadata that branch records")

    def test_the_dedupe_branch_is_split_without_a_second_inline_copy(self):
        close = _segment("_project_dedupe_close")
        keep = _segment("_project_dedupe_keep")
        self.assertIsNotNone(close, "no module-level _project_dedupe_close: the "
                             "dedupe branch was not split as promised")
        self.assertIsNotNone(keep, "no module-level _project_dedupe_keep: the "
                             "dedupe branch was not split as promised")
        self.assertIn("duplicate_sources", close)
        self.assertIn("Duplicate of ", close)
        self.assertIn("recurrence_of", keep)
        self.assertIn("kept_for_", keep)
        # The collapse loop and the two keep markers must exist exactly once in
        # the module: a second inline copy left behind in project() would close
        # and persist the same duplicate twice per step.
        for fragment in ('sources[dup_id] = dup_desc',
                         'm["duplicate_of"] = original["id"]',
                         "kept_for_closed_original",
                         "kept_for_own_duplicate"):
            self.assertEqual(
                SOURCE.count(fragment), 1,
                f"{fragment!r} appears more than once in sofa/planning.py: "
                "wrong change - the dedupe branch was delegated while its inline "
                "copy stayed behind, so the close runs twice")
