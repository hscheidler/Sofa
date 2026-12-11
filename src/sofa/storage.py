"""The sofa store seam.

The sofa layer talks to ``ottoman.Tracker`` through this adapter, which keeps the operation
shapes the workflow code already uses (labels as queues, ``metadata.sofa``, ``ready`` / ``gate``
helpers). It replaces the removed Beads client. The goal is to shrink this file over time —
new code should call ``Tracker`` directly — but every ``native(...)`` and ``Beads`` call site
resolves through here for now.
"""

import json
import time
from pathlib import Path

from ottoman import IssueError, Tracker, merge_metadata

BeadsError = IssueError
ACTOR = "sofa"


def node(*args, **kwargs):
    """A no-op placeholder for removed Beads-only infrastructure (serve/dolt/sql/config)."""
    return None


def _split_flags(argv):
    positionals, flags = [], {}
    index = 0
    while index < len(argv):
        token = argv[index]
        if token.startswith("--") and len(token) > 2:
            key = token[2:]
            if index + 1 < len(argv) and not argv[index + 1].startswith("--"):
                flags.setdefault(key, []).append(argv[index + 1])
                index += 2
            else:
                flags.setdefault(key, []).append(True)
                index += 1
        else:
            positionals.append(token)
            index += 1
    return positionals, flags


def _first(flags, key, default=None):
    values = flags.get(key)
    return values[0] if values else default


