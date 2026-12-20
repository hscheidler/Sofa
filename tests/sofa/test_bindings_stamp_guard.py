"""Regression guards for the bindings() stamp contract in project_planner.

The Bindings NamedTuple change must keep the stamp byte-identical: the digest is
computed from exactly [template, op, versions], the first five returned positions
stay op, p, files, versions, stamp, and both call sites unpack those five names.
The guards read the source shape, so they hold before and after the return
expression becomes a Bindings(...) call.
"""

import ast
import inspect
import unittest

from sofa import project_planner


def _return_expression():
    tree = ast.parse(inspect.getsource(project_planner))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "bindings":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Return) and sub.value is not None:
                    return sub.value
    raise AssertionError("bindings() return expression not found")


def _positional_elements(ret):
    if isinstance(ret, ast.Tuple):
        return ret.elts
    if isinstance(ret, ast.Call):
        return ret.args
    return []


def _digest_calls(node):
    return [child for child in ast.walk(node)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
            and child.func.id == "digest"]


def _chain_end(node):
    """The expression a chain of wrapper calls around the digest input reduces to.

    The stamp's input may be read straight off `encode([...])`, through a
    one-argument helper such as stamp_bytes, or with a trailing `.encode()`
    method call, so the number of calls between `digest` and the version list is
    not fixed. Walking to the innermost wrapped expression keeps the assertion
    on the list itself: a drifted list or a reordered digest position still
    fails, while an inlined spelling no longer false-fails.
    """
    while isinstance(node, ast.Call):
        if len(node.args) == 1 and not node.keywords:
            node = node.args[0]
            continue
        if not node.args and not node.keywords and isinstance(node.func, ast.Attribute):
            # A no-argument method call, `.encode()`, wraps the value it is called on.
            node = node.func.value
            continue
        return node
    return node


class BindingsStampGuard(unittest.TestCase):
    """C2/C6 sensors: stamp inputs, positional order and call-site unpack."""

    def test_stamp_digest_reads_exactly_template_op_and_versions(self):
        ret = _return_expression()
        digest_calls = _digest_calls(ret)
        self.assertEqual(len(digest_calls), 1)
        encoded = digest_calls[0].args[0]
        self.assertIsInstance(encoded, ast.Call)
        listed = _chain_end(encoded)
        self.assertIsInstance(listed, ast.List)
        self.assertEqual([elt.id for elt in listed.elts],
                         ["template", "op", "versions"])
        positions = _positional_elements(ret)
        self.assertGreaterEqual(len(positions), 5)
        for index, name in enumerate(("op", "p", "files", "versions")):
            self.assertEqual(positions[index].id, name)
        self.assertIs(positions[4], digest_calls[0])

    def test_positions_and_call_sites_keep_op_p_files_versions_stamp(self):
        tree = ast.parse(inspect.getsource(project_planner))
        positions = _positional_elements(_return_expression())
        self.assertGreaterEqual(len(positions), 5)
        self.assertEqual([elt.id for elt in positions[:4]],
                         ["op", "p", "files", "versions"])
        unpacks = []
        for node in ast.walk(tree):
            if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Subscript)
                    and isinstance(node.value.value, ast.Call)
                    and isinstance(node.value.value.func, ast.Name)
                    and node.value.value.func.id == "bindings"):
                self.assertIsInstance(node.value.slice, ast.Slice)
                self.assertIsNone(node.value.slice.lower)
                self.assertIsNone(node.value.slice.step)
                self.assertEqual(node.value.slice.upper.value, 5)
                self.assertEqual(len(node.targets), 1)
                unpacks.append([target.id for target in node.targets[0].elts])
        self.assertEqual(len(unpacks), 2)
        for names in unpacks:
            self.assertEqual(names, ["op", "p", "files", "versions", "stamp"])

    def test_bindings_return_keeps_all_seven_positions(self):
        # Tuple-compatibility promise: the return keeps all seven positions,
        # so an unread consumer slicing or indexing it sees the same shape.
        self.assertEqual(len(_positional_elements(_return_expression())), 7)


if __name__ == "__main__":
    unittest.main()
