"""Which tasks a workflow could run now, listed without writing to the store.

`sofa list` answers "what would run next" from the controller's own eligibility
query, so the list cannot disagree with what the scheduler would claim. Titles
come from reporters, so each one is flattened before it reaches a terminal.
"""

import os
import re

from ottoman import IssueError
from .storage import issue_parent, started_issues

CHILD_OF = "child-of"
CONTROLS = re.compile(r"[\r\n\t]")


def _flatten(text):
    """A title is reporter-supplied; one task must stay one terminal line."""
    return CONTROLS.sub(" ", "" if text is None else str(text))


def _priority(task):
    """A row's sort priority: an integer, or 2 (the store's own default) when the record carries none."""
    try:
        return int(task.get("priority", 2))
    except (TypeError, ValueError):
        return 2


def _edges(store, task):
    """A task's links. A list record may omit them, so fall back to the tracker's own edge list."""
    edges = task.get("links")
    if not edges:
        try:
            edges = store.links(task["id"])
        except IssueError:
            edges = []
    return edges or []


def _target(edge):
    """A link's far end is `target` on a stored edge; a caller's input names it `target_id`."""
    return edge.get("target") or edge.get("target_id")


def _parent(store, task):
    """The issue a task hangs off: its child-of link, its recorded parent, else the task itself.

    The child-of edge is what ``Store.create(parent=...)`` writes and what the C2 guard proof mutates:
    ignoring it makes the rendered line name the task where its issue belongs.
    """
    for edge in _edges(store, task):
        if edge.get("type") == CHILD_OF and _target(edge):
            return _target(edge)
    metadata = task.get("metadata")
    if isinstance(metadata, dict):
        sofa = metadata.get("sofa")
        recorded = [sofa.get("parent") if isinstance(sofa, dict) else None, metadata.get("parent")]
        for candidate in recorded:
            if isinstance(candidate, str) and candidate:
                return candidate
    return task["id"]


BLOCKS = "blocks"


def _dependent_index(store, records):
    """Open dependents per blocked task, indexed once per build.

    Built once per build rather than once per row: the count is a property of the whole record
    set, and rescanning it for every row makes the list quadratic. A closed dependent no longer
    holds its target, so it is not counted.
    """
    index = {}
    for record in records:
        if record.get("status") != "open":
            continue
        for edge in _edges(store, record):
            if edge.get("type") == BLOCKS:
                target = _target(edge)
                if target:
                    index[target] = index.get(target, 0) + 1
    return index


def _dependents(index, task_id):
    """How many open tasks block on task_id, read from build's by-target index."""
    return index.get(task_id, 0)


def _row(store, task, name, dependents, started=None):
    """One row for the list: the rendered columns plus the type and open-dependent count.

    The type falls back to the parent issue's type because a task raised from an issue often
    carries none of its own. `started` is passed by build so the started-issue set is computed
    once per build; a row built on its own falls back to the store's records.
    """
    if started is None:
        started = started_issues(store.records())
    parent = _parent(store, task)
    try:
        issue = store.issue(parent)
    except IssueError:
        issue = task
    return {
        "id": task["id"],
        "title": task.get("title") or "",
        "issue_id": issue.get("id") or parent,
        "issue_title": issue.get("title") or "",
        "step": name,
        "type": task.get("type") or issue.get("type") or "",
        "priority": _priority(task),
        "dependents": dependents,
        "completion": 0 if issue_parent(task) in started else 1,
        "created": str(task.get("created") or task.get("created_at") or ""),
    }


