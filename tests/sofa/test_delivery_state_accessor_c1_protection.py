"""c1 protection guard owned by this step; base revert keeps this file."""

import contextlib
import unittest
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch

from sofa import delivery


class StepSpec(NamedTuple):
    """Local spec; base needs no implementation symbols."""

    contract: str
    process: str
    successor: str
    action: str = ""


def _table():
    """Head table, or minimal fixture for literal base dispatch."""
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


class DeliveryStepRenameDispatchProtectionGuard(unittest.TestCase):
    def test_renamed_related_step_dispatches_through_table_action(self):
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
            try:
                for patcher in patches:
                    stack.enter_context(patcher)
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
