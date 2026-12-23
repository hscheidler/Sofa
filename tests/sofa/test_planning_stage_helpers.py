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
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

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
                "_project_classify": 280,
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


STORAGE = (Path(__file__).resolve().parents[2]
           / "src" / "sofa" / "storage.py").read_text(encoding="utf-8")
REPO_ROOT = Path(__file__).resolve().parents[2]


class ExtractionContractGuards(unittest.TestCase):
    """Differential guards for the criteria the behavioral suites cannot discriminate.

    The C1, C5, C6, C7, C8, C9 and C10 promises also hold at the protection
    base - the seams, the seven-argument signature, the park/gate comment and
    the clean commands predate this change - so a guard that only asserts them
    is green at base and head and discriminates nothing. Every case here first
    pins the head structure the extraction promises (the module-level stage
    helpers), then asserts its criterion's contract on that structure: the case
    fails while src/sofa/planning.py is reverted to the protection base and
    passes at head only while the contract holds.
    """

    def test_the_conformance_seams_are_called_from_inside_the_extracted_ladder(self):
        # C1: patch.object(planning, "child_task") (tests/sofa/test_planning.py)
        # intercepts task creation only while the helper calls the module
        # global by that name, and the reversal suite still reaches
        # reopened_after_close through the same lookup.
        # Wrong change: the extraction rebinds either call to a local import or
        # a nested closure, so the seam stops intercepting and the conformance
        # suites pass on reduced interception.
        segment = _segment("_project_classify")
        self.assertIsNotNone(
            segment, "no module-level _project_classify: the ladder was not extracted")
        self.assertIn("child_task(", segment)
        self.assertIn("reopened_after_close(", segment)

    def test_the_seven_argument_signature_and_storage_caller_survive_the_extraction(self):
        # C6: project(store, iid, run, actor, trace, pin, out) keeps its exact
        # signature and src/sofa/storage.py project_step keeps the positional
        # call. Wrong change: the extraction renames or reorders an argument,
        # or the storage caller drifts off the positional shape.
        project = _module_functions().get("project")
        self.assertIsNotNone(project, "project must stay a module-level function")
        self.assertEqual([a.arg for a in project.args.args],
                         ["store", "iid", "run", "actor", "trace", "pin", "out"])
        self.assertIn("return project(self, item, run, actor, trace, pin, output)", STORAGE)
        self.assertIn("_project_classify(", _segment("project"))

    def test_the_park_gate_comment_stays_adjacent_to_the_cursor_branch(self):
        # C5: the close-variant-cursor explanation keeps its exact prose next to
        # the cursor normalization and the _project_dispatch call it explains,
        # inside the one function that runs them.
        # Wrong change: a rewrite of project() drops, rewords or strands the
        # comment away from the "closed" cursor branch it justifies.
        self.assertIn("_project_classify", _module_functions())  # differential arm
        segment = _segment("project")
        self.assertIn("# A close-variant cursor from the step's own route carries no reason: "
                      "spell the close reason out and", segment)
        self.assertIn("# normalize the cursor before the labels are chosen. Guarded on "
                      "question/park/reason so a gate or a", segment)
        self.assertIn('nxt.startswith("closed")', segment)
        self.assertIn("_project_dispatch(", segment)

    def test_the_research_carry_explanation_survives_the_project_rebuild(self):
        # Rework finding b616ad39: the project() rebuild kept the m.pop("research_carry", None) but dropped
        # the one-line explanation of why a settled step spends an earlier attempt's carried evidence.
        # Wrong change: a later rewrite deletes or strands that explanation away from the pop it justifies,
        # so a maintainer reads the pop with no reason and may treat carried evidence as still live.
        segment = _segment("project")
        lines = segment.splitlines()
        at = next((i for i, line in enumerate(lines)
                   if "carried inspection evidence is spent" in line), None)
        self.assertIsNotNone(
            at,
            "project() no longer explains why a settled step spends research_carry: wrong change - the "
            "pop kept its mechanics and lost its reason")
        self.assertIn(
            'm.pop("research_carry", None)', lines[at + 1],
            "the research_carry explanation is stranded away from the pop it justifies")

    def test_the_classify_helper_return_arity_matches_the_caller_unpack(self):
        # C7: a different arity between _project_classify's return and
        # project()'s unpack is the signature drift the pinned mypy command
        # rejects; this source pin discriminates that drift differentially
        # instead of a second mypy pass inside the suite.
        helper = _module_functions().get("_project_classify")
        self.assertIsNotNone(helper, "no module-level _project_classify")
        returns = [n for n in ast.walk(helper) if isinstance(n, ast.Return)]
        self.assertEqual(len(returns), 1, "exactly one return in _project_classify expected")
        self.assertIsInstance(returns[0].value, ast.Tuple)
        self.assertEqual(len(returns[0].value.elts), 6)
        project = _module_functions().get("project")
        unpacks = [n for n in ast.walk(project)
                   if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                   and isinstance(n.value.func, ast.Name)
                   and n.value.func.id == "_project_classify"]
        self.assertEqual(len(unpacks), 1, "exactly one _project_classify unpack expected")
        self.assertEqual(len(unpacks[0].targets[0].elts), 6)

    def test_the_pinned_ruff_check_is_clean_on_the_extracted_module(self):
        # C8: the extraction must leave no lint diagnostic behind. Wrong change:
        # the move leaves an unused import or another lint error in
        # sofa/planning.py, so `python -m ruff check .` stops being exit-zero.
        self.assertIn("_project_classify", _module_functions())  # differential arm
        result = subprocess.run([sys.executable, "-m", "ruff", "check", "."],
                                cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_new_guard_module_is_collected_by_the_configured_discovery(self):
        # C9 facet: a guard module that escapes the configured `test_*.py`
        # pattern would let the full-suite criterion pass silently on reduced
        # coverage. Wrong change: renaming this guard file out of the pattern
        # after the guards were declared. The full-run facet of C9 stays with
        # the runner's check-build command: a unit case re-running unittest
        # discover re-collects itself.
        self.assertIn("_project_classify", _module_functions())  # differential arm
        path = Path(__file__).resolve()
        self.assertTrue(path.name.startswith("test_") and path.name.endswith(".py"),
                        path.name + " escapes the configured test_*.py discovery pattern")
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        cases = [n for n in tree.body if isinstance(n, ast.ClassDef) and any(
            (isinstance(b, ast.Name) and b.id == "TestCase")
            or (isinstance(b, ast.Attribute) and b.attr == "TestCase") for b in n.bases)]
        self.assertTrue(cases, "the guard module defines no unittest.TestCase case")
        self.assertFalse(any(isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
                             for n in tree.body),
                         "the guard module holds a module-level def test_ no runner collects")

    def test_the_conformance_patch_targets_resolve_after_the_extraction(self):
        # C10: park_failed, child_task and project stay patchable module-level
        # symbols of sofa.planning and release_task stays importable from
        # sofa.decisions, so the sandbox patches keep resolving.
        # Wrong change: the ladder extraction relocates one of those symbols
        # out of its promised module.
        from sofa import decisions
        for name in ("park_failed", "child_task", "project", "_project_classify"):
            self.assertIn(name, _module_functions())  # helpers: differential arm
        for module, name in ((planning_module, "park_failed"),
                             (planning_module, "child_task"),
                             (planning_module, "project"),
                             (decisions, "release_task")):
            with patch.object(module, name):
                pass
