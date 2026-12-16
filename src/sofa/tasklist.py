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


def build(store, steps, count=10):
    """Rows for the tasks each step could claim, ordered by priority, issue completion, age, step then id.

    Tasks belonging to an issue that already has an implemented or completed task come before new issues of the
    same priority, so the scheduler finishes what it started. The workflow's step order breaks remaining ties. A
    positive count caps the list; zero means every row.
    """
    from .controller import ready

    started = started_issues(store.records())
    order = {name: position for position, name in enumerate(steps)}
    rows = []
    for name in steps:
        for task in ready(store.repo, os.environ, steps, name):
            parent = _parent(store, task)
            try:
                issue = store.issue(parent)
            except IssueError:
                issue = task
            rows.append({
                "id": task["id"],
                "title": task.get("title") or "",
                "issue_id": issue.get("id") or parent,
                "issue_title": issue.get("title") or "",
                "step": name,
                "priority": _priority(task),
                "completion": 0 if issue_parent(task) in started else 1,
                "created": str(task.get("created") or task.get("created_at") or ""),
            })
    rows.sort(key=lambda row: (row["priority"], row["completion"], row["created"], order[row["step"]],
                               row["id"]))
    return rows[:count] if count > 0 else rows


def render(rows):
    """One line per task: '<task id> <task title> for <issue id> <issue title>: <step>'."""
    return "".join(
        "{id} {title} for {issue_id} {issue_title}: {step}\n".format(
            id=row["id"], title=_flatten(row.get("title")), issue_id=row["issue_id"],
            issue_title=_flatten(row.get("issue_title")), step=row["step"])
        for row in rows)
