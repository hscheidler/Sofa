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
import os
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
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


def named_schedules(
    entries: Iterable[Mapping[str, Any]],
) -> tuple[list[Trigger], list[str]]:
    """The named schedule entries of a profile, refusing a duplicated name.

    ``fire_key`` folds the trigger's name into its fire window, so two schedule
    entries sharing one name mint the same id per window and the second entry
    can never fire. Refusing the duplicate keeps that silent loss out of a
    profile; an unnamed entry is not returned here, because it carries no
    cadence identity for the caller to read.
    """
    parsed, diagnostics = parse_triggers(entries)
    named: list[Trigger] = []
    seen: set[str] = set()
    for trigger in parsed:
        if trigger.kind != "schedule" or trigger.name is None:
            continue
        if trigger.name in seen:
            raise TriggerConfigError(
                f"duplicate schedule name: {trigger.name!r}"
            )
        seen.add(trigger.name)
        named.append(trigger)
    return named, diagnostics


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


PULL_INTAKE_BODY = 'The ready-for-implementation queue is empty; pull the next intake item.'


def _pull_source(parent: str) -> dict[str, str] | None:
    '''The trusted-intake source for a pull item when `parent` is the project checkout.

    A condition pull created a record with no metadata.sofa, so the intake step refused it as
    ``invalid trusted intake record`` (and previously crashed on the missing key). Production passes
    the checkout path as ``parent``; unit tests pass a synthetic project name and need no metadata.
    '''
    repo = Path(parent)
    if not repo.is_dir() or not (repo / '.git').exists():
        return None
    from .project import declared_profile, command
    from .project_config import load_workflow
    from .profile import load_profile

    _, template, _ = load_workflow(repo)
    name = declared_profile(template)
    source_path = (load_profile(name=name)[0].get('source') or {}).get('path') or 'internal'
    revision = command(repo, dict(os.environ), 'git', 'rev-parse', 'HEAD^{commit}')
    return {'path': source_path, 'revision': revision}


def pull_intake(store: Any, parent: str, edge: str, now: float, *,
                source: Mapping[str, str] | None = None) -> str:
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
    source = source if source is not None else _pull_source(parent)
    if source is not None and (
            not isinstance(source, Mapping) or not isinstance(source.get('path'), str)
            or not source.get('path') or not isinstance(source.get('revision'), str)
            or not source.get('revision')):
        raise Refused('invalid pull intake source')
    metadata = None
    if source is not None:
        metadata = {'sofa': {
            'schema_version': 1,
            'source': {'path': source['path'], 'revision': source['revision'],
                       'entry_sha256': hashlib.sha256(PULL_INTAKE_BODY.encode()).hexdigest()},
            'origin': {'kind': 'pull-intake', 'edge': edge},
        }}
    fields: dict[str, object] = {
        'id': item_id,
        'title': 'Pull intake: ready queue empty',
        'description': PULL_INTAKE_BODY,
        'issue_type': 'task',
        'external_ref': 'sofa:trigger-fire:' + item_id,
        'labels': ['sofa:q-internal-issues'],
    }
    if metadata is not None:
        fields['metadata'] = metadata
    try:
        store.create(**fields)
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

# The request kinds `serve_clients` may record for a fire that runs later on the
# controller thread; anything else is refused before it is persisted.
PENDING_KINDS: tuple[str, ...] = ('event', 'manual')

# The pending outbox carries the same flat-cost promise as the fired map: a store
# outage plus a sustained event source must not grow triggers.json without limit.
# Past the cap a new caller key is refused, so the caller learns its trigger was
# not accepted instead of the map growing without bound.
PENDING_LIMIT = 256

# The same promise covers the payload, not just the entry count: every accept
# rewrites the whole file, so an unbounded key or body would grow triggers.json
# per accept. An oversized request is refused before it is persisted.
PENDING_TEXT_LIMIT = 8192

# One process-wide lock around the state file's read-merge-write. The responder
# thread records a request while the controller thread fires or forgets one;
# without this, a save whose _read ran before the other writer's write rewrites
# the file without it, and an acknowledged request is lost with the next crash.
_SAVE_LOCK = threading.RLock()


