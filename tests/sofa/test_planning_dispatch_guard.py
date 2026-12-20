"""Structural guards for the project() park/gate dispatch extraction (task sofa-8321d0912cabe48bd4c8077534debdd9).

These guards are part of the protected set: the implementing agent may not edit them.

- C4: the `if question:` decision block must live one indent level inside a module-level
  helper, with the open_decision call carrying exactly (store, item, run, question, policy,
  q, resume) — never nested under the writer flock inside project(), never passed extra
  writer-scoped arguments.
- C5: the park/gate explanatory comment moves with the branch verbatim; its needles must
  survive extraction word-for-word.
- C6: project(store, iid, run, actor, trace, pin, out) keeps its signature and the
  storage.py caller keeps passing all seven arguments positionally.
- C10: park_failed, child_task and project stay patchable module-level symbols in
  sofa.planning, and release_task stays importable from sofa.decisions, so the
  conformance sandbox patches keep resolving.
- replay finish: a replayed trace whose persisted next_step is 'closed' finishes the
  interrupted projection — store.close runs once with the default reason and the pre-branch
  `reason` binding is never read unbound.

The shape guards parse the source instead of executing it, so they are green before the
change (project() still owns the block) and stay green after a correct extraction
(_project_dispatch owns it at module level), while a nested helper, a dropped comment or
a drifted signature turns them red. The replay-finish case instead executes project() over
a mock store: it pins the replay branch — a trace already in step_runs finishes the
interrupted, persisted-closed projection with the default close reason.
"""
import ast
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


def _planning_source():
    return Path(__file__).resolve().parents[2] / "src" / "sofa" / "planning.py"


def _storage_source():
    return Path(__file__).resolve().parents[2] / "src" / "sofa" / "storage.py"


