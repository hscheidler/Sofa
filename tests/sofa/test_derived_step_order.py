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

The refusal and guard-proof-fallback cases drive branches this change added to
src/sofa/implement.py (the named graph lookups and the boundary == head re-target
to the task base), so they also fail against the protection base.

The literal-detection case keeps only contracts that hold under a production
revert (imports, names present, profile graph loads, no literal step
collection in a contracted definition), so its verdict under the runner's
differential revert is the verdict of the C6 promise itself, not of some
other assertion on the shared path.
"""

import ast
import unittest
from pathlib import Path

from diwan import Refused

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


def _implement_order_contract():
    """ORDER, CURSORS and MODEL against the declared implement graph."""
    p = _profile()
    implement_graph = _graph_steps(p, "implement")
    # CURSORS carries every graph step in order; ORDER is the same chain without
    # the trailing referee, which the dispatcher never advances past.
    assert CURSORS == implement_graph, (CURSORS, implement_graph)
    assert tuple(ORDER) == implement_graph[:-1], (ORDER, implement_graph)
    # MODEL stays exactly the model-mechanism steps of the implement graph.
    assert set(MODEL) == {s for s in implement_graph
                          if p["steps"][s]["mechanism"] == "model"}, MODEL


def _validate_set_contract():
    """VALIDATE_STEPS and VALIDATE_MODEL against the declared validate-and-merge graph."""
    p = _profile()
    validate_graph = _graph_steps(p, "validate-and-merge")
    assert set(VALIDATE_STEPS) == set(validate_graph), (VALIDATE_STEPS, validate_graph)
    assert set(VALIDATE_MODEL) == {s for s in validate_graph
                                   if p["steps"][s]["mechanism"] == "model"}, VALIDATE_MODEL


def _next_step_contract():
    """next_step walks the derived ORDER, and the last step maps to the out queue."""
    for index, step in enumerate(ORDER[:-1]):
        assert next_step(step) == ORDER[index + 1], (step, ORDER)
    assert next_step(ORDER[-1]) == OUT_QUEUE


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
        _implement_order_contract()

    def test_derived_validate_set_equals_the_profile_graph(self):
        _validate_set_contract()

    def test_next_step_follows_the_derived_order_and_last_maps_out(self):
        _next_step_contract()

    def test_step_definitions_are_literal_free_expressions_over_the_profile_graph(self):
        _literal_definition_guard()

    def test_unchanged_merge_conflict_guard_stays_green(self):
        # C4: the untouched guard module's own dispatcher case still passes here,
        # and the derived set equals its four declared validate cursors.
        from sofa.promote import CONFLICT, MERGE, REVIEW
        from tests.sofa.test_merge_conflict_contract_guard import MergeConflictRegistrationGuard
        assert set(VALIDATE_STEPS) == {REVIEW, MERGE, CONFLICT, "risk-audit"}, VALIDATE_STEPS
        MergeConflictRegistrationGuard(
            "test_the_dispatcher_accepts_every_validate_cursor"
        ).test_the_dispatcher_accepts_every_validate_cursor()


class GraphRefusalGuard(unittest.TestCase):
    """The refusals the derived lookups added: a profile that declares no single
    process, or a graph step with no step definition, is refused by name so a
    rename is diagnosable instead of a bare ValueError/KeyError at import."""

    def setUp(self):
        self._original = implement_module._profile

    def tearDown(self):
        implement_module._profile = self._original

    def test_a_missing_or_duplicated_process_is_refused_by_name(self):
        implement_module._profile = lambda: {"processes": [], "steps": {}}
        with self.assertRaises(Refused) as caught:
            implement_module._graph_steps("implement")
        assert "implement" in str(caught.exception), caught.exception
        implement_module._profile = lambda: {
            "processes": [{"name": "implement", "graph": "worktree"},
                          {"name": "implement", "graph": "worktree"}],
            "steps": {"worktree": {"mechanism": "compute"}}}
        with self.assertRaises(Refused) as caught:
            implement_module._graph_steps("implement")
        assert "implement" in str(caught.exception), caught.exception

    def test_an_undefined_graph_step_is_refused_naming_process_and_step(self):
        implement_module._profile = lambda: {
            "processes": [{"name": "validate-and-merge",
                           "graph": "risk-audit -> ghost-step"}],
            "steps": {"risk-audit": {"mechanism": "model"}}}
        with self.assertRaises(Refused) as caught:
            implement_module._model_steps("validate-and-merge")
        message = str(caught.exception)
        assert "validate-and-merge" in message, message
        assert "ghost-step" in message, message

    def test_a_defined_step_without_a_mechanism_is_refused_naming_process_and_step(self):
        # A defined graph step that lost its mechanism key used to pass the undefined-step need and then
        # raise bare KeyError('mechanism') at import, naming neither the process nor the step; the named
        # refusal is the same diagnosability contract the undefined-step case above pins.
        implement_module._profile = lambda: {
            "processes": [{"name": "implement", "graph": "worktree -> implement"}],
            "steps": {"worktree": {"mechanism": "compute"}, "implement": {"role": "work"}}}
        with self.assertRaises(Refused) as caught:
            implement_module._model_steps("implement")
        message = str(caught.exception)
        assert "process implement" in message, message
        assert "mechanism" in message, message
        assert "implement" in message, message
        # The refusal does not over-reach: a graph whose steps all carry a mechanism still resolves.
        implement_module._profile = lambda: {
            "processes": [{"name": "implement", "graph": "worktree"}],
            "steps": {"worktree": {"mechanism": "compute"}}}
        assert implement_module._model_steps("implement") == frozenset(), "a compute step is not a model turn"


class GuardProofBoundaryFallbackGuard(unittest.TestCase):
    """A protection commit recorded at the implementation head leaves no production
    diff to revert, so the proof re-targets the task base instead of reporting no
    executable proof; with no differing base the named refusal is kept."""

    HEAD = "a" * 40
    BASE = "b" * 40

    def _worker(self, impl):
        worker = implement_module.Worker(".", ".", None, None, {}, {}, {}, {}, "stamp",
                                         "step.jsonl", None)
        worker.git = lambda tree, *args: self.HEAD
        worker._proof_m = {"impl": impl}
        calls = []

        def differential(tree, guard, unit, boundary, head):
            calls.append((boundary, head))
            return {"proof": "pass", "method": "differential",
                    "detail": "the guard case failed with the implementation reverted to "
                              + boundary[:12]}
        worker._differential_proof = differential
        return worker, calls

    def test_the_proof_re_targets_the_task_base_when_the_boundary_is_the_head(self):
        worker, calls = self._worker({"protection_head": self.HEAD, "base": self.BASE})
        record = worker.prove_guard(".", {"criterion": "C3", "case": "tests.t.G.test_x"}, [])
        assert calls == [(self.BASE, self.HEAD)], calls
        assert record["proof"] == "pass", record
        assert record["head"] == self.HEAD, record
        assert self.BASE[:12] in record["detail"], record

    def test_no_differing_base_keeps_the_named_no_executable_proof_refusal(self):
        for impl in ({"protection_head": self.HEAD},
                     {"protection_head": self.HEAD, "base": self.HEAD}):
            worker, calls = self._worker(impl)
            record = worker.prove_guard(".", {"criterion": "C3", "case": "tests.t.G.test_x"}, [])
            assert calls == [], calls
            assert record["proof"] == "fail", record
            assert "no executable proof" in record["detail"], record


if __name__ == "__main__":
    unittest.main()
