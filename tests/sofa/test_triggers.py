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

    def test_pull_item_carries_trusted_intake_metadata_when_source_is_supplied(self) -> None:
        import hashlib

        from sofa.triggers import PULL_INTAKE_BODY, pull_intake

        class Recorder:
            def __init__(self) -> None:
                self.items: dict[str, dict] = {}

            def create(self, **fields: object) -> None:
                self.items[fields["id"]] = dict(fields)

            def issue(self, item_id: str) -> dict:
                return dict(self.items[item_id])

        store = Recorder()
        iid = pull_intake(store, "sofa-test-project", "edge-1", 1000.0,
                          source={"path": "internal", "revision": "a" * 40})
        meta = store.issue(iid)["metadata"]["sofa"]
        self.assertEqual(meta["schema_version"], 1)
        self.assertEqual(meta["source"], {
            "path": "internal", "revision": "a" * 40,
            "entry_sha256": hashlib.sha256(PULL_INTAKE_BODY.encode()).hexdigest()})
        self.assertEqual(meta["origin"], {"kind": "pull-intake", "edge": "edge-1"})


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
    and event trigger request path through the serve_clients trigger branch
    (src/sofa/controller.py).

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

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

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
            # The request travels operator -> controller: serve_clients reads it
            # from controller_end, and the reply is read back on operator.
            # (Writing it on controller_end instead delivers it into the
            # operator's own read buffer, so the reply check reads the request
            # back.)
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

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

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


class DecisionsTickTests(unittest.TestCase):
    """Pins the controller-mode gate replay/expiry timer.

    advance() calls maybe_tick_decisions() after pull_ready_edge(); without an
    executed case a regression there leaves a waiting gate stuck forever in
    controller mode with the suite green, which is the exact defect the timer
    exists to fix.
    """

    def _controller(self):
        import threading

        from sofa.controller import Controller

        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-decisions-tick-guard"
        controller.decisions_at = 0
        controller.lock = threading.Lock()
        return controller

    def test_due_pass_ticks_once_and_paces_the_next(self) -> None:
        import time
        from unittest.mock import patch

        from sofa.controller import DECISIONS_TICK_SECONDS

        controller = self._controller()
        calls: list[object] = []
        events: list[tuple[str, dict]] = []

        def fake_tick(store: object) -> list[dict]:
            calls.append(store)
            return [{"state": "expired"}]

        def remember(event: str, **fields: object) -> None:
            events.append((event, fields))

        store = object()
        with patch("sofa.controller._store", new=lambda repo: store), \
                patch("sofa.decisions.tick", new=fake_tick), \
                patch("sofa.controller.activity", new=remember):
            controller.maybe_tick_decisions()
            self.assertEqual(calls, [store])
            self.assertEqual([event for event, _fields in events], ["decisions.ticked"])
            # The pace advanced by the configured interval, not by zero.
            self.assertGreater(
                controller.decisions_at - time.monotonic(), DECISIONS_TICK_SECONDS - 5
            )
            # A second pass inside the interval does not scan the store again.
            controller.maybe_tick_decisions()
            self.assertEqual(len(calls), 1)
            # Once the pace elapses the next pass ticks again.
            controller.decisions_at = 0
            controller.maybe_tick_decisions()
            self.assertEqual(len(calls), 2)

    def test_unreadable_store_is_a_skip_not_a_fault(self) -> None:
        from unittest.mock import patch

        from sofa.storage import StoreError

        controller = self._controller()
        events: list[tuple[str, dict]] = []

        def remember(event: str, **fields: object) -> None:
            events.append((event, fields))

        def broken(repo: str) -> object:
            raise StoreError("store temporarily unavailable")

        with patch("sofa.controller._store", new=broken), \
                patch("sofa.controller.activity", new=remember):
            # A transient store failure is a tolerated skip, never a raised fault.
            controller.maybe_tick_decisions()
        self.assertEqual([event for event, _fields in events], ["decisions.tick_failed"])


