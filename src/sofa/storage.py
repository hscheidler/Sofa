"""The sofa store seam.

The sofa layer talks to ``ottoman.Tracker`` through this adapter, which keeps the operation
shapes the workflow code uses (queues as labels, ``metadata.sofa``, ready/gate helpers).
It replaces the removed external tracker client and the ``native(...)`` escape hatch; every call is a
typed ``Tracker`` operation now, and this file should keep shrinking.
"""

import hashlib
from datetime import datetime, timezone
from pathlib import Path

from diwan import Refused
from ottoman import IssueError, Tracker

StoreError = IssueError
ACTOR = "sofa"
# A claim is a lease owned by an actor. Reclaim is event-driven (launch releases every orphaned claim; a
# killed step releases its own), so the lease expiry is only a backstop for a crash that never relaunches.
CLAIM_TTL = 3600


def _sofa_meta(row):
    metadata = row.get("metadata") if isinstance(row, dict) else None
    sofa = metadata.get("sofa") if isinstance(metadata, dict) else None
    return sofa if isinstance(sofa, dict) else {}


# A stamp the parser rejects is read on every ready scan, so reporting it on each read would flood the
# activity log: one record per item and stamp, bounded so a store of broken stamps cannot grow it.
_REPORTED_STAMPS: set = set()
_REPORTED_STAMPS_CAP = 256


def _report_unreadable(row, stamp):
    """Name one rejected ``retry_due`` through the activity log, once per item and stamp."""
    issue = row.get("id") if isinstance(row, dict) else None
    key = (issue, stamp)
    if key in _REPORTED_STAMPS:
        return
    if len(_REPORTED_STAMPS) >= _REPORTED_STAMPS_CAP:
        _REPORTED_STAMPS.clear()
    _REPORTED_STAMPS.add(key)
    from .activity import activity
    activity("retry_due.unreadable", issue=issue, stamp=stamp[:64])


def retry_due(row):
    """When an item's durable backoff ends, or None when it carries no stamp.

    ``metadata.sofa.retry_due`` is stored state, so a restarted controller — which builds a fresh Store over
    the same workspace — keeps the backoff instead of resetting it and claiming an item early. A stamp that
    cannot be parsed is not evidence of a backoff: read it as none and name it once, because failing closed
    would leave a hand-edited or truncated item unclaimable forever with nothing saying why.
    """
    stamp = _sofa_meta(row).get("retry_due")
    if not isinstance(stamp, str) or not stamp:
        return None
    text = stamp[:-1] + "+00:00" if stamp.endswith("Z") else stamp
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        _report_unreadable(row, stamp)
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def backing_off(row, now):
    """Whether a stored retry_due still lies ahead of `now`; a missing or elapsed stamp is claimable."""
    due = retry_due(row)
    return due is not None and due > now


def issue_parent(row):
    """The issue a task belongs to, or the row's own id for a top-level issue.

    Planned tasks carry their parent in metadata; Store.create(parent=...) writes a child-of edge; planning's
    child_task writes a parent-child edge. All three mean the same thing to the queue's completion preference.
    """
    sofa = _sofa_meta(row)
    if isinstance(sofa.get("parent"), str) and sofa["parent"]:
        return sofa["parent"]
    metadata = row.get("metadata") if isinstance(row, dict) else None
    if isinstance(metadata, dict) and isinstance(metadata.get("parent"), str) and metadata["parent"]:
        return metadata["parent"]
    for edge in (row.get("links") or []) if isinstance(row, dict) else ():
        if isinstance(edge, dict) and edge.get("type") in ("child-of", "parent-child"):
            target = edge.get("target")
            if isinstance(target, str) and target:
                return target
    return row.get("id")


IMPLEMENTED_STEPS = frozenset({"check-build", "verify-done", "verify-quality", "review-prepare",
                               "adversarial-review", "merge", "merge-conflict", "closed",
                               "closed-successful"})


def task_implemented(row):
    """Whether a child task has been implemented (an implementation commit exists) or completed."""
    if not isinstance(row, dict):
        return False
    if row.get("status") == "closed":
        return True
    sofa = _sofa_meta(row)
    if sofa.get("next_step") in IMPLEMENTED_STEPS:
        return True
    impl = sofa.get("impl")
    return isinstance(impl, dict) and bool(impl.get("implement_head"))


def started_issues(records):
    """Issue ids that have at least one implemented or completed child task."""
    started = set()
    for row in records or ():
        parent = issue_parent(row)
        if parent != row.get("id") and task_implemented(row):
            started.add(parent)
    return started