def _pending_entry(value: object, key: str) -> dict[str, str] | None:
    '''One recorded request under its caller key, or None when it cannot fire.'''
    if not isinstance(value, dict) or value.get('trigger') not in PENDING_KINDS:
        return None
    if not isinstance(key, str) or not key or len(key) > PENDING_TEXT_LIMIT:
        return None
    body = value.get('body')
    if not isinstance(body, str) or not body or len(body) > PENDING_TEXT_LIMIT:
        return None
    return {'trigger': str(value['trigger']), 'key': key, 'body': body}


def trigger_request(action: object) -> dict[str, str] | None:
    '''The one accepted shape of a manual/event trigger control request.

    The control-protocol gate (``controller.serve_clients``), the drain and the
    persistence gate (``TriggersState.record_request``) all call this, so a rule
    change lands in one place instead of two validators that can drift apart.
    '''
    if not isinstance(action, dict) or 'trigger' not in action:
        return None
    key = action.get('key')
    if not isinstance(key, str):
        return None
    return _pending_entry(action, key)


class TriggersState:
    '''Fire keys, paused processes and edge counters persisted beside the project state.

    The file is written whole, so two live instances (an overlapping restart, a
    second scheduler) are reconciled by merging on save: `save` re-reads what is
    on disk and unions it with this snapshot, so a stale instance cannot delete
    another writer's pause entry. The fired map is capped at FIRED_LIMIT recent
    entries, so per-fire IO and startup load stay flat; an evicted key loses no
    work, because `enqueue_fire` derives the same item id and the store's
    `already exists` refusal returns the item it already holds.

    The same file carries the accepted-but-unfired requests (`pending`): the
    responder thread records one before it answers `accepted`, and the drain
    deletes it only after the fire landed, or was refused as a caller-key
    conflict. A deletion needs a tombstone in `_forgotten`, because `save`
    merges the disk copy back in; the save that wrote the file clears it.

    Writes are serialized by one process-wide lock (``_SAVE_LOCK``). That scope
    assumes a single active project per process, which is how the controller
    runs today; key the lock per repo before two projects share a process.
    '''

    def __init__(self, repo: str | Path) -> None:
        from .project_config import state_dir

        self.path = Path(state_dir(repo)) / 'triggers.json'
        # Kept for the fire-key derivation the accept path shares with the drain.
        self.repo = repo
        self._fired: dict[str, str] = {}
        self._paused: set[str] = set()
        self._edges: dict[str, int] = {}
        self._pending: dict[str, dict[str, str]] = {}
        self._forgotten: set[str] = set()
        self._load()

    def _read(self) -> tuple[dict[str, str], set[str], dict[str, int], dict[str, dict[str, str]]] | None:
        '''This file's (fired, paused, edges, pending) state, or None when it does not exist.'''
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
        # own trigger state and stall the pull it carries. The same rule covers
        # 'pending', which exists only since accepted requests are recorded.
        edges = data.get('edges', {})
        pending = data.get('pending', {})
        if not isinstance(fired, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in fired.items()):
            raise Refused('invalid trigger fired state: ' + str(self.path))
        if not isinstance(paused, list) or not all(isinstance(p, str) for p in paused):
            raise Refused('invalid trigger pause state: ' + str(self.path))
        if not isinstance(edges, dict) or not all(
                isinstance(k, str) and type(v) is int and v >= 0 for k, v in edges.items()):
            raise Refused('invalid trigger edge state: ' + str(self.path))
        if not isinstance(pending, dict):
            raise Refused('invalid trigger pending state: ' + str(self.path))
        recorded: dict[str, dict[str, str]] = {}
        for key, value in pending.items():
            entry = _pending_entry(value, key)
            # _pending_entry already refuses a non-str, empty or oversized key,
            # so no second key clause belongs here.
            if entry is None:
                raise Refused('invalid trigger pending state: ' + str(self.path))
            recorded[key] = entry
        return dict(fired), set(paused), dict(edges), recorded

    def _load(self) -> None:
        loaded = self._read()
        if loaded is not None:
            self._fired, self._paused, self._edges, self._pending = loaded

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

    def pending_requests(self) -> list[dict[str, str]]:
        '''The accepted-but-unfired requests, in caller-key order.'''
        return [dict(self._pending[key]) for key in sorted(self._pending)]

    def record_request(self, request: dict[str, str]) -> None:
        '''Persist one accepted manual/event request under its caller key.

        Written before the caller is told `accepted`: the fire runs later on the
        controller thread, so a termination or a store failure in between must
        replay the request instead of losing an acknowledged trigger.
        '''
        key = request.get('key')
        if not isinstance(key, str) or not key:
            raise Refused('missing trigger request key')
        entry = _pending_entry(request, key)
        if entry is None:
            raise Refused('invalid trigger request: ' + key)
        with _SAVE_LOCK:
            # Another writer may have recorded since this instance loaded; the
            # disk copy is the authority for the conflict and cap checks, not
            # this snapshot. Without the refresh a stale instance accepts a
            # conflicting body and reports success for a request the file will
            # never hold.
            on_disk = self._read()
            disk_fired: dict[str, str] = {}
            if on_disk is not None:
                # Unpack by name, as _save_locked does: a positional index reads
                # the wrong field the moment the state tuple grows.
                disk_fired, _paused, _edges, disk_pending = on_disk
                # Rebuild from the disk authority instead of merging into this
                # snapshot: a key another writer forgot since this instance
                # loaded must stay forgotten, or the next save resurrects it.
                self._pending = {k: v for k, v in disk_pending.items() if k not in self._forgotten}
            fired = dict(self._fired)
            fired.update(disk_fired)
            # A key already bound to a fired item would be accepted here and then
            # dropped by the drain's Refused branch, so the caller would never
            # learn its trigger produced nothing. Refuse at accept time instead;
            # the drain's Refused drop stays the backstop past FIRED_LIMIT.
            if fire_key(str(self.repo), Trigger(kind=entry['trigger']), 0.0, key) in fired.values():
                # Distinct from a live-record conflict: the caller retrying an
                # already-executed key must stop, not conclude its body clashed.
                raise Refused('conflicting trigger request body: ' + key
                              + ' (trigger key already fired)')
            known = self._pending.get(key)
            if known is not None and (known.get('trigger') != entry['trigger']
                                      or known.get('body') != entry['body']):
                # A kind change is a different fire id under one caller key; keep
                # the first acknowledged record and refuse the second, or an
                # unfired event request is overwritten and never fires.
                raise Refused('conflicting trigger request: ' + key)
            if known is None and len(self._pending) >= PENDING_LIMIT:
                raise Refused('too many unfired trigger requests')
            self._pending[key] = entry
            self._forgotten.discard(key)
            self.save()

    def forget_request(self, key: str) -> None:
        '''Delete the record once the fire landed or was refused as caller error.'''
        if not isinstance(key, str) or not key:
            raise Refused('missing trigger request key')
        with _SAVE_LOCK:
            self._pending.pop(key, None)
            # save() merges the disk copy back in, so the deletion needs a tombstone.
            self._forgotten.add(key)
            self.save()

    def save(self) -> None:
        # Serialized across threads: record, forget and mark_fired saves run on
        # different threads, and an unserialized read-merge-write lets one
        # writer's read predate another's write and erase it.
        with _SAVE_LOCK:
            self._save_locked()

    def _save_locked(self) -> None:
        '''The read-merge-write body; the caller holds _SAVE_LOCK.'''
        from .project_config import write_json

        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fired = dict(self._fired)
        paused = set(self._paused)
        edges = dict(self._edges)
        pending = {key: dict(value) for key, value in self._pending.items()}
        # Another writer may have persisted since this instance loaded; merge
        # instead of overwriting so a stale snapshot cannot drop a pause entry,
        # a recorded request or an edge counter.
        on_disk = self._read()
        if on_disk is not None:
            disk_fired, disk_paused, disk_edges, disk_pending = on_disk
            for fire, item_id in disk_fired.items():
                fired.setdefault(fire, item_id)
            paused |= disk_paused
            for key, value in disk_edges.items():
                if value > edges.get(key, 0):
                    edges[key] = value
            for key, request in disk_pending.items():
                pending.setdefault(key, request)
        for key in self._forgotten:
            pending.pop(key, None)
        while len(fired) > FIRED_LIMIT:
            fired.pop(next(iter(fired)))
        write_json(self.path, {
            'fired': dict(sorted(fired.items())),
            'paused': sorted(paused),
            'edges': dict(sorted(edges.items())),
            'pending': {key: pending[key] for key in sorted(pending)},
        })
        # The write is what makes the tombstone superfluous: the file no longer
        # holds the deleted key, so a later merge cannot resurrect it.
        self._forgotten.clear()