def build(store, steps, count=10):
    """Rows for the tasks each step could claim, ordered by priority, issue completion, age, step then id.

    Tasks belonging to an issue that already has an implemented or completed task come before new issues of the
    same priority, so the scheduler finishes what it started. The workflow's step order breaks remaining ties. A
    positive count caps the list; zero means every row. Each row also carries the issue type and
    the count of open tasks blocking on it, both built from one pass over the records.
    """
    from .controller import ready

    records = store.records()
    started = started_issues(records)
    blocked = _dependent_index(store, records)
    order = {name: position for position, name in enumerate(steps)}
    rows = []
    for name in steps:
        for task in ready(store.repo, os.environ, steps, name):
            blocking = _dependents(blocked, task["id"])
            rows.append(_row(store, task, name, blocking, started))
    rows.sort(key=lambda row: (row["priority"], row["completion"], row["created"], order[row["step"]],
                               row["id"]))
    return rows[:count] if count > 0 else rows


def _selector_labels(labels):
    """One selector's label group as the flat tuple `Store.ready_from` compares against rows.

    ``controller.step_selector`` names a step's queue labels as a group; a caller that already
    passes flat labels keeps them, so both shapes reach the same filter instead of matching nothing.
    """
    flat = []
    for label in labels or ():
        if isinstance(label, (list, tuple)):
            flat.extend(label)
        else:
            flat.append(label)
    return tuple(flat)


def build_queue(store, steps, count=0):
    """Rows in the order the controller would claim them: step order first, then the claim key.

    `sofa list` and the scheduler must not disagree, so the records are read once, each step asks
    `Store.ready_ordered` for its ready rows with the same key `claim_ready_from` uses, and the rows are
    appended in `steps` order with no global re-sort: a higher-priority task of a later step does not
    jump ahead of the first step's queue. A positive count caps the list after that ordering.
    """
    from .controller import step_selector

    records = store.records()
    dependents = _dependent_index(store, records)
    started = started_issues(records)
    rows = []
    for name in steps:
        labels, excluded, type_ = step_selector(steps, name)
        for task in store.ready_ordered(records, labels=_selector_labels(labels), exclude=excluded,
                                        type=type_, step=name):
            rows.append(_row(store, task, name, _dependents(dependents, task["id"]), started))
    return rows[:count] if count > 0 else rows


def render(rows):
    """One line per task: '<task id> <task title> for <issue id> <issue title>: <step>'."""
    return "".join(
        "{id} {title} for {issue_id} {issue_title}: {step}\n".format(
            id=row["id"], title=_flatten(row.get("title")), issue_id=row["issue_id"],
            issue_title=_flatten(row.get("issue_title")), step=row["step"])
        for row in rows)


COLUMNS = ("taskid", "title", "priority", "type", "next step", "dependents")
RIGHT = (2, 5)


def _table(headers, rows, *, right=()):
    """Fixed-width lines: header, a rule of dashes, then one line per row.

    A local copy of the report's table, not an import of its private helper: the list
    and the report drift independently, and `rendered` cells already carry no control
    character. Columns are two spaces apart and the named ones right-aligned, so a
    caller can print the result without adding a newline of its own.
    """
    widths = [len(header) for header in headers]
    for cells in rows:
        for position, cell in enumerate(cells):
            if len(cell) > widths[position]:
                widths[position] = len(cell)

    def line(cells):
        parts = []
        for position, cell in enumerate(cells):
            pad = " " * (widths[position] - len(cell))
            parts.append(pad + cell if position in right else cell + pad)
        return "  ".join(parts)

    lines = [line(headers), line(["-" * width for width in widths])]
    lines.extend(line(cells) for cells in rows)
    return "\n".join(lines) + "\n"


def render_table(rows):
    """Six-column table of the claimable tasks, one terminal line per task.

    Titles and every other reporter-supplied cell go through `_flatten` first, so a
    CR, LF or TAB inside one cannot split a row or move the cursor. With no rows the
    header and its dashes still print, so an empty queue reads as empty rather than
    as a failure.
    """
    body = [
        (
            _flatten(row.get("id")),
            _flatten(row.get("title")),
            str(_priority(row)),
            _flatten(row.get("type")),
            _flatten(row.get("step")),
            _flatten(row.get("dependents", 0)),
        )
        for row in rows
    ]
    return _table(COLUMNS, body, right=RIGHT)