PARKED_LABEL = "sofa:q-failed-work"
HELD_LABEL = "sofa:needs-inspection"
STALL_STATES = ("parked", "held")


def is_parked(row):
    """The one parked predicate: open work that failed and waits for an operator.

    report.build's failed-work count and the stalled-dependent attribution both read this, so the two can never
    name different items parked. A closed row is never parked: a directly closed item can keep stale
    `next_step=parked` metadata, and counting it would report closed work as waiting.
    """
    if not isinstance(row, dict) or row.get("status") == "closed":
        return False
    return PARKED_LABEL in (row.get("labels") or ()) or _sofa_meta(row).get("next_step") == "parked"


def is_held(row):
    """Open work a person must inspect before it may be claimed."""
    if not isinstance(row, dict) or row.get("status") == "closed":
        return False
    return HELD_LABEL in (row.get("labels") or ())


def prerequisite_state(row):
    """The state a `blocks` prerequisite presents to its dependents: parked, held, closed or open."""
    if not isinstance(row, dict) or row.get("status") == "closed":
        return "closed"
    if is_parked(row):
        return "parked"
    if is_held(row):
        return "held"
    return "open"


def stalled_dependents(records):
    """Ready-queue dependents that wait with nothing actionable left: every outstanding `blocks` prerequisite is
    parked or held.

    `_ready` is right to keep withholding such a dependent - a parked task is not done - but the queue then shows
    it as merely blocked and the operator cannot see which failed item holds it. One entry per dependent, naming
    one prerequisite (the lowest id) so the report is deterministic; a dependent that still has an open, unheld
    prerequisite is not stalled.
    """
    rows = [r for r in records or () if isinstance(r, dict) and r.get("id")]
    by_id = {r["id"]: r for r in rows}
    stalled = []
    for row in rows:
        if row.get("status") != "open" or row.get("assignee"):
            continue
        if "sofa:q-ready-for-implementation" not in (row.get("labels") or ()):
            continue
        outstanding = []
        for edge in row.get("links") or ():
            if not isinstance(edge, dict) or edge.get("type") != "blocks":
                continue
            target = edge.get("target")
            prerequisite = by_id.get(target)
            state = prerequisite_state(prerequisite)
            if state != "closed":
                outstanding.append((state, str(target), prerequisite))
        if not outstanding or any(state not in STALL_STATES for state, _, _ in outstanding):
            continue
        outstanding.sort(key=lambda entry: entry[1])
        state, target, prerequisite = outstanding[0]
        reason = "held"
        if state == "parked":
            recorded = " ".join(str(_sofa_meta(prerequisite).get("park_reason") or "").split())
            reason = recorded or "parked without a recorded reason"
        stalled.append({"dependent": row["id"], "prerequisite": target, "state": state, "reason": reason})
    return sorted(stalled, key=lambda entry: (entry["dependent"], entry["prerequisite"]))


def _shape(record):
    """Present a tracker record in the shape the workflow code reads: ottoman stores the body as `body`
    and the timestamp as `created`, while the workflow reads `description` and `created_at`."""
    if not isinstance(record, dict):
        return record
    shaped = record
    if "description" not in shaped and "body" in shaped:
        shaped = {**shaped, "description": shaped["body"]}
    if "created_at" not in shaped and "created" in shaped:
        shaped = {**shaped, "created_at": shaped["created"]}
    # The tracker keeps the close timestamp under `closed.at`; the workflow reads a flat `closed_at`. A
    # closed item without it (or a closed_at that is None) makes the dedupe pool projection raise KeyError. The
    # close reason is presented the same way, as `close_reason` (the field the work-item schema names), so it has
    # one home — the close event — and no caller keeps a second copy in metadata.
    if "closed_at" not in shaped or "close_reason" not in shaped:
        closed = shaped.get("closed")
        shaped = {**shaped,
                  "closed_at": shaped.get("closed_at", closed.get("at") if isinstance(closed, dict) else None),
                  "close_reason": shaped.get("close_reason",
                                            closed.get("reason") if isinstance(closed, dict) else None)}
    return shaped


def _closed_at(value):
    """Refuse a closed_at the readers could not parse, before it reaches the tracker.

    The dedupe pool projection (planning._fresh_closed) and the tracker search both parse this field
    defensively, and a stored unparseable value is still wrong data: the write boundary names it here
    instead of coercing it, so no caller has to guess whether a None, naive or malformed stamp means
    "open" or "closed". A valid aware stamp is returned unchanged and persisted verbatim.
    """
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
        if parsed is not None and parsed.tzinfo is not None:
            return value
    raise Refused(f"closed_at must be an ISO-8601 timestamp with a timezone, got {value!r}")


