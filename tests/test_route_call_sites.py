"""Regression guard for sofa-78w.12 C9: the controller opens the store without initializing it.

sofa/controller.py opens the project store twice - in diagnostics for the status
check and in launch - always with initialize=False, so a repository without a
store is refused with the documented guidance instead of having .beads created
implicitly behind a health check. This guard pins the keyword argument at those
call sites, which the store-level guard cannot see.
"""

import ast
import inspect
import unittest

import sofa.controller as controller


def project_store_calls(source):
    calls = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if name == "project_store":
                calls.append((node.lineno, {k.arg: k.value for k in node.keywords if k.arg}.get("initialize")))
    return calls


class StoreCallSites(unittest.TestCase):
    def test_controller_never_initializes_a_store(self):
        """C9: diagnostics and launch must not create a missing store implicitly."""
        calls = project_store_calls(inspect.getsource(controller))
        self.assertGreaterEqual(len(calls), 2, "expected the diagnostics and launch call sites")
        for lineno, initialize in calls:
            with self.subTest(line=lineno):
                self.assertIsInstance(initialize, ast.Constant,
                                      "sofa/controller.py:%d must pass initialize=False" % lineno)
                self.assertIs(initialize.value, False,
                              "sofa/controller.py:%d must pass initialize=False" % lineno)
