"""Guard the configured unit-test discovery itself.

The gate runs ``python -m unittest discover -s tests -p 'test_*.py'``. Two wrong
changes stay green under that command: a test module whose file name escapes the
pattern silently drops out of the suite, and a collected module whose tests only
a pytest-style runner would pick up collects zero cases. Sandbox helper scripts
are enumerated explicitly; every other ``.py`` file at the top level of
``tests/`` must be collected by the configured pattern.

The second check flags a collected module that holds a test no unittest runner
collects: a module-level ``def test_`` function, or a ``test_`` method of a class
the scan reads as a non-case (no base at all, or only bases it resolves to
non-cases). The scope enforced is exactly this, and the shapes it does NOT flag
are named so the promise equals the comprehension: a module that defines no test
holder at all (imports and a docstring only), a case built by a module-level
factory call rather than a ``class`` statement, a case whose base is imported and
therefore unresolvable here, and any file below the top level of ``tests/``.
Each of those is a filed follow-up, not a promise this guard makes; the gap for a module
with no test holder at all is pinned by
``DiscoveryGuardTests.test_a_module_with_no_test_holder_is_out_of_scope``.

A module's shape is read with ``ast``, never by matching header text: a
``TestCase`` header may span lines, end in a comma, or list ``TestCase`` after
another base, and the parser reads all of those the way the runner does. A class
that only inherits from a case the same module defined is still a case, because
the runner collects it too. A base the scan cannot resolve is read as unknown,
never as absent, so a case whose base is imported is not reported as a missing
case. Both checks below read the top level of ``tests/``
only: discovery recursing into an importable ``tests/<pkg>/`` is a filed
follow-up, so the scope enforced here equals the scope this paragraph states.
"""

import ast
import fnmatch
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PATTERN = "test_*.py"


def parsed(path):
    """The module's syntax tree; every shape below is read from it, never from header text."""
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def class_kind(node, known=frozenset(), local=frozenset()):
    """How a unittest runner reads one class: 'case', 'unknown' or 'other'.

    'case' when a base is a case: ``class A(TestCase)``, ``class A(unittest.TestCase)``,
    ``class A(unittest.TestCase, object)``, ``class A(object, TestCase)``, any of those wrapped
    across lines or ending in a comma, or a base named by ``known`` (a case this module already
    defined). 'unknown' when a base is imported or computed, so this scan cannot resolve it: an
    unknown base is never read as absent, which is what keeps an imported-base case subclass from
    being reported as a missing case. 'other' otherwise -- no base, or only bases this module
    defines without a case ancestor.
    """
    unresolved = False
    for base in node.bases:
        if isinstance(base, ast.Name):
            if base.id == "TestCase" or base.id in known:
                return "case"
            unresolved = unresolved or base.id not in local
        elif isinstance(base, ast.Attribute):
            if base.attr == "TestCase":
                return "case"
            unresolved = True
        else:                      # a call, subscript or other computed base
            unresolved = True
    return "unknown" if unresolved else "other"


def case_classes(tree):
    """(the class names a runner collects, the class names whose base cannot be resolved here)."""
    local = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    cases, unknowns = set(), set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            kind = class_kind(node, cases, local)
            if kind == "case":
                cases.add(node.name)
            elif kind == "unknown":
                unknowns.add(node.name)
    return cases, unknowns


def module_shape(path):
    """(has a unittest case, holds a test only a pytest-style runner would collect).

    The second value covers a module-level ``def test_`` function and a ``test_`` method of a class
    ``class_kind`` reads as 'other' -- the forgotten-``TestCase`` shape, which unittest discover
    imports and collects zero cases from. A method of an 'unknown' class is not counted, so a case
    whose base is imported is never flagged.
    """
    tree = parsed(path)
    cases, unknowns = case_classes(tree)
    stray = [node for node in tree.body
             if isinstance(node, ast.ClassDef) and node.name not in cases and node.name not in unknowns]
    holders = list(tree.body) + [member for node in stray for member in node.body]
    return bool(cases), any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and node.name.startswith("test_") for node in holders)

# Scripts the sandbox runners execute directly. The configured discovery does
# not collect them and they define no unittest cases.
HELPERS = frozenset({
    "beads_conformance.py",
    "controller_conformance.py",
    "delivery_conformance.py",
    "experiment_conformance.py",
    "m12_sandbox.py",
    "m13_sandbox.py",
    "m14_real_probe.py",
    "m14_sandbox.py",
    "m15_backup_fixture.py",
    "m15_backup_sandbox.py",
    "m15_sandbox.py",
    "m16_sandbox.py",
    "opencode_conformance.py",
    "planning_conformance.py",
    "project_conformance.py",
    "project_planner_conformance.py",
    "recovery_conformance.py",
    "step_conformance.py",
})


