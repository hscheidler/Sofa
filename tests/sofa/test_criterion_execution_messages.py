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
from sofa import implement as implement_module
from sofa.delivery import Delivery, digest
from sofa.implement import Worker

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

    def test_not_run_causes_survive_long_unverifiable_evidence_in_park_reason(self):
        defined = [dict(id="C%d" % i, kind="executable", check="python -m unittest tests.sofa.test_x")
                   for i in range(1, 5)]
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
            "records": {c["id"]: dict(id=c["id"], status="not-run", exit=None,
                                      reason="the executor timed out") for c in defined},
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
                 criteria=[dict(id=c["id"], verdict="unverifiable", evidence="long evidence " * 40)
                           for c in defined]), "run-1")
        patches = [
            mock.patch.object(delivery_module, "workspace", lambda *_a: Path("/ws/ws")),
            mock.patch.object(delivery_module, "clean", lambda *_a: None),
            mock.patch.object(delivery_module, "git", lambda *_a, **_k: ""),
            mock.patch.object(delivery_module, "files_at", lambda *_a: {}),
            mock.patch.object(delivery_module, "criteria", lambda rows: {r["id"]: r for r in rows}),
            mock.patch.object(delivery_module, "inventory", lambda _report: set()),
            mock.patch.object(delivery_module, "cursor_labels", lambda _task: ["sofa:next-verify-done"]),
            mock.patch.object(delivery_module, "persist", lambda *_a, **_k: None),
        ]
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            result = worker._advance("sofa-x", None)
        self.assertEqual(result, "parked")
        park_reason = sofa["park_reason"]
        self.assertIn("C1 not-run", park_reason)
        self.assertIn("the executor timed out", park_reason)


