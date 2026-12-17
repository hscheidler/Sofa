"""Executing guards for the review-delta promises (criteria c2 and c3).

The source pins in tests/sofa/test_review_delta_guards.py bind the delta
text but never execute it. These registered cases drive the real rework
round in process: they run the compiled conformance scenario (first
adversarial review, reject, correction, second adversarial review) and
assert it stays green, so a wrong fallback head, a fabricated round-0
prior, or an inverted delta fails a discovered unit case.
"""

import os
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
_CACHE = {}

if str(_HERE) not in sys.path:
    # The conformance module imports its helpers as top-level modules.
    sys.path.insert(0, str(_HERE))

SCENARIO = ("tests.sofa.delivery_conformance.CompiledDelivery"
            ".test_real_claim_checks_review_rework_and_idempotent_merge")


@contextmanager
def _fixture_room():
    """Run the scenario from a private cwd: fixture.json is staged there and evidence writes stay out of the tree."""
    source = None
    for candidate in (Path.cwd() / "fixture.json", _HERE / "fixture.json", _ROOT / "fixture.json"):
        if candidate.is_file():
            source = candidate.read_text(encoding="utf-8")
            break
    with tempfile.TemporaryDirectory(prefix="review-delta-guard-") as room:
        if source is not None:
            Path(room, "fixture.json").write_text(source, encoding="utf-8")
        previous = os.getcwd()
        os.chdir(room)
        try:
            yield
        finally:
            os.chdir(previous)


def _rework_scenario_result():
    """Execute the conformance rework scenario once per process and return its result."""
    if not _CACHE:
        with _fixture_room():
            result = unittest.TestResult()
            unittest.TestLoader().loadTestsFromName(SCENARIO).run(result)
        _CACHE["result"] = result
    return _CACHE["result"]


class ReworkReviewContextExecutes(unittest.TestCase):
    """c2-rework-context-has-delta: the rework review names the rejecting head and diffs since it."""

    def test_a_rework_review_names_the_rejecting_head_and_diffs_since_it(self):
        result = _rework_scenario_result()
        self.assertEqual(result.testsRun, 1)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.failures, [])


class FirstReviewContextExecutes(unittest.TestCase):
    """c3-first-round-no-delta: the first review gets no prior head and no fabricated delta."""

    def test_the_first_review_has_no_prior_head_and_no_delta(self):
        result = _rework_scenario_result()
        self.assertEqual(result.testsRun, 1)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.failures, [])
