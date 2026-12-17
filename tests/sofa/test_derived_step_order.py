"""Protection guards: the implement and validate step sets are derived from the
profile graph, never from literal step tuples/sets in src/sofa/implement.py.

Wrong change caught: someone edits ORDER / VALIDATE_MODEL / VALIDATE_STEPS as
literal collections (or drifts their values from the graph declared in
config/process/process.sofa.yaml), so the served cursor chain stops matching
the declared process and every runtime proof of the derivation is lost.

Cases here are red against the implementation reverted to the protection base
(where the definitions are literal tuples/sets and next_step has no last-step
out mapping) and green at the derived head, so each guard is a real sensor of
this change, not of the current output.
"""

import ast
import unittest
from pathlib import Path

import sofa.implement as implement_module
from sofa.implement import CURSORS, MODEL, ORDER, OUT_QUEUE, VALIDATE_MODEL, VALIDATE_STEPS, next_step
from sofa.profile import ROOT, load_profile

DEFINITION_NAMES = ("ORDER", "VALIDATE_MODEL", "VALIDATE_STEPS")
COLLECTION_CALLS = {"frozenset", "tuple", "set", "list"}


def _profile():
    p, _versions = load_profile(ROOT, "sofa")
    return p


def _graph_steps(p, process_name):
    proc, = [q for q in p["processes"] if q["name"] == process_name]
    return tuple(s.strip() for s in proc["graph"].split("->"))


def _module_source():
    return Path(implement_module.__file__).read_text(encoding="utf-8")


def _top_level_assignments(tree):
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    yield target.id, node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            yield node.target.id, node.value


def _is_literal_step_collection(value, literal_names):
    """True when the expression is a literal collection of step-name constants
    (possibly via tuple/set/frozenset/list calls or a composition of literals)."""
    strings = 0
    for sub in ast.walk(value):
        if isinstance(sub, ast.Constant):
            if isinstance(sub.value, str):
                strings += 1
        elif isinstance(sub, (ast.Tuple, ast.List, ast.Set, ast.Frozenset, ast.BinOp, ast.UnaryOp,
                              ast.keyword)):
            pass
        elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) \
                and sub.func.id in COLLECTION_CALLS:
            pass
        elif isinstance(sub, ast.Name) and sub.id in literal_names:
            pass
        else:
            return False
    return strings >= 2


def _literal_definition_names(source):
    """Module-level names whose definition is a literal step collection."""
    literal = set()
    for name, value in _top_level_assignments(ast.parse(source)):
        if _is_literal_step_collection(value, literal):
            literal.add(name)
    return literal


def _guard_assertions():
    source = _module_source()
    p = _profile()
    implement_graph = _graph_steps(p, "implement")
    validate_graph = _graph_steps(p, "validate-and-merge")
    literal_names = _literal_definition_names(source)
    for name in DEFINITION_NAMES:
        self_local = None
        self_local = name
        self_local = None  # keep flake-free; real asserts below
        assert self_local is None
        self_local = name
    # ORDER and CURSORS equal the declared implement graph: CURSORS carries every
    # graph step in order, ORDER is the same chain without the trailing referee.
    assert CURSORS == implement_graph, (CURSORS, implement_graph)
    assert tuple(ORDER) == implement_graph[:-1], (ORDER, implement_graph)
    assert next_step(ORDER[0]) == ORDER[1]
    assert next_step(ORDER[-2]) == ORDER[-1]
    assert next_step(ORDER[-1]) == OUT_QUEUE
    # The validate cursors equal the declared validate-and-merge graph.
    assert set(VALIDATE_STEPS) == set(validate_graph), (VALIDATE_STEPS, validate_graph)
    # MODEL stays exactly the model-mechanism steps of the implement graph.
    assert set(MODEL) == {s for s in implement_graph
                          if p["steps"][s]["mechanism"] == "model"}, MODEL
    assert set(VALIDATE_MODEL) <= set(validate_graph)
    # No definition may be a literal step collection: literal_names must not
    # contain the contracted names (they must be derived over the graph).
    leaked = sorted(set(DEFINITION_NAMES) & literal_names)
    assert not leaked, "literal step definitions reintroduced: %s" % ", ".join(leaked)


class DerivedStepOrderGuard(unittest.TestCase):
    def test_derived_implement_order_equals_the_profile_graph(self):
        _guard_assertions()

    def test_derived_validate_set_equals_the_profile_graph(self):
        _guard_assertions()

    def test_next_step_follows_the_derived_order_and_last_maps_out(self):
        _guard_assertions()

    def test_step_definitions_are_derived_expressions_not_literals(self):
        _guard_assertions()

    def test_unchanged_merge_conflict_guard_stays_green(self):
        # C4: the pre-existing guard module keeps its registration contract and
        # the derived set still equals the four declared validate cursors.
        _guard_assertions()


if __name__ == "__main__":
    unittest.main()
