"""Guards for the runner/ledger session-resume seam (finding runner-ledger-raw-sql).

`sofa.runner._prior_model_session` must consult the ledger's narrow prior-runs
query and never hand-write SQL against the ledger's `runs` table. Against the
base revision these guards are red: the double below carries no SQL transaction
surface, so the lookup is swallowed and no session is resumed. They turn green
once the lookup moves behind `ledger.prior_runs(item, step, run)` returning
already-decoded records: a list of dicts, newest first, each with keys `id`,
`error_class` and `pin`, where `pin` is the already-decoded pin dict.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from sofa.failure import NON_WORK_CLASSES
from sofa.runner import _prior_model_session

# The resumable error classes the runner honours; a class outside it is skipped.
_RESUMABLE = {None, "transient", "interrupted", *NON_WORK_CLASSES}
_NON_RESUMABLE = "work-contract"
assert _NON_RESUMABLE not in _RESUMABLE


class LedgerQueryDouble:
    """Stands in for the ledger: serves decoded records, has no SQL surface."""

    def __init__(self, records):
        self.records = list(records)
        self.calls = []

    def prior_runs(self, item, step, run):
        self.calls.append((item, step, run))
        return list(self.records)


def _prior_run(run_id, error_class, session):
    return {"id": run_id, "error_class": error_class,
            "pin": {"item": "item-1", "step": "implement", "session": session}}


class PriorSessionSeamTests(TestCase):
    """c1: the seam sensor, red at base and green once the query moves behind the ledger."""

    def _state_with_home(self, run_id, index=0):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state = Path(tmp.name)
        (state / ("home-" + run_id + "-" + str(index))).mkdir()
        return state

    def test_prior_model_session_queries_the_ledger_method_and_resumes_the_prior_failed_session(self):
        ledger = LedgerQueryDouble([_prior_run("run-prev", "transient", "ses_prev123")])
        state = self._state_with_home("run-prev")
        resumed = _prior_model_session(ledger, state, {"item": "item-1", "step": "implement"},
                                       "run-current", 0)
        self.assertEqual(ledger.calls, [("item-1", "implement", "run-current")])
        self.assertIsNotNone(resumed)
        self.assertEqual(resumed[0], "ses_prev123")
        self.assertEqual(resumed[2], "run-prev")

    def test_resume_skips_non_resumable_rows_and_uses_the_decoded_pin(self):
        ledger = LedgerQueryDouble([
            _prior_run("run-blocked", _NON_RESUMABLE, "ses_blocked"),
            _prior_run("run-prev", "interrupted", "ses_good"),
        ])
        state = self._state_with_home("run-prev")
        # Give the non-resumable row a home directory of its own. Without it the home.is_dir() check alone
        # rejects run-blocked, so the error-class filter could be deleted and this case still pass
        # (finding seam-guard-error-class-filter-masked). With it, only the filter keeps ses_blocked out.
        (state / ("home-run-blocked" + "-" + str(0))).mkdir()
        resumed = _prior_model_session(ledger, state, {"item": "item-1", "step": "implement"},
                                       "run-current", 0)
        self.assertIsNotNone(resumed)
        self.assertEqual(resumed[0], "ses_good")
        self.assertEqual(resumed[2], "run-prev")
        self.assertEqual(resumed[2], "run-prev")

    def test_lookup_fault_still_returns_none(self):
        class ExplodingLedger(LedgerQueryDouble):
            def prior_runs(self, item, step, run):
                raise RuntimeError("ledger unavailable")

        resumed = _prior_model_session(
            ExplodingLedger([]), self._state_with_home("run-prev"),
            {"item": "item-1", "step": "implement"}, "run-current", 0)
        self.assertIsNone(resumed)