class TriggerRequestRefusalTests(unittest.TestCase):
    """Pins the whitelist that refuses a malformed trigger request.

    Review finding 38fc09e: the refuse branch of serve_clients and the None
    returns of trigger_request were reached by no case, so a weakened
    whitelist would have started minting items with the suite green. One case
    per refusal branch, plus the drain's defensive skip, pins the promise.
    """

    def setUp(self) -> None:
        import os
        import tempfile

        # The drain forgets a fired or caller-refused request, which rewrites
        # triggers.json under state_dir(repo). Sandbox the state root so no case
        # writes triggers.json into the machine's real state directory.
        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def _controller(self):
        import threading

        from sofa.controller import Controller

        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-trigger-request-refusal"
        controller.steps = {}
        controller.lock = threading.Lock()
        controller.trigger_requests = []
        return controller

    def test_trigger_request_whitelists_kind_key_and_body(self) -> None:
        from sofa.controller import trigger_request

        # The accepted shape normalizes to exactly the fields the drain uses.
        self.assertEqual(
            trigger_request({"trigger": "event", "key": "k1", "body": "sent"}),
            {"trigger": "event", "key": "k1", "body": "sent"},
        )
        for action in (
            "manual",
            {},
            {"key": "k1", "body": "b"},
            {"trigger": "bogus", "key": "k1", "body": "b"},
            {"trigger": "manual", "key": "", "body": "b"},
            {"trigger": "manual", "key": 7, "body": "b"},
            {"trigger": "manual", "key": "k1", "body": ""},
            {"trigger": "manual", "key": "k1", "body": 7},
            {"trigger": "manual", "key": "k1", "body": "x" * 10000},
            {"trigger": "manual", "key": "k" * 10000, "body": "b"},
        ):
            self.assertIsNone(trigger_request(action), action)

    def test_malformed_request_is_refused_and_not_queued(self) -> None:
        import socket
        import threading

        from sofa.controller import message, send, serve_clients

        controller = self._controller()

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

        for action in (
            {"trigger": "bogus", "key": "k1", "body": "b"},
            {"trigger": "manual", "key": "", "body": "b"},
            {"trigger": "manual", "key": "k1", "body": ""},
        ):
            operator, controller_end = socket.socketpair()
            try:
                send(operator, action)
                controller.listener = OneShotListener(controller_end)
                serve_clients(controller, threading.Event())
                with operator.makefile("rb") as stream:
                    reply = message(stream)
            finally:
                operator.close()
                controller_end.close()
            # Refused, not accepted: an operator typo never becomes an item.
            self.assertEqual(
                reply,
                {"state": "refused",
                 "reason": "trigger request needs manual or event, a key and a body"},
            )
            with controller.lock:
                self.assertEqual(controller.trigger_requests, [])

    def test_drain_skips_a_malformed_queued_request(self) -> None:
        from unittest.mock import patch

        controller = self._controller()
        controller.trigger_requests = [{"trigger": "bogus", "key": "k1", "body": "b"}]
        events: list[str] = []

        def remember(event: str, **fields: object) -> None:
            events.append(event)

        class NoStore:
            """A refused request must never reach the fire path."""

            def issue(self, item_id: str) -> dict:
                raise KeyError(item_id)

            def create(self, **fields: object) -> None:
                raise AssertionError("malformed request reached create")

        with patch("sofa.controller.activity", new=remember):
            controller.drain_trigger_requests(NoStore())
        self.assertEqual(events, ["trigger.request_refused"])
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])

    def test_accepted_request_is_replayed_after_a_restart(self) -> None:
        """Review finding 203fe46f: the acknowledgment must outlive the process.

        The request is recorded in triggers.json before the reply, a fresh
        controller reloads it, and the next drain fires it exactly once.
        """
        import os
        import socket
        import tempfile
        import threading

        from sofa.controller import Controller, message, send, serve_clients
        from sofa.triggers import Trigger, TriggersState, fire_key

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

        class OneShotListener:
            def __init__(self, client: socket.socket) -> None:
                self.client = client
                self.calls = 0

            def accept(self):
                self.calls += 1
                if self.calls == 1:
                    return self.client, None
                raise OSError("no further clients")

        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo = tmp / "repo"
            repo.mkdir()
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(tmp / "state")
            try:
                store = Recorder()
                controller = Controller.__new__(Controller)
                controller.repo = repo
                controller.steps = {}
                controller.lock = threading.Lock()
                controller.trigger_requests = []
                operator, controller_end = socket.socketpair()
                try:
                    send(operator, {"trigger": "event", "key": "k1",
                                    "body": "event fire body"})
                    controller.listener = OneShotListener(controller_end)
                    serve_clients(controller, threading.Event())
                    with operator.makefile("rb") as stream:
                        reply = message(stream)
                finally:
                    operator.close()
                    controller_end.close()
                self.assertEqual(reply, {"state": "accepted"})
                # Acknowledged, not fired: no Store item from the responder.
                self.assertEqual(store.creates, 0)
                # But the record is durable before the reply.
                self.assertEqual(
                    [r["key"] for r in TriggersState(repo).pending_requests()], ["k1"]
                )

                # The restart drops the in-memory queue; only the record replays.
                restarted = Controller(repo, {}, {})
                self.assertEqual([r["key"] for r in restarted.trigger_requests], ["k1"])
                restarted.drain_trigger_requests(store)
                item_id = fire_key(str(repo), Trigger(kind="event"), 0.0, "k1")
                self.assertEqual(list(store.items), [item_id])
                self.assertEqual(store.creates, 1)
                # Fired once: nothing is left for the next restart.
                self.assertEqual(TriggersState(repo).pending_requests(), [])
                self.assertEqual(Controller(repo, {}, {}).trigger_requests, [])
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous

    def test_conflicting_replay_is_dropped_not_requeued(self) -> None:
        """A replayed key with a different body is caller error: drop it once.

        Review finding 066d4d3f: the drain's `except Refused` branch was reached
        by no case, so the drop-vs-requeue split against `except ERRORS` could
        invert with the suite green. A conflict is not retried forever; the
        queue stays empty and nothing is created.
        """
        from unittest.mock import patch

        from sofa.triggers import Trigger, fire_key

        controller = self._controller()
        item_id = fire_key(controller.repo, Trigger(kind="manual"), 0.0, "k1")
        controller.trigger_requests = [
            {"trigger": "manual", "key": "k1", "body": "second body"}
        ]
        events: list[tuple[str, dict]] = []

        def remember(event: str, **fields: object) -> None:
            events.append((event, fields))

        class ConflictStore:
            """issue() finds the same key already fired with another body."""

            def __init__(self) -> None:
                self.creates = 0

            def issue(self, key: str) -> dict:
                if key != item_id:
                    raise KeyError(key)
                return {"id": item_id, "description": "first body"}

            def create(self, **fields: object) -> None:
                self.creates += 1

        store = ConflictStore()
        with patch("sofa.controller.activity", new=remember):
            controller.drain_trigger_requests(store)
        self.assertEqual([event for event, _fields in events], ["trigger.fire_failed"])
        self.assertEqual(store.creates, 0)
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])


