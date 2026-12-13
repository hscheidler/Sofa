"""Acceptance guards for the scheduling trigger parser.

Added before the module exists: these cases are the protected set the
implement step is measured against (task
sofa-8864f9bae27286bfd112f77b5fbfc3f4, done criteria c0-c2).

Pinned contract, decided before implementation:

- kinds: interval, schedule, condition, event, manual
- required time keys: interval -> every, schedule -> at
- an entry missing its required time key parses inert: time field cleared,
  inert true, no dispatch, and the trigger.unconfigured diagnostic recorded
  once per inert entry
- unknown kinds raise TriggerConfigError
- scheduling in config/process/process.sofa.yaml declares
  rework_pause_threshold: 3 and pull_period_seconds: 60
"""

from __future__ import annotations

import unittest
from pathlib import Path

from sofa.triggers import (
    REQUIRED_TIME,
    TRIGGER_KINDS,
    TRIGGER_UNCONFIGURED,
    Trigger,
    TriggerConfigError,
    parse_triggers,
)

CONFIG_PATH = Path("config/process/process.sofa.yaml")


class TriggerParserTests(unittest.TestCase):
    """Done criteria c1 and c2 plus the reject-unknown-kinds promise."""

    def test_parses_interval_schedule_condition_event_manual(self) -> None:
        parsed, diagnostics = parse_triggers(
            [
                {"kind": "interval", "every": "5m",
                 "processes": ["refactoring-producer"]},
                {"kind": "schedule", "at": "06:00",
                 "processes": ["ktlo-producer"]},
                {"kind": "condition", "action": "reevaluate-waiters"},
                {"kind": "event", "name": "cve-match",
                 "processes": ["ktlo-producer"]},
                {"kind": "manual"},
            ]
        )
        self.assertIsInstance(parsed[0], Trigger)
        self.assertEqual(
            [t.kind for t in parsed],
            ["interval", "schedule", "condition", "event", "manual"],
        )
        self.assertEqual(parsed[0].every, "5m")
        self.assertEqual(parsed[1].at, "06:00")
        self.assertEqual(parsed[2].action, "reevaluate-waiters")
        self.assertEqual(parsed[3].name, "cve-match")
        self.assertEqual(parsed[3].processes, ["ktlo-producer"])
        self.assertEqual(parsed[4].processes, [])
        self.assertFalse(any(t.inert for t in parsed))
        self.assertEqual(diagnostics, [])
        self.assertEqual(
            set(TRIGGER_KINDS),
            {"interval", "schedule", "condition", "event", "manual"},
        )
        self.assertEqual(REQUIRED_TIME, {"interval": "every", "schedule": "at"})

    def test_trigger_without_required_time_is_inert(self) -> None:
        parsed, diagnostics = parse_triggers(
            [
                {"kind": "schedule", "processes": ["ktlo-producer"]},
                {"kind": "interval", "processes": ["refactoring-producer"]},
            ]
        )
        self.assertTrue(all(t.inert for t in parsed))
        self.assertIsNone(parsed[0].at)
        self.assertIsNone(parsed[1].every)
        self.assertEqual(parsed[0].processes, ["ktlo-producer"])
        self.assertEqual(
            diagnostics,
            [TRIGGER_UNCONFIGURED, TRIGGER_UNCONFIGURED],
        )
        self.assertEqual(TRIGGER_UNCONFIGURED, "trigger.unconfigured")

    def test_unknown_trigger_kind_is_rejected(self) -> None:
        with self.assertRaises(TriggerConfigError) as ctx:
            parse_triggers([{"kind": "typo"}])
        self.assertIn("unknown trigger kind", str(ctx.exception))


class TriggerConfigGuardTests(unittest.TestCase):
    """Touchpoint config/process/process.sofa.yaml:410-416."""

    def test_scheduling_declares_rework_pause_threshold_and_pull_period(
        self,
    ) -> None:
        import yaml

        with CONFIG_PATH.open(encoding="utf-8") as handle:
            config = yaml.safe_load(handle)
        scheduling = config["scheduling"]
        self.assertEqual(scheduling["rework_pause_threshold"], 3)
        self.assertEqual(scheduling["pull_period_seconds"], 60)
