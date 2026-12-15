"""Regression guards for model-inventory exhaustion (sofa-f7e9b2ab).

The controller classifies through a pool of model slots. When every eligible
slot refuses, the deferral must name every model tried and its rejection
reason in one place, so status and the step note show the whole exhausted
inventory instead of one model the controller happens to be waiting on. The
per-model 429 deferral itself is preserved.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Ledger


class InventoryExhaustionGuard(unittest.TestCase):
    """C4: exhausting every eligible model defers with a named reason listing
    the models tried; the controller never waits silently on one of them.

    Wrong change guarded: the fallback selection narrows the eligible slot list
    to its first entry, so later models are never tried and no single record
    names the whole exhausted inventory. The declared mutation makes exactly
    that change to src/sofa/controller.py and this case fails under it.
    """

    def test_exhausting_every_model_defers_with_a_reason_naming_each(self):
        from sofa.controller import Controller
        from sofa.project_planner import InventoryUnavailable
        from sofa.storage import Store

        refusal = "HTTP 429 refused by upstream"
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        ledger = Ledger.create(folder / "ledger.db", 1, 1)
        self.addCleanup(ledger.close)  # the reused connection holds the file until it is closed
        # advance() gates the inventory probe on the step's own ready set read from the Store (the
        # claim path in src/sofa/controller.py), not on the module-level ready() helper, which the
        # dispatcher never calls. The fixture is one real claimable item carrying this step's queue
        # and cursor labels, and the step spec carries the type every queue selector filters on
        # (src/sofa/controller.py step_selector): a missing type raised KeyError 'type'.
        Store(folder).create(id="one", title="queued", issue_type="task",
                             labels=["sofa:q-classify", "sofa:next-classify"])
        steps = {"c.classify": dict(type="task", queue="classify", cursor="classify", timeout_seconds=60,
                                    slots=["local", "fixture:free"])}
        with (patch("sofa.controller.ledger_path", return_value=folder / "ledger.db"),
              patch("sofa.controller.activity") as log,
              patch("sofa.project_planner.health", side_effect=InventoryUnavailable(refusal)) as health):
            controller = Controller(folder, {"SOFA_MAX_WORKERS": "2", "SOFA_STEP_LOG_DIR": str(folder)}, steps)
            # A poll's side work (gate replay, cursor reconcile, provider budget read) is not what this
            # case judges; pin the timers out so it exercises the slot loop alone and reaches no network.
            controller.decisions_at = controller.cursor_at = controller.budget_at = float("inf")
            controller.advance()

        # A refusal is a wait, not a fault: nothing started and nothing latched unhealthy.
        self.assertEqual(controller.workers, {})
        self.assertIsNone(controller.error)
        # Every eligible model was tried: no silent wait on one model.
        self.assertEqual(health.call_count, 2)
        self.assertEqual({call.kwargs.get("slot") for call in health.call_args_list},
                         {"local", "fixture:free"})
        # Each tried model keeps its own per-model deferral with the rejection (preserved 429 shape).
        deferred = {model: state[1] for model, state in controller.unavailable.items()}
        self.assertTrue({"local", "fixture:free"} <= set(deferred), deferred)
        for model in ("local", "fixture:free"):
            self.assertIn("429", deferred[model])
        # The exhaustion is deferred with one reason naming every model tried: some single record -
        # an unavailable entry or one logged deferral - carries both model names and the rejection.
        surfaces = list(deferred.values()) + [
            str(call.args) + " " + str(sorted((key, str(value)) for key, value in call.kwargs.items()))
            for call in log.call_args_list]
        named = [text for text in surfaces
                 if all(model in text for model in ("local", "fixture:free")) and "429" in text]
        self.assertTrue(named, "exhausting every model must defer with a reason naming each model tried "
                               "and its rejection; saw %r" % surfaces)
