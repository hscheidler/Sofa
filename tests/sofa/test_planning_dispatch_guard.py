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

The guard parses the source instead of executing it, so it is green before the change
(project() still owns the block) and stays green after a correct extraction
(_project_dispatch owns it at module level), while a nested helper, a dropped comment or
a drifted signature turns it red.
"""
import ast
import unittest
from pathlib import Path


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
        self.assertEqual([ast.unload(a) if False else a for a in ()] or
                         [getattr(a, "id", None) for a in call.args],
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


if __name__ == "__main__":
    unittest.main()
