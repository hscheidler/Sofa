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

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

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
