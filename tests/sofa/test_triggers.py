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


class _FakeFireStore:
    """Duck type `enqueue_fire` may rely on, the same contract planning.ensure
    (src/sofa/planning.py:437-443) is written against: `create(**fields)`
    raises ``sofa.storage.StoreError`` naming "already exists" when the id is
    taken, and `issue(id)` returns the stored fields."""

    def __init__(self) -> None:
        self.items: dict[str, dict] = {}
        self.creates = 0

    def create(self, **fields: object) -> None:
        self.creates += 1
        if fields["id"] in self.items:
            from sofa.storage import StoreError

            raise StoreError(f"item {fields['id']} already exists")
        self.items[fields["id"]] = dict(fields)

    def issue(self, item_id: str) -> dict:
        return dict(self.items[item_id])


class FireKeyContractTests(unittest.TestCase):
    """Done criterion c3: fire-key derivation and idempotent enqueue.

    Pinned contract (task sofa-778099b7721da5968f0dbaafbd3897a0, decided
    before implementation):

    - fire keys reuse the derived-id pattern of src/sofa/planning.py:424-438:
      "sofa-" + sha256(diwan encode([parent, kind label, key]))[:32], the kind
      label inside the digest so fire ids never share a keyspace with task or
      criterion ids
    - interval: the key component is the integer window floor(now / every);
      every="5m" -> 300 seconds
    - the same fire key returns the existing item (exactly one create); the
      same fire key with a different body is Refused, as planning.ensure
      refuses a conflicting replay
    """

    def test_repeated_interval_fire_enqueues_once(self) -> None:
        import hashlib

        from diwan import Refused, encode
        from sofa.triggers import enqueue_fire, fire_key

        parent = "sofa-test-parent"
        trigger = Trigger(kind="interval", every="5m", action="pull")
        # floor(1000/300) == floor(1199/300) == 3: one window, one fire key.
        self.assertEqual(
            fire_key(parent, trigger, 1000.0),
            fire_key(parent, trigger, 1199.0),
        )
        # The digest mixes the kind label in, per planning.py:424-438.
        expected = "sofa-" + hashlib.sha256(
            encode([parent, "trigger-fire", 3]).encode()
        ).hexdigest()[:32]
        self.assertEqual(fire_key(parent, trigger, 1000.0), expected)
        # floor(1300/300) == 4: the next window is a different fire.
        self.assertNotEqual(
            fire_key(parent, trigger, 1000.0),
            fire_key(parent, trigger, 1300.0),
        )

        store = _FakeFireStore()
        first = enqueue_fire(store, parent, trigger, 1000.0, "fire body")
        self.assertEqual(first, expected)
        # Same window, same body: the same item is returned, created once.
        self.assertEqual(
            enqueue_fire(store, parent, trigger, 1199.0, "fire body"), first
        )
        self.assertEqual(store.creates, 1)
        # Same fire key, different body: Refused, never a second item.
        with self.assertRaises(Refused):
            enqueue_fire(store, parent, trigger, 1199.0, "different body")
        self.assertEqual(len(store.items), 1)


class FireStatePersistenceTests(unittest.TestCase):
    """Done criterion c7: fire keys and pause set survive a restart.

    Pinned contract (task sofa-778099b7721da5968f0dbaafbd3897a0, decided
    before implementation):

    - the state lives at state_dir(repo) / "triggers.json"
      (src/sofa/project_config.py:33)
    - state_dir is keyed by the canonical absolute repo path, so one repo
      spelled differently is one state directory
    - after a restart (a fresh load from disk) a recorded fire key still
      resolves to its item, so a repeated fire is suppressed, and a paused
      process stays paused
    """

    def test_fire_keys_and_pause_set_survive_restart(self) -> None:
        import os
        import tempfile

        from sofa.project_config import state_dir
        from sofa.triggers import TriggersState

        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo = tmp / "repo"
            repo.mkdir()
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(tmp / "state")
            try:
                # One state directory per repo, whatever spelling reaches it.
                self.assertEqual(state_dir(repo), state_dir(repo / "sub" / ".."))
                self.assertTrue(state_dir(repo).is_absolute())
                self.assertFalse(
                    state_dir(repo).resolve().is_relative_to(repo.resolve())
                )

                state = TriggersState(repo)
                state.mark_fired("interval:3", "sofa-item-1")
                state.pause("refactoring-producer")
                state.save()
                self.assertTrue((state_dir(repo) / "triggers.json").is_file())

                restart = TriggersState(repo)
                self.assertEqual(restart.fired("interval:3"), "sofa-item-1")
                self.assertTrue(restart.is_paused("refactoring-producer"))
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous

