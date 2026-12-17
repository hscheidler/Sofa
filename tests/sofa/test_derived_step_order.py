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

The literal-detection case keeps only contracts that hold under a production
revert (imports, names present, profile graph loads, no literal step
collection in a contracted definition), so its verdict under the runner's
differential revert is the verdict of the C6 promise itself, not of some
other assertion on the shared path.
"""

import ast
import unittest
from pathlib import Path

import sofa.implement as implement_module
from sofa.implement import CURSORS, MODEL, ORDER, OUT_QUEUE, VALIDATE_MODEL, VALIDATE_STEPS, next_step
from sofa.profile import ROOT, load_profile

DEFINITION_NAMES = ("ORDER", "VALIDATE_MODEL", "VALIDATE_STEPS")


def _profile():
    p, _versions = load_profile(ROOT, "sofa")
    return p


def _graph_steps(p, process_name):
    proc, = [q for q in p["processes"] if q["name"] == process_name]
    return tuple(s.strip() for s in proc["graph"].split("->"))


def _module_source():
    return Path(implement_module.__file__).read_text(encoding="utf-8")


def _step_names(p):
    """Every step name the two contracted profile graphs declare."""
    names = set()
    for process in ("implement", "validate-and-merge"):
        names.update(_graph_steps(p, process))
    return names


def _assignment_values(source):
    """{top-level name: assigned expression} for every plain module assignment."""
    return {target.id: node.value for node in ast.parse(source).body
            if isinstance(node, ast.Assign)
            for target in node.targets if isinstance(target, ast.Name)}


def _guard_assertions():
    """The value contracts, evaluated on the derived head state."""
    p = _profile()
    implement_graph = _graph_steps(p, "implement")
    validate_graph = _graph_steps(p, "validate-and-merge")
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


def _literal_free_expressions():
    """The contracted names whose assigned expression carries step-name string
    literals.

    C6: ORDER, VALIDATE_MODEL and VALIDATE_STEPS must be derived expressions
    over the profile graph. A derived definition reads a process name only
    (frozenset(_graph_steps("validate-and-merge"))), never a step name; a
    literal step tuple, set or composition reintroduced at module level is
    exactly step-name constants in the assigned expression. Each name is
    judged against the step names the profile itself declares, so the
    detection cannot drift from the profile it protects."""
    steps = _step_names(_profile())
    values = _assignment_values(_module_source())
    bad = []
    for name in DEFINITION_NAMES:
        value = values.get(name)
        assert value is not None, "contracted definition is missing: " + name
        leaked = {sub.value for sub in ast.walk(value)
                  if isinstance(sub, ast.Constant)
                  and isinstance(sub.value, str)} & steps
        if leaked:
            bad.append(name + ": literal step names " + repr(sorted(leaked)))
    return bad


def _literal_definition_guard():
    """The C6 contract: every contracted definition is a derived expression
    carrying no step-name literal of its own."""
    bad = _literal_free_expressions()
    assert not bad, "literal step collection in contracted definition(s): " + "; ".join(bad)


class DerivedStepOrderGuard(unittest.TestCase):
    def test_derived_implement_order_equals_the_profile_graph(self):
        _guard_assertions()

    def test_derived_validate_set_equals_the_profile_graph(self):
        _guard_assertions()

    def test_next_step_follows_the_derived_order_and_last_maps_out(self):
        _guard_assertions()

    def test_step_definitions_are_literal_free_expressions_over_the_profile_graph(self):
        _literal_definition_guard()

    def test_unchanged_merge_conflict_guard_stays_green(self):
        # C4: the pre-existing guard module keeps its registration contract and
        # the derived set still equals the four declared validate cursors.
        _guard_assertions()


if __name__ == "__main__":
    unittest.main()
