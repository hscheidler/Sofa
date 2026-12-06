import concurrent.futures
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa.ledger import Ledger, Refused, identity, units
from sofa.runner import FIELDS, result


def model(name, free=False):
    return dict(provider="strata" if free else "copilot", model=name, version="fixture", options={},
                input_usd_per_token=0 if free else .001, output_usd_per_token=0 if free else .002,
                max_output_tokens=100)


PRIMARY, OTHER, FREE = model("sample"), model("other"), model("local", True)


def pin(step="implement", *, ceiling=.2, item="task", routes=None, iterations=3):
    return {"item": item, "family": "parent", "step": step, "routes": routes or [PRIMARY, OTHER],
            "reserve_usd": ceiling, "tokens": 1000, "iterations": iterations}


def answer():
    return {"work_class": "enhancement", "disposition": "assessed", "evidence": "synthetic feature request",
            "retrospective": {**dict.fromkeys(FIELDS["retrospective"], "none"), "cheaper": "unsure",
                              "fit": "One category-only turn.", "cost": "Fixture response; no model inference."},
            "handover": {**dict.fromkeys(FIELDS["handover"], "none"), "done": "Produced the fixture category.",
                         "remains": "Deduplication has not run.", "next": "Run dedupe on this item.",
                         "invariants": "Do not dispatch implementation.", "assumed": "No Chufu behavior tested."}}


class AccountingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.sqlite"
        self.ledger = Ledger.create(self.path, .11, .22)

    def spend(self, step, tin, tout, **kwargs):
        run = self.ledger.admit([pin(step, **kwargs)])
        rid = self.ledger.begin_request(run, PRIMARY, tin, tout)
        self.ledger.settle(rid, rid, PRIMARY, tin, tout)
        self.ledger.complete(run, answer())
        self.ledger.published(run)
        return run, rid

    def test_shared_pool_selection_warning_pause_and_reset(self):
        self.spend("diagnostic-coverage", 60, 30)  # .12, leaves .10
        self.assertEqual(self.ledger.get(self.ledger.admit([
            pin(ceiling=.11), pin("implement", ceiling=.10, item="fits")]))["item"], "fits")
        with self.ledger.transaction() as db:
            run = db.execute("SELECT id FROM runs WHERE item='fits'").fetchone()[0]
            self.assertTrue(db.execute("SELECT 1 FROM events WHERE kind='soft-limit'").fetchone())
        self.ledger.cancel(run, "fixture stops before claim")
        with self.assertRaisesRegex(Refused, "budget-exhausted"):
            self.ledger.admit([pin("implement", ceiling=.101)])
        restarted = Ledger(self.path)
        with self.assertRaisesRegex(Refused, "budget-exhausted"):
            restarted.admit([pin(ceiling=.01)])
        restarted.pause("budget-exhausted", int(time.time()) + 3600)
        with self.assertRaisesRegex(Refused, "waiting"):
            restarted.resume()
        restarted.resume(operator="test operator")
        with self.assertRaisesRegex(Refused, "budget-exhausted"):
            restarted.admit([pin(ceiling=.11)])  # manual resume did not wipe spend.
        when = int(time.time()) + 1
        restarted.pause("budget-exhausted", when)
        with patch("sofa.ledger.time.time", return_value=when):
            restarted.resume()
        self.assertTrue(restarted.admit([pin(ceiling=.22)]))

    def test_strata_contention_and_independent_counters(self):
        row = pin("implement", ceiling=0, routes=[FREE], iterations=1)

        def offer(_):
            try:
                return Ledger(self.path).admit([row])
            except Refused as exc:
                self.assertIn("slot occupied", str(exc))
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            a, b = pool.map(offer, range(2))
        self.assertNotEqual(bool(a), bool(b))
        run = a or b
        request = self.ledger.begin_request(run, FREE, 12, 8)
        self.ledger.settle(request, "local-1", FREE, 10, 6)
        with self.assertRaisesRegex(Refused, "iteration limit"):
            self.ledger.begin_request(run, FREE, 1, 1)
        self.ledger.correction("task", "redo", 1)
        self.ledger.correction("task", "redo", 1)
        with self.assertRaisesRegex(Refused, "correction limit"):
            self.ledger.correction("task", "different", 1)
        self.ledger.complete(run, answer())
        self.ledger.published(run)
        another = self.ledger.admit([row])
        self.assertTrue(self.ledger.begin_request(another, FREE, 1, 1))
        q, = self.ledger.usage(run)
        self.assertEqual((q["input"], q["output"], q["cost"]), (10, 6, 0))

    def test_actual_identity_and_independence_on_fallback(self):
        self.spend("implement", 10, 10, ceiling=.1)
        variant = {**PRIMARY, "options": {"effort": "high"}}
        for step in ("define-done", "verify-done", "adversarial-review"):
            run = self.ledger.admit([pin(step, routes=[OTHER, variant], ceiling=.1)])
            self.ledger.not_sent(self.ledger.begin_request(run, OTHER, 10, 10))
            with self.assertRaisesRegex(Refused, "independence"):
                self.ledger.begin_request(run, variant, 10, 10)
            self.ledger.cancel(run, "no independent fallback")
        run = self.ledger.admit([pin("verify-quality", ceiling=.1)])
        request = self.ledger.begin_request(run, OTHER, 10, 10)
        with self.assertRaisesRegex(Refused, "charged actuals"):
            self.ledger.settle(request, "wrong-deployment", PRIMARY, 10, 5)
        q, = self.ledger.usage(run)
        self.assertEqual((json.loads(q["actual"]), q["cost"]), (identity(PRIMARY), units(.020)))
        with self.assertRaisesRegex(Refused, "conflicting completion"):
            self.ledger.complete(run, answer())

    def test_replay_and_uncertain_or_missing_meter(self):
        run, req = self.spend("rework", 10, 5, ceiling=.1)
        ledger = Ledger(self.path)
        ledger.settle(req, req, PRIMARY, 10, 5)
        ledger.complete(run, answer())
        with self.assertRaisesRegex(Refused, "conflicting receipt"):
            ledger.settle(req, req, PRIMARY, 10, 6)
        with self.assertRaisesRegex(Refused, "conflicting completion"):
            ledger.complete(run, {"different": True})
        self.assertEqual(len(ledger.usage(run)), 1)
        run = ledger.admit([pin(ceiling=.1)])
        ledger.begin_request(run, PRIMARY, 5, 5)
        with self.assertRaisesRegex(Refused, "unreconciled"):
            ledger.cancel(run, "unknown response after crash")
        with self.assertRaisesRegex(Refused, "unreconciled"):
            Ledger(self.path).admit([pin(ceiling=.1)])
        self.path.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            Ledger(self.path).admit([pin()])
        self.assertFalse(self.path.exists())

    def test_structured_output_required(self):
        value = answer()
        value["handover"].pop("verified")
        with self.assertRaisesRegex(ValueError, "incomplete handover"):
            result(json.dumps(value), {"classes": ["enhancement"], "dispositions": ["assessed"]})
