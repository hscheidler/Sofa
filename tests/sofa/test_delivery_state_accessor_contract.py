import ast
import inspect
import textwrap
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

from sofa import delivery


def _table():
    if not hasattr(delivery, "DELIVERY_STEPS"):
        raise AssertionError("delivery exposes no DELIVERY_STEPS table")
    return delivery.DELIVERY_STEPS


def _require_accessor():
    if not hasattr(delivery, "DeliveryState"):
        raise AssertionError("delivery exposes no DeliveryState")
    for name in ("current_step", "delivery_state", "state_of"):
        if not hasattr(delivery.Delivery, name):
            raise AssertionError("Delivery exposes no " + name)


def _is_table_successor(node):
    return (isinstance(node, ast.Attribute) and node.attr == "successor"
            and isinstance(node.value, ast.Subscript)
            and isinstance(node.value.value, ast.Name)
            and node.value.value.id == "DELIVERY_STEPS")


class FakeStore:
    def __init__(self, tasks):
        self.tasks = tasks

    def issue(self, iid):
        return self.tasks[iid]


class _FakeCursor:
    def fetchone(self):
        return (0,)


class _FakeDb:
    def execute(self, *_args, **_kwargs):
        return _FakeCursor()


class FakeLedger:
    @contextmanager
    def transaction(self):
        yield _FakeDb()

    def check_holds(self, _db):
        return None

    def active_event(self, _db):
        return None


def _worker(tasks):
    worker = delivery.Delivery.__new__(delivery.Delivery)
    worker.store = FakeStore(tasks)
    return worker