class Beads:
    """A ``Tracker`` presented in the shape the sofa workflow code expects."""

    def __init__(self, *args, **kwargs):
        workspace = kwargs.pop("workspace", None)
        if workspace is None:
            if len(args) == 1:
                workspace = args[0]
            elif len(args) >= 3:
                workspace = args[2]
            else:
                raise ValueError("Beads needs a workspace")
        self.workspace = Path(workspace)
        self.repo = self.workspace
        self.tracker = Tracker(self.workspace / ".sofa")

    # --- the store interface used directly ------------------------------------------------
    def issue(self, issue_id):
        return self.tracker.get(issue_id)

    def create(self, **fields):
        labels = fields.pop("labels", []) or []
        metadata = fields.pop("metadata", None)
        title = fields.pop("title", "")
        body = fields.pop("description", fields.pop("body", ""))
        type_ = fields.pop("issue_type", fields.pop("type", "chore"))
        priority = fields.pop("priority", 2)
        external_ref = fields.pop("external_ref", None)
        parent = fields.pop("parent", None)
        record = self.tracker.create(title=title, body=body, type=type_, labels=labels,
                                     metadata=metadata, priority=priority, external_ref=external_ref)
        if parent:
            self.tracker.link(record["id"], parent, "child-of")
        return record

    def link(self, dependent, prerequisite, kind):
        return self.tracker.link(dependent, prerequisite, kind)

    def unlink(self, dependent, prerequisite, kind):
        return self.tracker.unlink(dependent, prerequisite, kind)

    def removal_available(self):
        return True

    def claim_next(self, actor, queue):
        rows = self._ready(labels=["sofa:q-" + queue])
        return self._claim_first(actor, rows, None)

    def step_ready(self, queue, *, actor=None, priority=None, step=None):
        labels = ["sofa:q-" + queue]
        exclude = []
        if step:
            labels.append("sofa:next-" + step)
        else:
            exclude = ["sofa:step-pending"]
        rows = self._ready(labels=labels, exclude=exclude)
        if actor is None:
            return rows
        return self._claim_first(actor, rows, priority)

    def release(self, item, actor):
        return self.tracker.update(item, set={"status": "open", "assignee": None, "lease": None},
                                   guard={"assignee": actor, "status": "in_progress"})

    def manual_gate(self, waiter, question):
        gate = self.tracker.create(title=question, type="gate")
        self.tracker.link(gate["id"], waiter, "blocks")
        return gate

    def remember(self, key, text, task, step_run):
        self.tracker.memory_put(key, text, source=[task])
        return self.recall(key)

    def recall(self, key):
        note = self.tracker.memory_get(key)
        return {"text": note["text"], "source_task": (note.get("source") or [None])[0],
                "source_step_run": None}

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
        return self.tracker.update(item, set={"status": "open", "assignee": None, "lease": None},
                                   add_labels=["sofa:step-pending", "sofa:next-" + meta["next_step"]],
                                   metadata={"sofa": meta}, guard={"assignee": actor})

    # --- ready / claim -------------------------------------------------------------------
    def _ready(self, *, labels=(), label_any=(), exclude=(), type=None):
        rows = self.tracker.list(labels=labels, label_any=label_any, exclude_labels=exclude,
                                 status="open", unassigned=True, type=type)
        return sorted(rows, key=lambda r: (r.get("priority", 2), r.get("created", "")))

    def _claim_first(self, actor, rows, priority):
        for row in rows:
            try:
                return self.tracker.claim(actor, ttl=3600, labels=row.get("labels") or [])
            except IssueError:
                continue
        return None

    # --- the native(...) escape hatch ----------------------------------------------------
    def native(self, *argv):
        command, rest = argv[0], list(argv[1:])
        positionals, flags = _split_flags(rest)
        if command == "list":
            rows = self.tracker.list(labels=flags.get("label", []),
                                     status=_first(flags, "status"), type=_first(flags, "type"))
            return json.dumps(rows)
        if command == "ready":
            rows = self._ready(labels=_labels(flags, "label"),
                               label_any=_any_labels(flags),
                               exclude=_labels(flags, "exclude-label"),
                               type=_first(flags, "type"))
            if "claim" in flags and _first(flags, "actor"):
                claimed = self._claim_first(_first(flags, "actor"), rows, _first(flags, "priority"))
                return json.dumps(claimed)
            limit = _first(flags, "limit")
            if limit is not None and limit.isdigit() and int(limit) > 0:
                rows = rows[:int(limit)]
            return json.dumps(rows)
        if command == "update":
            return json.dumps(self._update(positionals[0], flags))
        if command == "close":
            return json.dumps(self.tracker.close(positionals[0], _first(flags, "reason")))
        if command == "gate":
            return json.dumps(self._gate(positionals, flags, rest))
        if command == "remember":
            key = _first(flags, "key")
            text = positionals[-1] if positionals else ""
            self.tracker.memory_put(key, text)
            return json.dumps(self.recall(key))
        raise BeadsError(f"unsupported native command: {command}")

    def _update(self, item, flags):
        guard, setting = {}, {}
        if "if-status" in flags:
            guard["status"] = _first(flags, "if-status")
        if "if-assignee" in flags:
            guard["assignee"] = _first(flags, "if-assignee") or None
        for key in ("status", "assignee", "priority"):
            if key in flags:
                setting[key] = _first(flags, key) or None
        metadata = json.loads(_first(flags, "metadata")) if "metadata" in flags else None
        return self.tracker.update(item, set=setting, add_labels=flags.get("add-label", []),
                                   remove_labels=flags.get("remove-label", []),
                                   metadata=metadata, guard=guard or None)

    def _gate(self, positionals, flags, rest):
        sub = positionals[0] if positionals else None
        if sub == "create":
            gate = self.tracker.create(title=_first(flags, "title") or "gate", type="gate")
            waiter = _first(flags, "blocks")
            if waiter:
                self.tracker.link(gate["id"], waiter, "blocks")
            return gate
        if sub == "list":
            target = positionals[1] if len(positionals) > 1 else None
            return [g for g in self.tracker.list(type="gate")
                    if target is None or {"type": "blocks", "target": target} in (g.get("links") or [])]
        if sub == "resolve":
            return self.tracker.close(positionals[1], _first(flags, "reason"))
        raise BeadsError(f"unsupported gate command: {sub}")


def _any_labels(flags):
    values = flags.get("label-any", [])
    return [part for value in values for part in value.split(",") if part]


def _labels(flags, key):
    return [part for value in flags.get(key, []) for part in value.split(",") if part]
