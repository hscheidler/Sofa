"""Read-only dashboard data for the Sofa project.

``build`` reads the issues once through ``store.list()`` and groups them:

- queue: the ``sofa:q-<name>`` label (src/sofa/storage.py:88)
- step: the ``sofa:next-<step>`` label, else ``sofa:step-pending``
  (src/sofa/storage.py:94-96), else the ``sofa.next_step`` metadata key

An issue is counted at most once per group. The module never writes, never
opens a network connection and never mutates the store; ``render`` prints the
data through the project's markdown table helper (``sofa.report._table``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from sofa import controller, report

QUEUE_PREFIX = "sofa:q-"
NEXT_PREFIX = "sofa:next-"
STEP_PENDING_LABEL = "sofa:step-pending"
PENDING_STEP = "step-pending"
NEXT_STEP_KEY = "sofa.next_step"
RETRY_LABEL = "sofa:retry"
RECENT_LIMIT = 5
CONTROLLER_STOPPED = "controller stopped"
CONTROLLER_RUNNING = "controller running"
CONTROLLER_UNREACHABLE = "controller unreachable"


def _labels(issue: Any) -> list[str]:
    """Return the issue's labels as strings; empty when it has none."""
    return [str(label) for label in getattr(issue, "labels", None) or []]


def _metadata(issue: Any) -> Mapping[str, Any]:
    """Return the issue's metadata; empty when it is not a mapping."""
    metadata = getattr(issue, "metadata", None)
    if isinstance(metadata, Mapping):
        return metadata
    return {}


def _queue_of(labels: Sequence[str]) -> str | None:
    """Return the queue named by ``sofa:q-<name>``, if the issue has one."""
    for label in labels:
        if label.startswith(QUEUE_PREFIX):
            name = label.removeprefix(QUEUE_PREFIX)
            if name:
                return name
    return None


def _step_of(labels: Sequence[str], metadata: Mapping[str, Any]) -> str | None:
    """Return the step an issue waits at, or ``None``.

    Precedence: ``sofa:next-<step>``, then ``sofa:step-pending``, then the
    ``sofa.next_step`` metadata key. Only one value is returned per issue, so
    the fallbacks cannot count the same issue twice.
    """
    for label in labels:
        if label.startswith(NEXT_PREFIX):
            name = label.removeprefix(NEXT_PREFIX)
            if name:
                return name
    if STEP_PENDING_LABEL in labels:
        return PENDING_STEP
    pending = metadata.get(NEXT_STEP_KEY)
    if isinstance(pending, str) and pending:
        return pending
    return None


def _count(values: Iterable[str]) -> dict[str, int]:
    """Count values, sorted by name so the render is stable."""
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return {name: counts[name] for name in sorted(counts)}


def _project_name(project: Any) -> str:
    """Return the project name from a mapping or an object."""
    if isinstance(project, Mapping):
        return str(project.get("name") or "")
    return str(getattr(project, "name", "") or "")


def _ledger_data(ledger_path: Path | str) -> dict[str, Any]:
    """Read the ledger once through the read-only reader.

    A ledger that cannot be read yields ``{"error": <reason>}`` so the
    renderer can say it is unreadable instead of showing zero figures that
    look like a genuinely empty project.
    """
    try:
        data = report._ledger(Path(ledger_path))
    except Exception as exc:
        return {"error": str(exc) or type(exc).__name__}
    if isinstance(data, Mapping):
        return dict(data)
    return {"error": "ledger reader returned no mapping"}


def _ledger_figures(ledger: Mapping[str, Any]) -> dict[str, Any]:
    """Spend, done, failed and failure classes from one ledger read."""
    requests = ledger.get("requests")
    if not isinstance(requests, Sequence) or isinstance(requests, (str, bytes)):
        requests = []
    spend = 0.0
    for request in requests:
        if not isinstance(request, Mapping):
            continue
        try:
            spend += float(request.get("cost") or 0)
        except (TypeError, ValueError):
            continue
    runs = ledger.get("runs")
    if not isinstance(runs, Sequence) or isinstance(runs, (str, bytes)):
        runs = []
    done = 0
    failed = 0
    failures: dict[str, int] = {}
    for run in runs:
        if not isinstance(run, Mapping):
            continue
        state = run.get("state")
        if state == "done":
            done += 1
        elif state == "failed":
            failed += 1
            error_class = run.get("error_class")
            if error_class:
                name = str(error_class)
                failures[name] = failures.get(name, 0) + 1
    return {
        "spend": spend / 1e12,
        "done": done,
        "failed": failed,
        "failures": {name: failures[name] for name in sorted(failures)},
    }


