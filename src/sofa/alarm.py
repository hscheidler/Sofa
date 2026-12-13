"""Alarm records: one trusted internal issue per alarm, with severity and channel truth."""

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .activity import activity
from .storage import Store

ALARM_SEVERITY = ("critical", "major", "minor", "trivial")
DELIVERED_CHANNELS = ("alarm-issue", "controller-log")
SCHEMA_VERSION = 1
_REVISION = re.compile(r"[0-9a-f]{40}\Z")


def _profile_path() -> Path:
    return Path(__file__).resolve().parents[2] / "config" / "process" / "process.sofa.yaml"


def _configured_names(text: str) -> List[str]:
    names: List[str] = []
    in_alarms = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("alarms:"):
            in_alarms = True
            continue
        if not in_alarms:
            continue
        if line and not line.startswith((" ", "\t", "#")):
            break
        if stripped.startswith("configured:"):
            value = stripped.split(":", 1)[1].strip()
            if value.startswith("[") and value.endswith("]"):
                names = [part.strip().strip("'\"")
                         for part in value[1:-1].split(",") if part.strip()]
    return names


def configured_undelivered(path: Optional[Path] = None) -> List[str]:
    """Channels the deployment configures but this build does not deliver. An absent or unreadable
    profile yields no names: an empty list claims no delivery, while a hardcoded fallback would
    assert channels this deployment may never have configured. `path` is injectable so a deployment
    points at its own profile instead of relying on this file's repo layout."""
    try:
        text = (path or _profile_path()).read_text(encoding="utf-8")
    except OSError:
        return []
    return [name for name in _configured_names(text) if name not in DELIVERED_CHANNELS]


def _alarm_meta(record: Dict[str, Any]) -> Dict[str, Any]:
    metadata = record.get("metadata") or {}
    sofa = metadata.get("sofa") or {}
    alarm = sofa.get("alarm") or {}
    return dict(alarm) if isinstance(alarm, dict) else {}


def _description(summary: str, details: Optional[Dict[str, Any]]) -> str:
    text = summary.strip()
    if details:
        text = text + "\n\n" + json.dumps(details, sort_keys=True, ensure_ascii=True, default=str)
    return text.strip()


def _source_meta(description: str, revision: str) -> Dict[str, str]:
    """The trusted-intake shape: internal path, a 40-hex revision and the body's digest."""
    return {"path": "internal", "revision": revision,
            "entry_sha256": hashlib.sha256(description.encode()).hexdigest()}


def _emit(issue_id: str, *, kind: str, severity: str, key: str, dedupe_key: str,
          source: str, revision: str, channels: Dict[str, List[str]]) -> None:
    activity("alarm.raised", id=issue_id, kind=kind, severity=severity, key=key,
             dedupe_key=dedupe_key, source=source, revision=revision, channels=channels)


def _silence_window(value: Optional[str]) -> Optional[datetime]:
    """Read an ISO-8601 silence bound as an aware datetime.

    An unreadable value reads as no silence: a typo in the window must never mute a page,
    because a lost alarm costs more than a noisy one.
    """
    if not value:
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _is_silenced(value: Optional[str], now: datetime) -> bool:
    window = _silence_window(value)
    return window is not None and window > now


def _record_silence(store: Store, *, kind: str, severity: str, key: str, summary: str,
                    source: str, details: Optional[Dict[str, Any]], revision: str,
                    silenced_until: str, channels: Dict[str, List[str]],
                    now: str) -> Dict[str, Any]:
    """Keep the signal, keep the trace, open no page.

    A silence window mutes the page but never the activity stream: the `alarm.silenced` line is
    what an operator's dashboard reads, so it is emitted whatever the window says (C4). The
    raise is still recorded, as a closed internal record carrying `sofa.alarm.silenced_until`
    and no `sofa:alarm` label, so no alarm issue is open for it while the raise stays findable
    by id afterwards.
    """
    description = _description(summary, details)
    dedupe_key = f"{kind}\x00{key}"
    alarm_meta = {"schema_version": SCHEMA_VERSION, "kind": kind, "severity": severity,
                  "key": key, "dedupe_key": dedupe_key, "silenced_until": silenced_until,
                  "occurrences": 1, "first_seen": now, "last_seen": now,
                  "channels": channels}
    sofa_meta: Dict[str, Any] = {"schema_version": SCHEMA_VERSION,
                                 "source": _source_meta(description, revision),
                                 "alarm": alarm_meta}
    saved = store.create(title=summary.strip()[:255], description=description,
                         issue_type="chore", labels=["sofa:q-internal-issues"],
                         metadata={"sofa": sofa_meta})
    issue_id = saved["id"]
    stored = store.issue(issue_id).get("description") or ""
    healed = _heal_source(sofa_meta, stored, revision)
    if healed != sofa_meta:
        store.update(issue_id, metadata={"sofa": healed})
    store.close(issue_id, "silenced until " + silenced_until)
    activity("alarm.silenced", id=issue_id, kind=kind, severity=severity, key=key,
             dedupe_key=dedupe_key, source=source, revision=revision, channels=channels)
    return store.issue(issue_id)


def _fold_duplicates(store: Store, issue_id: str, dedupe_key: str) -> None:
    """Fold concurrent duplicates into the issue just created: two raises can both scan empty and
    both create, so close the later issues and add their occurrences instead of leaving two open
    issues for one dedupe_key."""
    folded = 0
    for row in store.list(labels=["sofa:alarm"], status="open"):
        other = row.get("id")
        if not other or other == issue_id:
            continue
        alarm = _alarm_meta(store.issue(other))
        if alarm.get("dedupe_key") != dedupe_key:
            continue
        folded += int(alarm.get("occurrences") or 1)
        store.close(other, "duplicate alarm folded into " + issue_id)
    if not folded:
        return
    fresh = store.issue(issue_id)
    sofa = dict((fresh.get("metadata") or {}).get("sofa") or {})
    alarm = _alarm_meta(fresh)
    alarm["occurrences"] = int(alarm.get("occurrences") or 0) + folded
    sofa["alarm"] = alarm
    store.update(issue_id, metadata={"sofa": sofa})