class PendingRequestStateTests(unittest.TestCase):
    """Pins the durable pending map: compatibility, conflict, bound, diagnostic.

    Review findings: 82a96512 (a file without 'pending' must still read),
    0f264fcd (a conflicting accept must not overwrite the first body),
    49f821a1 (the map is bounded), 511981ea (an unreadable file is named, not
    swallowed) and 8c7b4275/97ac329c/22365f51 (concurrent writers must not
    erase a recorded request).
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

    def test_state_file_without_pending_still_loads(self) -> None:
        from sofa.project_config import state_dir
        from sofa.triggers import TriggersState

        folder = state_dir(self.repo)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        (folder / "triggers.json").write_text(
            '{"fired": {"interval:3": "sofa-item-1"}, '
            '"paused": ["ktlo-producer"], "edges": {"ready-empty": 2}}',
            encoding="utf-8",
        )
        state = TriggersState(self.repo)
        self.assertEqual(state.fired("interval:3"), "sofa-item-1")
        self.assertTrue(state.is_paused("ktlo-producer"))
        self.assertEqual(state.next_edge("ready-empty"), 3)
        self.assertEqual(state.pending_requests(), [])

    def test_key_bound_to_a_fired_item_is_refused_at_accept(self) -> None:
        """Review finding e550ad73: never accept a key already fired with another body.

        The pending record is gone after a fire, so a pending-only conflict check
        accepted the request and the drain then dropped it silently. The fired
        map carries the binding, so the refusal lands at accept time.
        """
        from diwan import Refused
        from sofa.triggers import Trigger, TriggersState, fire_key

        state = TriggersState(self.repo)
        key = "k1"
        state.mark_fired(key, fire_key(str(self.repo), Trigger(kind="manual"), 0.0, key))
        state.save()
        with self.assertRaises(Refused) as ctx:
            TriggersState(self.repo).record_request(
                {"trigger": "manual", "key": key, "body": "second body"}
            )
        self.assertIn("conflicting trigger request body", str(ctx.exception))
        self.assertEqual(TriggersState(self.repo).pending_requests(), [])

    def test_conflicting_accept_keeps_the_first_body(self) -> None:
        from diwan import Refused
        from sofa.triggers import TriggersState

        state = TriggersState(self.repo)
        state.record_request(
            {"trigger": "manual", "key": "k1", "body": "first body"}
        )
        with self.assertRaises(Refused):
            state.record_request(
                {"trigger": "manual", "key": "k1", "body": "second body"}
            )
        # A same-body replay stays an idempotent no-op, and the first body holds.
        state.record_request(
            {"trigger": "manual", "key": "k1", "body": "first body"}
        )
        self.assertEqual(
            TriggersState(self.repo).pending_requests(),
            [{"trigger": "manual", "key": "k1", "body": "first body"}],
        )

    def test_kind_change_under_one_key_keeps_the_first_request(self) -> None:
        """Review finding 259880a5: a cross-kind accept must not overwrite."""
        from diwan import Refused
        from sofa.triggers import TriggersState

        state = TriggersState(self.repo)
        state.record_request(
            {"trigger": "event", "key": "k1", "body": "same body"}
        )
        with self.assertRaises(Refused):
            state.record_request(
                {"trigger": "manual", "key": "k1", "body": "same body"}
            )
        self.assertEqual(
            TriggersState(self.repo).pending_requests(),
            [{"trigger": "event", "key": "k1", "body": "same body"}],
        )

    def test_stale_instance_cannot_overwrite_a_recorded_body(self) -> None:
        """A stale snapshot must not accept a conflicting body.

        The responder and controller threads each build their own
        TriggersState. The save lock serializes writes, but the conflict check
        must read what the other writer persisted, or the second caller is
        told accepted for a body the file does not hold.
        """
        from diwan import Refused
        from sofa.triggers import TriggersState

        first = TriggersState(self.repo)
        second = TriggersState(self.repo)
        first.record_request(
            {"trigger": "manual", "key": "k1", "body": "first body"}
        )
        with self.assertRaises(Refused):
            second.record_request(
                {"trigger": "manual", "key": "k1", "body": "second body"}
            )
        self.assertEqual(
            TriggersState(self.repo).pending_requests(),
            [{"trigger": "manual", "key": "k1", "body": "first body"}],
        )

    def test_pending_map_is_bounded(self) -> None:
        from unittest.mock import patch

        from diwan import Refused
        from sofa.triggers import TriggersState

        with patch("sofa.triggers.PENDING_LIMIT", new=2):
            state = TriggersState(self.repo)
            for index in range(2):
                state.record_request(
                    {"trigger": "event", "key": f"k{index}", "body": "body"}
                )
            with self.assertRaises(Refused):
                state.record_request(
                    {"trigger": "event", "key": "one-too-many", "body": "body"}
                )
        self.assertEqual(len(TriggersState(self.repo).pending_requests()), 2)

    def test_oversized_payload_is_refused(self) -> None:
        """Review finding 73c2e234/ad57353d: the payload bound backs the comment.

        PENDING_LIMIT bounds entries; the same flat-cost promise needs a byte
        bound, because every accept rewrites the whole file.
        """
        from unittest.mock import patch

        from diwan import Refused
        from sofa.triggers import TriggersState

        with patch("sofa.triggers.PENDING_TEXT_LIMIT", new=8):
            state = TriggersState(self.repo)
            with self.assertRaises(Refused):
                state.record_request(
                    {"trigger": "event", "key": "k1", "body": "x" * 9}
                )
            with self.assertRaises(Refused):
                state.record_request(
                    {"trigger": "event", "key": "k" * 9, "body": "body"}
                )
            # A request at the bound is still accepted.
            state.record_request(
                {"trigger": "event", "key": "k1", "body": "x" * 8}
            )
        self.assertEqual(len(TriggersState(self.repo).pending_requests()), 1)

    def test_malformed_pending_entry_refuses_the_file(self) -> None:
        """Review finding 842b264a/f6dea98e: the per-entry read check is executed.

        A well-formed file whose pending entry cannot fire must be refused at
        load, not degraded into a refused-on-fire request later.
        """
        from diwan import Refused
        from sofa.project_config import state_dir
        from sofa.triggers import TriggersState

        folder = state_dir(self.repo)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        (folder / "triggers.json").write_text(
            '{"fired": {}, "paused": [], "edges": {}, '
            '"pending": {"k1": {"trigger": "bogus", "key": "k1", "body": "b"}}}',
            encoding="utf-8",
        )
        with self.assertRaises(Refused) as ctx:
            TriggersState(self.repo)
        self.assertIn("invalid trigger pending state", str(ctx.exception))

    def test_unreadable_state_names_the_lost_replay(self) -> None:
        from unittest.mock import patch

        from sofa.controller import pending_trigger_requests
        from sofa.project_config import state_dir

        folder = state_dir(self.repo)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        (folder / "triggers.json").write_text("{not json", encoding="utf-8")
        events: list[str] = []

        def remember(event: str, **fields: object) -> None:
            events.append(event)

        with patch("sofa.controller.activity", new=remember):
            self.assertEqual(pending_trigger_requests(self.repo), [])
        self.assertEqual(events, ["trigger.state_unreadable"])

    def test_concurrent_records_all_survive(self) -> None:
        import threading

        from sofa.triggers import TriggersState

        def write(index: int) -> None:
            TriggersState(self.repo).record_request(
                {"trigger": "event", "key": f"k{index}", "body": "body"}
            )

        threads = [threading.Thread(target=write, args=(index,)) for index in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        # Interleaved record saves must not erase one another.
        self.assertEqual(
            sorted(r["key"] for r in TriggersState(self.repo).pending_requests()),
            sorted(f"k{index}" for index in range(12)),
        )


class TriggerRequestRecordFailureTests(unittest.TestCase):
    """The fail-closed halves of the durability path.

    Review findings 719f2878 (a record failure must answer refused, never
    accepted) and dbcd9830 (a failed forget costs one idempotent replay).
    """

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def test_record_failure_is_refused_and_not_queued(self) -> None:
        import socket
        import threading
        from unittest.mock import patch

        from sofa.controller import Controller, message, send, serve_clients
        from sofa.storage import StoreError

        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-trigger-record-failure"
        controller.steps = {}
        controller.lock = threading.Lock()
        controller.trigger_requests = []

        class OneShotListener:
            def __init__(self, client: socket.socket) -> None:
                self.client = client
                self.calls = 0

            def accept(self):
                self.calls += 1
                if self.calls == 1:
                    return self.client, None
                raise OSError("no further clients")

        events: list[str] = []

        def remember(event: str, **fields: object) -> None:
            events.append(event)

        def broken(repo: object, request: object) -> None:
            raise StoreError("state file is locked")

        operator, controller_end = socket.socketpair()
        try:
            send(operator, {"trigger": "manual", "key": "k1", "body": "body"})
            controller.listener = OneShotListener(controller_end)
            with patch("sofa.controller.record_trigger_request", new=broken), \
                    patch("sofa.controller.activity", new=remember):
                serve_clients(controller, threading.Event())
            with operator.makefile("rb") as stream:
                reply = message(stream)
        finally:
            operator.close()
            controller_end.close()
        # Refused, not accepted: no acknowledged request without a record.
        self.assertEqual(
            reply, {"state": "refused", "reason": "could not record trigger request"}
        )
        self.assertEqual(events, ["trigger.request_record_failed"])
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])

    def test_failed_forget_costs_one_idempotent_replay(self) -> None:
        import threading
        from unittest.mock import patch

        from sofa.controller import Controller
        from sofa.storage import StoreError
        from sofa.triggers import Trigger, fire_key

        class Recorder:
            def __init__(self) -> None:
                self.items: dict[str, dict] = {}
                self.creates = 0

            def create(self, **fields: object) -> None:
                self.creates += 1
                if fields["id"] in self.items:
                    raise StoreError(f"item {fields['id']} already exists")
                self.items[fields["id"]] = dict(fields)

            def issue(self, item_id: str) -> dict:
                return dict(self.items[item_id])

        store = Recorder()
        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-trigger-forget-failure"
        controller.lock = threading.Lock()
        controller.trigger_requests = [
            {"trigger": "manual", "key": "k1", "body": "body"}
        ]
        events: list[str] = []

        def remember(event: str, **fields: object) -> None:
            events.append(event)

        def refuse(self, key: str) -> None:
            raise StoreError("state file is locked")

        with patch("sofa.triggers.TriggersState.forget_request", new=refuse), \
                patch("sofa.controller.activity", new=remember):
            controller.drain_trigger_requests(store)
            # The record survived the failed delete; replaying it adds no item.
            with controller.lock:
                controller.trigger_requests.append(
                    {"trigger": "manual", "key": "k1", "body": "body"}
                )
            controller.drain_trigger_requests(store)
        self.assertEqual(store.creates, 1)
        self.assertEqual(
            list(store.items),
            [fire_key(controller.repo, Trigger(kind="manual"), 0.0, "k1")],
        )
        self.assertIn("trigger.request_forget_failed", events)


class PendingRequestForgetRaceTests(unittest.TestCase):
    """Review finding 2e2aea28: a stale snapshot must not resurrect a forgotten key.

    record_request refreshes its view from the disk authority, not by merging
    into the snapshot it loaded, so a request another writer already fired and
    forgot stays gone after this instance saves.
    """

    def test_stale_instance_does_not_resurrect_a_forgotten_key(self) -> None:
        import os
        import tempfile

        from sofa.triggers import TriggersState

        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo = tmp / "repo"
            repo.mkdir()
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(tmp / "state")
            try:
                TriggersState(repo).record_request(
                    {"trigger": "manual", "key": "k1", "body": "body"}
                )
                stale = TriggersState(repo)          # snapshot still holds k1
                TriggersState(repo).forget_request("k1")
                stale.record_request(
                    {"trigger": "manual", "key": "k2", "body": "body"}
                )
                # k1 was fired and forgotten by another writer; only k2 remains.
                self.assertEqual(
                    [r["key"] for r in TriggersState(repo).pending_requests()],
                    ["k2"],
                )
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous


class AdvanceTriggerWiringTests(unittest.TestCase):
    """Review finding 8fcdde99: advance() must drain and tick, executed.

    Every other case calls the drain and the tick directly, so deleting either
    call site from Controller.advance() left the suite green while an accepted
    trigger never fired and a waiting gate never resolved in controller mode.
    """

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def test_advance_drains_requests_and_ticks_decisions(self) -> None:
        import threading
        from unittest.mock import patch

        from sofa.controller import Controller
        from sofa.storage import StoreError
        from sofa.triggers import Trigger, fire_key

        class Recorder:
            """Duck Store for the shared fire path; duplicate create refused."""

            def __init__(self) -> None:
                self.items: dict[str, dict] = {}
                self.creates = 0

            def create(self, **fields: object) -> None:
                self.creates += 1
                if fields["id"] in self.items:
                    raise StoreError(f"item {fields['id']} already exists")
                self.items[fields["id"]] = dict(fields)

            def issue(self, item_id: str) -> dict:
                return dict(self.items[item_id])

        class ScanningStore(Recorder):
            """Recorder plus the one full scan advance() takes before the drain."""

            def records(self) -> list[dict]:
                return []

        store = ScanningStore()
        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-advance-trigger-wiring"
        # The Store commit cadence is another case's subject; advance() reads
        # store_at on every pass, so it must exist here too.
        controller.store_at = float("inf")
        controller.workers = {}
        controller.pool_models = set()
        controller.draining = False
        controller.poll_at = 0
        controller.deploy_probe_at = float("inf")
        controller.lock = threading.Lock()
        controller.trigger_requests = [
            {"trigger": "manual", "key": "k1", "body": "manual fire body"}
        ]
        ticks: list[int] = []
        with patch("sofa.controller._store", new=lambda repo: store), \
                patch("sofa.controller.activity", new=lambda *a, **k: None), \
                patch("sofa.triggers.TriggersState.forget_request",
                      new=lambda self, key: None), \
                patch.object(Controller, "pull_ready_edge",
                             new=lambda self, store=None, records=None: None), \
                patch.object(Controller, "maybe_tick_decisions",
                             new=lambda self: ticks.append(1)), \
                patch.object(Controller, "ledger_gate", new=lambda self: False):
            controller.advance()
        item_id = fire_key(controller.repo, Trigger(kind="manual"), 0.0, "k1")
        # advance() fired the queued request through the shared path...
        self.assertEqual(list(store.items), [item_id])
        self.assertEqual(store.creates, 1)
        # ...emptied the queue and took the decisions tick in the same pass.
        self.assertEqual(ticks, [1])
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])


class TriggerDrainUnexpectedFaultTests(unittest.TestCase):
    """Review finding 9ca7401b: an out-of-contract drain fault keeps the queue.

    The swap empties the in-memory queue before the loop, so only the ERRORS
    handler re-queued; any other fault dropped every unprocessed request from
    memory while its record persisted, and only a restart replayed it.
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

    def test_unexpected_fault_requeues_and_propagates(self) -> None:
        import threading
        from unittest.mock import patch

        from sofa.controller import Controller

        class Boom(RuntimeError):
            """Out-of-contract: neither Refused nor one of controller.ERRORS."""

        controller = Controller.__new__(Controller)
        controller.repo = self.repo
        controller.lock = threading.Lock()
        controller.trigger_requests = [
            {"trigger": "manual", "key": "k1", "body": "b"},
            {"trigger": "event", "key": "k2", "body": "b"},
        ]
        events: list[str] = []

        def remember(event: str, **fields: object) -> None:
            events.append(event)

        def explode(*args: object, **fields: object) -> str:
            raise Boom("store defect outside the contract")

        class NoStore:
            """The fire path is patched; the drain must not touch the store."""

            def issue(self, item_id: str) -> dict:
                raise KeyError(item_id)

            def create(self, **fields: object) -> None:
                raise AssertionError("unexpected fault was swallowed")

        with patch("sofa.triggers.enqueue_fire", new=explode), \
                patch("sofa.controller.activity", new=remember):
            with self.assertRaises(Boom):
                controller.drain_trigger_requests(NoStore())
        # The fault surfaced, and no acknowledged request was withheld.
        self.assertIn("trigger.drain_unexpected", events)
        with controller.lock:
            self.assertEqual(
                [r["key"] for r in controller.trigger_requests], ["k1", "k2"]
            )