def _recent_runs(ledger: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return the last runs, newest first, synthesized from the ledger."""
    runs = ledger.get("runs")
    if not isinstance(runs, Sequence) or isinstance(runs, (str, bytes)):
        return []
    tail = [run for run in runs if isinstance(run, Mapping)][-RECENT_LIMIT:]
    return [dict(run) for run in reversed(tail)]


def _active_steps(
    status: Any, repo: Path | str | None
) -> list[dict[str, str]]:
    """Return issue ids and absolute step-log paths from the controller."""
    if not isinstance(status, Mapping):
        return []
    entries = status.get("active_steps")
    if not isinstance(entries, Sequence) or isinstance(entries, (str, bytes)):
        return []
    result: list[dict[str, str]] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        raw = entry.get("step_log")
        if raw is None:
            continue
        path = Path(str(raw))
        if not path.is_absolute() and repo is not None:
            path = Path(repo) / path
        result.append(
            {
                "issue": str(entry.get("issue") or ""),
                "step_log": str(path.resolve()),
            }
        )
    return result


def _controller_status(repo: Path | str | None) -> tuple[str, Any, str]:
    """Ask the controller for its status; a stopped controller is ``None``.

    Only the documented ``None`` contract renders as ``controller stopped``.
    An exception is a distinct state: a live controller that cannot be
    reached must never be reported as stopped.
    """
    try:
        status = controller.request(cast(Any, repo), "status")
    except Exception as exc:
        return CONTROLLER_UNREACHABLE, None, str(exc) or type(exc).__name__
    if status is None:
        return CONTROLLER_STOPPED, None, ""
    return CONTROLLER_RUNNING, status, ""


def build(
    store: Any,
    ledger_path: Path | str,
    log_dir: Path | str,
    project: Any,
    repo: Path | str | None = None,
) -> dict[str, Any]:
    """Read the issues, controller status and ledger once; group the issues.

    ``store`` must provide ``list()``. The controller status comes from
    ``controller.request(repo, "status")`` and the ledger from
    ``report._ledger`` so the ledger is opened read-only only.
    """
    issues = list(store.list())
    queues = _count(
        name for name in (_queue_of(_labels(issue)) for issue in issues) if name
    )
    steps = _count(
        name
        for name in (_step_of(_labels(issue), _metadata(issue)) for issue in issues)
        if name
    )
    controller_state, status, controller_error = _controller_status(repo)
    ledger = _ledger_data(ledger_path)
    figures = _ledger_figures(ledger)
    figures["retries"] = (
        sum(1 for issue in issues if RETRY_LABEL in _labels(issue))
        + figures["failed"]
    )
    ledger_error = str(ledger["error"]) if "error" in ledger else ""
    return {
        "project": _project_name(project),
        "issues": len(issues),
        "queues": queues,
        "steps": steps,
        "controller": controller_state,
        "controller_error": controller_error,
        "active_steps": _active_steps(status, repo),
        "ledger": figures,
        "ledger_error": ledger_error,
        "recent": [] if ledger_error else _recent_runs(ledger),
        "ledger_path": str(ledger_path),
        "logs": str(log_dir),
        "repo": str(repo) if repo is not None else "",
    }


def _table_block(title: str, counts: Any) -> list[str]:
    """Render one ``{name: count}`` mapping as a markdown table block."""
    items = sorted((counts or {}).items())
    if not items:
        return [f"No {title} counts.", ""]
    table = cast(Callable[..., object], report._table)
    rows = [[str(name), str(value)] for name, value in items]
    return [*str(table([title, "issues"], rows)).splitlines(), ""]


def render(data: Mapping[str, Any]) -> str:
    """Render dashboard data as text tables."""
    lines = [f"Sofa dashboard: {data.get('project') or 'unknown'}", ""]
    lines.extend(_table_block("queue", data.get("queues")))
    lines.extend(_table_block("step", data.get("steps")))

    controller_state = data.get("controller")
    if controller_state:
        lines.append(f"Controller: {controller_state}")
        controller_error = data.get("controller_error")
        if controller_error:
            lines.append(f"Reason: {controller_error}")
        lines.append("")

    active = data.get("active_steps")
    if (
        isinstance(active, Sequence)
        and not isinstance(active, (str, bytes))
        and active
    ):
        rows = [
            [str(entry.get("issue", "")), str(entry.get("step_log", ""))]
            for entry in active
            if isinstance(entry, Mapping)
        ]
        if rows:
            table = cast(Callable[..., object], report._table)
            lines.extend(
                [*str(table(["issue", "step_log"], rows)).splitlines(), ""]
            )

    ledger = data.get("ledger")
    ledger_error = data.get("ledger_error")
    if ledger_error:
        lines.extend([f"ledger unreadable: {ledger_error}", ""])
    elif isinstance(ledger, Mapping):
        lines.extend(
            [
                "Ledger",
                "",
                f"spend: {ledger.get('spend', 0.0)}",
                f"done: {ledger.get('done', 0)}",
                f"failed: {ledger.get('failed', 0)}",
                f"retries: {ledger.get('retries', 0)}",
                "",
            ]
        )
        failures = ledger.get("failures")
        if isinstance(failures, Mapping) and failures:
            rows = [
                [str(name), str(count)] for name, count in sorted(failures.items())
            ]
            table = cast(Callable[..., object], report._table)
            lines.extend(
                [*str(table(["failure", "runs"], rows)).splitlines(), ""]
            )

    recent = data.get("recent")
    if (
        isinstance(recent, Sequence)
        and not isinstance(recent, (str, bytes))
        and recent
    ):
        rows = [
            [str(run.get("id", "")), str(run.get("state", ""))]
            for run in recent
            if isinstance(run, Mapping)
        ]
        if rows:
            table = cast(Callable[..., object], report._table)
            lines.extend([*str(table(["run", "state"], rows)).splitlines(), ""])

    return "\n".join(lines).rstrip() + "\n"
