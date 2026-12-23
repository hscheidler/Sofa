"""Guards for the payload-builder and prerequisite refactor of test_runner_tree_wiring.

Carries two criteria of sofa-f5c2b1bb43b246404298830058329e86 as unit sensors:

- c2: payloads() must return a fresh deep copy per call and no test body may
  name a module fixture template directly;
- c3: a host without real git or sqlite3 must skip the dispatch cases with a
  message naming the missing tool, never an ERROR raised inside the fixture.

Both cases import the wiring module lazily and read its source from disk, so
collection always succeeds and the case itself fails under the wrong change.
"""

import ast
import importlib
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

WIRING_SOURCE = Path(__file__).resolve().parent / "test_runner_tree_wiring.py"
WIRING_MODULE = "tests.sofa.test_runner_tree_wiring"
TEMPLATES = frozenset(
    {"PIN", "ITEM", "BUNDLE", "CONTEXT", "RETRO", "HANDOVER", "ANSWER", "TEXT"}
)


class PerCallPayloadGuard(unittest.TestCase):
    def test_payloads_returns_fresh_objects_and_no_test_body_names_a_template(self):
        # c2 sensor: every payloads() call must hand back its own deep copies, so a
        # wiring case that mutates a payload cannot leak into a sibling case, and no
        # test body may name a module template directly (shared mutable state again).
        module = importlib.import_module(WIRING_MODULE)
        first, second = module.payloads(), module.payloads()
        for field in ("PIN", "ITEM", "BUNDLE", "CONTEXT",
                      "RETRO", "HANDOVER", "ANSWER", "TEXT"):
            self.assertIsNot(getattr(first, field), getattr(second, field),
                             "payloads() shared %s across calls" % field)
        offenders = []

        def visit(node, in_test):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                in_test = in_test or node.name.startswith("test_")
            for child in ast.iter_child_nodes(node):
                if in_test and isinstance(child, ast.Name) and child.id in TEMPLATES:
                    offenders.append(child.id)
                visit(child, in_test)

        visit(ast.parse(WIRING_SOURCE.read_text(encoding="utf-8")), False)
        self.assertEqual(offenders, [],
                         "test body names a module fixture template: %r" % offenders)


class NamedPrerequisiteSkipGuard(unittest.TestCase):
    def test_a_dead_git_or_dead_sqlite_skips_the_dispatch_fixture_by_name_not_with_an_error(self):
        # c3 sensor: the dispatch fixture declares its prerequisites, so a host without
        # real git or sqlite3 reports a skip naming the missing tool; a raw
        # CalledProcessError or sqlite3 error from the fixture body must never surface
        # as ERROR, and the declaration must run before the fixture bootstraps git.
        module = importlib.import_module(WIRING_MODULE)
        with patch.object(module.subprocess, "run",
                          side_effect=subprocess.CalledProcessError(1, "git --version")):
            with self.assertRaises(unittest.SkipTest) as git_skip:
                module.require_dispatch_prerequisites()
        self.assertIn("git", str(git_skip.exception))
        with patch.object(module.importlib, "import_module",
                          side_effect=ImportError("No module named sqlite3")):
            with self.assertRaises(unittest.SkipTest) as sqlite_skip:
                module.require_dispatch_prerequisites()
        self.assertIn("sqlite3", str(sqlite_skip.exception))
        source = WIRING_SOURCE.read_text(encoding="utf-8")
        self.assertIn("require_dispatch_prerequisites()", source)
        self.assertLess(source.index("def bootstrap"), source.index('git("init")'))
        bootstrap = source[source.index("def bootstrap"):source.index('git("init")')]
        self.assertIn("require_dispatch_prerequisites()", bootstrap,
                      "dispatch fixture bootstrap does not declare its prerequisites")
        # The check must precede every sqlite3-dependent import, not only git init.
        self.assertLess(bootstrap.index("require_dispatch_prerequisites()"),
                        bootstrap.index("import sqlite3"))
        self.assertLess(bootstrap.index("require_dispatch_prerequisites()"),
                        bootstrap.index("from diwan import Ledger"))


if __name__ == "__main__":
    unittest.main()
