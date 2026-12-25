"""Registered unit guards for the review-delta change.

tests/sofa/delivery_conformance.py sits outside the test_*.py discovery pattern,
so its CompiledDelivery rework scenario is a conformance sandbox, not a
registered unit sensor. These guards pin the delta promises at unit level: one
case per done criterion that no inventory case carries, each failing for the
wrong change named in its guard record.
"""

import inspect
import unittest

from sofa.delivery import Delivery


class ExistingDeliveryModulesStand(unittest.TestCase):
    """c1-existing-delivery-tests-green: the three existing delivery modules keep passing."""

    def test_the_three_existing_delivery_modules_run_green(self):
        result = unittest.TestResult()
        for module in ("tests.sofa.test_delivery",
                       "tests.sofa.test_delivery_sources",
                       "tests.sofa.test_review_resume_guards"):
            unittest.TestLoader().loadTestsFromName(module).run(result)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.failures, [])
        self.assertGreaterEqual(result.testsRun, 15)


class ReworkDeltaSources(unittest.TestCase):
    """Source pins on Delivery._advance for the rework-delta promises (c2, c3, c5)."""

    def test_the_review_record_keeps_the_head_the_delta_falls_back_on(self):
        source = inspect.getsource(Delivery._advance)
        self.assertIn('d["review"] = dict(head=head, verdict=verdict', source)

    def test_history_keeps_the_step_tag_so_round_zero_cannot_fabricate_a_prior_head(self):
        source = inspect.getsource(Delivery._advance)
        self.assertIn('d["history"].append(dict(step=name, head=head, round=d["round"], run=run))', source)
        self.assertLess(
            source.index('reports[p] = invoke(step, perspective=p, reviewer=i % d["reviewers"])'),
            source.index('d["review"] = dict(head=head'))

    def test_the_cumulative_diff_previous_slice_and_findings_keys_survive_the_delta(self):
        source = inspect.getsource(Delivery._advance)
        self.assertIn('previous=d["history"][-4:]', source)
        # The cumulative diff still rides the context under diff=; it is the numbered render of
        # base..head now, so the bare build this change replaced must no longer appear.
        self.assertIn('render_diff(tree, d["base"], head', source)
        self.assertIn("diff=diff)", source)
        self.assertNotIn('git(tree, "diff", "--no-ext-diff", d["base"], head)', source)
        self.assertIn('previous_findings=d.get("open_findings", {})', source)