class ForgetFaultRequeueTests(unittest.TestCase):
    """Review finding df3e5641: a non-ERRORS fault at the forget keeps the queue.

    The swap empties the in-memory queue before the loop, so only a guard around
    the forget keeps the faulting and every unprocessed request in memory.
    """

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def test_unexpected_forget_fault_requeues_and_propagates(self) -> None:
        import threading
        from unittest.mock import patch

        from sofa.controller import Controller
        from sofa.storage import StoreError

        class Boom(RuntimeError):
            """Out-of-contract: neither Refused nor one of controller.ERRORS."""

        class Recorder:
            def __init__(self) -> None:
                self.items: dict[str, dict] = {}
                self.creates = 0

            def create(self, **fields: object) -> None:
                self.creates += 1
                if fields["id"] in self.items:
                    raise StoreError(f"item {fields['id']} already exists")
                self.items[fields["id"]] = dict(fields)

            def issue(self, item_id: str) -> dict:
                return dict(self.items[item_id])

        store = Recorder()
        controller = Controller.__new__(Controller)
        controller.repo = "/tmp/sofa-forget-fault"
        controller.lock = threading.Lock()
        controller.trigger_requests = [
            {"trigger": "manual", "key": "k1", "body": "b"},
            {"trigger": "event", "key": "k2", "body": "b"},
        ]
        events: list[str] = []

        def remember(event: str, **fields: object) -> None:
            events.append(event)

        def explode(self, key: str) -> None:
            raise Boom("state defect outside the contract")

        with patch("sofa.triggers.TriggersState.forget_request", new=explode), \
                patch("sofa.controller.activity", new=remember):
            with self.assertRaises(Boom):
                controller.drain_trigger_requests(store)
        # k1 fired, k2 never processed; both stay queued for the next tick.
        self.assertEqual(store.creates, 1)
        self.assertIn("trigger.drain_unexpected", events)
        with controller.lock:
            self.assertEqual(
                [r["key"] for r in controller.trigger_requests], ["k1", "k2"]
            )