def _schedule_label(trigger: Trigger) -> str:
    if trigger.kind == "interval":
        return "every " + str(trigger.every or "")
    at = str(trigger.at or "")
    return ("monthly day 1 at " if str(trigger.name or "").startswith("monthly-") else "daily at ") + at + " UTC"


def _next_run(trigger: Trigger, now: datetime) -> datetime:
    if trigger.kind == "interval":
        seconds = _interval_seconds(trigger.every)
        return datetime.fromtimestamp((int(now.timestamp()) // seconds + 1) * seconds, timezone.utc)
    parts = str(trigger.at or "00:00").split(":", 1)
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return now
    if str(trigger.name or "").startswith("monthly-"):
        candidate = now.replace(day=1, hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= now:
            candidate = (candidate.replace(day=28) + timedelta(days=4)).replace(
                day=1, hour=hour, minute=minute, second=0, microsecond=0)
        return candidate
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def scheduled_review_key(origin: Any) -> tuple[str, str, str] | None:
    """Stable dedupe key for generated scheduled-review items; component/area keeps distinct scans."""
    if not isinstance(origin, Mapping):
        return None
    kind = str(origin.get("kind") or "")
    if kind not in ("scheduled-review", "quality-scan", "scheduled-manual"):
        return None
    process = str(origin.get("process") or "")
    if not process:
        return None
    target = str(origin.get("component") or origin.get("area") or "")
    return kind, process, target


def pending_scheduled_item(store: Any, kind: str, process: str, target: str = "") -> dict[str, Any] | None:
    """Return an unresolved scheduled item for this process/target, if one already exists."""
    lister = getattr(store, "list", None)
    if not callable(lister):
        return None
    wanted = (kind, process, target)
    for item in lister():
        if item.get("status") == "closed":
            continue
        sofa = (item.get("metadata") or {}).get("sofa") or {}
        if scheduled_review_key(sofa.get("origin")) == wanted:
            return item
    return None


def dedupe_scheduled_items(store: Any) -> list[dict[str, Any]]:
    """Close redundant unresolved scheduled-review items, keeping one per process/component target."""
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for item in store.list():
        if item.get("status") == "closed":
            continue
        sofa = (item.get("metadata") or {}).get("sofa") or {}
        key = scheduled_review_key(sofa.get("origin"))
        if key is not None:
            groups.setdefault(key, []).append(item)
    closed = []
    for key, items in groups.items():
        if len(items) < 2:
            continue
        active = [item for item in items if item.get("status") == "in_progress"]
        if active:
            keep = sorted(active, key=lambda row: (str(row.get("updated") or ""), str(row.get("id") or "")))[0]
        else:
            keep = sorted(items, key=lambda row: (str(row.get("updated") or ""), str(row.get("id") or "")))[0]
        for item in items:
            if item is keep:
                continue
            reason = "Superseded: unrelated duplicate scheduled review for %s" % key[1]
            store.close(item["id"], reason)
            closed.append({"id": item["id"], "kept": keep["id"], "process": key[1]})
    return closed


def scheduled_task_rows(profile: Mapping[str, Any], issues: Iterable[Any], *, now: float | None = None) -> list[dict[str, Any]]:
    """Configured schedule/interval tasks with their schedule, latest fire and next fire."""
    scheduling = profile.get("scheduling") if isinstance(profile, Mapping) else None
    if not isinstance(scheduling, Mapping):
        return []
    entries: list[Mapping[str, Any]] = []
    for block in (scheduling.get("triggers"), scheduling.get("retrospectives")):
        if isinstance(block, list):
            entries.extend(entry for entry in block if isinstance(entry, Mapping) and entry.get("kind") in ("schedule", "interval"))
    try:
        parsed, _diagnostics = parse_triggers(entries)
    except TriggerConfigError:
        return []
    processes = {str(proc.get("name")): proc for proc in (profile.get("processes") or [])
                 if isinstance(proc, Mapping)}
    now_dt = datetime.fromtimestamp(float(now if now is not None else __import__("time").time()), timezone.utc)
    rows = []
    for trigger in parsed:
        if trigger.kind not in ("schedule", "interval") or trigger.inert:
            continue
        if not trigger.name:
            continue
        for process_name in trigger.processes:
            proc = processes.get(process_name)
            if not isinstance(proc, Mapping):
                continue
            graph = str(proc.get("graph") or "")
            first_step = graph.split("->")[0].strip() if graph else ""
            last_run = ""
            for issue in issues:
                if not isinstance(issue, Mapping):
                    continue
                sofa = ((issue.get("metadata") or {}).get("sofa") or {}) if isinstance(issue.get("metadata"), Mapping) else {}
                origin = sofa.get("origin") if isinstance(sofa, Mapping) else None
                if not isinstance(origin, Mapping) or str(origin.get("process") or "") != process_name:
                    continue
                stamp = str(issue.get("updated") or issue.get("created") or issue.get("created_at") or "")
                if stamp > last_run:
                    last_run = stamp
            rows.append({
                "name": trigger.name,
                "step": (process_name + "." + first_step) if first_step else process_name,
                "process": process_name,
                "schedule": _schedule_label(trigger),
                "last_run": last_run,
                "next_run": _next_run(trigger, now_dt).isoformat(),
            })
    return rows


def run_scheduled_task_now(store: Any, repo: Any, profile: Mapping[str, Any], revision: str, name: str, *, now: float | None = None) -> dict[str, Any]:
    """Create the run item for one configured scheduled task without changing its schedule state."""
    import hashlib
    import time
    scheduling = profile.get("scheduling") if isinstance(profile, Mapping) else None
    if not isinstance(scheduling, Mapping):
        raise Refused("no scheduled tasks configured")
    entries: list[Mapping[str, Any]] = []
    for block in (scheduling.get("triggers"), scheduling.get("retrospectives")):
        if isinstance(block, list):
            entries.extend(entry for entry in block
                           if isinstance(entry, Mapping) and entry.get("kind") in ("schedule", "interval"))
    parsed, _diagnostics = parse_triggers(entries)
    trigger = next((item for item in parsed if item.name == name and item.kind in ("schedule", "interval") and not item.inert), None)
    if trigger is None:
        raise Refused("unknown scheduled task: " + str(name))
    processes = {str(proc.get("name")): proc for proc in (profile.get("processes") or [])
                 if isinstance(proc, Mapping)}
    created = []
    stamp = float(now if now is not None else time.time())
    for process_name in trigger.processes:
        proc = processes.get(process_name)
        if not isinstance(proc, Mapping):
            continue
        graph = str(proc.get("graph") or "")
        first_step = graph.split("->")[0].strip() if graph else ""
        if not first_step:
            continue
        title = "Scheduled task (run now): " + process_name
        body = "Manual run of scheduled task %s for process %s at revision %s." % (name, process_name, revision)
        if isinstance(proc.get("in"), str):
            labels = ["sofa:q-" + proc["in"], "sofa:next-" + first_step, "sofa:step-pending"]
        else:
            labels = ["sofa:step:" + process_name + "." + first_step]
        fire = Trigger(kind="manual", name=name, action="run-now")
        item_id = fire_key(str(Path(repo).resolve()), fire, stamp, key="%s:%d" % (name, time.time_ns()))
        metadata = {"sofa": {
            "schema_version": 1,
            "work_class": "operations",
            "source": {"path": "internal", "revision": revision,
                       "entry_sha256": hashlib.sha256(body.encode()).hexdigest()},
            "next_step": first_step,
            "origin": {"kind": "scheduled-manual", "process": process_name,
                       "trigger": name},
        }}
        try:
            store.issue(item_id)
        except Exception:
            store.create(id=item_id, title=title, description=body, issue_type="chore",
                         external_ref="sofa:scheduled-manual:" + item_id, labels=labels,
                         metadata=metadata)
            created.append(item_id)
    if not created:
        raise Refused("scheduled task produced no runnable step: " + str(name))
    return {"scheduled": name, "items": created}

