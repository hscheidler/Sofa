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


class FireKeyBranchTests(unittest.TestCase):
    """Pins the fire_key branches and enqueue_fire's re-issue path.

    Each case names a promised semantic (schedule=date+at, condition=edge
    re-armed after clear, event/manual=caller key, inert refused) so a
    regression in one branch turns a case red before merge.
    """

    def test_schedule_key_is_the_utc_day_and_time(self) -> None:
        import hashlib
        from datetime import datetime, timezone

        from diwan import encode
        from sofa.triggers import fire_key

        trigger = Trigger(kind="schedule", at="06:00")
        stamp = datetime(2021, 1, 1, 6, 0, tzinfo=timezone.utc).timestamp()
        expected = "sofa-" + hashlib.sha256(
            encode(["p", "trigger-fire", "2021-01-01T06:00"]).encode()
        ).hexdigest()[:32]
        self.assertEqual(fire_key("p", trigger, stamp), expected)

    def test_condition_rearms_with_a_new_caller_key(self) -> None:
        from sofa.triggers import fire_key

        trigger = Trigger(kind="condition", action="reevaluate-waiters")
        first = fire_key("p", trigger, 0.0, "edge-1")
        second = fire_key("p", trigger, 0.0, "edge-2")
        self.assertNotEqual(first, second)
        # The declared action is the identity when no caller key is given.
        other = Trigger(kind="condition", action="reevaluate-producers")
        self.assertNotEqual(fire_key("p", trigger, 0.0), fire_key("p", other, 0.0))

    def test_event_needs_a_caller_key(self) -> None:
        from diwan import Refused
        from sofa.triggers import fire_key

        with self.assertRaises(Refused):
            fire_key("p", Trigger(kind="event", name="cve-match"), 0.0)

    def test_inert_and_malformed_triggers_are_refused(self) -> None:
        from diwan import Refused
        from sofa.triggers import fire_key

        with self.assertRaises(Refused):
            fire_key("p", Trigger(kind="interval", inert=True), 0.0)
        for every in ("", "five", "0m", "-1s"):
            with self.assertRaises(Refused):
                fire_key("p", Trigger(kind="interval", every=every), 0.0)

    def test_same_period_triggers_mint_their_own_ids(self) -> None:
        from sofa.triggers import fire_key

        one = Trigger(kind="interval", every="5m", name="pull-a")
        two = Trigger(kind="interval", every="300s", name="pull-b")
        self.assertNotEqual(fire_key("p", one, 1000.0), fire_key("p", two, 1000.0))

    def test_create_race_reissues_and_refuses_conflict(self) -> None:
        from diwan import Refused
        from sofa.triggers import enqueue_fire, fire_key

        trigger = Trigger(kind="interval", every="5m")
        item_id = fire_key("p", trigger, 1000.0)

        class Racing(_FakeFireStore):
            """issue() misses once, then create() finds the id taken."""

            def __init__(self) -> None:
                super().__init__()
                self.missed = False

            def issue(self, key: str) -> dict:
                if not self.missed:
                    self.missed = True
                    raise KeyError(key)
                return super().issue(key)

        winner = Racing()
        winner.items[item_id] = {"id": item_id, "description": "fire body"}
        self.assertEqual(
            enqueue_fire(winner, "p", trigger, 1000.0, "fire body"), item_id
        )

        loser = Racing()
        loser.items[item_id] = {"id": item_id, "description": "other body"}
        with self.assertRaises(Refused):
            enqueue_fire(loser, "p", trigger, 1000.0, "fire body")


