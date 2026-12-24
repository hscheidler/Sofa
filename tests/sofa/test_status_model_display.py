"""`sofa status` reports the configured canonical model ids without alias rewriting.

Model ids in project and operator bindings are the real provider model names, so the public
status report shows the same canonical id the worker uses for route admission and deferrals.
"""

import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from sofa import controller


class StatusModelDisplayTests(unittest.TestCase):
    def _controller(self, model):
        c = controller.Controller.__new__(controller.Controller)
        c.repo = Path("/tmp/unused")
        c.env = {"SOFA_CONTROLLER_LOG": "/tmp/controller.log",
                 "SOFA_STEP_LOG_DIR": "/tmp/steps"}
        c.started = time.monotonic()
        c.steps = {}
        c.workers = {"item-1": controller.Worker(
            {"step": "implement.implement", "issue": "item-1", "model": model}, 0, [])}
        c.lock = threading.Lock()
        c.draining = False
        c.error = None
        c.unavailable = {}
        c.defer_backoff = {}
        return c

    def test_status_reports_the_configured_canonical_model_id(self):
        cases = (
            "subquadratic/subq-savant-1.5",
            "deepseek/deepseek-v4.1-flash-1214",
        )
        for model in cases:
            with self.subTest(model=model), mock.patch.object(controller, "activity"):
                c = self._controller(model)
                report = c.status()
            self.assertEqual(report["active_steps"][0]["model"], model)
            self.assertEqual(c.workers["item-1"].info["model"], model)

    def test_displayed_status_preserves_canonical_models_and_leaves_unknown_models_literal(self):
        report = {
            "active_steps": [
                {"issue": "a", "model": "deepseek/deepseek-v4.1-flash-1214"},
                {"issue": "b", "model": "unknown/model"},
                {"issue": "c", "model": None},
                {"issue": "d"},
            ],
            "health": {"planner": {"ok": True, "model": "subquadratic/subq-savant-1.5"},
                       "queue": {"ok": True}},
        }
        got = controller.displayed_status(report)
        self.assertEqual([entry.get("model") for entry in got["active_steps"]],
                         ["deepseek/deepseek-v4.1-flash-1214", "unknown/model", None, None])
        self.assertEqual(got["health"]["planner"]["model"], "subquadratic/subq-savant-1.5")
        self.assertEqual(report["active_steps"][0]["model"], "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(report["health"]["planner"]["model"], "subquadratic/subq-savant-1.5")


if __name__ == "__main__":
    unittest.main()