def _heal_source(sofa: Dict[str, Any], description: str, revision: str) -> Dict[str, Any]:
    """Keep the trusted shape's digest on sha256 of the stored body (src/sofa/project.py:68-76).
    Checked on every path, so a create torn between the write and its correction cannot leave a
    record that fails trusted intake forever."""
    stored = sofa.get("source") or {}
    digest = hashlib.sha256(description.encode()).hexdigest()
    if stored.get("path") == "internal" and stored.get("entry_sha256") == digest:
        return sofa
    return {**sofa, "source": _source_meta(description, revision)}


def _refresh(store: Store, row: Dict[str, Any], *, kind: str, severity: str, key: str,
             dedupe_key: str, source: str, revision: str, channels: Dict[str, List[str]],
             now: str, silenced_until: Optional[str]) -> Dict[str, Any]:
    """Update the open issue of a recurring alarm.

    Severity is last-raise-wins: the record states the severity of the call that most recently
    raised the alarm, so the stored record and that call's alarm.raised event never disagree
    (criterion C1). A `silenced_until` value replaces the stored window; None keeps it.
    """
    issue_id = row["id"]
    # Re-read right before the write: metadata.sofa is written wholesale, so a row read during the
    # dedupe scan could drop keys another writer added in between.
    fresh = store.issue(issue_id)
    sofa = dict((fresh.get("metadata") or {}).get("sofa") or {})
    alarm = _alarm_meta(fresh)
    alarm["severity"] = severity
    alarm["occurrences"] = int(alarm.get("occurrences") or 0) + 1
    alarm["last_seen"] = now
    alarm["channels"] = channels
    if silenced_until is not None:
        alarm["silenced_until"] = silenced_until
    sofa["alarm"] = alarm
    sofa = _heal_source(sofa, fresh.get("description") or "", revision)
    store.update(issue_id, metadata={"sofa": sofa})
    _emit(issue_id, kind=kind, severity=severity, key=key, dedupe_key=dedupe_key,
          source=source, revision=revision, channels=channels)
    return store.issue(issue_id)


def raise_alarm(store: Store, *, kind: str, severity: str, key: str, summary: str,
                source: str, details: Optional[Dict[str, Any]] = None, revision: str,
                silenced_until: Optional[str] = None, profile_path: Optional[Path] = None
                ) -> Dict[str, Any]:
    if severity not in ALARM_SEVERITY:
        raise ValueError(f"unknown alarm severity: {severity}")
    if not kind.strip() or not key.strip() or not summary.strip():
        raise ValueError("kind, key and summary are required")
    if not _REVISION.fullmatch(revision):
        raise ValueError(f"revision is not a 40-hex commit id: {revision}")
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat()
    dedupe_key = f"{kind}\x00{key}"
    channels = {"delivered": list(DELIVERED_CHANNELS),
                "configured_undelivered": configured_undelivered(profile_path)}
    # Silence mutes the page, not the signal: checked before the dedupe scan so a silenced
    # raise neither opens a new alarm issue nor counts towards an open one (C4).
    if silenced_until is not None and _is_silenced(silenced_until, now_dt):
        return _record_silence(store, kind=kind, severity=severity, key=key, summary=summary,
                               source=source, details=details, revision=revision,
                               silenced_until=silenced_until, channels=channels, now=now)
    for row in store.list(labels=["sofa:alarm"], status="open"):
        issue_id = row.get("id")
        if not issue_id:
            continue
        # Read the record: the dedupe match needs metadata.sofa.alarm, which a list row need not carry.
        candidate = store.issue(issue_id)
        if _alarm_meta(candidate).get("dedupe_key") != dedupe_key:
            continue
        return _refresh(store, candidate, kind=kind, severity=severity, key=key,
                        dedupe_key=dedupe_key, source=source, revision=revision,
                        channels=channels, now=now, silenced_until=silenced_until)
    description = _description(summary, details)
    alarm_meta = {"schema_version": SCHEMA_VERSION, "kind": kind, "severity": severity,
                  "key": key, "dedupe_key": dedupe_key, "silenced_until": silenced_until,
                  "occurrences": 1, "first_seen": now, "last_seen": now,
                  "channels": channels}
    sofa_meta: Dict[str, Any] = {"schema_version": SCHEMA_VERSION,
                                 "source": _source_meta(description, revision),
                                 "alarm": alarm_meta}
    saved = store.create(title=summary.strip()[:255], description=description,
                         issue_type="chore",
                         labels=["sofa:q-internal-issues", "sofa:alarm"],
                         metadata={"sofa": sofa_meta})
    issue_id = saved["id"]
    # The store persists the body under its own whitespace rules, so the digest is taken from the
    # stored description; the source record is corrected from that stored text.
    stored = store.issue(issue_id).get("description") or ""
    healed = _heal_source(sofa_meta, stored, revision)
    if healed != sofa_meta:
        sofa_meta = healed
        store.update(issue_id, metadata={"sofa": sofa_meta})
    _fold_duplicates(store, issue_id, dedupe_key)
    _emit(issue_id, kind=kind, severity=severity, key=key, dedupe_key=dedupe_key,
          source=source, revision=revision, channels=channels)
    return store.issue(issue_id)
