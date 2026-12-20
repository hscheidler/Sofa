"""Guard: a verify-done correction names why a criterion did not run.

``execution_gaps`` earns its place only when the message an implementer or operator reads carries the
``not-run`` cause ``run_criteria`` recorded, so these cases drive the real verify-done branch of
``Delivery._advance`` instead of reading the helper in isolation.
"""

import contextlib
import unittest
from pathlib import Path
from unittest import mock

from sofa import delivery as delivery_module
from sofa.delivery import Delivery, digest

BASE = "a" * 40
HEAD = "b" * 40


class _Db:
    """The one query _advance makes before it reads the task: the pool's pause flag."""

    def execute(self, *_args):
        return self

    def fetchone(self):
        return (0,)


class _Tx:
    def __enter__(self):
        return _Db()

    def __exit__(self, *_exc):
        return False


class _Ledger:
    def transaction(self):
        return _Tx()

    def check_holds(self, _db):
        pass

    def active_event(self, _db):
        return None


class _Store:
    def __init__(self, task):
        self.task = task

    def issue(self, _iid):
        return self.task


class VerifyDoneNamesExecutionGap(unittest.TestCase):
    """A pass over a not-run record is refused, and the correction carries the recorded cause."""

    def _advance(self, status, exit_code, reason_text, verdict="pass"):
        corrected, persisted = [], []
        defined = [dict(id="C1", kind="executable", check="python -m unittest tests.sofa.test_x")]
        task = {}
        sofa = dict(next_step="verify-done", done_criteria=defined, assessment={"change_risk": "low"},
                    parent="sofa-parent", touchpoints=["src/sofa/delivery.py"], required_links=[],
                    delivery=dict(version="v1", workspace="ws", base=BASE, head=HEAD, round=0, history=[],
                                  protected={}, guards=[], cap=2, perspectives=[], baseline={},
                                  route="implementation", precheck={"passed": True, "checks": []}))
        sofa["delivery"]["inputs"] = digest([defined, sofa["assessment"], sofa["parent"],
                                             sofa["touchpoints"]])
        sofa["delivery"]["criterion_records"] = {
            "head": HEAD,
            "records": {"C1": dict(id="C1", status=status, exit=exit_code, reason=reason_text)},
        }
        task.update(id="sofa-x", status="in_progress", assignee=Delivery.actor, labels=[], description="task",
                    metadata={"sofa": sofa})
        worker = object.__new__(Delivery)
        worker.state, worker.actor, worker.version = Path("/ws"), Delivery.actor, "v1"
        worker.bundles = {"implement": {"timeout": 5}}
        worker.capacity = lambda: None
        worker.store, worker.ledger = _Store(task), _Ledger()
        worker.model = lambda *_a, **_k: (
            dict(integrity="sensors-intact",
                 criteria=[dict(id="C1", verdict=verdict, evidence="looks green")]), "run-1")

        def correct(task, step, message):
            corrected.append((step, message))
            # Emulate Delivery.correct's persisted routing: _advance re-reads next_step from the store after
            # the correction, so a stub that only returns a step name makes the result look unchanged.
            task["metadata"]["sofa"]["next_step"] = "implement"
            return "implement"

        worker.correct = correct

        def persist(*args, **kwargs):
            persisted.append((args, kwargs))

        patches = [
            mock.patch.object(delivery_module, "workspace", lambda *_a: Path("/ws/ws")),
            mock.patch.object(delivery_module, "clean", lambda *_a: None),
            mock.patch.object(delivery_module, "git", lambda *_a, **_k: ""),
            mock.patch.object(delivery_module, "files_at", lambda *_a: {}),
            mock.patch.object(delivery_module, "criteria", lambda rows: {r["id"]: r for r in rows}),
            mock.patch.object(delivery_module, "inventory", lambda _report: set()),
            mock.patch.object(delivery_module, "cursor_labels", lambda _task: ["sofa:next-verify-done"]),
            mock.patch.object(delivery_module, "persist", persist),
        ]
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            result = worker._advance("sofa-x", None)
        return result, corrected

    def test_not_run_cause_reaches_the_correction_message(self):
        result, corrected = self._advance("not-run", None, "the executor timed out")
        self.assertEqual(result, "implement")
        self.assertEqual(len(corrected), 1)
        self.assertEqual(corrected[0][0], "verify-done")
        self.assertIn("C1 not-run", corrected[0][1])
        self.assertIn("the executor timed out", corrected[0][1])

    def test_executed_clean_record_advances_without_a_correction(self):
        result, corrected = self._advance("executed", 0, "")
        self.assertEqual(result, "verify-quality")
        self.assertEqual(corrected, [])


if __name__ == "__main__":
    unittest.main()
