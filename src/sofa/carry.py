"""Keyed per-step carry store.

A step that spans several rounds (implement, review) keeps the model's partial
output in ``metadata.sofa.step_carry`` so a later round resumes instead of paying
for the same model call again. The parts are only valid for the inputs they were
produced from: ``input_key`` digests the base, head, task names, checks and test
inventory, and ``load`` throws the parts away as soon as the digest moves.
Without that check a summary written against an older head would be posted as if
it described the current tree.

The read path is pure: ``load`` and ``complete`` never write, so a step can ask
what it already holds before it decides to spend another model call.
"""

import hashlib
import json
import logging

log = logging.getLogger(__name__)

STEP_CARRY = "step_carry"
CAP = 4000


def _blank(key):
    """A fresh carry entry for ``key``, in the documented schema order."""
    return {"key": key, "input": None, "parts": {}, "complete": False,
            "posted_head": None, "stamped": None}


def _entries(sofa_meta):
    """The ``step_carry`` mapping inside ``metadata.sofa``; ``{}`` when absent or misshapen."""
    if not isinstance(sofa_meta, dict):
        return {}
    entries = sofa_meta.get(STEP_CARRY)
    return entries if isinstance(entries, dict) else {}


def _entry(sofa_meta, step):
    entry = _entries(sofa_meta).get(step)
    return entry if isinstance(entry, dict) else None


def input_key(step, **parts):
    """Digest of the step name and every input the carried parts depend on.

    Ordered JSON keeps the key stable across processes and keyword order, and
    every named input (base, head, names, checks, test_inventory) moves it alone.
    """
    payload = {"step": step, "parts": parts}
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load(sofa_meta, step, key):
    """The parts carried for ``step`` under ``key``, or ``{}`` once the key moved."""
    entry = _entry(sofa_meta, step)
    if entry is None:
        log.warning("%s.carry_discarded reason=no_entry key=%s", step, key)
        return {}
    if entry.get("key") != key:
        log.warning("%s.carry_discarded reason=key_moved stored=%s key=%s",
                    step, entry.get("key"), key)
        return {}
    parts = entry.get("parts")
    return dict(parts) if isinstance(parts, dict) else {}


def put(store, item, step, key, part, value, cap=CAP):
    """Record one truncated part for ``step`` and persist the whole entry.

    A key that moved replaces the entry: parts written against another input set
    are not evidence about this one.
    """
    metadata = item.setdefault("metadata", {})
    if not isinstance(metadata, dict):
        metadata = item["metadata"] = {}
    # Stored metadata is data, not caller input: a record written by an older shape
    # (or hand-edited) can carry a null or scalar where a mapping belongs. Healing the
    # containers keeps one bad record from failing every later put on that item.
    sofa_meta = metadata.setdefault("sofa", {})
    if not isinstance(sofa_meta, dict):
        sofa_meta = metadata["sofa"] = {}
    entries = sofa_meta.setdefault(STEP_CARRY, {})
    if not isinstance(entries, dict):
        entries = sofa_meta[STEP_CARRY] = {}
    entry = entries.get(step)
    if not isinstance(entry, dict) or entry.get("key") != key:
        entry = _blank(key)
    parts = entry.get("parts")
    entry["parts"] = dict(parts) if isinstance(parts, dict) else {}
    text = value if isinstance(value, str) else str(value)
    entry["parts"][part] = text[:cap]
    entries[step] = entry
    store.update(item["id"], metadata=metadata)
    return entry


def complete(sofa_meta, step, key, expected):
    """True when every expected part is already carried for this exact key."""
    entry = _entry(sofa_meta, step)
    if entry is None or entry.get("key") != key:
        return False
    parts = entry.get("parts")
    return isinstance(parts, dict) and all(name in parts for name in expected)
