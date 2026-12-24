"""The git-plain-files adapter.

Issues are text: stable master data in ``issues/<id>.md`` (YAML front matter plus a Markdown
body) and operational state in ``issues/<id>.state.json``. Memory notes are ``memory/<key>.md``
and attachments are content-addressed under ``attachments/``. Everything lives under the
project's ``.sofa/`` directory and is meant to be committed; the service owns the git
operations, not the files' authors.

The store is the source of truth here; an SQLite working set and the file/SQLite
reconciliation described in the design are a later optimisation. A single writer is assumed
(one service process), so mutations are serialized with an in-process lock.
"""

import hashlib
import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path

import yaml

from .ids import new_id
from .model import IssueError, merge_metadata
from .schema import Schema

FRONT = "---"
MASTER_KEYS = ("title", "type", "source", "external_ref", "author", "body")
OPEN, IN_PROGRESS, CLOSED = "open", "in_progress", "closed"
# The controller's HOLD literal, repeated rather than imported: the store layer takes no controller dependency,
# and a parked record must stay out of every later claim without one (tests/sofa/test_hold_label_parity.py
# pins the two strings together).
PARK = "sofa:needs-inspection"

logger = logging.getLogger(__name__)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _epoch():
    return time.time()


def _split_master(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != FRONT:
        raise IssueError("missing front matter")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == FRONT)
    except StopIteration:
        raise IssueError("unterminated front matter") from None
    front = yaml.safe_load("\n".join(lines[1:end])) or {}
    body = "\n".join(lines[end + 1:]).strip("\n")
    return front, body