class ImplementVerifyDoneNamesExecutionGap(unittest.TestCase):
    """The implement process's verify-done branch surfaces the recorded not-run cause too.

    The gate raises on a pass over a not-run record; that refusal must reach the durable correction message
    together with the recorded cause, exactly as the delivery branch does, instead of escaping the step.
    """

    def test_not_run_cause_reaches_the_implement_correction(self):
        found = []
        worker = object.__new__(Worker)
        worker.log = lambda *_a, **_k: None
        worker.correct = lambda task, m, reason, **_k: (found.append(reason), "implement")[1]
        defined = [dict(id="C1", kind="executable", check="python -m unittest tests.sofa.test_x")]
        m = dict(next_step="verify-done", done_criteria=defined, assessment={"change_risk": "low"},
                 impl=dict(guard_proofs=[dict(criterion="C1")]))
        task = dict(id="sofa-x", metadata={"sofa": m})
        records = {"C1": dict(id="C1", status="not-run", exit=None, reason="the executor timed out")}
        out = dict(integrity="sensors-intact",
                   criteria=[dict(id="C1", verdict="pass", evidence="looks green")])
        # The criterion fixture is deliberately minimal: it names only what this case reads (id and kind), so the
        # real done-criteria validator is mapped away here instead of failing the case on fields it never varies.
        with mock.patch.object(implement_module, "run_criteria", return_value=records), \
                mock.patch.object(implement_module, "criteria",
                                  lambda rows: {r["id"]: r for r in rows}):
            result = worker.apply_model_step(task, m, "verify-done", out, Path("/ws/ws"))
        self.assertEqual(result, "implement")
        self.assertEqual(len(found), 1)
        self.assertIn("criterion passed without an executed check: C1", found[0])
        self.assertIn("C1 not-run", found[0])
        self.assertIn("the executor timed out", found[0])

    def test_executed_clean_record_reaches_verify_quality(self):
        found = []
        worker = object.__new__(Worker)
        worker.log = lambda *_a, **_k: None
        worker.correct = lambda task, m, reason, **_k: (found.append(reason), "implement")[1]
        defined = [dict(id="C1", kind="executable", check="python -m unittest tests.sofa.test_x")]
        m = dict(next_step="verify-done", done_criteria=defined, assessment={"change_risk": "low"},
                 impl=dict(guard_proofs=[dict(criterion="C1")]))
        task = dict(id="sofa-x", metadata={"sofa": m})
        records = {"C1": dict(id="C1", status="executed", exit=0)}
        out = dict(integrity="sensors-intact",
                   criteria=[dict(id="C1", verdict="pass", evidence="suite green")])
        # Same minimal fixture: map the criteria so this case pins the clean-record advance, not the validator.
        with mock.patch.object(implement_module, "run_criteria", return_value=records), \
                mock.patch.object(implement_module, "criteria",
                                  lambda rows: {r["id"]: r for r in rows}):
            result = worker.apply_model_step(task, m, "verify-done", out, Path("/ws/ws"))
        self.assertEqual(result, "verify-quality")
        self.assertEqual(found, [])

    def test_executed_nonzero_record_reaches_the_implement_correction(self):
        found = []
        worker = object.__new__(Worker)
        worker.log = lambda *_a, **_k: None
        worker.op = {"timeout": 5}
        worker.correct = lambda task, m, reason, **_k: (found.append(reason), "implement")[1]
        defined = [dict(id="C1", kind="executable", check="python -m unittest tests.sofa.test_x")]
        m = dict(next_step="verify-done", done_criteria=defined, assessment={"change_risk": "low"},
                 impl=dict(guard_proofs=[dict(criterion="C1")]))
        task = dict(id="sofa-x", metadata={"sofa": m})
        records = {"C1": dict(id="C1", status="executed", exit=1,
                              command="python -m unittest tests.sofa.test_x")}
        out = dict(integrity="sensors-intact",
                   criteria=[dict(id="C1", verdict="pass", evidence="looks green")])
        # The record the run contradicts must reach the text: without forwarding the run, the correction named
        # only the refused row and the executed exit never surfaced.
        with mock.patch.object(implement_module, "run_criteria", return_value=records), \
                mock.patch.object(implement_module, "criteria",
                                  lambda rows: {r["id"]: r for r in rows}):
            result = worker.apply_model_step(task, m, "verify-done", out, Path("/ws/ws"))
        self.assertEqual(result, "implement")
        self.assertEqual(len(found), 1)
        self.assertIn("criterion passed without an executed check: C1", found[0])
        self.assertIn("contradicted by the executed criterion run", found[0])
        self.assertIn("exit 1", found[0])

    def test_not_run_causes_survive_long_unverifiable_evidence(self):
        found = []
        worker = object.__new__(Worker)
        worker.log = lambda *_a, **_k: None
        worker.escalate_to_referee = lambda task, m, **kw: (found.append(kw), "referee")[1]
        defined = [dict(id="C%d" % i, kind="executable", check="python -m unittest tests.sofa.test_x")
                   for i in range(1, 5)]
        m = dict(next_step="verify-done", done_criteria=defined, assessment={"change_risk": "low"},
                 impl=dict(guard_proofs=[dict(criterion=c["id"]) for c in defined]))
        task = dict(id="sofa-x", metadata={"sofa": m})
        records = {c["id"]: dict(id=c["id"], status="not-run", exit=None,
                                 reason="the executor timed out") for c in defined}
        out = dict(integrity="sensors-intact",
                   criteria=[dict(id=c["id"], verdict="unverifiable", evidence="long evidence " * 40)
                             for c in defined])
        with mock.patch.object(implement_module, "run_criteria", return_value=records), \
                mock.patch.object(implement_module, "criteria",
                                  lambda rows: {r["id"]: r for r in rows}):
            result = worker.apply_model_step(task, m, "verify-done", out, Path("/ws/ws"))
        self.assertEqual(result, "referee")
        self.assertEqual(len(found), 1)
        self.assertIn("C1 not-run", found[0]["reason"])
        self.assertIn("the executor timed out", found[0]["reason"])


if __name__ == "__main__":
    unittest.main()