class TriggersStateBoundsTests(unittest.TestCase):
    """Pins the state file's bound and its merge-on-save invariant."""

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def test_fired_map_stays_bounded(self) -> None:
        from sofa.triggers import FIRED_LIMIT, TriggersState

        state = TriggersState(self.repo)
        for index in range(FIRED_LIMIT + 50):
            state.mark_fired(f"k{index}", f"sofa-item-{index}")
        state.save()
        restart = TriggersState(self.repo)
        self.assertIsNone(restart.fired("k0"))
        self.assertEqual(
            restart.fired(f"k{FIRED_LIMIT + 49}"), f"sofa-item-{FIRED_LIMIT + 49}"
        )

    def test_save_merges_a_concurrent_writers_pause(self) -> None:
        from sofa.triggers import TriggersState

        first = TriggersState(self.repo)
        second = TriggersState(self.repo)
        first.pause("refactoring-producer")
        first.save()
        second.pause("ktlo-producer")
        second.save()
        restart = TriggersState(self.repo)
        self.assertTrue(restart.is_paused("refactoring-producer"))
        self.assertTrue(restart.is_paused("ktlo-producer"))


class PullIntakeEdgeTests(unittest.TestCase):
    """Done criterion c4 (sofa-45581b963e991dafe5f64a2274f6ca7b): the
    empty-ready pull fires one intake item per empty edge.

    Added before the seam exists: the pre-implementation acceptance guard the
    implement step is measured against, so it is red until the change lands.
    Pinned contract (requirements.md:187; controller.py:938 idle edge;
    process.sofa.yaml:425-431):

    - sofa.triggers exports pull_intake(store, parent, edge, now) -> str.
      Controller.advance calls it after the poll gate and before the ledger
      gate, passing a fresh edge id per ready-for-implementation empty edge.
    - the fire id follows the derived-id rule through fire_key, so every edge
      mints its own item:
      "sofa-" + sha256(encode([parent, "trigger-fire", edge]))[:32]
    - the created item carries the label sofa:q-internal-issues so the intake
      step's ready() claim finds it; writes go through the controller's Store.
    - repeating the same edge id never creates a second item; a refire needs
      a new edge (queue refilled and emptied again).
    """

    def test_empty_ready_queue_pulls_intake_once_per_edge(self) -> None:
        import hashlib

        from diwan import encode
        from sofa.triggers import Trigger, fire_key, pull_intake

        class Recorder:
            """Duck-typed Store: create(**fields), issue(id), refuse dupe."""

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

        parent = "sofa-test-project"
        store = Recorder()
        first = pull_intake(store, parent, "edge-1", 1000.0)
        self.assertIsNotNone(first)
        expected = "sofa-" + hashlib.sha256(
            encode([parent, "trigger-fire", "edge-1"]).encode()
        ).hexdigest()[:32]
        self.assertEqual(first, expected)
        # The pull mints its id through fire_key, not a private restatement.
        self.assertEqual(
            first,
            fire_key(parent, Trigger(kind="condition", action="pull"),
                     1000.0, "edge-1"),
        )
        item = store.issue(first)
        self.assertEqual(item.get("labels"), ["sofa:q-internal-issues"])
        # The edge holds: the same edge id re-issues the one item.
        self.assertEqual(pull_intake(store, parent, "edge-1", 1100.0), first)
        self.assertEqual(store.creates, 1)
        # Queue refilled and emptied again: a new edge fires a new item.
        second = pull_intake(store, parent, "edge-2", 1200.0)
        self.assertIsNotNone(second)
        self.assertNotEqual(second, first)
        self.assertEqual(store.creates, 2)
        self.assertEqual(store.issue(second).get("labels"),
                         ["sofa:q-internal-issues"])


class PullEdgeRestartTests(unittest.TestCase):
    """The pull edge sequence survives a controller restart.

    Added in rework: an in-memory edge counter reset to 1 after every restart,
    and a fire id excludes the clock, so the replayed edge collided with the
    already-consumed pre-restart item and the due refire was skipped. The
    counter lives in the same triggers.json as the fired/pause state, and a
    file written before the 'edges' key existed still reads.
    """

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def test_edge_sequence_continues_after_restart(self) -> None:
        from sofa.triggers import TriggersState

        first = TriggersState(self.repo)
        self.assertEqual(first.next_edge("ready-empty"), 1)
        first.record_edge("ready-empty", 1)
        first.save()
        restart = TriggersState(self.repo)
        self.assertEqual(restart.next_edge("ready-empty"), 2)
        restart.record_edge("ready-empty", 2)
        restart.save()
        self.assertEqual(TriggersState(self.repo).next_edge("ready-empty"), 3)
        # A lower recorded value never moves the counter backwards.
        restart.record_edge("ready-empty", 1)
        self.assertEqual(restart.next_edge("ready-empty"), 3)

    def test_state_file_without_edges_still_loads(self) -> None:
        from sofa.project_config import state_dir
        from sofa.triggers import TriggersState

        folder = state_dir(self.repo)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        (folder / "triggers.json").write_text(
            '{"fired": {"interval:3": "sofa-item-1"}, '
            '"paused": ["ktlo-producer"]}',
            encoding="utf-8",
        )
        state = TriggersState(self.repo)
        self.assertEqual(state.fired("interval:3"), "sofa-item-1")
        self.assertTrue(state.is_paused("ktlo-producer"))
        self.assertEqual(state.next_edge("ready-empty"), 1)


