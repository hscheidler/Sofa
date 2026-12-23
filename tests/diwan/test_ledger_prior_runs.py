"""Guards for the ledger's narrow prior-runs query.

``Ledger.prior_runs(item, step, run)`` is the one seam the coordinator's session
resume depends on: it must return this item and step's prior attempts that ended
``failed`` or ``cancelled``, newest first, excluding the current run, with the
pin already decoded and ``None`` when a pin does not decode. A rename of the
table, a column or a state literal must fail here, never silently stop a
session resume in the runner.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from diwan import Ledger


class PriorRunsQueryTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger = Ledger.create(str(Path(tmp.name) / "ledger.db"), 10, 10)

    def _run(self, run_id, state, item="item-1", step="implement",
             error_class=None, pin="{}"):
        with self.ledger.transaction() as db:
            db.execute(
                "INSERT INTO runs(id,item,family,step,pin,period,ceiling,tokens,"
                "iterations,state,error_class) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, item, "family-x", step, pin, 1, 0, 0, 0, state,
                 error_class))

    def test_prior_runs_returns_only_this_item_and_step_failed_or_cancelled_records_excluding_the_current_run_newest_first(self):
        self._run("run-a", "failed", error_class="transient")
        self._run("run-done", "done")
        self._run("run-live", "reserved")
        self._run("run-c", "cancelled")
        self._run("run-other-item", "failed", item="item-2",
                  error_class="transient")
        self._run("run-other-step", "failed", step="verify",
                  error_class="transient")
        self._run("run-current", "failed", error_class="transient")
        records = self.ledger.prior_runs("item-1", "implement", "run-current")
        self.assertEqual([r["id"] for r in records], ["run-c", "run-a"])

    def test_prior_runs_decodes_the_pin_and_carries_pin_none_for_an_undecodable_pin(self):
        self._run("run-bad", "failed", error_class="interrupted", pin="not-json{")
        self._run("run-good", "failed", error_class="transient",
                  pin=json.dumps({"session": "ses_good"}))
        records = self.ledger.prior_runs("item-1", "implement", "run-current")
        by_id = {r["id"]: r for r in records}
        self.assertEqual(by_id["run-good"]["pin"], {"session": "ses_good"})
        self.assertIsNone(by_id["run-bad"]["pin"])

    def test_prior_runs_returns_at_most_the_newest_eight_records(self):
        for n in range(1, 10):
            self._run("run-" + str(n), "failed", error_class="transient")
        records = self.ledger.prior_runs("item-1", "implement", "run-current")
        self.assertEqual([r["id"] for r in records],
                         ["run-" + str(n) for n in range(9, 1, -1)])
