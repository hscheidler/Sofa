"""Regression guard: Delivery._advance dispatches from DELIVERY_STEPS, not literal step names.

Criterion c1: DELIVERY_STEPS is the single delivery step vocabulary read by _advance,
freeze_delivery and DELIVERY_CONTRACTS. Renaming a non-terminal step in the table must still
dispatch through its action and advance to its renamed successor.
"""

import contextlib
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple
from unittest.mock import patch

from sofa import delivery


class StepSpec(NamedTuple):
    """Local spec keeps this guard independent of implementation symbols."""

    contract: str
    process: str
    successor: str
    action: str = ""


def _table():
    """Current table, or minimal base fixture isolating literal dispatch."""
    table = getattr(delivery, "DELIVERY_STEPS", None)
    if table is not None:
        return table
    return {
        "related-tasks": StepSpec("", "implement", "protect-tests", "related"),
        "protect-tests": StepSpec("", "implement", "implement", "protect"),
    }


class _FakeCursor:
    def fetchone(self):
        return (0,)


class _FakeDb:
    def execute(self, *_args, **_kwargs):
        return _FakeCursor()


class _FakeTransaction:
    def __enter__(self):
        return _FakeDb()

    def __exit__(self, *_exc):
        return False


class _FakeLedger:
    def transaction(self):
        return _FakeTransaction()

    def check_holds(self, _db):
        return None

    def active_event(self, _db):
        return None


class _FakeStore:
    def __init__(self, task):
        self.task = task

    def issue(self, _iid):
        return self.task


def _renamed_table(table, step, successor):
    aliases = {step: "renamed-" + step}
    if successor:
        aliases[successor] = "renamed-" + successor
    renamed = {}
    for name, spec in table.items():
        renamed_successor = aliases.get(spec.successor, spec.successor)
        renamed[aliases.get(name, name)] = StepSpec(
            spec.contract, spec.process, renamed_successor, spec.action)
    return renamed


class DeliveryStepRenameDispatchGuard(unittest.TestCase):
    def test_advance_dispatches_a_renamed_nonterminal_step(self):
        table = _table()
        step, spec = next((name, value) for name, value in table.items()
                           if value.action == "related" and value.successor)
        renamed = "renamed-" + step
        patched = _renamed_table(table, step, spec.successor)
        expected_next = patched[renamed].successor
        self.assertNotEqual(expected_next, spec.successor,
                            "renamed successor keeps the assertion meaningful")

        done_criteria, assessment, parent, touchpoints = [], {}, "sofa-parent", []
        sofa = {
            "next_step": renamed,
            "done_criteria": done_criteria,
            "assessment": assessment,
            "parent": parent,
            "touchpoints": touchpoints,
            "required_links": [],
            "delivery": {
                "version": "v-rename",
                "inputs": delivery.digest([done_criteria, assessment, parent, touchpoints]),
                "workspace": "ws",
                "base": "a" * 40,
                "head": "b" * 40,
                "round": 0,
                "history": [],
            },
        }
        task = {"id": "sofa-renamed", "status": "in_progress",
                "assignee": delivery.Delivery.actor, "labels": [],
                "description": "task", "metadata": {"sofa": sofa}}
        worker = delivery.Delivery.__new__(delivery.Delivery)
        worker.state = Path("/ws")
        worker.version = "v-rename"
        worker.store = _FakeStore(task)
        worker.ledger = _FakeLedger()
        worker.capacity = lambda: None
        worker.model = lambda *_a, **_k: (
            {"related": [], "evidence": "no related items"}, "run-1")
        patches = [
            patch.object(delivery, "DELIVERY_STEPS", patched, create=True),
            patch.object(delivery, "workspace", lambda *_a: Path("/ws/ws")),
            patch.object(delivery, "clean", lambda *_a: None),
            patch.object(delivery, "git", lambda *_a, **_k: ""),
            patch.object(delivery, "files_at", lambda *_a: {}),
            patch.object(delivery, "criteria", lambda rows: {r["id"]: r for r in rows}),
            patch.object(delivery, "cursor_labels", lambda _task: []),
            patch.object(delivery, "persist", lambda *_a, **_k: None),
        ]
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            try:
                nxt = worker._advance("sofa-renamed", None)
                state = worker.delivery_state("sofa-renamed")
            except Exception as exc:
                self.fail(
                    "renamed non-terminal step did not dispatch through DELIVERY_STEPS: "
                    "%s: %s" % (type(exc).__name__, exc)
                )

        self.assertEqual(nxt, expected_next)
        self.assertEqual(state.current_step, expected_next)
        self.assertEqual(state.successor, patched[expected_next].successor)

    def test_protect_path_resolves_renamed_implement_bundle_and_check_step(self):
        table = _table()
        implement = next((name for name, spec in table.items() if spec.action == "implement"), None)
        check_step = next((name for name, spec in table.items() if spec.action == "check"), None)
        self.assertIsNotNone(implement, "delivery step table has no implement action")
        self.assertIsNotNone(check_step, "delivery step table has no check action")
        aliases = {implement: "renamed-" + implement, check_step: "renamed-" + check_step}
        patched = {}
        for name, spec in table.items():
            patched[aliases.get(name, name)] = StepSpec(
                spec.contract, spec.process, aliases.get(spec.successor, spec.successor), spec.action)
        renamed_implement, renamed_check = aliases[implement], aliases[check_step]
        done_criteria, assessment, parent, touchpoints = [], {}, "sofa-parent", []
        sofa = {
            "next_step": "protect-tests",
            "done_criteria": done_criteria,
            "assessment": assessment,
            "parent": parent,
            "touchpoints": touchpoints,
            "required_links": [],
            "delivery": {
                "version": "v-rename",
                "inputs": delivery.digest([done_criteria, assessment, parent, touchpoints]),
                "workspace": "ws",
                "base": "a" * 40,
                "head": "b" * 40,
                "round": 0,
                "history": [],
            },
        }
        task = {"id": "sofa-renamed", "status": "in_progress",
                "assignee": delivery.Delivery.actor, "labels": [],
                "description": "task", "metadata": {"sofa": sofa}}
        worker = delivery.Delivery.__new__(delivery.Delivery)
        worker.state = Path("/ws")
        worker.version = "v-rename"
        worker.store = _FakeStore(task)
        worker.ledger = _FakeLedger()
        worker.capacity = lambda: None
        worker.rules = {"allow_crc_skip": False}
        worker.bundles = {renamed_implement: {"timeout": 7}}
        worker.model = lambda *_a, **_k: ({"verdict": "protected", "guards": [], "edits": []}, "run-1")
        phases = []

        def fake_checks(_tree, _head, phase, **_kwargs):
            phases.append(phase)
            return {"passed": True, "checks": [], "directory": "/tmp/check"}

        patches = [
            patch.object(delivery, "DELIVERY_STEPS", patched, create=True),
            patch.object(delivery, "workspace", lambda *_a: Path("/ws/ws")),
            patch.object(delivery, "clean", lambda *_a: None),
            patch.object(delivery, "git", lambda *_a, **_k: ""),
            patch.object(delivery, "files_at", lambda *_a: {}),
            patch.object(delivery, "criteria", lambda rows: {r["id"]: r for r in rows}),
            patch.object(delivery, "seq", lambda value, *_args, **_kwargs: value),
            patch.object(delivery, "inventory", lambda _report: set()),
            patch.object(delivery, "inventory_evidence",
                         lambda _report: SimpleNamespace(cases=[], names=set())),
            patch.object(delivery, "cursor_labels", lambda _task: []),
            patch.object(delivery, "persist", lambda *_a, **_k: None),
            patch.object(delivery, "run_checks", side_effect=fake_checks),
        ]
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            nxt = worker._advance("sofa-renamed", None)
        self.assertEqual(nxt, renamed_implement)
        self.assertEqual(phases, [renamed_check])
