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


class SharedPoolSplitGuard(unittest.TestCase):
    """protect-tests guards for the shared-pool split (sofa-8deabbb8e3119fd8145f54e77a65662e).

    test_the_ceiling_constants_replace_the_monolith guards the new contract: the
    five module-level ceiling constants land with their exact values and the
    monolith AccountingTests.test_shared_pool_selection_warning_pause_and_reset
    is replaced by the focused cases. It also pins the promised unchanged
    boundaries: pin() keeps its keyword-only ceiling=.2 default, spend() keeps
    its signature, setUp keeps the Ledger.create pool, and the module helpers
    model/answer/PRIMARY/OTHER/FREE stay. Red at base by design: the constants
    do not exist and the monolith is still present; the case goes green on the
    candidate split. test_every_focused_behavior_survives_the_split pins one
    focused AccountingTests case per named behavior, each carrying its behavior
    marker and a msg= naming the scenario on every assert, so a split that drops
    a behavior, an assertion or the scenario naming reds here.
    """

    CONSTANTS = (
        ("CEILING_11", ".11"),
        ("CEILING_101", ".101"),
        ("CEILING_01", ".01"),
        ("CEILING_22", ".22"),
        ("CEILING_10", ".10"),
    )

    SPLIT_CASES = (
        ("test_soft_limit_admit_sets_the_soft_limit_event", "kind='soft-limit'"),
        ("test_cancel_then_a_larger_reserve_refuses_budget_exhausted", "budget-exhausted"),
        ("test_a_reopened_ledger_keeps_the_refusal", "Ledger(self.path)"),
        ("test_a_paused_pool_refuses_resume_with_waiting", "waiting"),
        ("test_manual_resume_keeps_the_settled_spend", "resume(operator="),
        ("test_an_expired_pause_resumes_and_admits_again",
         ('self.spend("diagnostic-coverage", 60, 30)', "diwan.time.time")),
    )

    UNCHANGED = (
        'def pin(step="implement", *, ceiling=.2, item="task", routes=None, iterations=3):',
        "def spend(self, step, tin, tout, **kwargs):",
        "Ledger.create(self.path,",
        "def model(name, free=False):",
        'PRIMARY, OTHER, FREE = model("sample"), model("other"), model("local", True)',
        "def answer():",
    )

    def test_the_ceiling_constants_replace_the_monolith(self):
        text = "".join(Path(runner_module.__file__).read_text(encoding="utf-8").split())
        for name, value in self.CONSTANTS:
            self.assertIn(f"{name}={value}", text, msg=f"ceiling constant {name} landed wrong")
        self.assertNotIn("test_shared_pool_selection_warning_pause_and_reset", text,
                         msg="the monolith must be replaced by the focused cases")
        for needle in self.UNCHANGED:
            self.assertIn("".join(needle.split()), text, msg=f"boundary changed: {needle}")

    def test_every_focused_behavior_survives_the_split(self):
        import ast
        import inspect
        import textwrap

        holder = getattr(runner_module, "AccountingTests", None)
        self.assertIsNotNone(holder, msg="AccountingTests was removed from test_runner.py")
        for case, marker in self.SPLIT_CASES:
            with self.subTest(case=case):
                method = getattr(holder, case, None)
                self.assertIsNotNone(method, msg=f"focused case {case} is missing")
                source = inspect.getsource(method)
                markers = (marker,) if isinstance(marker, str) else marker
                for needle in markers:
                    self.assertIn(needle, source, msg=f"{case} no longer exercises its behavior")
                tree = ast.parse(textwrap.dedent(source))
                unnamed = [node for node in ast.walk(tree)
                           if isinstance(node, ast.Call)
                           and isinstance(node.func, ast.Attribute)
                           and node.func.attr.startswith("assert")
                           and isinstance(node.func.value, ast.Name)
                           and node.func.value.id == "self"
                           and not any(keyword.arg == "msg" for keyword in node.keywords)]
                self.assertEqual(unnamed, [], msg=f"{case} has asserts without msg=")
