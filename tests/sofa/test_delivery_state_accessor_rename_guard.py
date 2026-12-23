"""Regression guard: Delivery._advance dispatches from DELIVERY_STEPS, not literal step names.

Criterion c1: DELIVERY_STEPS is the single delivery step vocabulary read by _advance,
freeze_delivery and DELIVERY_CONTRACTS. Renaming a non-terminal step in the table must still
dispatch through its action and advance to its renamed successor.
"""

import contextlib
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import delivery


def _table():
    if not hasattr(delivery, "DELIVERY_STEPS"):
        raise AssertionError("delivery exposes no DELIVERY_STEPS table")
    return delivery.DELIVERY_STEPS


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
        renamed[aliases.get(name, name)] = delivery.StepSpec(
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
            patch.object(delivery, "DELIVERY_STEPS", patched),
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
            nxt = worker._advance("sofa-renamed", None)
            state = worker.delivery_state("sofa-renamed")

        self.assertEqual(nxt, expected_next)
        self.assertEqual(state.current_step, expected_next)
        self.assertEqual(state.successor, patched[expected_next].successor)