class PullReadyLatchTests(unittest.TestCase):
    """Pins the controller seam of the empty-ready pull.

    Repeated empty polls must not refire, a non-empty observation re-arms the
    latch, and each new empty episode takes the next durable edge id from
    TriggersState (src/sofa/controller.py pull_ready_edge)."""

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def test_latch_fires_once_per_empty_episode(self) -> None:
        from unittest.mock import patch

        from sofa.controller import Controller

        rows: list[dict] = []

        class Probe:
            """Duck-typed Store: ready(**fields) is the only call made here."""

            def ready(self, **fields: object) -> list[dict]:
                return list(rows)

        edges: list[str] = []

        def fake_pull(store, parent, edge, now):
            edges.append(edge)
            return "sofa-item-" + edge

        controller = Controller.__new__(Controller)
        controller.repo = self.repo
        controller.steps = {"implement": {"queue": "ready-for-implementation"}}
        controller.ready_empty = None
        store_patch = patch("sofa.controller._store", new=lambda repo: Probe())
        pull_patch = patch("sofa.triggers.pull_intake", new=fake_pull)
        with store_patch, pull_patch:
            # Same empty queue, two ticks: one episode, one pull.
            controller.pull_ready_edge()
            controller.pull_ready_edge()
            self.assertEqual(len(edges), 1)
            # Queue refilled then emptied again: a fresh edge.
            rows.append({"id": "work"})
            controller.pull_ready_edge()
            rows.clear()
            controller.pull_ready_edge()
            controller.pull_ready_edge()
        self.assertEqual(edges, ["ready-empty-1", "ready-empty-2"])


