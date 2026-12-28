"""Regression sensors for the criterion-records wiring
(sofa-b9ace7665538953c45f7b35d9aa9a27c).

The delivery change promises two caller-visible facts. check-build runs the
kind=executable done criteria through ``checks.run_criteria`` and stores
``d["criterion_records"]`` bound to the head that ran them. verify-done
forwards those stored records to ``check_verification``, so a verdict
contradicted by an executed nonzero-exit record routes to correct/park and
never reaches verify-quality. Both round-1 source cases in
``tests/sofa/test_delivery_records.py`` are load-bearing sensors too:
the wiring-deletion mutant fails CheckBuildRecords via its assertIn
"from .checks import run_criteria", and the two-argument gate-call
mutant fails VerifyDoneWiring via its assertIn
"check_verification(out, defined, records=records)"; the runner
recorded proof=pass for both mutants. The focused cases below stand
beside them as belt-and-braces sensors for the same two promises.
"""

import inspect
import re
import unittest

from sofa.delivery import DELIVERY_STEPS, Delivery

_ADVANCE = inspect.getsource(Delivery._advance)


def _branch(start_step, end_step):
    """One Delivery._advance branch, delimited by DELIVERY_STEPS action values."""
    start_marker = 'action == "%s"' % DELIVERY_STEPS[start_step].action
    end_marker = 'action == "%s"' % DELIVERY_STEPS[end_step].action
    start = _ADVANCE.index(start_marker)
    return _ADVANCE[start:_ADVANCE.index(end_marker, start)]


class CheckBuildCriterionRecords(unittest.TestCase):
    """c6: check-build runs the executable done criteria and stores their
    records bound to the head that ran them."""

    def test_check_build_stores_criterion_records_bound_to_verified_head(self):
        block = _branch("check-build", "verify-done")
        self.assertRegex(
            block,
            r"run_criteria\(",
            "check-build must run the executable done criteria through "
            "checks.run_criteria; a criterion nobody ran is never a pass",
        )
        self.assertRegex(
            block,
            r'criterion_records"\]\s*=\s*\{"head": head, "records": ',
            "check-build must store d['criterion_records'] with the head "
            "that ran the criteria, so verify-done can catch a verdict the "
            "executed run contradicts",
        )


class VerifyDoneForwardsRecords(unittest.TestCase):
    """c7: verify-done forwards the stored criterion records to the
    verification gate, so a contradicted verdict routes to correct/park
    and never to verify-quality."""

    def test_verify_done_forwards_stored_records_to_check_verification(self):
        block = _branch("verify-done", "verify-quality")
        calls = re.findall(r"check_verification\(([^)]*)\)", block)
        self.assertTrue(calls, "verify-done must call check_verification")
        self.assertTrue(
            any("records=" in call for call in calls),
            "verify-done must forward the stored criterion records to "
            "check_verification; a two-argument call accepts a verdict "
            "the executed run contradicts",
        )
        self.assertIn(
            "verification_unverifiable(out)",
            block,
            "a verify-done reply with nothing failed must park for a person",
        )
        self.assertIn(
            "self.correct(task, step",
            block,
            "a failed verify-done reply must route to correct, never "
            "verify-quality",
        )
