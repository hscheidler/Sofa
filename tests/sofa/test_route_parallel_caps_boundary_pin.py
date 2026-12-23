"""Structure pin for the route_parallel_caps read boundary (done criterion C5).

Criterion C5 asks the reviewer to check the change two ways: the non-list rows
are guarded with `isinstance(rows, list)` before the loop, or the catalog loop
runs inside the existing read boundary. Both disjuncts guard the same
regression -- the loop iterating a payload that parses but is not a list
outside the try that catches the read error, the pre-PR-#208 layout the task
report describes. This case pins that disjunction with ast, plus the
zero-argument `gateway_rows()` signature the task promised to leave alone.
The behavioral half of the promise (None and scalars return {}) is carried by
the NonListRowsDegradeToEmptyMap cases in
tests/sofa/test_route_parallel_caps_guard.py; this pin carries the structural
half, which no registered case pinned (criterion C5 had no executed guard
proof in the previous attempt).
"""

import ast
import pathlib
import unittest

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "src" / "sofa" / "project_config.py"


class RouteCapsBoundaryPin(unittest.TestCase):
    """The non-list degrade is structural, and gateway_rows() keeps its shape."""

    def test_the_non_list_degrade_is_grounded_in_the_boundary_structure(self):
        """C5's disjunction: an isinstance guard before the loop, or the loop inside the try."""
        text = SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(text)
        route = next((node for node in ast.walk(tree)
                      if isinstance(node, ast.FunctionDef) and node.name == "route_parallel_caps"),
                     None)
        self.assertIsNotNone(route, "route_parallel_caps() is gone from project_config")
        segment = ast.get_source_segment(text, route) or ""
        guarded = "if not isinstance(rows, list):" in segment
        loops = [node for node in ast.walk(route) if isinstance(node, ast.For)]
        self.assertTrue(loops, "route_parallel_caps() lost its catalog iteration")
        boundaries = [node for node in ast.walk(route) if isinstance(node, ast.Try)]
        inside = any(loop in ast.walk(boundary) for boundary in boundaries for loop in loops)
        self.assertTrue(
            guarded or inside,
            "the non-list degrade must be an isinstance guard before the loop, "
            "or the catalog loop must run inside the read boundary")

    def test_gateway_rows_keeps_its_zero_argument_signature(self):
        """The task promises not to edit gateway_rows(): still present, still zero arguments."""
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        rows = next((node for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef) and node.name == "gateway_rows"), None)
        self.assertIsNotNone(rows, "gateway_rows() is gone from project_config")
        self.assertEqual(rows.args.args, [], "gateway_rows() must keep its zero-argument signature")


if __name__ == "__main__":
    unittest.main()