def _read_memory_note(path):
    """Read one memory note, naming the file's own defect instead of raising it.

    A bulk scan over memory/ that raises on the first damaged file hides every note behind it, so an
    unreadable file, front matter that is not a mapping, or a links value the note format does not allow comes
    back as a problem string naming the file. memory_get keeps raising: there the caller asked for that one note.
    """
    try:
        front, text = _split_master(path.read_text(encoding="utf-8"))
    except (IssueError, OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return None, f"corrupt memory note {path.name}: {exc}"
    if not isinstance(front, dict):
        return None, f"corrupt memory note {path.name}: front matter is not a mapping"
    links = front.get("links")
    if links is not None and not isinstance(links, list):
        # Worded as the health sweep words it, so the note and its defect read the same in both reports.
        return None, f"corrupt memory note {path.name}: {path.parent.name}/{path.name} has a non-list links value"
    try:
        _expires_value(front)
    except IssueError as exc:
        # memory_search compares expires against a string clock; a value it cannot compare is this note's
        # defect and must cost the scan nothing beyond the note itself.
        return None, f"corrupt memory note {path.name}: {exc}"
    return (front, text), None


def _expires_value(front):
    """The note's ``expires`` in the form the clock compare reads: a timestamp string, or None.

    The compare against _now() is a string compare, so an expires that a hand edit left as an epoch number,
    a mapping or a bool raises TypeError inside the scan and hides every note sorted behind it. The value is
    named as the note's own defect here, once, for both readers: memory_search skips that note, and memory_get,
    asked for that note by key, raises the same sentence.
    """
    expires = front.get("expires")
    if expires is None or isinstance(expires, str):
        return expires
    raise IssueError(f"note carries a non-string expires: {expires!r}")


def _dump_master(front, body):
    head = yaml.safe_dump(front, sort_keys=False, allow_unicode=True).strip("\n")
    return f"{FRONT}\n{head}\n{FRONT}\n\n{body.strip()}\n"


def _fsync_dir(directory):
    """Flush a directory entry to disk, or raise OSError.

    The rename that replaces the target is durable only once its directory is fsynced, so a host interruption or
    power loss cannot leave the previous bytes, or no file, after a write that already reported success. A
    platform that cannot open or fsync a directory raises here instead of letting the caller believe the write is
    durable. Same pattern as sofa.project_gc._fsync_dir."""
    fd = os.open(str(directory), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write_bytes(path, data):
    """Write a sibling temp file durably, then rename it over the target.

    The controller and the step workers are separate processes; a plain truncate-then-write lets a reader in
    another process catch a half-written file ("missing front matter") and abort the step. os.replace is atomic
    within a directory, so a reader sees the old bytes or the new bytes, never a mix. The temp file is fsynced
    before the rename and its parent directory after it, so a completed write survives a host interruption or
    power loss, not only a process crash; an fsync failure raises OSError rather than reporting a write that is
    not durable. Bytes are written, not text, so the caller can hash exactly what landed on disk."""
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    try:
        _fsync_dir(path.parent)
    except OSError as exc:
        # The rename already landed: the target holds the new bytes, only the directory entry may not be durable.
        # A bare fsync errno carries no file name and is indistinguishable from a write that never applied, so
        # the caller is told the bytes are in place at this path but the write is not verified durable.
        # Re-raised as the original class: a handler matching a subclass or a strerror keeps classifying this
        # failure; an unset strerror reads as unknown, never "None".
        raise type(exc)(exc.errno,
                        f"applied but not verified durable: {path} holds the new bytes; "
                        f"fsync of {path.parent} failed: {exc.strerror or 'unknown error'}") from exc


def _atomic_write(path, text):
    """Write text as UTF-8 and hand back the bytes written, so a caller can hash the file it just wrote."""
    data = text.encode("utf-8")
    _atomic_write_bytes(path, data)
    return data


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _adopt_defect(state):
    """Name the state field that makes a no-history pair inadoptable, or None when it can be adopted.

    The imported line an adopted pair gains carries the rev a later claim compares against and the status the
    ready query reads. Anything but a positive int rev and a status this store knows would import a record the
    controller then acts on wrongly, so the pair is labelled for a person instead. bool is an int subclass and
    would pass a bare isinstance check, and a rev of zero or less names no write the store ever made.
    """
    rev = state.get("rev")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev <= 0:
        return "rev"
    if state.get("status") not in (OPEN, IN_PROGRESS, CLOSED):
        return "status"
    return None


class Tracker:
    def __init__(self, root, prefix=None):
        self.root = Path(root)
        self.issues = self.root / "issues"
        self.memory_dir = self.root / "memory"
        self.attachments = self.root / "attachments"
        self.history_dir = self.root / "history"
        for directory in (self.root, self.issues, self.memory_dir, self.attachments, self.history_dir):
            directory.mkdir(parents=True, exist_ok=True)
        self.config_path = self.root / "tracker.json"
        self.schema = self._load_schema(prefix)
        self._lock = threading.RLock()

    # --- configuration -------------------------------------------------------------------
    def _load_schema(self, prefix):
        if self.config_path.is_file():
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
        else:
            data = {"schema": 1, "id_prefix": prefix or "sofa", "attributes": {}, "link_types": []}
            self.config_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        if prefix:
            data["id_prefix"] = prefix
            self.config_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return Schema(data)

    def health(self):
        return {"tracker": self.schema.data.get("id_prefix"), "root": str(self.root),
                "issues": len(list(self.issues.glob("*.md"))), "schema": self.schema.data.get("schema", 1)}

    # --- ids -----------------------------------------------------------------------------
    def new_id(self):
        while True:
            candidate = new_id(self.schema.id_prefix)
            if not self._master_path(candidate).exists():
                return candidate

    # --- raw files -----------------------------------------------------------------------
    def _master_path(self, iid):
        return self.issues / f"{iid}.md"

    def _state_path(self, iid):
        return self.issues / f"{iid}.state.json"

    def _read(self, iid):
        master_path, state_path = self._master_path(iid), self._state_path(iid)
        if not master_path.is_file() or not state_path.is_file():
            raise IssueError(f"no such issue: {iid}")
        front, body = _split_master(master_path.read_text(encoding="utf-8"))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        return front, state, body

    def _write(self, iid, front, state, body, *, event=None):
        # A foreign writer is exposed by these hashes, not prevented: the state file records the master hash it
        # was written against, and each history line names both files as written. The state is written last, so
        # its hash covers the master_sha256 it carries, and a crash between the two writes leaves a mismatch a
        # hash-comparing reader can see. reconcile() compares the recorded master hash against the bytes on disk
        # and reports a mismatch without repairing it. The hash is set on the caller's own state dict, so the
        # dict create()/update() hand back names the master bytes the state file was written against.
        master_bytes = _atomic_write(self._master_path(iid), _dump_master(front, body))
        state["master_sha256"] = _sha256(master_bytes)
        master_sha = state["master_sha256"]
        state_bytes = _atomic_write(self._state_path(iid), json.dumps(state, indent=2) + "\n")
        if event:
            # **event is spread before the integrity fields, so an event key that happens to be named
            # master_sha256 or state_sha256 cannot overwrite the hashes of the bytes just written.
            line = {"at": _now(), "rev": state.get("rev"), **event, "master_sha256": master_sha,
                    "state_sha256": _sha256(state_bytes)}
            with (self.history_dir / f"{iid}.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(line) + "\n")

    def _record(self, front, state, body):
        return {**front, **state, "body": body}

    # --- issues --------------------------------------------------------------------------
    def create(self, *, title, body="", type="chore", labels=(), metadata=None, links=(),
               source=None, external_ref=None, author="sofa", priority=2, id=None, **attributes):
        title = (title or "").strip()
        if not title:
            raise IssueError("an issue needs a title")
        with self._lock:
            iid = id or self.new_id()
            if id is not None and self._master_path(id).exists():
                raise IssueError("issue already exists: " + id)
            now = _now()
            front = {"schema": 1, "id": iid, "title": title, "type": type, "created": now,
                     "author": author, "source": source, "external_ref": external_ref,
                     "links": list(links), "attachments": []}
            state = {"schema": 1, "id": iid, "rev": 1, "status": OPEN, "assignee": None, "lease": None,
                     "priority": priority, "labels": list(labels), "updated": now, "closed": None,
                     "metadata": json.loads(json.dumps(metadata)) if metadata else {},
                     **attributes}
            self._write(iid, front, state, body, event={"event": "created"})
            return self.get(iid)

    def get(self, iid):
        # The two halves are read separately so the error names the file that actually failed: a master that is
        # not UTF-8 must not be reported as a damaged state file, because that sends the operator to repair the
        # healthy half while the damaged one stays on disk. _read stays whole for the callers that write.
        master_path, state_path = self._master_path(iid), self._state_path(iid)
        if not master_path.is_file() or not state_path.is_file():
            raise IssueError(f"no such issue: {iid}")
        try:
            front, body = _split_master(master_path.read_text(encoding="utf-8"))
        # Named here so a damaged master is never labelled a damaged state; front-matter faults keep the
        # IssueError _split_master raises, since IssueError is a ValueError too.
        except UnicodeDecodeError as error:
            raise IssueError(f"unreadable master: {master_path.name}") from error
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        # A damaged state half is named, not surfaced as a bare JSON or encoding error: a launch flow that
        # reads one record must report it and carry on instead of aborting on it.
        except ValueError as error:
            raise IssueError(f"unreadable state: {state_path.name}") from error
        if not isinstance(state, dict):
            raise IssueError(f"unreadable state: {state_path.name}")
        return self._record(front, state, body)

    def update(self, iid, *, set=None, add_labels=(), remove_labels=(), metadata=None,
               guard=None, actor=None):
        with self._lock:
            front, state, body = self._read(iid)
            if guard and not _guard(state, guard):
                raise IssueError(f"guard failed for {iid}: {guard}")
            for key, value in (set or {}).items():
                if key in MASTER_KEYS:
                    if key == "body":
                        body = value
                    else:
                        front[key] = value
                else:
                    state[key] = value
            labels = state.setdefault("labels", [])
            for label in add_labels:
                if label not in labels:
                    labels.append(label)
            for label in remove_labels:
                if label in labels:
                    labels.remove(label)
            if metadata is not None:
                state["metadata"] = merge_metadata(state.get("metadata") or {}, metadata)
            state["rev"] = int(state.get("rev", 1)) + 1
            state["updated"] = _now()
            self._write(iid, front, state, body,
                        event={"event": "updated", "actor": actor, "set": sorted((set or {}))})
            return self._record(front, state, body)

    def close(self, iid, reason=None, actor=None):
        return self._terminal(iid, CLOSED, reason, actor)

    def reopen(self, iid, actor=None):
        return self._terminal(iid, OPEN, None, actor)

    def _terminal(self, iid, status, reason, actor):
        with self._lock:
            front, state, body = self._read(iid)
            state["status"] = status
            state["assignee"] = None
            state["lease"] = None
            state["closed"] = {"at": _now(), "reason": reason} if status == CLOSED else None
            state["rev"] = int(state.get("rev", 1)) + 1
            state["updated"] = _now()
            self._write(iid, front, state, body,
                        event={"event": status, "actor": actor, "reason": reason})
            return self._record(front, state, body)

    def history(self, iid):
        path = self.history_dir / f"{iid}.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    def _history_or_problem(self, iid, problems):
        """Read an id's history for the issues loop, naming a damaged log instead of raising.

        An unreadable log is damage the health sweep must survive: treating it as an empty log would adopt,
        import over, or recreate state from bytes that are the evidence. The caller gets None and the problem
        is reported; history() itself keeps raising, so planning and storage keep their failure mode.
        """
        try:
            return self.history(iid)
        except (OSError, ValueError, TypeError):
            problems.append(f"unreadable history for {iid}: {iid}.jsonl")
            return None

    def _read_history(self, iid):
        """Return (events, problem); a corrupt log is named, never raised, so the sweep continues."""
        try:
            return self.history(iid), None
        except (OSError, ValueError, UnicodeDecodeError):
            return None, f"unreadable history for {iid}: {iid}.jsonl"

    def _recorded_events(self, iid):
        """History rows a health sweep can read, or none when the log is absent or damaged.

        reconcile() reports problems and keeps going, so a log it cannot read is not itself one of the drift
        problems: the caller sees no rows, the sweep still names every other problem, and no OSError or
        ValueError escapes to abort the report.
        """
        return self._history_state(iid)[0]

    def _history_state(self, iid):
        """The rows one log yields to a sweep, and whether that log is readable at all.

        A deleted log is genuinely empty - a pair this store never logged, which adoption can repair - while a
        log that exists and cannot be read or parsed is another writer's damage. Collapsing the two into one
        answer would route damage to _adopt, which appends an 'imported' line to the damaged file and refreshes
        the record's hashes on every sweep, so the tamper the sweep exists to name would be normalized away.
        """
        if not (self.history_dir / f"{iid}.jsonl").is_file():
            return [], True
        try:
            return self.history(iid), True
        except (OSError, ValueError, UnicodeDecodeError):
            return [], False

    def _adopt_or_report_history(self, iid, problems):
        """Report a log no reader can use, or adopt a pair with no history line; True when drift can be compared.

        A damaged log is named and never adopted: _adopt would append an 'imported' line to the damaged file and
        refresh the record's hashes, so the tamper this sweep exists to expose would be normalized away on every
        later sweep. A row that parses to something other than an object is damage too - the drift comparison can
        read no rev from it, and a bare AttributeError there once aborted the whole report - so it is named exactly
        as an unparseable line is. False means the caller has nothing to compare drift against.
        """
        events, readable = self._history_state(iid)
        if not readable or not all(isinstance(row, dict) for row in events):
            problems.append(f"unreadable history for {iid}: {iid}.jsonl")
            return False
        if not events:
            problem = self._adopt(iid)
            if isinstance(problem, str):
                problems.append(problem)
            return False
        return True

    def _records(self):
        for path in sorted(self.issues.glob("*.md")):
            # A master that cannot be read - invalid UTF-8, missing front matter, malformed YAML - is named by
            # reconcile() and left on disk as evidence. Every sweep that walks the store (list, ready, claim,
            # reap, snapshot) must survive it too, and the record must not vanish from the listing: it is held
            # for a person when its state half survives, and skipped when there is no state half to hold.
            # Same catch as reconcile()'s loop head: UnicodeDecodeError and IssueError are ValueErrors, and
            # malformed YAML raises yaml.YAMLError, which is not one and must be caught explicitly.
            try:
                front, body = _split_master(path.read_text(encoding="utf-8"))
            except (ValueError, OSError, yaml.YAMLError):
                # Hold the damaged record on the read side: nothing on disk is rewritten, so reconcile's
                # evidence stays byte-identical, yet the record still lists for a person while a ready or
                # claim sweep skips it, and the hold is what the sibling damage branches carry. A damaged
                # master whose state half is gone has no record to hold, so it is skipped, never listed
                # under an id no file agrees with. The stem names the record without parsing the master.
                stem = Path(path).stem
                if self._state_path(stem).is_file():
                    yield self._record({"id": stem}, {"id": stem, "labels": [PARK]}, "")
                continue
            # A state file that cannot be parsed is named by reconcile() and left on disk as evidence. Every
            # sweep that walks the store (list, ready, claim, reap, snapshot) must survive it too: one damaged
            # file must not abort the caller, and the issue must not disappear from the listing either, because
            # a caller that lists or counts would then disagree with the master files on disk and lose sight of
            # the record a person has to repair. Only the id is carried over: no rev, status or lease is
            # invented, so no consumer acts on a write nobody made and the claim path still skips it.
            # reconcile() stays the one place that names the damaged file and leaves its bytes untouched.
            try:
                state = json.loads(self._state_path(front["id"]).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = None
            if not isinstance(state, dict):
                # Hold the damaged record on the read side: nothing on disk is rewritten, so reconcile's
                # evidence stays byte-identical, yet the record still lists for a person while a ready or
                # claim sweep skips it, and the hold is what the sibling damage branches carry.
                state = {"id": front.get("id"), "labels": [PARK]}
            yield self._record(front, state, body)

    def list(self, *, labels=(), label_any=(), exclude_labels=(), status=None, type=None,
             assignee=None, unassigned=False, attribute=None):
        wanted, any_of = set(labels), set(label_any)
        excluded = set(exclude_labels)
        found = []
        for record in self._records():
            row = set(record.get("labels") or [])
            if wanted and not wanted <= row:
                continue
            if any_of and not (any_of & row):
                continue
            if excluded & row:
                continue
            if status is not None and record.get("status") != status:
                continue
            if type is not None and record.get("type") != type:
                continue
            if assignee is not None and record.get("assignee") != assignee:
                continue
            if unassigned and record.get("assignee"):
                continue
            if attribute and any(record.get(k) != v for k, v in attribute.items()):
                continue
            found.append(record)
        return found

    def count(self, **filter_args):
        return len(self.list(**filter_args))

    # --- claims (leases) -----------------------------------------------------------------
    def claim(self, actor, *, ttl, **filter_args):
        if not actor or not str(actor).strip():
            raise IssueError("a claim needs a named actor")
        with self._lock:
            self.reap()
            attribute = filter_args.get("attribute")
            if set(filter_args) == {"attribute"} and isinstance(attribute, dict) and set(attribute) == {"id"}:
                # Direct id selection is how the Sofa store claims the specific row its ready query chose.
                # Reading that record avoids the extra full-store scan; reap() above still expires stale leases.
                iid = attribute["id"]
                try:
                    front, state, body = self._read(iid)
                # An unreadable state half is held for a person by reconcile(); the claim must read it as
                # unavailable, not crash the controller, so a damaged file cannot stop the step that claims.
                except (IssueError, ValueError, OSError):
                    return None
                if not isinstance(state, dict) or state.get("status") != OPEN or state.get("assignee"):
                    return None
                token = hashlib.sha256(f"{actor}:{_epoch()}".encode()).hexdigest()[:24]
                state["assignee"] = actor
                state["status"] = IN_PROGRESS
                state["lease"] = {"actor": actor, "token": token, "expires": _epoch() + ttl}
                state["rev"] = int(state.get("rev", 1)) + 1
                state["updated"] = _now()
                self._write(iid, front, state, body, event={"event": "claimed", "actor": actor})
                return self._record(front, state, body)
            for record in self.list(status=OPEN, unassigned=True, **filter_args):
                front, state, body = self._read(record["id"])
                token = hashlib.sha256(f"{actor}:{_epoch()}".encode()).hexdigest()[:24]
                state["assignee"] = actor
                state["status"] = IN_PROGRESS
                state["lease"] = {"actor": actor, "token": token, "expires": _epoch() + ttl}
                state["rev"] = int(state.get("rev", 1)) + 1
                state["updated"] = _now()
                self._write(record["id"], front, state, body, event={"event": "claimed", "actor": actor})
                return self._record(front, state, body)
        return None

    def heartbeat(self, token, *, ttl):
        with self._lock:
            for record in self._records():
                lease = record.get("lease")
                if lease and lease.get("token") == token:
                    front, state, body = self._read(record["id"])
                    state["lease"]["expires"] = _epoch() + ttl
                    state["rev"] = int(state.get("rev", 1)) + 1
                    state["updated"] = _now()
                    self._write(record["id"], front, state, body, event={"event": "heartbeat"})
                    return self._record(front, state, body)
        raise IssueError("no active lease for that token")

    def release(self, token, *, status=None):
        with self._lock:
            for record in self._records():
                lease = record.get("lease")
                if lease and lease.get("token") == token:
                    front, state, body = self._read(record["id"])
                    state["lease"] = None
                    state["assignee"] = None
                    if status:
                        state["status"] = status
                    state["rev"] = int(state.get("rev", 1)) + 1
                    state["updated"] = _now()
                    self._write(record["id"], front, state, body, event={"event": "released"})
                    return self._record(front, state, body)
        raise IssueError("no active lease for that token")

    def reap(self, *, now=None):
        """Release every expired lease; an issue that is never released cannot be stranded."""
        now = _epoch() if now is None else now
        reclaimed = []
        with self._lock:
            for record in self._records():
                lease = record.get("lease")
                if lease and lease.get("expires", 0) < now:
                    front, state, body = self._read(record["id"])
                    state["lease"] = None
                    state["assignee"] = None
                    state["status"] = OPEN
                    state["rev"] = int(state.get("rev", 1)) + 1
                    state["updated"] = _now()
                    self._write(record["id"], front, state, body, event={"event": "lease_expired"})
                    reclaimed.append(record["id"])
        return reclaimed

    # --- links ---------------------------------------------------------------------------
    def link(self, source, target, type):
        return self._edge(source, target, type, add=True)

    def unlink(self, source, target, type):
        return self._edge(source, target, type, add=False)

    def links(self, iid):
        return list(self.get(iid).get("links") or [])

    def _edge(self, source, target, type, *, add):
        with self._lock:
            front, state, body = self._read(source)
            edges = [e for e in front.get("links") or []
                     if not (e.get("target") == target and e.get("type") == type)]
            if add:
                edges.append({"type": type, "target": target})
            front["links"] = edges
            state["rev"] = int(state.get("rev", 1)) + 1
            state["updated"] = _now()
            self._write(source, front, state, body,
                        event={"event": "linked" if add else "unlinked", "target": target, "type": type})
            return self._record(front, state, body)

    # --- memory --------------------------------------------------------------------------
    def memory_put(self, key, text, *, source=(), links=(), expires=None, actor=None):
        if not key or not str(key).strip():
            raise IssueError("a memory needs a key")
        path = self.memory_dir / f"{key}.md"
        front = {"schema": 1, "key": key, "created": _now(), "expires": expires, "status": "active",
                 "source": list(source), "links": list(links), "supersedes": []}
        if path.is_file():
            old, _ = _split_master(path.read_text(encoding="utf-8"))
            front["created"] = old.get("created", front["created"])
            front["supersedes"] = old.get("supersedes", [])
        path.write_text(_dump_master(front, text), encoding="utf-8")
        return {"key": key, "text": text, **front}

    def memory_get(self, key):
        path = self.memory_dir / f"{key}.md"
        if not path.is_file():
            raise IssueError(f"no such memory: {key}")
        front, text = _split_master(path.read_text(encoding="utf-8"))
        # The caller asked for this one note, so a bad expires is named by raising here, not skipped.
        _expires_value(front)
        return {"key": key, "text": text, **front}

    def memory_delete(self, key):
        """Delete one memory note; a missing note is a no-op."""
        if not key or not str(key).strip():
            raise IssueError("a memory needs a key")
        path = self.memory_dir / f"{key}.md"
        if not path.is_file():
            return False
        path.unlink()
        return True

    def memory_search(self, *, link=None, include_expired=False, problems=None):
        """Every memory note, with a damaged note named instead of raised.

        A bulk reader that stops at the first corrupt file costs the caller every note behind it, so the scan
        continues: the problem is appended to `problems` when the caller passed a list, and logged for a caller
        that passed nothing, so the file's name reaches an operator either way.
        """
        found = []
        for path in sorted(self.memory_dir.glob("*.md")):
            note, problem = _read_memory_note(path)
            if problem is not None:
                if problems is not None:
                    problems.append(problem)
                else:
                    logger.warning("%s", problem)
                continue
            front, text = note
            if not include_expired and front.get("expires") and front["expires"] < _now():
                continue
            if link and link not in (front.get("links") or []):
                continue
            found.append({"key": front.get("key", path.stem), "text": text, **front})
        return found

    # --- attachments ---------------------------------------------------------------------
    def attach(self, data, name):
        digest = hashlib.sha256(data).hexdigest()
        suffix = Path(name).suffix
        (self.attachments / f"{digest}{suffix}").write_bytes(data)
        return {"name": name, "sha256": digest, "size": len(data)}

    def attachment(self, digest):
        for path in self.attachments.glob(f"{digest}.*"):
            return path.read_bytes()
        raise IssueError(f"no such attachment: {digest}")

    # --- maintenance ---------------------------------------------------------------------
    def snapshot(self):
        """Operational state already lives in the files; committing them is the snapshot."""
        return [str(self._state_path(record["id"])) for record in self._records()]

    def reconcile(self):
        """Import a master/state pair no history records, and park the drift it cannot resolve.

        A foreign writer is exposed by the recorded hashes, never repaired: an id two files claim, or a state
        naming another id, may describe work somebody did by hand, so the record is labelled for a person and
        every file stays where it is. A pair with no history line predates this store's event log (or was copied
        in), and adopting it writes the line a later reader needs without rewriting the master. An id the log
        records whose two files are both gone is reported and left gone, as a tombstone when the log records the
        deletion: the store never recreates a record from history.

        A duplicate master over a canonical state half that cannot be parsed is reported and left alone: the
        two problems are named and nothing is written, because a state that does not parse cannot carry the
        inspection label the other duplicate variants park with. The corrupt bytes stay on disk as the evidence
        a person repairs. Nothing here rewrites them: the listing hold from _records() keeps the record visible
        while every ready or claim sweep that walks the listing skips it, and a claim by id reads the damaged
        record as unavailable and returns None through its broadened fast-path catch. A get()-based read -
        show, update, and _park's own get - is where IssueError names the damaged file for a person.
        """
        problems = []
        for path in sorted(self.issues.glob("*.md")):
            # One unreadable master must not cost the operator every problem behind it: the sweep is a health
            # report, so the file is named and the loop continues. UnicodeDecodeError and IssueError are
            # ValueErrors; malformed YAML raises yaml.YAMLError, which is not one and must be caught explicitly.
            try:
                front, _ = _split_master(path.read_text(encoding="utf-8"))
            except (ValueError, OSError, yaml.YAMLError):
                problems.append(f"unreadable master: {path.name}")
                continue
            if not isinstance(front, dict):
                # Front matter that parses to a scalar or a list carries no id to read: front.get below
                # would raise AttributeError and abort the sweep, the failure this guard exists to prevent.
                # The reason rides in the same line: "unreadable master" alone is the wording a truncated or
                # non-UTF-8 master gets, so a launch report would read a valid YAML list or scalar as a parse
                # failure. The prefix stays byte-identical, so a reader matching it keeps working.
                problems.append(f"unreadable master: {path.name}: front matter is not a mapping")
                continue
            iid = front.get("id")
            if not iid or str(iid) != Path(str(iid)).name:
                # An id that is not a file stem would build a path outside issues/: name it, touch nothing.
                problems.append(f"master without a usable id: {path.name}")
            elif path != self._master_path(iid):
                if self._master_path(iid).is_file():
                    problems.append(f"duplicate id {iid}: {path.name} claims it; "
                                    f"kept {self._master_path(iid).name}")
                    # The canonical pair goes through the else-branch's guard first: _adopt() parses the
                    # state itself, so corrupt bytes would otherwise raise out of reconcile and lose the
                    # report collected so far, the exposure this scan exists to close.
                    if self._state_path(iid).is_file():
                        try:
                            state = json.loads(self._state_path(iid).read_text(encoding="utf-8"))
                            if not isinstance(state, dict):
                                raise ValueError("state is not an object")
                        except (ValueError, AttributeError, OSError):
                            problems.append(f"unreadable state: {self._state_path(iid).name}")
                            state = None
                        if state is not None:
                            history = self._history_or_problem(iid, problems)
                            # An unreadable log is damage, not an empty log: never adopt a pair over it.
                            if history is not None and not history:
                                problem = self._adopt(iid)
                                if isinstance(problem, str):
                                    problems.append(problem)
                            elif history is not None and not all(isinstance(row, dict) for row in history):
                                problems.append(f"unreadable history for {iid}: {iid}.jsonl")
                    problem = self._park(iid, path.name)
                    if problem:
                        problems.append(problem)
                else:
                    problems.append(f"master id mismatch: {path.name} claims {iid}")
                    if self._state_path(iid).is_file():
                        problem = self._park_state(iid)
                        if problem:
                            problems.append(problem)
            elif not self._state_path(iid).is_file():
                history = self._history_or_problem(iid, problems)
                if history is None:
                    # Reported unreadable; still name the missing half, then skip: creating or adopting
                    # state here would write over evidence.
                    problems.append(f"missing state for {iid}")
                    continue
                if history:
                    problems.append(f"missing state for {iid}")
                else:
                    # The repair writes for a disk-only master are named per pair: a read-only mount or a full
                    # disk must not discard every problem the sweep collected before this pair.
                    try:
                        self._create_state(iid)
                    except OSError as error:
                        problems.append(f"could not repair {iid}: {error}")
                    else:
                        problem = self._adopt(iid)
                        if isinstance(problem, str):
                            problems.append(problem)
            else:
                # One damaged file must not hide every problem behind it, and its bytes stay on disk as the
                # evidence a person repairs; this guard mirrors _state_or_problem's parse and naming.
                try:
                    state = json.loads(self._state_path(iid).read_text(encoding="utf-8"))
                    if not isinstance(state, dict):
                        raise ValueError("state is not an object")
                except (ValueError, AttributeError, OSError):
                    problems.append(f"unreadable state: {self._state_path(iid).name}")
                    continue
                if state.get("id") != iid:
                    problems.append(f"state id mismatch for {iid}: {self._state_path(iid).name} records "
                                    f"{state.get('id')!r}")
                    problem = self._park(iid, self._state_path(iid).name)
                    if problem:
                        problems.append(problem)
                else:
                    history = self._history_or_problem(iid, problems)
                    if history is None:
                        # Reported unreadable; never adopt or drift-check over a damaged log.
                        continue
                    if not all(isinstance(row, dict) for row in history):
                        problems.append(f"unreadable history for {iid}: {iid}.jsonl")
                        continue
                    if not history:
                        problem = self._adopt(iid)
                        if isinstance(problem, str):
                            problems.append(problem)
                    else:
                        problems.extend(self._drift(iid, state, path))
        for path in sorted(self.issues.glob("*.state.json")):
            iid = path.name[: -len(".state.json")]
            if self._master_path(iid).is_file():
                continue
            problems.append(f"state without a master: {path.name}")
            problem = self._park_state(iid)
            if problem:
                problems.append(problem)
        # An id the history still records whose two files are both gone is named, never imported or recreated:
        # the log is the only evidence left, and rebuilding a pair from it would undo whatever removed the files.
        # A recorded 'deleted' event makes the absence expected, so it is named as a tombstone, not a fault.
        for path in sorted(self.history_dir.glob("*.jsonl")):
            iid = path.name[: -len(".jsonl")]
            if not iid or self._master_path(iid).is_file() or self._state_path(iid).is_file():
                continue
            problems.append(self._missing_pair(iid, path))
        # A memory note whose links target was renamed or never written is named with the note and the target;
        # the target is compared against note stems on disk, so stored text never builds a path to read.
        # This sweep reports ill health, so one damaged note must not cost the operator every other problem it
        # found: an unreadable or unparseable note is named and the sweep continues, as it does for a corrupt
        # state file, and a links value the note format does not allow is named rather than silently skipped.
        notes = sorted(self.memory_dir.glob("*.md"))
        keys = {path.stem for path in notes}
        for path in notes:
            try:
                front, _ = _split_master(path.read_text(encoding="utf-8"))
            except (IssueError, OSError, UnicodeDecodeError, yaml.YAMLError):
                problems.append(f"memory/{path.name} has unreadable or malformed front matter")
                continue
            if not isinstance(front, dict):
                problems.append(f"memory/{path.name} has unreadable or malformed front matter")
                continue
            links = front.get("links")
            if links is None:
                continue
            if not isinstance(links, list):
                problems.append(f"memory/{path.name} has a non-list links value")
                continue
            for target in links:
                # Only a plain string names a note; anything else is the note's own defect, not a dangling link.
                if not isinstance(target, str):
                    problems.append(f"memory/{path.name} has non-string links target {target!r}")
                elif target not in keys:
                    problems.append(f"memory/{path.name} links missing target {target}")
        # One entry per finding: a duplicate master over a damaged state half reaches the same "unreadable
        # state" string twice, once from _state_or_problem and once from _park_state through _park, and a
        # report that repeats an entry reads as two damaged files when there is one. Scan order is kept
        # (dict.fromkeys preserves insertion order), so a reader still sees the sweep's own sequence.
        return list(dict.fromkeys(problems))

    def _state_or_problem(self, iid, problems):
        """Return the parsed state half, or name it in ``problems`` and return None.

        This sweep is a health report: one damaged state file must not hide every problem behind it, and its
        bytes stay on disk as the evidence a person repairs. ValueError covers json.JSONDecodeError and the
        UnicodeDecodeError read_text raises on a half-written multibyte character; a state that parsed to
        something other than an object is raised as ValueError here so this one place names it rather than
        letting AttributeError escape the sweep. Every caller gets the same naming, so a corrupt pair cannot be
        reported by one branch of reconcile() and abort another.
        """
        path = self._state_path(iid)
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                raise ValueError("state is not an object")
        except (ValueError, AttributeError, OSError):
            problems.append(f"unreadable state: {path.name}")
            return None
        return state

    def _drift(self, iid, state, master_path):
        """Name a foreign master edit, a hand-edited state or a state rev with no history line behind it.

        Every comparison reads the bytes on disk and reports the disagreement; none repairs it, because a
        mismatch means a writer other than this store touched the record and overwriting either file would
        destroy the evidence a person needs. The state file carries only the master hash it was written
        against, so an in-place edit that keeps the recorded keys is exposed by the state_sha256 the newest
        history line names. A record whose lines carry no hashes predates them: it is exempt, never reported,
        rewritten or migrated. A foreign writer can also remove or lock either file between the sweep's first
        read and this comparison, so a failed read is named and its comparison skipped, never raised: one
        record's mid-sweep change must not hide every other problem in the report (finding b20f418b).
        """
        recorded = state.get("master_sha256")
        # The master was read once at the top of the sweep and is read again here for its hash, so the foreign
        # writer that can remove the state between those two reads can remove the master too. An OSError escaping
        # here would abort the whole report and hide every other problem - the failure the state read below is
        # already wrapped against (finding b20f418b) - so the master read gets the same treatment: no hash is
        # compared against bytes that are not there, and the record is named instead of raised.
        try:
            actual = _sha256(master_path.read_bytes())
        except OSError:
            return [f"unreadable master for {iid}: {master_path.name} could not be read; its recorded "
                    f"master_sha256 was not compared"]
        hash_changed = bool(recorded) and recorded != actual
        history = self._recorded_events(iid)
        newest = history[-1] if history and isinstance(history[-1], dict) else None
        last_rev = newest.get("rev") if newest else None
        try:
            state_rev = int(state.get("rev"))
        except (TypeError, ValueError):
            state_rev = None
        rev_ahead = isinstance(last_rev, int) and state_rev is not None and state_rev > last_rev
        if hash_changed and rev_ahead:
            return [f"reconcile conflict for {iid}: {master_path.name} sha256 differs from the recorded "
                    f"master_sha256 and state rev {state_rev} is ahead of history rev {last_rev}"]
        problems = []
        if hash_changed:
            problems.append(f"master hash mismatch for {iid}: {master_path.name} sha256 differs from the "
                            f"recorded master_sha256")
        if rev_ahead:
            problems.append(f"state rev ahead of history for {iid}: state rev {state_rev}, history rev {last_rev}")
        recorded_state = newest.get("state_sha256") if newest else None
        state_path = self._state_path(iid)
        if recorded_state:
            # The state was read once to pair the record and is read again here, so a foreign writer can delete
            # or lock it in between. Every other read on this sweep's problem paths tolerates that failure; this
            # one must too, or one record's mid-sweep change aborts the report and hides every other problem.
            # The unreadable record is named and the sweep continues; no hash is compared against no bytes.
            try:
                state_bytes = state_path.read_bytes()
            except OSError:
                problems.append(f"unreadable state for {iid}: {state_path.name} could not be read; its "
                                f"recorded state_sha256 was not compared")
            else:
                if recorded_state != _sha256(state_bytes):
                    problems.append(f"state hash mismatch for {iid}: {state_path.name} sha256 differs from the "
                                    f"state_sha256 recorded in the newest history line")
        return problems

    def _missing_pair(self, iid, path):
        """Name an id whose master and state are both absent, as a tombstone when the log records the deletion.

        The history is the only evidence left, so it is read and never written to: an 'imported' line here would
        record a resurrection. A corrupt log is reported instead of raised, because a health sweep that stops at
        the first damaged file hides every problem behind it.
        """
        events, history_problem = self._read_history(iid)
        if history_problem:
            return history_problem
        # A line that parses to a non-object (123, [1], a bare string) is damage too: row.get would raise
        # AttributeError here and abort the whole sweep, hiding every problem behind this one file - the exact
        # failure this branch exists to prevent. It is named unreadable, the same as an unparseable line.
        if not all(isinstance(row, dict) for row in events):
            return f"unreadable history for {iid}: {path.name}"
        if any(row.get("event") == "deleted" for row in events):
            return f"tombstoned {iid}: history records a deleted event and no files remain"
        return f"missing master and state for {iid}: history records it, nothing was recreated"

    def _create_state(self, iid):
        """Create the missing state half of a disk-only master, hashing the bytes on disk.

        The master is evidence and is never rewritten; the state carries the hash a later reader compares
        against and _adopt writes the imported line."""
        state = {"schema": 1, "id": iid, "rev": 1, "status": OPEN,
                 "master_sha256": _sha256(self._master_path(iid).read_bytes())}
        _atomic_write(self._state_path(iid), json.dumps(state, indent=2) + "\n")

    def _adopt(self, iid):
        """Write the 'imported' line a pair with no history is missing, hashing the bytes actually on disk.

        The state's own master_sha256 is refreshed first, so the hash the record carries and the hash the line
        records describe the same bytes. The master is never rewritten: its content is the evidence. Only a
        positive int rev and a known status describe work a later claim can act on, so anything else is labelled
        for a person and left on disk, and the caller reports it by name rather than importing a record whose
        revision or status the ready query would misread. The refusal comes before any history write.
        """
        master_path, state_path = self._master_path(iid), self._state_path(iid)
        # A read fault is named for this pair, like every write fault below: a master removed or made unreadable
        # between the sweep's listing and this call must not abort the health report and lose the problems
        # collected behind this pair. Same per-pair rule as the guarded writes further down.
        try:
            master_sha = _sha256(master_path.read_bytes())
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except OSError as error:
            return f"could not read {iid}: {error}"
        field = _adopt_defect(state)
        if field is not None:
            # The original value is the evidence a person needs to repair the pair; capture it before the rev
            # normalisation below replaces a value _park_state could not add one to, so the note stays
            # self-describing instead of leaving only the substituted rev on disk.
            was = state.get(field)
            if not isinstance(state.get("rev"), int) or isinstance(state.get("rev"), bool):
                # _park_state adds one to the rev it reads back from disk, so a rev that is not a number is given
                # one first; the pair is parked either way and no imported line is written.
                state["rev"] = 1
                # A write fault is named for this pair, not raised: the sweep is a health report and must
                # still return what it collected.
                try:
                    _atomic_write(state_path, json.dumps(state, indent=2) + "\n")
                except OSError as error:
                    return f"could not write {state_path.name}: {error}"
            note = (f"reconcile: {state_path.name} cannot be adopted: "
                    f"invalid {field} (was {was!r})")
            refused = self._park_state(iid, note)
            if refused:
                return f"cannot adopt {iid}: {refused}"
            return f"cannot adopt {iid}: {state_path.name} has an invalid {field}"
        if state.get("master_sha256") == master_sha:
            state_bytes = state_path.read_bytes()
        else:
            state["master_sha256"] = master_sha
            # A write fault is named for this pair and the sweep carries on: a read-only mount, a full disk or
            # an unwritable target must not turn the health report into an exception and lose every problem
            # collected so far. Same rule as _park_state's log append.
            try:
                state_bytes = _atomic_write(state_path, json.dumps(state, indent=2) + "\n")
            except OSError as error:
                return f"could not write {state_path.name}: {error}"
        line = {"at": _now(), "rev": state.get("rev"), "event": "imported", "master_sha256": master_sha,
                "state_sha256": _sha256(state_bytes)}
        try:
            with (self.history_dir / f"{iid}.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(line) + "\n")
        except OSError as error:
            return f"could not write {iid}.jsonl: {error}"
        return None

    def _park(self, iid, name):
        """Label the record a person must inspect, never the disputed file: the label is what the controller's
        ready() excludes, so removing it is the whole of the release, and the note names what disagreed."""
        if name.endswith(".state.json"):
            note = (f"reconcile: {name} records another id for {iid}; "
                    f"kept {self._master_path(iid).name}, deleted nothing")
        else:
            note = f"reconcile: {name} also claims id {iid}; kept {self._master_path(iid).name}, deleted nothing"
        try:
            row = self.get(iid)
        # A half-written state surfaces from _read as a JSON or encoding error, not only IssueError; the
        # surviving state half still carries the label either way.
        except (IssueError, ValueError, OSError):
            return self._park_state(iid, note)
        if PARK in (row.get("labels") or []) and note in (row.get("notes") or ""):
            return None  # A later launch must not stack the same note onto the record.
        current = row.get("notes") or ""
        # The label write is guarded like every other repair write: a pair that cannot be written is named as
        # this pair's problem, so one unwritable record costs no other problem its report.
        try:
            self.update(iid, set={"notes": (current + "\n" + note).strip("\n") if current else note},
                        add_labels=[PARK])
        except OSError as error:
            return f"could not write {self._state_path(iid).name}: {error}"
        return None

    def _park_state(self, iid, note=None):
        """Label a state whose master is missing or whose id disagrees. The record cannot be read whole, so the
        surviving half carries the label and a person decides what the files mean."""
        path = self._state_path(iid)
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                raise ValueError("state is not an object")
            rev = int(state.get("rev", 1))
        except (OSError, ValueError, TypeError):
            return f"unreadable state: {path.name}"
        if note is None:
            note = f"reconcile: {path.name} has no {self._master_path(iid).name}; deleted nothing"
        labels = state.setdefault("labels", [])
        notes = state.get("notes") or ""
        if not isinstance(labels, list) or not isinstance(notes, str):
            return f"unreadable state: {path.name}"
        if PARK in labels and note in notes:
            return None
        if PARK not in labels:
            labels.append(PARK)
        state["notes"] = (notes + "\n" + note).strip("\n") if notes else note
        state["rev"] = rev + 1
        state["updated"] = _now()
        # Named, not raised: the sweep reports the pair it could not label and keeps the rest of the report.
        try:
            _atomic_write(path, json.dumps(state, indent=2) + "\n")
        except OSError as error:
            return f"could not write {path.name}: {error}"
        # Record the bump in the log when it is writable: a revived pair must not read as drift, because
        # _drift compares the state rev with the last history rev. A log that cannot be written is not
        # allowed to abort the health sweep; the label is already on disk.
        try:
            with (self.history_dir / f"{iid}.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps({"at": _now(), "rev": state["rev"], "event": "parked"}) + "\n")
        except OSError as error:
            # Named for this pair rather than swallowed: the label is already on disk, so the caller reports
            # both and a later sweep's rev comparison stays traceable to the append that never landed.
            return f"could not write {iid}.jsonl: {error}"
        return None


def _guard(state, guard):
    for key, expected in guard.items():
        if state.get(key) != expected:
            return False
    return True
