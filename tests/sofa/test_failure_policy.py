"""Acceptance guards for the cause decision module.

Task sofa-cba2f84e94dbc4cd2747a331605e4936. Written by protect-tests before
the module exists: every case must fail until the implementing step creates
``src/sofa/failure_policy.py`` with ``decide``. The import is deferred into
each case so each guard fails under its own name and verify-done can report
per criterion. These cases are the protected set: the implementing agent may
not edit them.

'fatal' below stands for any non-transient error_class: decide must route
every non-'transient' class through the same no-progress / near-done /
wrong-direction logic.
"""

import inspect
import unittest


def load_decide():
    from sofa.failure_policy import decide

    return decide


class TransientBackoffContract(unittest.TestCase):
    """c1-transient-backoff (requirement 458): a transient error reruns after
    the first profile delay, with no model or budget override and no bumped
    retry counter. Also pins the profile delay shape (unit-suffixed strings,
    src/sofa/profile.py step-retry validation)."""

    def test_transient_error_retries_with_the_first_profile_delay(self):
        decide = load_decide()
        retry = {"max": 3, "delays": [60, 300]}
        decision = decide(error_class="transient", retry=retry)
        self.assertEqual(decision["cause"], "transient")
        self.assertEqual(decision["action"], "retry")
        self.assertEqual(decision["delay_seconds"], 60)
        self.assertIsNone(decision["model_override"])
        self.assertIsNone(decision["budget_boost"])
        self.assertIsNone(decision["park_reason"])
        self.assertEqual(retry, {"max": 3, "delays": [60, 300]})
        profiled = decide(
            error_class="transient",
            retry={"max": 3, "delays": ["60s", "300s"]},
        )
        self.assertEqual(profiled["action"], "retry")
        self.assertEqual(profiled["delay_seconds"], 60)


class NoProgressModelReroute(unittest.TestCase):
    """c2-no-progress-model (requirement 456): a rerun with no progress goes
    to the next stronger model on the ladder; no budget boost, no park."""

    def test_no_progress_reroutes_to_the_next_stronger_model(self):
        decide = load_decide()
        decision = decide(
            progress=0,
            error_class="fatal",
            model_ladder=["m1", "m2"],
            attempt=1,
        )
        self.assertEqual(decision["model_override"], "m2")
        self.assertIsNone(decision["budget_boost"])
        self.assertIsNone(decision["park_reason"])


class NearDoneBudgetBoost(unittest.TestCase):
    """c3-near-done-budget (requirement 456): progress made and the budget
    ceiling near (usage fraction >= 0.8) reruns on a doubled budget; the
    model stays; nothing is parked."""

    def test_near_done_rerun_boosts_budget_and_keeps_the_model(self):
        decide = load_decide()
        decision = decide(
            progress=1,
            error_class="fatal",
            usage_fraction=0.8,
            attempt=1,
        )
        self.assertEqual(decision["budget_boost"], 2)
        self.assertIsNone(decision["model_override"])
        self.assertIsNone(decision["park_reason"])


class WrongDirectionReview(unittest.TestCase):
    """c4-wrong-direction-review (requirement 456): progress made while the
    usage fraction stays below 0.8 is wrong-direction: park on the
    failed-work queue for human review, not a retry."""

    def test_progress_with_budget_left_parks_for_human_review(self):
        decide = load_decide()
        decision = decide(
            progress=1,
            error_class="fatal",
            usage_fraction=0.4,
            attempt=1,
        )
        self.assertEqual(decision["action"], "park")
        self.assertEqual(decision["queue"], "sofa:q-failed-work")
        self.assertIn("wrong-direction", decision["park_reason"])
        self.assertIsNone(decision["model_override"])
        self.assertIsNone(decision["budget_boost"])


class MissingLadderBoundary(unittest.TestCase):
    """Task contract: a missing model ladder parks no-progress, naming the
    ladder, instead of rerouting, boosting or crashing."""

    def test_no_progress_without_a_ladder_parks_naming_the_ladder(self):
        decide = load_decide()
        decision = decide(progress=0, error_class="fatal", attempt=1)
        self.assertEqual(decision["action"], "park")
        self.assertIn("ladder", decision["park_reason"])
        self.assertIsNone(decision["model_override"])
        self.assertIsNone(decision["budget_boost"])


class NoLedgerPolicyBoundary(unittest.TestCase):
    """Task contract: no ledger policy. decide is a pure mapping from its
    documented inputs; it takes no store, ledger or connection handle and
    holds no state between calls."""

    DOCUMENTED_INPUTS = {
        "error_class",
        "progress",
        "usage_fraction",
        "attempt",
        "retry",
        "model_ladder",
    }

    def test_decide_takes_no_store_or_ledger_handle(self):
        decide = load_decide()
        parameters = set(inspect.signature(decide).parameters)
        self.assertLessEqual(parameters, self.DOCUMENTED_INPUTS)
        inputs = dict(
            progress=0,
            error_class="fatal",
            model_ladder=["m1", "m2"],
            attempt=1,
        )
        self.assertEqual(decide(**inputs), decide(**inputs))
