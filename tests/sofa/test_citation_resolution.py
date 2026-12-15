"""Regression sensors for sofa.citations.resolve (task sofa-d02256f4526d69293ee52dec051bc895).

Each case pins a documented contract item, never the current output of a
implementation that does not exist yet: the guards stay the sensors the
implement step is measured against.
"""

import os
import shutil
import tempfile
import unittest

from sofa.citations import resolve


def _make_tree(files):
    root = tempfile.mkdtemp(prefix="citations-guard-")
    for rel, content in files.items():
        path = os.path.join(root, rel)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
    return root


class AbsentPathCase(unittest.TestCase):
    def test_absent_path_refused_with_the_documented_message(self):
        tree = _make_tree({"f.py": "present_func()\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(
            resolve(tree, "see missing.py and f.py"),
            "cited path absent at base revision: missing.py",
        )
        self.assertEqual(resolve(tree, "see f.py"), "")


class PastEofCase(unittest.TestCase):
    def test_range_past_eof_refused_and_in_range_accepted(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertTrue(
            resolve(tree, "f.py:9999").startswith("cited range past EOF: ")
        )
        self.assertTrue(
            resolve(tree, "f.py:30-9999").startswith("cited range past EOF: ")
        )
        self.assertEqual(resolve(tree, "f.py:1-3"), "")


class SymbolCase(unittest.TestCase):
    def test_module_symbol_citation_resolved_or_refused(self):
        tree = _make_tree(
            {"f.py": "def present_func():\n    return 1\n\npresent_const = 2\n"}
        )
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertTrue(
            resolve(tree, "f.py:absent_func").startswith(
                "cited symbol not defined: "
            )
        )
        self.assertTrue(
            resolve(tree, "f.py:absent_const").startswith(
                "cited symbol not defined: "
            )
        )
        self.assertEqual(resolve(tree, "f.py:present_func"), "")
        self.assertEqual(resolve(tree, "f.py:present_const"), "")


class TestCaseCase(unittest.TestCase):
    def test_test_citation_resolved_or_refused(self):
        tree = _make_tree(
            {
                "tests/x.py": (
                    "class PresentCase(unittest.TestCase):\n"
                    "    def test_ok(self):\n"
                    "        return None\n"
                )
            }
        )
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertTrue(
            resolve(tree, "tests/x.py:Missing.test_x", tests_only=True).startswith(
                "cited test case not found: "
            )
        )
        self.assertEqual(
            resolve(tree, "tests/x.py:PresentCase.test_ok", tests_only=True), ""
        )
        self.assertEqual(resolve(tree, "tests/x.py:PresentCase", tests_only=True), "")


class ExemptAndLimitCase(unittest.TestCase):
    def test_sofa_paths_and_slashless_tokens_are_untouched(self):
        tree = _make_tree({})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(resolve(tree, ".sofa/issues/42"), "")
        self.assertEqual(resolve(tree, ".sofa/history/x"), "")
        self.assertEqual(resolve(tree, ".sofa/attachments/a"), "")
        self.assertEqual(resolve(tree, "README"), "")