class TriggerRequestPathTests(unittest.TestCase):
    """Done criterion c6 (sofa-85d7da5a48305e18e04ae5d1cb48febe): the manual
    and event trigger request path through serve_clients
    (src/sofa/controller.py:952-995).

    Added before the seam exists: the pre-implementation acceptance guard the
    implement step is measured against, so it is red until the change lands.
    Pinned contract (task sofa-85d7..., decided before implementation):

    - serve_clients accepts a dict control request {"trigger": kind,
      "key": caller idempotency key, "body": ...} with kind "manual" or
      "event": the request dict is appended to the controller's
      trigger_requests queue under c.lock and the client is answered with
      {"state": "accepted"}; nothing is fired and no Store write happens on
      the responder thread.
    - the controller drains trigger_requests in advance and evaluates every
      queued request through the same idempotent fire path as the scheduled
      kinds (triggers.enqueue_fire keyed by the caller key, parent
      str(repo)), so one item is created per caller key and a replayed key
      is accepted without a second item; the queue is empty after a drain.
    """

    def test_manual_and_event_requests_use_same_trigger_path(self) -> None:
        import socket
        import threading

        from sofa.controller import Controller, message, send, serve_clients
        from sofa.triggers import Trigger, fire_key

        class Recorder:
            """Duck Store for the shared fire path; duplicate create refused."""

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

        store = Recorder()
        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-trigger-request-guard"
        controller.steps = {}
        controller.lock = threading.Lock()
        controller.trigger_requests = []

        class OneShotListener:
            """serve_clients reads c.listener; a second accept ends the loop."""

            def __init__(self, client: socket.socket) -> None:
                self.client = client
                self.calls = 0

            def accept(self) -> tuple[socket.socket, None]:
                self.calls += 1
                if self.calls == 1:
                    return self.client, None
                raise OSError("no further clients")

        operator, controller_end = socket.socketpair()
        try:
            # The request travels operator -> controller. The accepted
            # server-side socket is controller_end, so writing the request
            # there delivers it into the operator's own read buffer; the
            # reply check below then reads the request back instead of the
            # answer (the previous round's AssertionError). Same assertion
            # strength, corrected harness wiring only.
            send(operator, {"trigger": "manual", "key": "k1",
                            "body": "manual fire body"})
            controller.listener = OneShotListener(controller_end)
            serve_clients(controller, threading.Event())
            with operator.makefile("rb") as stream:
                reply = message(stream)
        finally:
            operator.close()
            controller_end.close()
        # Accepted, not fired: one reply, and the responder thread wrote
        # nothing to the Store.
        self.assertEqual(reply, {"state": "accepted"})
        self.assertEqual(store.creates, 0)
        with controller.lock:
            queued = list(controller.trigger_requests)
            self.assertEqual(len(queued), 1)
            self.assertEqual(queued[0]["trigger"], "manual")
            self.assertEqual(queued[0]["key"], "k1")

        # The drain runs the same idempotent fire path: one item per caller
        # key, the id minted through fire_key.
        controller.drain_trigger_requests(store)
        first, = store.items
        self.assertEqual(
            first, fire_key(controller.repo, Trigger(kind="manual"), 0.0, "k1")
        )
        self.assertEqual(store.creates, 1)

        # A replayed caller key is accepted without a second item.
        with controller.lock:
            controller.trigger_requests.append(
                {"trigger": "manual", "key": "k1", "body": "manual fire body"}
            )
        controller.drain_trigger_requests(store)
        self.assertEqual(store.creates, 1)
        self.assertEqual(len(store.items), 1)

        # An event request is the same path with its own caller key.
        with controller.lock:
            controller.trigger_requests.append(
                {"trigger": "event", "key": "k2", "body": "event fire body"}
            )
        controller.drain_trigger_requests(store)
        self.assertEqual(store.creates, 2)
        self.assertEqual(len(store.items), 2)
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])


class TriggerRequestDurabilityTests(unittest.TestCase):
    """An accepted request survives a drain whose store write fails."""

    def test_store_failure_keeps_request_for_next_drain(self) -> None:
        import threading
        from unittest.mock import patch

        from sofa.controller import Controller
        from sofa.storage import StoreError
        from sofa.triggers import Trigger, fire_key

        class FlakyStore:
            """Fails the first create, then behaves like the duck store."""

            def __init__(self) -> None:
                self.items: dict[str, dict] = {}
                self.creates = 0
                self.fail = True

            def issue(self, item_id: str) -> dict:
                return dict(self.items[item_id])

            def create(self, **fields: object) -> None:
                if self.fail:
                    raise StoreError("store temporarily unavailable")
                self.creates += 1
                if fields["id"] in self.items:
                    raise StoreError(f"item {fields['id']} already exists")
                self.items[fields["id"]] = dict(fields)

        store = FlakyStore()
        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-trigger-request-durability"
        controller.lock = threading.Lock()
        controller.trigger_requests = [
            {"trigger": "manual", "key": "k1", "body": "manual fire body"}
        ]
        events: list[tuple[str, dict]] = []

        def remember(event: str, **fields: object) -> None:
            events.append((event, fields))

        with patch("sofa.controller.activity", new=remember):
            controller.drain_trigger_requests(store)
        with controller.lock:
            queued = list(controller.trigger_requests)
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued[0]["key"], "k1")
        self.assertIn("trigger.drain_failed", [event for event, _fields in events])
        self.assertEqual(store.creates, 0)

        store.fail = False
        with patch("sofa.controller.activity", new=remember):
            controller.drain_trigger_requests(store)
        self.assertEqual(store.creates, 1)
        first, = store.items
        self.assertEqual(
            first, fire_key(controller.repo, Trigger(kind="manual"), 0.0, "k1")
        )
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])

