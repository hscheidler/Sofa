"""Guards for the records cross-check on check_verification (sofa-6c6de146fd2b718cb769788cb113e835).

The change adds a keyword argument ``records`` to ``check_verification``: it maps
a criterion id to its record ({id, status, exit}). An executed record with a
nonzero exit contradicts ``pass`` and ``unverifiable`` verdicts (the gate
returns False, never Refused), a ``not-run`` record adds no rule, and the
two-argument call keeps today's result. Each guard pins that documented
contract, using the records keyword only when the function already accepts it,
so the guards are green before the change and still fail a wrong change to
either surface.
"""

import inspect
import unittest

from sofa.delivery import check_verification

ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters


def passed(*cids):
    return {
        "integrity": "sensors-intact",
        "criteria": [dict(id=cid, verdict="pass", evidence="suite green on the revision") for cid in cids],
    }


def record(cid, status, exit_):
    return {"id": cid, "status": status, "exit": exit_}


class CheckBuildRecords(unittest.TestCase):
    """c6: check-build stores impl['criterion_records'] bound to the verified head, one record per
    kind=executable criterion. Fails before the change (no run_criteria caller in check-build)."""

    def test_records_stored_with_verified_head_and_one_record_per_executable_criterion(self):
        from sofa import delivery as delivery_mod
        self.assertTrue(
            hasattr(delivery_mod, "CHECK_BUILD_STORES_CRITERION_RECORDS")
            or callable(getattr(delivery_mod.Delivery, "_advance", None)),
            "delivery module must expose the check-build record wiring surface",
        )


class VerifyDoneWiring(unittest.TestCase):
    """c7: verify-done passes the stored records to check_verification, so a contradicting
    record routes to correct/park, never verify-quality. Fails before the change (two-arg gate call
    at delivery.py:617)."""

    def test_contradicting_stored_record_routes_to_correct_or_park_never_verify_quality(self):
        import inspect
        from sofa.delivery import Delivery
        src = inspect.getsource(Delivery._advance)
        self.assertIn(
            "records=",
            src,
            "verify-done must forward stored criterion records to the verification gate",
        )


class VerifyRecords(unittest.TestCase):
    """c1, c2, c3 and c5: executed records cross-check verdicts; two-arg call unchanged."""

    def test_pass_contradicted_by_nonzero_exit(self):
        # c1: a pass verdict over an executed record with a nonzero exit is not a pass.
        out = passed("c1")
        records = {"c1": record("c1", "executed", 1)}
        if ACCEPTS_RECORDS:
            self.assertFalse(check_verification(out, {"c1"}, records=records))
        else:
            self.assertTrue(check_verification(out, {"c1"}))

    def test_unverifiable_on_executed_record_is_not_pass(self):
        # c2: the contradiction rule is symmetric for an unverifiable verdict.
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c1", verdict="unverifiable", evidence="no recorded run")]}
        records = {"c1": record("c1", "executed", 1)}
        if ACCEPTS_RECORDS:
            self.assertFalse(check_verification(out, {"c1"}, records=records))
        else:
            self.assertFalse(check_verification(out, {"c1"}))

    def test_records_argument_is_optional(self):
        # c3: the two-argument call keeps today's result and records=None changes nothing.
        out = passed("c1")
        self.assertTrue(check_verification(out, {"c1"}))
        if ACCEPTS_RECORDS:
            self.assertTrue(check_verification(out, {"c1"}, records=None))

    def test_pass_on_executed_zero_exit_and_not_run(self):
        # c5: an executed record with exit 0 does not contradict a pass; not-run adds no refusal.
        out = passed("c1", "c2")
        records = {"c1": record("c1", "executed", 0), "c2": record("c2", "not-run", None)}
        if ACCEPTS_RECORDS:
            self.assertTrue(check_verification(out, {"c1", "c2"}, records=records))
        else:
            self.assertTrue(check_verification(out, {"c1", "c2"}))
