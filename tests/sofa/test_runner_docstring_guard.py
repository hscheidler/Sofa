"""Guard the runner coordinator's documentation contract.

The coordinator must document its public entry points, the ledger and store
side effects, the exception types callers must handle, and the settings keys
it requires, instead of carrying a stale milestone tag.
"""

import ast
import unittest
from pathlib import Path

RUNNER_SOURCE = Path(__file__).resolve().parents[2] / "src" / "sofa" / "runner.py"

STALE_TAG = "M1.2 one-step coordinator"
STALE_CLAIM = "No live provider, store or credential defaults"
SEAMS = ("freeze", "bundle_for_step", "dispatch", "publish",
         "result", "validate_step", "worktree")
HANDLED_ERRORS = ("ValueError", "Refused", "HardLimit",
                  "BudgetExceeded", "NotDispatched")
SETTINGS_KEYS = ("budget_classes", "strata_model", "copilot_variants",
                 "gate_timeout", "step_timeout", "host_limits",
                 "stall_timeout", "recent_closed_window")


def _raised_names(function):
    """Exception names raised in the function body, outside nested scopes."""
    names, stack = set(), list(function.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, ast.Raise) and node.exc is not None:
            target = node.exc
            if isinstance(target, ast.Call):
                target = target.func
            if isinstance(target, ast.Name):
                names.add(target.id)
            elif isinstance(target, ast.Attribute):
                names.add(target.attr)
        stack.extend(ast.iter_child_nodes(node))
    return names


class RunnerDocstringGuard(unittest.TestCase):
    """The runner docstring must document the coordinator, not a milestone."""

    def test_the_runner_docstring_documents_the_coordination_contract(self):
        source = RUNNER_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source)
        module_doc = ast.get_docstring(tree)
        self.assertTrue(module_doc, "runner.py must carry a module docstring")
        # Whole-file breadth, matching criterion c1's grep: a nested docstring or comment
        # reintroducing the stale token must fail here, not only the module docstring.
        self.assertNotIn(STALE_TAG, source)
        self.assertNotIn(STALE_CLAIM, source)
        for seam in SEAMS:
            self.assertIn(seam, module_doc,
                          f"docstring must name the {seam} entry point")
        lowered = module_doc.lower()
        self.assertIn("ledger", lowered, "docstring must state ledger side effects")
        self.assertIn("store", lowered, "docstring must state store side effects")
        self.assertTrue(any(name in module_doc for name in HANDLED_ERRORS),
                        "docstring must name the exception types callers must handle")
        self.assertTrue(any(key in module_doc for key in SETTINGS_KEYS),
                        "docstring must record the settings keys the module requires")
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                     ast.ClassDef)):
                continue
            if node.name.startswith("_"):
                continue
            doc = ast.get_docstring(node)
            self.assertTrue(
                doc,
                f"{node.name} must carry a docstring naming its raised exception types")
            raised = set() if isinstance(node, ast.ClassDef) else _raised_names(node)
            if raised:
                self.assertTrue(
                    any(name in doc for name in raised),
                    f"{node.name} docstring must name its raised exceptions "
                    f"{sorted(raised)}")


if __name__ == "__main__":
    unittest.main()