class DeliveryStateAccessorContract(unittest.TestCase):
    def test_step_table_is_the_single_vocabulary_for_contracts_and_freeze(self):
        table = _table()
        self.assertTrue(table, "delivery step table is empty")
        for step, spec in table.items():
            self.assertTrue(step, "delivery step name must be nonempty")
            self.assertEqual(spec._fields, ("contract", "process", "successor", "action"), step)
            self.assertIsInstance(spec.process, str, step)
            self.assertIsInstance(spec.action, str, step)
            self.assertTrue(spec.process.strip(), step)
            if spec.successor:
                self.assertIn(spec.successor, table, step)
        contract_steps = {step for step, spec in table.items() if spec.contract}
        self.assertTrue(contract_steps, "step table exposes no contract step")
        self.assertEqual(set(delivery.DELIVERY_CONTRACTS), contract_steps)
        for step in contract_steps:
            self.assertTrue(delivery.DELIVERY_CONTRACTS[step].strip(), step)
            self.assertEqual(delivery.DELIVERY_CONTRACTS[step], table[step].contract)

        calls = []

        def fake_freeze(_settings, _capacity, **kwargs):
            calls.append(kwargs)
            return {"routes": [{"provider": "strata", "model": "local", "version": "local"}]}

        with patch("sofa.runner.freeze", side_effect=fake_freeze):
            bundles = delivery.freeze_delivery(object(), object(), owner="delivery-test")

        self.assertEqual(set(bundles), contract_steps)
        self.assertEqual(len(calls), len(contract_steps))
        self.assertEqual({call["step"]: call["process"] for call in calls},
                         {step: table[step].process for step in contract_steps})
        for call in calls:
            self.assertEqual(call["gate_owner"], "delivery-test")

    def test_delivery_accessor_reads_the_step_table_without_literal_step_names(self):
        table = _table()
        _require_accessor()
        step, spec = next((name, value) for name, value in table.items() if value.successor)
        findings = {"finding-1": {"severity": "major"}}
        evidence = {
            "baseline": {"passed": True},
            "precheck": {"passed": True},
            "verification": {"integrity": "sensors-intact"},
            "prediction": {"probability": 0.5},
            "review": {"verdict": "LGTM"},
            "criterion_records": {"head": "head-rev", "records": {}},
            "proofs": [],
            "guards": [],
            "protected": {"tests/sofa/test_example.py": ["100644", "abc"]},
            "merge_check": {"passed": True},
            "approval_gate": "decision-1",
        }
        record = {"round": 2, "base": "base-rev", "head": "head-rev",
                  "open_findings": findings, "history": [{"step": step}], "workspace": "tree",
                  **evidence}
        tasks = {"sofa-1": {"id": "sofa-1", "metadata": {"sofa": {
            "next_step": step, "delivery": record}}}}
        worker = _worker(tasks)

        self.assertEqual(worker.current_step("sofa-1"), step)
        state = worker.delivery_state("sofa-1")
        self.assertIsInstance(state, delivery.DeliveryState)
        self.assertEqual(state._fields,
                         ("current_step", "successor", "round", "base", "head", "open_findings", "evidence"))
        self.assertEqual(state.current_step, step)
        self.assertEqual(state.successor, spec.successor)
        self.assertEqual(state.round, 2)
        self.assertEqual(state.base, "base-rev")
        self.assertEqual(state.head, "head-rev")
        self.assertEqual(dict(state.open_findings), findings)
        self.assertEqual(dict(state.evidence), evidence)
        self.assertNotIn("history", state.evidence)

    def test_delivery_accessor_defaults_for_an_unset_step(self):
        _table()
        _require_accessor()
        tasks = {"sofa-2": {"id": "sofa-2", "metadata": {"sofa": {"delivery": {}}}}}
        worker = _worker(tasks)
        self.assertEqual(worker.current_step("sofa-2"), "")
        state = worker.delivery_state("sofa-2")
        self.assertEqual((state.current_step, state.successor, state.round, state.base, state.head),
                         ("", "", 0, "", ""))
        self.assertEqual(dict(state.open_findings), {})
        self.assertEqual(dict(state.evidence), {})

    def test_accessor_follows_a_step_renamed_in_the_delivery_table(self):
        table = _table()
        _require_accessor()
        step, spec = next((name, value) for name, value in table.items() if value.successor)
        successor = spec.successor
        renamed, renamed_successor = "renamed-" + step, "renamed-" + successor
        aliases = {step: renamed, successor: renamed_successor}
        patched = {}
        for name, value in table.items():
            patched[aliases.get(name, name)] = delivery.StepSpec(
                value.contract, value.process, aliases.get(value.successor, value.successor), value.action)
        record = {"round": 3, "base": "base-rev", "head": "head-rev", "open_findings": {}, "history": []}
        tasks = {"sofa-renamed": {"id": "sofa-renamed", "metadata": {"sofa": {
            "next_step": renamed, "delivery": record}}}}
        worker = _worker(tasks)
        with patch.object(delivery, "DELIVERY_STEPS", patched):
            self.assertEqual(worker.current_step("sofa-renamed"), renamed)
            state = worker.delivery_state("sofa-renamed")
        self.assertEqual(state.current_step, renamed)
        self.assertEqual(state.successor, renamed_successor)

    def test_delivery_accessor_defaults_when_delivery_record_is_absent(self):
        _table()
        _require_accessor()
        tasks = {"sofa-3": {"id": "sofa-3", "metadata": {"sofa": {}}}}
        worker = _worker(tasks)
        self.assertEqual(worker.current_step("sofa-3"), "")
        state = worker.delivery_state("sofa-3")
        self.assertEqual((state.current_step, state.successor, state.round), ("", "", 0))
        self.assertEqual(dict(state.open_findings), {})
        self.assertEqual(dict(state.evidence), {})

    def test_delivery_accessor_rejects_unknown_nonempty_step(self):
        _table()
        _require_accessor()
        unknown = "unknown-" + next(iter(_table()))
        tasks = {"sofa-4": {"id": "sofa-4", "metadata": {"sofa": {
            "next_step": unknown, "delivery": {}}}}}
        worker = _worker(tasks)
        with self.assertRaises(ValueError):
            worker.delivery_state("sofa-4")

    def test_delivery_accessor_represents_stored_non_step_cursors(self):
        _table()
        _require_accessor()
        for cursor in ("parked", "human-gate"):
            with self.subTest(cursor=cursor):
                record = {"round": 1, "base": "base-rev", "head": "head-rev",
                          "open_findings": {"finding-1": {"severity": "minor"}}, "history": []}
                tasks = {"sofa-cursor": {"id": "sofa-cursor", "metadata": {"sofa": {
                    "next_step": cursor, "delivery": record}}}}
                worker = _worker(tasks)
                self.assertEqual(worker.current_step("sofa-cursor"), cursor)
                state = worker.delivery_state("sofa-cursor")
                self.assertEqual(state.current_step, cursor)
                self.assertEqual(state.successor, "")
                self.assertEqual((state.round, state.base, state.head), (1, "base-rev", "head-rev"))
                self.assertEqual(dict(state.open_findings), record["open_findings"])

    def test_advance_dispatches_a_step_renamed_in_the_delivery_table(self):
        table = _table()
        closed = next((name for name, spec in table.items() if spec.action == "closed"), None)
        self.assertIsNotNone(closed, "delivery step table has no terminal step")
        renamed = "renamed-" + closed
        patched = {}
        for name, value in table.items():
            key = renamed if name == closed else name
            patched[key] = delivery.StepSpec(value.contract, value.process, value.successor, value.action)
        m = {"next_step": renamed, "done_criteria": [], "assessment": {}, "parent": "parent",
             "touchpoints": []}
        m["delivery"] = {"version": "v", "inputs": delivery.digest(
            [m["done_criteria"], m["assessment"], m["parent"], m["touchpoints"]]), "head": "head-rev",
            "round": 0, "history": []}
        tasks = {"sofa-advance": {"id": "sofa-advance", "status": "closed",
                                  "metadata": {"sofa": m}}}
        worker = _worker(tasks)
        worker.ledger = FakeLedger()
        worker.version = "v"
        with patch.object(delivery, "DELIVERY_STEPS", patched):
            self.assertEqual(worker._advance("sofa-advance", None), renamed)

    def test_advance_and_freeze_read_the_step_table_instead_of_literal_names(self):
        table = _table()
        advance_tree = ast.parse(textwrap.dedent(inspect.getsource(delivery.Delivery._advance)))
        assignments = []
        for node in ast.walk(advance_tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "nxt":
                        assignments.append(node.value)
        self.assertTrue(assignments, "_advance assigns no successor")
        for value in assignments:
            self.assertTrue(_is_table_successor(value),
                            "_advance assigns a successor not read from DELIVERY_STEPS")
        freeze_tree = ast.parse(textwrap.dedent(inspect.getsource(delivery.freeze_delivery)))
        literals = {node.value for node in ast.walk(freeze_tree)
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        self.assertEqual(literals & set(table), set(),
                         "freeze_delivery hardcodes delivery step names")

    def test_renamed_implement_and_check_steps_drive_the_check_path(self):
        table = _table()
        _require_accessor()
        implement = next(name for name, spec in table.items() if spec.action == "implement")
        check_step = next(name for name, spec in table.items() if spec.action == "check")
        aliases = {implement: "renamed-" + implement, check_step: "renamed-" + check_step}
        patched = {}
        for name, value in table.items():
            patched[aliases.get(name, name)] = delivery.StepSpec(
                value.contract, value.process, aliases.get(value.successor, value.successor), value.action)
        renamed_implement, renamed_check = aliases[implement], aliases[check_step]
        phases, timeouts = [], []

        def fake_checks(_tree, _head, phase, **_kwargs):
            phases.append(phase)
            return {"passed": True, "checks": [], "directory": "/tmp/check"}

        def fake_criteria(_tree, _listed, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            return []

        done_criteria, assessment, parent, touchpoints = [], {}, "sofa-parent", []
        sofa = {
            "next_step": renamed_check,
            "done_criteria": done_criteria,
            "assessment": assessment,
            "parent": parent,
            "touchpoints": touchpoints,
            "required_links": [],
            "delivery": {
                "version": "v",
                "inputs": delivery.digest([done_criteria, assessment, parent, touchpoints]),
                "workspace": "ws",
                "base": "a" * 40,
                "head": "b" * 40,
                "round": 0,
                "history": [],
                "protected": {},
                "baseline": {},
            },
        }
        tasks = {"sofa-renamed": {"id": "sofa-renamed", "status": "in_progress",
                                  "assignee": delivery.Delivery.actor, "labels": [],
                                  "description": "task", "metadata": {"sofa": sofa}}}
        worker = _worker(tasks)
        worker.state = Path("/ws")
        worker.version = "v"
        worker.ledger = FakeLedger()
        worker.capacity = lambda: None
        worker.rules = {"allow_crc_skip": False}
        worker.bundles = {renamed_implement: {"timeout": 17}}
        patches = [
            patch.object(delivery, "DELIVERY_STEPS", patched),
            patch.object(delivery, "workspace", lambda *_a: Path("/ws/ws")),
            patch.object(delivery, "clean", lambda *_a: None),
            patch.object(delivery, "git", lambda *_a, **_k: ""),
            patch.object(delivery, "files_at", lambda *_a: {}),
            patch.object(delivery, "criteria", lambda rows: {r["id"]: r for r in rows}),
            patch.object(delivery, "inventory", lambda _report: set()),
            patch.object(delivery, "cursor_labels", lambda _task: []),
            patch.object(delivery, "persist", lambda *_a, **_k: None),
            patch.object(delivery, "run_checks", side_effect=fake_checks),
            patch("sofa.checks.run_criteria", side_effect=fake_criteria),
        ]
        with ExitStack() as stack:
            for patcher in patches:
                stack.enter_context(patcher)
            nxt = worker._advance("sofa-renamed", None)
        self.assertEqual(nxt, patched[renamed_check].successor)
        self.assertEqual(phases, [renamed_check])
        self.assertEqual(timeouts, [17])