class RefusedRecordReplyTests(unittest.TestCase):
    """Review finding 0bc33c4b: a Refused accept answers refused, not a drop.

    A conflicting pending body is the reachable refusal; the reply must name it
    and the queue must stay untouched, so the responder thread survives.
    """

    def setUp(self) -> None:
        import os
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self._previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(Path(self._tmp.name) / "state")

    def tearDown(self) -> None:
        import os

        if self._previous is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous
        self._tmp.cleanup()

    def test_conflicting_pending_body_is_refused_and_not_queued(self) -> None:
        import socket
        import threading

        from sofa.controller import Controller, message, send, serve_clients
        from sofa.triggers import TriggersState

        repo = Path(self._tmp.name) / "repo"
        repo.mkdir()
        TriggersState(repo).record_request(
            {"trigger": "manual", "key": "k1", "body": "first body"}
        )
        controller = Controller.__new__(Controller)
        controller.repo = repo
        controller.steps = {}
        controller.lock = threading.Lock()
        controller.trigger_requests = []

        class OneShotListener:
            def __init__(self, client: socket.socket) -> None:
                self.client = client
                self.calls = 0

            def accept(self):
                self.calls += 1
                if self.calls == 1:
                    return self.client, None
                raise OSError("no further clients")

        operator, controller_end = socket.socketpair()
        try:
            send(operator, {"trigger": "manual", "key": "k1", "body": "second body"})
            controller.listener = OneShotListener(controller_end)
            serve_clients(controller, threading.Event())
            with operator.makefile("rb") as stream:
                reply = message(stream)
        finally:
            operator.close()
            controller_end.close()
        # Refused with a reply, never a dropped connection, and nothing queued.
        self.assertEqual(
            reply, {"state": "refused", "reason": "could not record trigger request"}
        )
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])

    def test_already_fired_key_is_refused_with_a_distinct_reason(self) -> None:
        """Review finding e379d401: a spent key says so, not a body conflict."""
        import socket
        import threading

        from sofa.controller import Controller, message, send, serve_clients
        from sofa.triggers import Trigger, TriggersState, fire_key

        repo = Path(self._tmp.name) / "fired"
        repo.mkdir()
        state = TriggersState(repo)
        state.mark_fired("k1", fire_key(str(repo), Trigger(kind="manual"), 0.0, "k1"))
        state.save()
        controller = Controller.__new__(Controller)
        controller.repo = repo
        controller.steps = {}
        controller.lock = threading.Lock()
        controller.trigger_requests = []

        class OneShotListener:
            def __init__(self, client: socket.socket) -> None:
                self.client = client
                self.calls = 0

            def accept(self):
                self.calls += 1
                if self.calls == 1:
                    return self.client, None
                raise OSError("no further clients")

        operator, controller_end = socket.socketpair()
        try:
            send(operator, {"trigger": "manual", "key": "k1", "body": "body"})
            controller.listener = OneShotListener(controller_end)
            serve_clients(controller, threading.Event())
            with operator.makefile("rb") as stream:
                reply = message(stream)
        finally:
            operator.close()
            controller_end.close()
        self.assertEqual(
            reply, {"state": "refused", "reason": "trigger key already fired"}
        )
        with controller.lock:
            self.assertEqual(controller.trigger_requests, [])

    def test_corrupt_state_starts_with_empty_replay_queue(self) -> None:
        from unittest.mock import patch

        from sofa.controller import Controller
        from sofa.project_config import state_dir

        repo = Path(self._tmp.name) / "corrupt"
        repo.mkdir()
        folder = state_dir(repo)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        (folder / "triggers.json").write_text("{not json", encoding="utf-8")
        events: list[str] = []

        def remember(event: str, **fields: object) -> None:
            events.append(event)

        with patch("sofa.controller.activity", new=remember):
            controller = Controller(repo, {}, {})
        # Startup completes and names the corruption instead of dying on it.
        self.assertEqual(controller.trigger_requests, [])
        self.assertEqual(events, ["trigger.state_unreadable"])