class DispatchShapeGuard(unittest.TestCase):
    def test_the_gate_decision_block_stays_in_a_module_level_helper(self):
        tree = ast.parse(_planning_source().read_text(encoding="utf-8"))

        # C6: the project() signature is pinned exactly.
        projects = [node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "project"]
        self.assertEqual(len(projects), 1, "project must stay a single module-level function")
        self.assertEqual([a.arg for a in projects[0].args.args],
                         ["store", "iid", "run", "actor", "trace", "pin", "out"])

        # C10: the symbols the conformance sandboxes patch stay module-level.
        module_names = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("park_failed", module_names)
        self.assertIn("child_task", module_names)

        # C4: exactly one `if question:` gate block, owned by a module-level function.
        gate_blocks = []
        for node in ast.walk(tree):
            if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "question":
                gate_blocks.append(node)
        self.assertEqual(len(gate_blocks), 1, "exactly one `if question:` gate block expected")
        gate = gate_blocks[0]
        self.assertLessEqual(gate.col_offset, 8,
                             "`if question:` must sit at one indent level inside its helper")

        parents = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        owner = parents.get(gate)
        while owner is not None and not isinstance(owner, ast.FunctionDef):
            owner = parents.get(owner)
        self.assertIsNotNone(owner, "the gate block must live inside a function")
        self.assertEqual(owner.col_offset, 0,
                         "the gate block's owning function must be module-level, not nested under writer")

        calls = [n for n in ast.walk(gate)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id in ("raise_gate", "open_decision")]
        self.assertEqual(len(calls), 1, "the gate block must raise the decision itself")
        call = calls[0]
        self.assertLessEqual(call.col_offset, 12, "the open_decision call must stay shallow")
        self.assertEqual([getattr(a, "id", None) for a in call.args],
                         ["store", "item", "run", "question", "policy", "q", "resume"],
                         "the decision call keeps the promised argument list, no writer-scoped extras")

        # C5: the park/gate explanation moves with the branch verbatim.
        source = _planning_source().read_text(encoding="utf-8")
        for needle in ("restate check above judged new",
                       "never asked the same thing twice",
                       "The import stays here so the restate-park path never needs the decision module."):
            self.assertIn(needle, source, f"park/gate comment needle lost: {needle}")

        # C6 (caller side): storage keeps the exact positional call.
        storage = _storage_source().read_text(encoding="utf-8")
        self.assertIn("return project(self, item, run, actor, trace, pin, output)", storage,
                      "the storage.py caller must keep passing all seven arguments")

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_a_replayed_trace_finishes_the_interrupted_close_projection(self):
        # Finding 7b9d33: a replayed trace (one already in step_runs) settles nothing new, but the
        # interrupted projection with persisted next_step == 'closed' must still be finished: store.close
        # runs once with the default reason, never an UnboundLocalError from an unbound `reason`.
        from sofa import planning
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sofa").mkdir()
            item = {"id": "sofa-x", "status": "open", "assignee": None, "labels": [],
                    "metadata": {"sofa": {"next_step": "closed", "step_runs": ["trace-1"]}}}
            store = Mock(workspace=Path(tmp))
            store.issue.side_effect = lambda iid: item
            planning.project(store, "sofa-x", "run-2", "sofa", "trace-1",
                             {"step": "dedupe", "policy": {}}, {})
            # The close reason lives only on the close event: the replay carries no reason of its own, so
            # the persisted marker closes the item with the pipeline's default reason.
            store.close.assert_called_once_with("sofa-x", "closed by the planning pipeline")

    def test_the_park_gate_comment_moves_with_the_branch_into_the_helper(self):
        # C5: the park/gate explanation does not merely survive somewhere in the file - it moves WITH
        # the dispatch branch into the module-level helper. A move that strands the comment behind in
        # project(), or drops prose while relocating, fails here; the plain needle check in
        # test_the_gate_decision_block_stays_in_a_module_level_helper would still pass if the comment
        # stayed behind.
        source = _planning_source().read_text(encoding="utf-8")
        tree = ast.parse(source)
        helpers = [node for node in tree.body
                   if isinstance(node, ast.FunctionDef) and node.name == "_project_dispatch"]
        self.assertEqual(len(helpers), 1, "the dispatch helper must stay module-level")
        helper = helpers[0]
        lines = source.splitlines()
        for needle in ("restate check above judged new",
                       "never asked the same thing twice",
                       "The import stays here so the restate-park path never needs the decision module."):
            self.assertTrue(
                any(needle in line and helper.lineno <= number + 1 <= helper.end_lineno
                    for number, line in enumerate(lines)),
                f"park/gate comment needle not inside _project_dispatch: {needle}")

    def test_the_storage_caller_still_passes_all_seven_arguments_to_project(self):
        # C6: storage.project_step keeps calling planning.project with all seven
        # arguments positionally: (store, item, run, actor, trace, pin, output). The
        # C4 case only assertIn's the source needle, which still passes when an
        # argument is appended; this case pins the recorded call shape itself.
        from sofa import storage
        caller = Mock()
        pin = {"step": "dedupe", "process": "internal-defect", "policy": {}}
        out = {"decision": "unique"}
        with patch("sofa.planning.project") as project:
            storage.Store.project_step(caller, "item-1", "run-1", "actor", "trace-1", pin, out)
        project.assert_called_once_with(caller, "item-1", "run-1", "actor", "trace-1", pin, out)

    def test_the_dispatch_helper_returns_cursor_queue_and_labels_as_promised(self):
        # C7 with the pinned mypy check: the helper's promised shape is (nxt, q, labels)
        # and project() unpacks all three. A two-value return against the three-name
        # unpack is the drift the pinned mypy check rejects; this source pin
        # discriminates the same drift differentially without invoking mypy.
        source = _planning_source().read_text(encoding="utf-8")
        tree = ast.parse(source)
        helpers = [node for node in tree.body
                   if isinstance(node, ast.FunctionDef) and node.name == "_project_dispatch"]
        self.assertEqual(len(helpers), 1, "the dispatch helper must exist at module level")
        returns = [n for n in ast.walk(helpers[0])
                   if isinstance(n, ast.Return) and isinstance(n.value, ast.Tuple)]
        self.assertEqual(len(returns), 1, "exactly one tuple return in _project_dispatch expected")
        self.assertEqual(len(returns[0].value.elts), 3,
                         "the helper returns the promised triple: cursor, queue, labels")
        projects = [node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "project"]
        self.assertEqual(len(projects), 1, "project must stay a single module-level function")
        unpacks = [n for n in ast.walk(projects[0])
                   if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Tuple)
                   and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name)
                   and n.value.func.id == "_project_dispatch"]
        self.assertEqual(len(unpacks), 1, "exactly one _project_dispatch unpack expected")
        self.assertEqual(len(unpacks[0].targets[0].elts), 3,
                         "the caller keeps unpacking all three helper results")

    def test_the_conformance_patch_targets_resolve_at_their_promised_modules(self):
        # C10: the sandboxes patch sofa.planning.park_failed (planning_conformance.py:189),
        # sofa.planning.child_task and sofa.decisions.release_task (test_planning.py), and
        # import sofa.planning.project (test_duplicate_chain.py). A symbol relocated out of
        # its promised module stops resolving as a patch target and fails here.
        from sofa import decisions, planning
        for module, name in ((planning, "park_failed"), (planning, "child_task"),
                             (planning, "project"), (decisions, "release_task")):
            with patch.object(module, name):
                pass


if __name__ == "__main__":
    unittest.main()
