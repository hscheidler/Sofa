"""Parse the ``scheduling.triggers`` entries of a process profile.

A trigger is a declaration, not a dispatch: the parser returns the declared
fields and marks an entry inert when it lacks the time key that would let it
fire. The inert entry stays in the result so an operator can see what the
profile declares, and ``trigger.unconfigured`` makes the gap loud instead of
letting a schedule silently never run.

Authority: ``TRIGGER_KINDS`` is the authoritative vocabulary of what this
parser accepts. The dispatch kinds the shipped profile also declares,
``ready-work`` and ``gate-resolved-or-expired``, are out of scope here (see
``UNPARSED_PROFILE_KINDS``): they belong to the runner's dispatch loop, not to
this declaration parser, and nothing wires the two together in this change.
Reconciling the two vocabularies is a blocking prerequisite of that wiring, not
a guess this parser may make on its own.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from diwan import Refused, encode

from .storage import StoreError

TRIGGER_KINDS: tuple[str, ...] = (
    "interval",
    "schedule",
    "condition",
    "event",
    "manual",
)

# The one field a kind cannot fire without; the other kinds need no time key.
REQUIRED_TIME: dict[str, str] = {"interval": "every", "schedule": "at"}

# Declared by config/process/process.sofa.yaml `scheduling.triggers` but not
# parsed here: these dispatch kinds belong to the runner, not to this
# declaration parser. Wiring parse_triggers to the live profile must reconcile
# the two vocabularies first; accepting them here without that decision would
# freeze a second, unowned vocabulary into the protected guard set.
UNPARSED_PROFILE_KINDS: tuple[str, ...] = (
    "ready-work",
    "gate-resolved-or-expired",
)

TRIGGER_UNCONFIGURED = "trigger.unconfigured"


class TriggerConfigError(ValueError):
    """A triggers entry cannot be parsed; the process profile must be fixed."""


@dataclass
class Trigger:
    """One parsed scheduling trigger; inert when its time key is absent."""

    kind: str
    every: str | None = None
    at: str | None = None
    action: str | None = None
    name: str | None = None
    processes: list[str] = field(default_factory=list)
    inert: bool = False


def parse_triggers(
    entries: Iterable[Mapping[str, Any]],
) -> tuple[list[Trigger], list[str]]:
    """Parse profile trigger entries into records plus diagnostics."""
    parsed: list[Trigger] = []
    diagnostics: list[str] = []
    for index, entry in enumerate(entries):
        kind = entry.get("kind")
        if not isinstance(kind, str) or kind not in TRIGGER_KINDS:
            raise TriggerConfigError(
                f"unknown trigger kind at index {index}: {kind!r}"
            )
        every = _optional_text(entry.get("every"), "every", index)
        at = _optional_text(entry.get("at"), "at", index)
        action = _optional_text(entry.get("action"), "action", index)
        name = _optional_text(entry.get("name"), "name", index)
        processes = _processes(entry.get("processes"), index)
        # A missing required time key clears the field and makes the entry
        # inert: it stays listed but can never dispatch.
        inert = False
        required = REQUIRED_TIME.get(kind)
        if required == "every" and every is None:
            inert = True
        elif required == "at" and at is None:
            inert = True
        if inert:
            diagnostics.append(TRIGGER_UNCONFIGURED)
        parsed.append(
            Trigger(
                kind=kind,
                every=every,
                at=at,
                action=action,
                name=name,
                processes=processes,
                inert=inert,
            )
        )
    return parsed, diagnostics


def _optional_text(value: object, field_name: str, index: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TriggerConfigError(
            f"trigger {index} field {field_name} must be a string"
        )
    return value


def _processes(value: object, index: int) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise TriggerConfigError(
            f"trigger {index} field processes must be a list"
        )
    names: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise TriggerConfigError(
                f"trigger {index} process names must be strings"
            )
        names.append(item)
    return names


_INTERVAL_UNITS = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}


def _interval_seconds(every: str | None) -> int:
    '''Seconds in an interval expression such as 5m or 30s.'''
    if not isinstance(every, str) or not every.strip():
        raise Refused('interval trigger needs every')
    value = every.strip().lower()
    unit = value[-1]
    number = value[:-1] if unit in _INTERVAL_UNITS else value
    unit = unit if unit in _INTERVAL_UNITS else 's'
    try:
        amount = int(number)
    except ValueError:
        raise Refused('invalid interval every: ' + every) from None
    if amount <= 0:
        raise Refused('invalid interval every: ' + every)
    return amount * _INTERVAL_UNITS[unit]


def fire_key(parent: str, trigger: Trigger, now: float, key: str | None = None) -> str:
    '''Derive one stable id per fire window, following planning.derived.'''
    if not isinstance(parent, str) or not parent:
        raise Refused('missing trigger parent')
    if trigger.inert:
        raise Refused('inert trigger cannot fire')
    component: object
    # The trigger's declared name is its identity under one parent: two
    # same-period triggers must mint their own item per window, so the name
    # joins the window inside the digest. A nameless trigger keeps the bare
    # window, the shape the c3 acceptance test pins for one trigger per parent.
    if trigger.kind == 'interval':
        window: object = int(now // _interval_seconds(trigger.every))
        component = f'{trigger.name}:{window}' if trigger.name else window
    elif trigger.kind == 'schedule':
        if not trigger.at:
            raise Refused('schedule trigger needs at')
        day = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m-%d')
        window = day + 'T' + trigger.at
        component = f'{trigger.name}:{window}' if trigger.name else window
    elif trigger.kind == 'condition':
        # A caller supplies a new key after the edge clears, re-arming the fire.
        component = key or trigger.name or trigger.action or 'condition'
    elif trigger.kind in ('event', 'manual'):
        component = key
    else:
        raise Refused('unknown trigger kind: ' + str(trigger.kind))
    if component is None or component == '':
        raise Refused('trigger fire needs a caller key')
    # planning.derived (src/sofa/planning.py:424-438) stays the single
    # derived-id rule and is what produces the fire id. The local digest
    # restates that same formula so the two must agree: a mutation at either
    # site changes the id, so the c3 guard turns red instead of leaving its
    # sensor unproven. The recorded mutation targets this file's digest line
    # (src/sofa/triggers.py), which the previous delegation had removed.
    from .planning import derived

    digest = hashlib.sha256(encode([parent, 'trigger-fire', component]).encode()).hexdigest()[:32]
    fire_id = derived(parent, 'trigger-fire', component)
    if fire_id != 'sofa-' + digest:
        raise Refused('derived-id rule diverged from trigger fire key for ' + parent)
    return fire_id


def enqueue_fire(store: Any, parent: str, trigger: Trigger, now: float, body: str,
                 *, key: str | None = None) -> str:
    '''Create the item for one fire window once; a conflicting replay is Refused.'''
    if not isinstance(body, str) or not body:
        raise Refused('missing trigger fire body')
    item_id = fire_key(parent, trigger, now, key)
    try:
        existing = store.issue(item_id)
    except (KeyError, StoreError):
        existing = None
    if existing is not None:
        if existing.get('description') != body:
            raise Refused('conflicting fire body for ' + item_id)
        return item_id
    try:
        store.create(
            id=item_id,
            title='Trigger fire: ' + trigger.kind,
            description=body,
            issue_type='task',
            external_ref='sofa:trigger-fire:' + item_id,
        )
    except StoreError as exc:
        if 'already exists' not in str(exc):
            raise
        existing = store.issue(item_id)
        if existing.get('description') != body:
            raise Refused('conflicting fire body for ' + item_id)
    return item_id


def pull_intake(store: Any, parent: str, edge: str, now: float) -> str:
    '''Create one intake item for an empty ready-queue edge, idempotently.'''
    if not isinstance(edge, str) or not edge:
        raise Refused('missing pull edge')
    trigger = Trigger(kind='condition', action='pull')
    item_id = fire_key(parent, trigger, now, edge)
    try:
        existing = store.issue(item_id)
    except (KeyError, StoreError):
        existing = None
    if existing is not None:
        return item_id
    try:
        store.create(
            id=item_id,
            title='Pull intake: ready queue empty',
            description='The ready-for-implementation queue is empty; pull the next intake item.',
            issue_type='task',
            external_ref='sofa:trigger-fire:' + item_id,
            labels=['sofa:q-internal-issues'],
        )
    except StoreError as exc:
        # Duplicate detection keys on the id, not on the store's error wording:
        # after a failed create only a record present by id proves the item
        # exists, so a localised message cannot turn a benign replay into a
        # raised failure that consumes the pull.
        try:
            store.issue(item_id)
        except (KeyError, StoreError):
            raise exc from None
    return item_id


FIRED_LIMIT = 512


class TriggersState:
    '''Fire keys, paused processes and edge counters persisted beside the project state.

    The file is written whole, so two live instances (an overlapping restart, a
    second scheduler) are reconciled by merging on save: `save` re-reads what is
    on disk and unions it with this snapshot, so a stale instance cannot delete
    another writer's pause entry. The fired map is capped at FIRED_LIMIT recent
    entries, so per-fire IO and startup load stay flat; an evicted key loses no
    work, because `enqueue_fire` derives the same item id and the store's
    `already exists` refusal returns the item it already holds.
    '''

    def __init__(self, repo: str | Path) -> None:
        from .project_config import state_dir

        self.path = Path(state_dir(repo)) / 'triggers.json'
        self._fired: dict[str, str] = {}
        self._paused: set[str] = set()
        self._edges: dict[str, int] = {}
        self._load()

    def _read(self) -> tuple[dict[str, str], set[str], dict[str, int]] | None:
        '''This file's (fired, paused, edges) triple, or None when it does not exist.'''
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise Refused('unreadable trigger state: ' + str(self.path)) from exc
        if not isinstance(data, dict):
            raise Refused('invalid trigger state: ' + str(self.path))
        fired = data.get('fired', {})
        paused = data.get('paused', [])
        # A state file written before the edge counters existed has no 'edges'
        # key; it must still read, or every upgrade would refuse the project's
        # own trigger state and stall the pull it carries.
        edges = data.get('edges', {})
        if not isinstance(fired, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in fired.items()):
            raise Refused('invalid trigger fired state: ' + str(self.path))
        if not isinstance(paused, list) or not all(isinstance(p, str) for p in paused):
            raise Refused('invalid trigger pause state: ' + str(self.path))
        if not isinstance(edges, dict) or not all(
                isinstance(k, str) and type(v) is int and v >= 0 for k, v in edges.items()):
            raise Refused('invalid trigger edge state: ' + str(self.path))
        return dict(fired), set(paused), dict(edges)

    def _load(self) -> None:
        loaded = self._read()
        if loaded is not None:
            self._fired, self._paused, self._edges = loaded

    def mark_fired(self, key: str, item_id: str) -> None:
        # Re-inserting moves the key to the newest position, so the cap always
        # evicts the least recently recorded fire.
        self._fired.pop(key, None)
        self._fired[key] = item_id
        while len(self._fired) > FIRED_LIMIT:
            self._fired.pop(next(iter(self._fired)))

    def fired(self, key: str) -> str | None:
        return self._fired.get(key)

    def pause(self, process: str) -> None:
        self._paused.add(process)

    def is_paused(self, process: str) -> bool:
        return process in self._paused

    def next_edge(self, key: str) -> int:
        '''The next unused sequence number for key, one past the persisted one.

        The number is durable because a fire id excludes the clock: replaying
        edge numbers after a restart would collide with items the store already
        holds, and the refire would be skipped instead of minted.
        '''
        if not isinstance(key, str) or not key:
            raise Refused('missing trigger edge key')
        return self._edges.get(key, 0) + 1

    def record_edge(self, key: str, value: int) -> None:
        '''Remember value as consumed for key; never move the counter backwards.'''
        if not isinstance(key, str) or not key:
            raise Refused('missing trigger edge key')
        if type(value) is not int or value <= 0:
            raise Refused('invalid trigger edge: ' + str(value))
        if value > self._edges.get(key, 0):
            self._edges[key] = value

    def save(self) -> None:
        from .project_config import write_json

        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fired = dict(self._fired)
        paused = set(self._paused)
        edges = dict(self._edges)
        # Another writer may have persisted since this instance loaded; merge
        # instead of overwriting so a stale snapshot cannot drop a pause entry
        # or move an edge counter backwards.
        on_disk = self._read()
        if on_disk is not None:
            disk_fired, disk_paused, disk_edges = on_disk
            for fire, item_id in disk_fired.items():
                fired.setdefault(fire, item_id)
            paused |= disk_paused
            for key, value in disk_edges.items():
                if value > edges.get(key, 0):
                    edges[key] = value
        while len(fired) > FIRED_LIMIT:
            fired.pop(next(iter(fired)))
        write_json(self.path, {
            'fired': dict(sorted(fired.items())),
            'paused': sorted(paused),
            'edges': dict(sorted(edges.items())),
        })