class QualityScanScheduleGuardTests(unittest.TestCase):
    """Done criteria c3, c4 and c8 (task sofa-c20a7eb6f04a5b7d74383a79e9bef34a).

    Added before the change lands: the pre-implementation guard the implement
    step is measured against, so it is red until scheduling.triggers gains
    the three quality-scan schedule entries.

    Pinned contract:

    - scheduling.triggers gains monthly-heatmap (at '01:00', processes
      [code-quality-heatmap]), monthly-cross-cutting-scan (at '02:00',
      processes [cross-cutting-review-scan]) and daily-quality-scan (at
      '06:00', processes [quality-review-scan]), each kind: schedule with a
      unique name (c3)
    - parse_triggers over the named schedule entries yields inert False with
      `at` set, and the names stay unique (c3)
    - monthly cadence is carried as a note, never as an `every` key or a new
      key: the interval units are s/m/h/d only (src/sofa/triggers.py:139),
      so a month has no interval expression (c4)
    - the historical inert producer declaration (kind: schedule, processes
      [ktlo-producer, refactoring-producer, self-improvement], note: not
      scheduled in this build) stays present and inert (c8)
    """

    def test_historical_inert_producer_declaration_is_kept(self) -> None:
        """Done criterion c8: the inert producer entry survives unchanged.

        Dedicated case so criterion c8 carries its own executed guard proof:
        the producer declaration must still parse as the one inert, unnamed,
        at-less schedule entry beside the three named quality-scan entries.
        """
        import yaml

        from sofa.triggers import parse_triggers

        with CONFIG_PATH.open(encoding="utf-8") as handle:
            config = yaml.safe_load(handle)
        schedule = [
            entry
            for entry in config["scheduling"]["triggers"]
            if entry.get("kind") == "schedule"
        ]
        parsed, diagnostics = parse_triggers(schedule)
        producers = [
            trigger
            for trigger in parsed
            if trigger.processes
            == ["ktlo-producer", "refactoring-producer", "self-improvement"]
        ]
        self.assertEqual(len(producers), 1)
        self.assertTrue(producers[0].inert)
        self.assertIsNone(producers[0].name)
        self.assertIsNone(producers[0].at)
        # The kept producer entry is the only inert declaration, so its
        # missing `at` stays the single trigger.unconfigured diagnostic.
        self.assertEqual(diagnostics, [TRIGGER_UNCONFIGURED])

    def test_named_schedule_entries_parse_non_inert_with_unique_names(self) -> None:
        import yaml

        from sofa.triggers import parse_triggers

        with CONFIG_PATH.open(encoding="utf-8") as handle:
            config = yaml.safe_load(handle)
        schedule = [
            entry
            for entry in config["scheduling"]["triggers"]
            if entry.get("kind") == "schedule"
        ]
        parsed, diagnostics = parse_triggers(schedule)
        named = [trigger for trigger in parsed if trigger.name is not None]
        self.assertEqual(
            sorted(trigger.name for trigger in named),
            ["daily-quality-scan", "monthly-cross-cutting-scan", "monthly-heatmap"],
        )
        # Four schedule declarations: the three named scans plus the kept
        # historical inert producer entry.
        self.assertEqual(len(parsed), 4)
        # Every named schedule entry fires: inert False and `at` set.
        self.assertTrue(all(not trigger.inert for trigger in named))
        self.assertTrue(all(trigger.at is not None for trigger in named))
        # The three names are unique across the schedule set.
        self.assertEqual(len({trigger.name for trigger in named}), len(named))
        by_name = {trigger.name: trigger for trigger in named}
        self.assertEqual(by_name["monthly-heatmap"].at, "01:00")
        self.assertEqual(
            by_name["monthly-heatmap"].processes, ["code-quality-heatmap"]
        )
        self.assertEqual(by_name["monthly-cross-cutting-scan"].at, "02:00")
        self.assertEqual(
            by_name["monthly-cross-cutting-scan"].processes,
            ["cross-cutting-review-scan"],
        )
        self.assertEqual(by_name["daily-quality-scan"].at, "06:00")
        self.assertEqual(
            by_name["daily-quality-scan"].processes, ["quality-review-scan"]
        )
        # c8: the historical inert producer declaration is kept unchanged.
        producers = [
            trigger
            for trigger in parsed
            if trigger.processes
            == ["ktlo-producer", "refactoring-producer", "self-improvement"]
        ]
        self.assertEqual(len(producers), 1)
        self.assertTrue(producers[0].inert)
        self.assertIsNone(producers[0].name)
        self.assertIsNone(producers[0].at)
        # Its single inert entry is the only diagnostic the set emits.
        self.assertEqual(diagnostics, [TRIGGER_UNCONFIGURED])

    def test_monthly_cadence_is_a_note_not_an_interval_key(self) -> None:
        import yaml

        from sofa.triggers import _INTERVAL_UNITS

        with CONFIG_PATH.open(encoding="utf-8") as handle:
            config = yaml.safe_load(handle)
        triggers = config["scheduling"]["triggers"]
        schedule = [entry for entry in triggers if entry.get("kind") == "schedule"]
        new_names = {
            entry.get("name")
            for entry in schedule
            if entry.get("name")
            in ("monthly-heatmap", "monthly-cross-cutting-scan", "daily-quality-scan")
        }
        self.assertEqual(
            new_names,
            {"monthly-heatmap", "monthly-cross-cutting-scan", "daily-quality-scan"},
        )
        for entry in schedule:
            if entry.get("name") in new_names:
                # The interval vocabulary has no month unit (s/m/h/d only,
                # src/sofa/triggers.py:139), so the monthly cadence is a note
                # beside `at`, never an `every` key and never a new key.
                self.assertNotIn("every", entry)
                self.assertIn("note", entry)
                self.assertLessEqual(
                    set(entry), {"kind", "at", "name", "processes", "note"}
                )
        # The interval unit map itself stays s/m/h/d.
        self.assertEqual(set(_INTERVAL_UNITS), {"s", "m", "h", "d"})
        self.assertEqual(_INTERVAL_UNITS["d"], 86400)
        # The monthly interval trigger is untouched by the extension.
        intervals = [entry for entry in triggers if entry.get("kind") == "interval"]
        self.assertEqual(
            [(entry.get("name"), entry.get("every")) for entry in intervals],
            [("improvement-review", "30d")],
        )