class DiscoveryGuardTests(unittest.TestCase):
    def test_a_test_module_outside_the_discovery_pattern_fails_loudly(self):
        """Every non-helper .py file at the top level of tests/ matches the configured pattern.

        The glob is non-recursive on purpose: a file below tests/ is the filed
        follow-up, not a gap this guard claims to cover.
        """
        missed = [
            p.name
            for p in sorted(TESTS.glob("*.py"))   # top level only, per the module docstring
            if not fnmatch.fnmatch(p.name, PATTERN)
            and p.name not in HELPERS
            and p.name != "__init__.py"
        ]
        self.assertEqual(missed, [], f"not collected by {PATTERN}: {', '.join(missed)}")

    def test_a_collected_module_with_only_uncollected_test_holders_is_named(self):
        """A collected module whose only test holders unittest does not collect is named.

        The enforced shape is the module docstring's: a module-level ``def test_`` function, or a
        ``test_`` method of a class ``class_kind`` reads as a non-case (the forgotten-``TestCase``
        shape), with no class a runner collects. A module with no test holder at all is out of
        scope in the module docstring, and pinned by
        ``test_a_module_with_no_test_holder_is_out_of_scope``.
        """
        empty = []
        for path in sorted(TESTS.glob(PATTERN)):   # top level only, per the module docstring
            has_case, has_holder = module_shape(path)
            if has_holder and not has_case:
                empty.append(path.name)
        self.assertEqual(empty, [],
                         "collected but no unittest case (accepted: class A(TestCase) or "
                         "class A(unittest.TestCase), any header shape): " + ", ".join(empty))

    def test_every_legal_test_case_header_shape_is_read_as_a_case(self):
        """A multi-line header, a trailing comma or TestCase after another base is still a case."""
        headers = ("class A(TestCase):\n    pass\n",
                   "class A(\n    TestCase,\n):\n    pass\n",
                   "class A(unittest.TestCase, object):\n    pass\n",
                   "class A(object, TestCase):\n    pass\n")
        with tempfile.TemporaryDirectory() as tmp:
            for index, header in enumerate(headers):
                path = Path(tmp) / f"test_shape_{index}.py"
                path.write_text("import unittest\n\n\n" + header, encoding="utf-8")
                self.assertEqual((True, False), module_shape(path), header)

    def test_a_class_inheriting_a_local_case_is_still_a_case(self):
        """A case defined in the module, then a subclass of it, is still a case under any header shape."""
        source = ("import unittest\n\n\nclass A(unittest.TestCase):\n    pass\n\n\n"
                  "class B(\n    A,\n):\n    pass\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_inherited_shape.py"
            path.write_text(source, encoding="utf-8")
            self.assertEqual((True, False), module_shape(path))

    def test_a_baseless_class_holding_test_methods_is_flagged(self):
        """The commonest zero-collect mistake, a class with no ``TestCase`` base, is read as a holder."""
        source = "class WidgetTests:\n    def test_one(self):\n        pass\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_widget.py"
            path.write_text(source, encoding="utf-8")
            self.assertEqual((False, True), module_shape(path))

    def test_a_test_method_of_an_unresolvable_base_class_is_not_flagged(self):
        """A base imported from elsewhere may be a case, so its module is unknown, not a missing case."""
        source = "from helpers import Base\n\n\nclass WidgetTests(Base):\n    def test_one(self):\n        pass\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_widget.py"
            path.write_text(source, encoding="utf-8")
            self.assertEqual((False, False), module_shape(path))

    def test_a_case_class_holding_test_methods_is_not_flagged(self):
        """A collected class with test methods is a case, not a holder."""
        source = ("import unittest\n\n\nclass Widgets(unittest.TestCase):\n"
                  "    def test_one(self):\n        pass\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_widget.py"
            path.write_text(source, encoding="utf-8")
            self.assertEqual((True, False), module_shape(path))

    def test_a_module_with_no_test_holder_is_out_of_scope(self):
        """A module with no test holder is named out of scope, not promised here.

        The module docstring names this shape; the scan reports no case and no holder, so the
        scope enforced here stays equal to the scope that paragraph states.
        """
        source = "import unittest\n\n# collected, and holds no test at all\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_empty.py"
            path.write_text(source, encoding="utf-8")
            self.assertEqual((False, False), module_shape(path))


if __name__ == "__main__":
    unittest.main()
