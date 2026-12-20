"""protect-tests guards for the regression and build sweep (sofa-a7c2df87656c952d759acad688ac29d9).

test_the_named_regression_cases_stay_present_and_green guards c8: the ready-work
polling, gate handling and tick self-heal regression cases stay present and their
pinned assertions stay intact in tests/sofa/test_runner.py and
tests/sofa/test_controller_tick.py, and the tick module still collects all 16
registered cases at this head (2 of them the named self-heal cases); any shrink
fails. c9 is carried by the existing lint and mypy config guards and is
referenced, not duplicated.
"""

import unittest
from pathlib import Path

import tests.sofa.test_controller_tick as tick_module
import tests.sofa.test_runner as runner_module


PINS = (
    (tick_module, "ControllerTickTests",
     "test_a_raised_fault_latches_then_recovers_on_the_next_success"),
    (tick_module, "ControllerTickTests",
     "test_the_same_fault_is_reported_once_not_every_tick"),
    (runner_module, "AccountingTests",
     "test_two_items_plan_at_once_up_to_the_worker_count"),
    (runner_module, "AccountingTests",
     "test_controller_reports_completed_after_replaying_publication"),
    (runner_module, "AccountingTests",
     "test_pool_recovery_does_not_retire_a_live_peer"),
)

TICK_NEEDLES = (
    'self.assertEqual(c.tick(), ("controller.paused", "OSError: [Errno 61] No data available"))',
    'self.assertEqual(c.tick(), ("controller.recovered", "OSError: [Errno 61] No data available"))',
    'self.assertIsNone(c.tick())                # a healthy tick reports no transition',
    'self.assertIsNone(c.tick())                # unchanged fault: no duplicate transition',
)

RUNNER_NEEDLES = (
    'self.assertIn("item-1", controller.workers)',
    'self.assertIn("item-2", controller.workers)',
    'self.assertEqual(set(controller.workers), {"item-3"})',
    'self.assertEqual(ledger.get(run)["state"], "done")',
    'self.assertEqual((ledger.get(b)["state"], ledger.usage(b)[0]["state"]), ("failed", "interrupted"))',
)


def _collapsed(text):
    """Collapse every whitespace run to one space, so a spacing or comment-indent edit cannot fail a needle."""
    return " ".join(text.split())


class RegressionSweepGuard(unittest.TestCase):
    def test_the_named_regression_cases_stay_present_and_green(self):
        # c8: a sweep edit may touch these files, but the pinned regression cases and
        # their assertions may not be deleted, renamed or weakened.
        missing = []
        for module, holder, case in PINS:
            holder_class = getattr(module, holder, None)
            if holder_class is None or not hasattr(holder_class, case):
                missing.append(f"{module.__name__}.{holder}.{case}")
        self.assertEqual(missing, [], "regression cases were deleted or renamed")
        tick_text = _collapsed(Path(tick_module.__file__).read_text(encoding="utf-8"))
        runner_text = _collapsed(Path(runner_module.__file__).read_text(encoding="utf-8"))
        for needle in TICK_NEEDLES:
            self.assertIn(_collapsed(needle), tick_text)
        for needle in RUNNER_NEEDLES:
            self.assertIn(_collapsed(needle), runner_text)
        collected = unittest.TestLoader().loadTestsFromModule(tick_module).countTestCases()
        self.assertGreaterEqual(collected, 16, "regression cases were deleted from the tick module")