class QualityScheduleParserGuardTests(unittest.TestCase):
    """Guard proof for c3, c4 and c8 through src/sofa/triggers.py itself.

    The declarations live in the profile, but c3 and c4 bind to the parser, and
    a case that only reads config/process/process.sofa.yaml stays green when
    src/sofa/triggers.py is reverted: the base parser already accepts `at`.
    Every case here calls named_schedules, so reverting the parser makes the
    guard red instead of silently passing.
    """

    def _schedule_entries(self) -> list[dict]:
        import yaml

        with CONFIG_PATH.open(encoding="utf-8") as handle:
            config = yaml.safe_load(handle)
        return [
            entry
            for entry in config["scheduling"]["triggers"]
            if entry.get("kind") == "schedule"
        ]

    def test_named_schedules_are_the_three_quality_scans(self) -> None:
        """c3: three named, at-carrying, non-inert schedule entries."""
        from sofa.triggers import named_schedules

        named, diagnostics = named_schedules(self._schedule_entries())
        self.assertEqual(
            [(t.name, t.at, t.processes) for t in named],
            [
                ("monthly-heatmap", "01:00", ["code-quality-heatmap"]),
                (
                    "monthly-cross-cutting-scan",
                    "02:00",
                    ["cross-cutting-review-scan"],
                ),
                ("daily-quality-scan", "06:00", ["quality-review-scan"]),
            ],
        )
        self.assertTrue(all(not trigger.inert for trigger in named))
        self.assertTrue(all(trigger.at is not None for trigger in named))
        self.assertEqual(len({trigger.name for trigger in named}), len(named))
        # c8: the kept producer declaration is the one inert schedule entry.
        self.assertEqual(diagnostics, [TRIGGER_UNCONFIGURED])

    def test_duplicate_schedule_name_is_refused(self) -> None:
        """c3 names-unique: one window per name, or the duplicate is refused."""
        from sofa.triggers import named_schedules

        with self.assertRaises(TriggerConfigError):
            named_schedules(
                [
                    {"kind": "schedule", "at": "01:00", "name": "same"},
                    {"kind": "schedule", "at": "02:00", "name": "same"},
                ]
            )

    def test_inert_producer_entry_is_kept_and_nameless(self) -> None:
        """c8: the historical producer declaration survives, still inert."""
        from sofa.triggers import named_schedules, parse_triggers

        entries = self._schedule_entries()
        named, diagnostics = named_schedules(entries)
        producers_processes = [
            "ktlo-producer",
            "refactoring-producer",
            "self-improvement",
        ]
        self.assertNotIn(producers_processes, [t.processes for t in named])
        parsed, _diagnostics = parse_triggers(entries)
        producers = [t for t in parsed if t.processes == producers_processes]
        self.assertEqual(len(producers), 1)
        self.assertTrue(producers[0].inert)
        self.assertIsNone(producers[0].name)
        self.assertIsNone(producers[0].at)
        self.assertEqual(diagnostics, [TRIGGER_UNCONFIGURED])

    def test_non_schedule_kinds_are_not_returned_as_named_schedules(self) -> None:
        """c3: the kind filter of named_schedules is executed, not assumed.

        A future caller hands the whole profile trigger list to
        ``named_schedules``; the ``trigger.kind != "schedule"`` skip is what
        keeps the named interval and event entries out of the result. Without
        this case a regression that returned every named entry would keep the
        suite green, because every other guard feeds schedule-only lists.
        """
        from sofa.triggers import named_schedules

        entries = self._schedule_entries() + [
            {
                "kind": "interval",
                "every": "30d",
                "name": "improvement-review",
                "processes": ["improvement-review"],
            },
            {
                "kind": "event",
                "name": "cve-match",
                "processes": ["ktlo-producer"],
            },
        ]
        named, diagnostics = named_schedules(entries)
        # Only the schedule entries survive, and their names stay the three scans.
        self.assertTrue(all(trigger.kind == "schedule" for trigger in named))
        self.assertEqual(
            [trigger.name for trigger in named],
            ["monthly-heatmap", "monthly-cross-cutting-scan", "daily-quality-scan"],
        )
        self.assertNotIn("improvement-review", [t.name for t in named])
        self.assertNotIn("cve-match", [t.name for t in named])
        # The mixed list adds no inert entry: the producer stays the only one.
        self.assertEqual(diagnostics, [TRIGGER_UNCONFIGURED])

