"""Guard that a delivery bundle ships no stall window when `stall_timeout` is null or absent.

Exercises both branches of bundle_for_step's stall_seconds argument, so the disable promise of C11 has an
executed check on the runner side and not only on the controller side.
"""

import unittest
from unittest import mock

from sofa import runner
from sofa.delivery import DELIVERY_CONTRACTS
from sofa.operator import duration

MISSING = object()


def _settings(stall=MISSING):
    settings = {"budget_classes": {"minimal": {"tokens": 1 << 20, "usd": 0.0}},
                "strata_model": "local-test", "copilot_variants": {}, "host_limits": {},
                "step_timeout": "1m", "gate_timeout": "1m", "recent_closed_window": "1m",
                "diagnostic_task_limit": 0}
    if stall is not MISSING:
        settings["stall_timeout"] = stall
    return settings


def _profile(step):
    """The smallest profile shape bundle_for_step reads for one delivery step."""
    return {"processes": [{"name": "implement", "in": "ready-for-implementation", "graph": step,
                           "out": None},
                          {"name": "internal-intake", "in": "separate-defects",
                           "graph": "separate-defects -> dedupe -> classify", "out_by_class": {}}],
            "steps": {step: {"skill": "test-skill", "cost": "s"},
                      "verify-quality": {"checklist": []}},
            "step_defaults": {"retry": {"delays": ["1m"]}},
            "review_skills": [], "common_activities": (), "source": {},
            "classification": {"dispositions": ["assessed"], "report_ranks": {}}}


class BundleStallSecondsTest(unittest.TestCase):
    def _bundle(self, settings):
        step = sorted(DELIVERY_CONTRACTS)[0]
        vocab = {"bands": [{"name": "s", "budget_class": "minimal", "max_iterations": 4}], "levels": []}
        with mock.patch("sofa.profile.load_yaml", lambda text: vocab):
            return runner.bundle_for_step(settings, _profile(step), {"Skills/test-skill/SKILL.md": "digest"},
                                          "v", lambda name: "text", "implement", step, None)

    def test_bundle_ships_no_stall_window_for_null_or_absent_timeout(self):
        absent = _settings()
        self.assertNotIn("stall_timeout", absent)
        self.assertIsNone(self._bundle(absent)["stall_seconds"])
        self.assertIsNone(self._bundle(_settings(None))["stall_seconds"])
        self.assertEqual(self._bundle(_settings("90s"))["stall_seconds"], duration("90s"))
