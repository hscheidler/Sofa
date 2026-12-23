"""`sofa status` reports configured upstream model names, not historical routing aliases.

The ledger and operator binding keep the historical aliases stable so recorded runs remain
addressable, and the installed gateway catalog maps each alias to the model currently served.
The public status report resolves those labels while workers keep the routing alias internally
for route admission and deferrals.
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

    def test_status_reports_configured_upstream_model_not_historical_alias(self):
        cases = (
            ("z-ai/glm-5.3-flash", "subquadratic/subq-savant-1.5"),
            ("deepseek/deepseek-v4.1-flash-1017", "deepseek/deepseek-v4.1-flash-1214"),
            ("strata", "subquadratic/subq-savant-1.5"),
        )
        for alias, upstream in cases:
            with self.subTest(alias=alias), mock.patch.object(controller, "activity"):
                c = self._controller(alias)
                report = c.status()
            self.assertEqual(report["active_steps"][0]["model"], upstream)
            self.assertEqual(c.workers["item-1"].info["model"], alias)

    def test_displayed_status_resolves_planner_health_and_leaves_unknown_models_literal(self):
        report = {
            "active_steps": [
                {"issue": "a", "model": "deepseek/deepseek-v4.1-flash-1017"},
                {"issue": "b", "model": "unknown/model"},
                {"issue": "c", "model": None},
                {"issue": "d"},
            ],
            "health": {"planner": {"ok": True, "model": "z-ai/glm-5.3-flash"},
                       "queue": {"ok": True}},
        }
        got = controller.displayed_status(report)
        self.assertEqual([entry.get("model") for entry in got["active_steps"]],
                         ["deepseek/deepseek-v4.1-flash-1214", "unknown/model", None, None])
        self.assertEqual(got["health"]["planner"]["model"], "subquadratic/subq-savant-1.5")
        # The source report stays untouched so callers holding worker status keep routing ids.
        self.assertEqual(report["active_steps"][0]["model"], "deepseek/deepseek-v4.1-flash-1017")
        self.assertEqual(report["health"]["planner"]["model"], "z-ai/glm-5.3-flash")


if __name__ == "__main__":
    unittest.main()