class Store:
    """A ``Tracker`` presented in the shape the sofa workflow code expects."""

    def __init__(self, *args, **kwargs):
        workspace = kwargs.pop("workspace", None)
        if workspace is None:
            if len(args) == 1:
                workspace = args[0]
            elif len(args) >= 3:
                workspace = args[2]
            else:
                raise ValueError("Store needs a workspace")
        self.workspace = Path(workspace)
        self.repo = self.workspace
        self.tracker = Tracker(self.workspace / ".sofa")

    # --- issues --------------------------------------------------------------------------
    def issue(self, issue_id):
        return _shape(self.tracker.get(issue_id))

    def create(self, **fields):
        labels = fields.pop("labels", []) or []
        metadata = fields.pop("metadata", None)
        title = fields.pop("title", "")
        body = fields.pop("description", fields.pop("body", ""))
        type_ = fields.pop("issue_type", fields.pop("type", "chore"))
        priority = fields.pop("priority", 2)
        external_ref = fields.pop("external_ref", None)
        parent = fields.pop("parent", None)
        id_ = fields.pop("id", None)
        links = [{"type": d["type"], "target": d["target_id"]} for d in fields.pop("dependencies", []) or []]
        record = self.tracker.create(title=title, body=body, type=type_, labels=labels, metadata=metadata,
                                     priority=priority, external_ref=external_ref, id=id_, links=links, **fields)
        if parent:
            self.tracker.link(record["id"], parent, "child-of")
        return _shape(record)

    def update(self, item, *, metadata=None, add=(), remove=(), guard=None, set=None, priority=None):
        # The write boundary, checked before the tracker writes: a closed_at the readers could not parse raises
        # diwan.Refused naming the field and repr(value), is never coerced, and leaves the stored value
        # untouched. Unconditional, because the criteria name this path and nothing else: a valid aware stamp
        # passes _closed_at unchanged and is persisted verbatim, so an import or restore of a valid record needs
        # no exemption here, and a recorded corruption already on disk stays readable through the tolerant
        # readers (planning._fresh_closed, the tracker search) instead of being written back through this seam.
        if set and "closed_at" in set:
            _closed_at(set["closed_at"])
        if priority is not None:
            set = {**(set or {}), "priority": priority}
        result = _shape(self.tracker.update(item, set=set, add_labels=list(add), remove_labels=list(remove),
                                           metadata=metadata, guard=guard))
        if set and "body" in set:
            # A body edit changes the item's source identity: intake compares the stored body's digest to
            # source.entry_sha256 and refuses a changed item with "claim or source changed", so refresh the digest
            # here or an edited item can never be dispatched. Re-read the shaped body, since the tracker trims it.
            source = ((result.get("metadata") or {}).get("sofa") or {}).get("source")
            digest = hashlib.sha256((result.get("description") or "").encode()).hexdigest()
            if isinstance(source, dict) and source.get("entry_sha256") != digest:
                data = result["metadata"]
                data["sofa"]["source"] = {**source, "entry_sha256": digest}
                result = _shape(self.tracker.update(item, metadata=data))
        return result

    def reopen(self, item, actor=None):
        """Reopen a closed item through the tracker's own transition event."""
        return _shape(self.tracker.reopen(item, actor))

    def close(self, item, reason=None):
        # Unwind a waiting decision first, so a closed waiter never leaves its native gate open. The unwind does
        # not take the writer flock -- flock is not re-entrant, and this method is reached from inside
        # `writer(store)` (planning closes a task there) as well as from callers holding nothing (promote,
        # delivery, alarm, recovery) -- so the caller's lock state does not matter here. It serializes decision
        # record writes on `.sofa/decisions.lock` instead, the lock `decide`/`tick` take, so a concurrent decision
        # is never overwritten by a close.
        from .decisions import supersede_decision
        supersede_decision(self, item, reason=reason)
        return _shape(self.tracker.close(item, reason))

    def append_notes(self, item, text):
        current = self.tracker.get(item).get("notes") or ""
        notes = (current + "\n" + text).strip("\n") if current else text
        return _shape(self.tracker.update(item, set={"notes": notes}))

    def list(self, *, labels=(), label_any=(), exclude=(), status=None, type=None, assignee=None):
        return [_shape(r) for r in self.tracker.list(labels=labels, label_any=label_any, exclude_labels=exclude,
                                                     status=status, type=type, assignee=assignee)]

    def link(self, dependent, prerequisite, kind):
        return self.tracker.link(dependent, prerequisite, kind)

    def unlink(self, dependent, prerequisite, kind):
        return self.tracker.unlink(dependent, prerequisite, kind)

    def links(self, item):
        return self.tracker.links(item)

    def removal_available(self):
        return True

    # --- ready / claims ------------------------------------------------------------------
    def ready(self, *, labels=(), exclude=(), type=None, limit=None, step=None):
        rows = self._ready(labels=labels, exclude=exclude, type=type, step=step)
        return rows[:limit] if limit else rows

    def claim_ready(self, actor, *, labels=(), exclude=(), type=None, priority=None, step=None):
        return self._claim_first(actor, self._ready(labels=labels, exclude=exclude, type=type, step=step),
                                 priority)

    def claim_ready_from(self, records, actor, *, labels=(), exclude=(), type=None, priority=None, step=None):
        """Claim the first ready row from preloaded records, in the same order as `_ready`."""
        rows = self.ready_from(records, labels=labels, exclude=exclude, type=type)
        return self._claim_first(actor, self._order(rows, step, records), priority)

    def ready_ordered(self, records, *, labels=(), exclude=(), type=None, step=None):
        """The ready rows for one selector, in the order `claim_ready_from` would claim them.

        A list that answers "what would run next" must not disagree with the claim after `_order` changes,
        so it sorts with the claim key here instead of keeping a second copy of the key in the caller.
        """
        return self._order(self.ready_from(records, labels=labels, exclude=exclude, type=type), step, records)

    def claim_next(self, actor, queue):
        return self._claim_first(actor, self._ready(labels=["sofa:q-" + queue]), None)

    def step_ready(self, queue, *, actor=None, priority=None, step=None):
        labels = ["sofa:q-" + queue]
        exclude = []
        if step:
            labels.append("sofa:next-" + step)
        else:
            exclude = ["sofa:step-pending"]
        rows = self._ready(labels=labels, exclude=exclude, step=step)
        if actor is None:
            return rows
        return self._claim_first(actor, rows, priority)

    def release(self, item, actor):
        return self.tracker.update(item, set={"status": "open", "assignee": None, "lease": None},
                                   guard={"assignee": actor, "status": "in_progress"})

    def _ready(self, *, labels=(), exclude=(), type=None, step=None):
        records = self.records()
        rows = self.ready_from(records, labels=labels, exclude=exclude, type=type)
        return self._order([_shape(r) for r in rows], step, records)

    @staticmethod
    def _order(rows, step=None, records=None):
        """Priority first, then prefer completing an already-started issue, then age, then attempts.

        Priority remains the model's routing judgement. Among tasks of the same priority, an issue that already
        has at least one implemented or completed task ranks ahead of a new issue, so its remaining tasks are
        finished before another issue of that priority starts. Age (oldest first) orders each band, and the
        step-scoped retry/deferral count only breaks an exact age tie.

        `records` is the full store snapshot used to see siblings that are not in the ready slice; without it
        only the ready rows themselves can say whether their issue has started.
        """
        started = started_issues(records if records is not None else rows)

        def priority(row):
            try:
                return int(row.get("priority", 2))
            except (TypeError, ValueError):
                return 2

        def age(row):
            return str(row.get("created") or row.get("created_at") or "")

        def attempts(row):
            count = 0
            prefixes = (f"sofa:deferred:{step}:", f"sofa:retry:{step}:") if step else ()
            for label in row.get("labels") or []:
                if not isinstance(label, str):
                    continue
                if step:
                    prefix = next((p for p in prefixes if label.startswith(p)), None)
                    if not prefix:
                        continue
                    tail = label[len(prefix):]
                else:
                    if not label.startswith(("sofa:deferred:", "sofa:retry:")):
                        continue
                    tail = label.rsplit(":", 1)[-1]
                if tail.isdigit():
                    count = max(count, int(tail))
            return count

        return sorted(rows, key=lambda r: (priority(r),
                                           0 if issue_parent(r) in started else 1,
                                           age(r), attempts(r), r.get("id", "")))

    def records(self):
        """Every raw store record, read once. A caller that counts many selectors (status health) reads this
        once and filters with `ready_from`, instead of one full scan per selector - 33 scans took 3+ minutes."""
        return list(self.tracker.list())

    def ready_from(self, records, *, labels=(), exclude=(), type=None):
        """The ready rows for one selector, from preloaded `records`: the same filter as `_ready` (open,
        unassigned, the required labels, no excluded label, no open `blocks` prerequisite, and no stored backoff
        whose ``retry_due`` is still ahead)."""
        wanted, excluded = set(labels), set(exclude)
        now = datetime.now(timezone.utc)
        by_id = {r["id"]: r for r in records}
        candidates = [r for r in records
                      if r.get("status") == "open" and not r.get("assignee")
                      and (type is None or r.get("type") == type)
                      and wanted <= set(r.get("labels") or []) and not (excluded & set(r.get("labels") or []))
                      and not backing_off(r, now)]
        return [r for r in candidates if all(
            edge.get("type") != "blocks"
            or by_id.get(edge["target"], {"status": "closed"}).get("status") == "closed"
            for edge in (r.get("links") or []))]

    def _claim_first(self, actor, rows, priority):
        # Claim the specific row the caller selected. Filtering the claim by the row's labels alone would let the
        # tracker re-select by label and claim a different, excluded record that happens to sort first.
        for row in rows:
            try:
                claimed = self.tracker.claim(actor, ttl=CLAIM_TTL, attribute={"id": row["id"]})
            except IssueError:
                continue
            if claimed is not None:
                return _shape(claimed)
            # The row was claimed or changed since the snapshot/ready query; try the next candidate.
        return None

    # --- gates ---------------------------------------------------------------------------
    def manual_gate(self, waiter, question):
        # A gate is a prerequisite of its waiter: the waiter carries the `blocks` link to the gate, so the ready
        # query and every reader of an item's blocks edges sees the gate block the waiter until it resolves. The
        # reverse direction (gate -> waiter) leaves the graph silently unblocked and no reader can find the gate.
        gate = self.tracker.create(title=question, type="gate")
        self.tracker.link(waiter, gate["id"], "blocks")
        return _shape(gate)

    def gates_for(self, target):
        wanted = {edge["target"] for edge in self.tracker.links(target) if edge.get("type") == "blocks"}
        return [_shape(gate) for gate in self.tracker.list(type="gate") if gate["id"] in wanted]

    def resolve_gate(self, gate_id, reason=None):
        return _shape(self.tracker.close(gate_id, reason))

    def history(self, item):
        """The item's event log (created/claimed/updated/closed/open/linked), oldest first. Read by the
        reversed-action guard, which needs the sequence, not just the current state."""
        return list(self.tracker.history(item))

    # --- memory --------------------------------------------------------------------------
    def remember(self, key, text, task, step_run):
        self.tracker.memory_put(key, text, source=[task])
        return self.recall(key)

    def recall(self, key):
        note = self.tracker.memory_get(key)
        return {"text": note["text"], "source_task": (note.get("source") or [None])[0],
                "source_step_run": None}

    def memory(self, key):
        """One note as {key, text, links, source}, or None. `links` are the peer keys, so the graph is walkable."""
        try:
            note = self.tracker.memory_get(key)
        except StoreError:
            return None
        return {"key": note["key"], "text": note["text"],
                "links": list(note.get("links") or []), "source": list(note.get("source") or [])}

    def memory_keys(self):
        return [note["key"] for note in self.tracker.memory_search()]

    def memory_linked(self, link):
        """The notes whose graph links name `link` (the outgoing edges' reverse)."""
        return [{"key": note["key"], "text": note["text"], "links": list(note.get("links") or [])}
                for note in self.tracker.memory_search(link=link)]

    def memory_put(self, key, text, *, source=(), links=()):
        return self.tracker.memory_put(key, text, source=source, links=links)

    def forget_memory(self, key):
        """Remove one memory note explicitly; file-observation cleanup keeps its note file."""
        return self.tracker.memory_delete(key)

    # --- step projection -----------------------------------------------------------------
    def project_step(self, item, run, actor, trace, pin, output):
        if pin["step"] != "separate-defects" or pin.get("policy"):
            from .planning import project
            return project(self, item, run, actor, trace, pin, output)
        record = self.tracker.get(item)
        meta = record["metadata"].setdefault("sofa", {})
        if trace in meta.get("step_runs", []):
            return None
        meta.update(step_runs=[*meta.get("step_runs", []), trace], last_step_run=run,
                    process_version=pin["version"], workspace=pin["workspace"],
                    next_step=("human-gate" if output["disposition"] == "clarification-needed"
                               else pin["next"]),
                    work_class=output["work_class"], disposition=output["disposition"])
        return _shape(self.tracker.update(item, set={"status": "open", "assignee": None, "lease": None},
                                          add_labels=["sofa:step-pending", "sofa:next-" + meta["next_step"]],
                                          metadata={"sofa": meta}, guard={"assignee": actor}))
