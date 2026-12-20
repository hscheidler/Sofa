"""Read-only dashboard data for the Sofa project.

``build`` reads the issues once through ``store.list()`` and projects queue,
step and item rows:

- queue: the ``sofa:q-<name>`` label (src/sofa/storage.py:88)
- step: the ``sofa:next-<step>`` label, else ``sofa:step-pending``
  (src/sofa/storage.py:94-96), else the ``sofa.next_step`` metadata key

An issue is counted at most once per group. ``build`` and ``render`` never
write and never mutate the store; ``render`` prints the data through the
project's markdown table helper (``sofa.report._table``). ``make_server`` and
``serve`` add read-only HTTP routes on the loopback address only: the listener
binds ``127.0.0.1`` and nothing else (docs/design/dashboard-design.md), so the
dashboard cannot be reached from another machine. The routes are URL-addressable
server-rendered tab pages, the snapshot JSON, paginated/filterable item JSON,
and the step transcripts under ``<state_dir>/steps``. A snapshot provider
callable is invoked per request so pages rebuild current state without adding
handler state.
"""

from __future__ import annotations

import html
import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from http import server as http_server
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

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
DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100
TABS = (
    ("status", "System Status", "/"),
    ("inputs", "Inputs", "/inputs"),
    ("in-progress", "In Progress", "/in-progress"),
    ("completed", "Completed Work", "/completed"),
    ("inbox", "Inbox", "/inbox"),
    ("experiments", "Experiments", "/experiments"),
    ("settings", "Settings", "/settings"),
)
TAB_PATHS = {"/": "status", "/status": "status", "/inputs": "inputs",
             "/in-progress": "in-progress", "/completed": "completed",
             "/inbox": "inbox", "/experiments": "experiments", "/settings": "settings"}
LIST_TABS: dict[str, dict[str, Any]] = {
    "inputs": {"status": "open"},
    "in-progress": {"status": "in_progress"},
    "completed": {"status": "closed"},
    "inbox": {"waiting": True},
}
FILTER_KEYS = ("status", "queue", "step", "type", "priority")


def _field(issue: Any, name: str, default: Any = None) -> Any:
    """Read one field from a mapping or an object; the store returns mappings, tests use objects."""
    if isinstance(issue, Mapping):
        return issue.get(name, default)
    return getattr(issue, name, default)


def _labels(issue: Any) -> list[str]:
    """Return the issue's labels as strings; empty when it has none."""
    raw = _field(issue, "labels")
    return [str(label) for label in raw or []] if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)) else []


def _metadata(issue: Any) -> Mapping[str, Any]:
    """Return the issue's metadata; empty when it is not a mapping."""
    metadata = _field(issue, "metadata")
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
    """Return the project name from a string, mapping or object."""
    if isinstance(project, str):
        return project
    if isinstance(project, Mapping):
        return str(project.get("name") or "")
    return str(getattr(project, "name", "") or "")


def _item_rows(issues: Sequence[Any]) -> list[dict[str, Any]]:
    """Project issues to the safe, allow-listed row shape used by the read pages and /api/items."""
    rows: list[dict[str, Any]] = []
    for issue in issues:
        labels = _labels(issue)
        metadata = _metadata(issue)
        step = _step_of(labels, metadata) or ""
        queue = _queue_of(labels) or "default"
        priority = _field(issue, "priority")
        rows.append({
            "id": str(_field(issue, "id", "") or ""),
            "title": str(_field(issue, "title", "") or ""),
            "status": str(_field(issue, "status", "") or ""),
            "type": str(_field(issue, "type", "") or ""),
            "priority": "" if priority is None else str(priority),
            "queue": queue,
            "step": step,
            "waiting": "sofa:waiting" in labels or step == "human-gate",
        })
    return rows


def _query_value(query: Mapping[str, Any] | None, name: str) -> str:
    raw = (query or {}).get(name)
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else ""
    return "" if raw is None else str(raw).strip()


def _query_int(query: Mapping[str, Any] | None, name: str, default: int,
               minimum: int, maximum: int | None = None) -> int:
    try:
        value = int(_query_value(query, name)) if _query_value(query, name) else default
    except ValueError:
        value = default
    value = max(minimum, value)
    return min(maximum, value) if maximum is not None else value


def _filter_rows(rows: Sequence[Any], query: Mapping[str, Any] | None,
                 defaults: Mapping[str, Any] | None = None):
    """Return matching item rows plus the active filter values and waiting-only mode."""
    defaults = defaults or {}
    filters = {key: _query_value(query, key) for key in FILTER_KEYS}
    if not filters["status"] and defaults.get("status"):
        filters["status"] = str(defaults["status"])
    waiting = bool(defaults.get("waiting"))
    matched: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if filters["status"] and str(row.get("status", "")) != filters["status"]:
            continue
        if filters["queue"] and str(row.get("queue", "")) != filters["queue"]:
            continue
        if filters["step"] and str(row.get("step", "")) != filters["step"]:
            continue
        if filters["type"] and str(row.get("type", "")) != filters["type"]:
            continue
        if filters["priority"] and str(row.get("priority", "")) != filters["priority"]:
            continue
        if waiting and not row.get("waiting"):
            continue
        matched.append(dict(row))
    return matched, filters, waiting


def _paginate_rows(rows: Sequence[Any], query: Mapping[str, Any] | None):
    page_size = _query_int(query, "page_size", DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)
    total = len(rows)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(_query_int(query, "page", 1, 1), pages)
    start = (page - 1) * page_size
    return list(rows[start:start + page_size]), page, page_size, total, pages


def _url_for(path: str, params: Mapping[str, Any]) -> str:
    clean = {str(key): str(value) for key, value in params.items() if value not in (None, "")}
    return path + ("?" + urlencode(sorted(clean.items())) if clean else "")


MISSING_SCHEMA_MARKERS = ("no such table",)


def _missing_schema_reason(reason: str) -> bool:
    """True when a reader failure names only an absent table.

    Only the proven shape counts: ``runs`` present, ``requests`` absent, the
    shape ``report.build`` degrades to an empty cost table. A missing column,
    or any other reason, keeps the unreadable marker -- no check shows the
    report surface treating that shape as readable, so the dashboard must not
    vouch for it either.

    One predicate answers for both shapes the reader produces: an exception
    it raises and an ``error`` mapping it returns. Two copies of the marker
    check drift, and the dashboard would then degrade one shape and mark the
    other for the same ledger.
    """
    return any(marker in reason for marker in MISSING_SCHEMA_MARKERS)


def _missing_schema_error(exc: BaseException) -> bool:
    """True when the reader raised only because the requests table is absent.

    A runs-only ledger (``runs`` without ``requests``) is readable data, so
    the dashboard shows zero cost figures for it, as ``report.build`` does on
    the cost side; the unreadable marker stays for a file that cannot be read
    at all. Runs-derived figures are not shown for this shape: the reader
    raises mid-read, so ``build`` cannot recover the runs table through it and
    ``failed`` reads zero here where ``sofa report`` still counts the run.
    An ``isinstance`` check keeps a lookalike message on another exception
    type out of the readable branch, which a class-name comparison let in.
    """
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    return _missing_schema_reason(str(exc))


def _ledger_data(ledger_path: Path | str) -> dict[str, Any]:
    """Read the ledger once through the read-only reader.

    A ledger that cannot be read yields ``{"error": <reason>}`` so the
    renderer can say it is unreadable instead of showing zero figures that
    look like a genuinely empty project.
    """
    path = Path(ledger_path)
    try:
        data = report._ledger(path)
    except Exception as exc:
        # A runs-only ledger is readable: report.build already degrades it to
        # an empty cost table, so the dashboard must not turn the same shape
        # into the unreadable marker. An absent table is that shape; a missing
        # column or any other failure keeps the reason.
        if _missing_schema_error(exc):
            return {"runs": [], "requests": [], "cost": []}
        return {"error": str(exc) or type(exc).__name__}
    if isinstance(data, Mapping):
        result = dict(data)
        error = result.get("error")
        if error:
            # The reader can also surface the missing table as an error mapping
            # instead of raising; the same missing-table shape is readable and
            # must show zero figures, not the marker.
            if _missing_schema_reason(str(error)):
                return {"runs": [], "requests": [], "cost": []}
        return result
    return {"error": "ledger reader returned no mapping"}


def _ledger_figures(ledger: Mapping[str, Any]) -> dict[str, Any]:
    """Spend, done, failed and failure classes from one ledger read.

    ``report._ledger`` returns aggregate ``runs`` state counts and a
    ``spent_pico_usd`` total (with per-provider cost rows); test fakes may pass
    chronological run/request rows. Support both shapes instead of reporting
    zeroes for the real aggregate reader.
    """
    requests = ledger.get("requests")
    runs = ledger.get("runs")
    spend = 0.0
    if isinstance(ledger.get("spent_pico_usd"), (int, float)):
        spend = float(ledger["spent_pico_usd"])
    elif isinstance(requests, Sequence) and not isinstance(requests, (str, bytes)):
        for request in requests:
            if not isinstance(request, Mapping):
                continue
            try:
                spend += float(request.get("cost") or 0)
            except (TypeError, ValueError):
                continue
    elif isinstance(ledger.get("cost"), Sequence) and not isinstance(ledger.get("cost"), (str, bytes)):
        for row in ledger["cost"]:
            if isinstance(row, Mapping) and isinstance(row.get("pico_usd"), (int, float)):
                spend += float(row["pico_usd"])
    done = 0
    failed = 0
    failures: dict[str, int] = {}
    if isinstance(runs, Mapping):
        # A runs-only ledger (no requests/cost data) renders zero figures by
        # contract; only count aggregate run states when the ledger has its
        # request/cost surface too.
        has_usage = bool(ledger.get("cost")) or (
            isinstance(requests, int) and requests > 0
        )
        if has_usage:
            done = int(runs.get("done") or 0)
            failed = int(runs.get("failed") or 0)
    elif isinstance(runs, Sequence) and not isinstance(runs, (str, bytes)):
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
    # The three reads are independent: issue projection, controller status and the
    # ledger aggregate run concurrently so a request pays the slowest, not their sum.
    with ThreadPoolExecutor(max_workers=3) as pool:
        issues_future = pool.submit(lambda: list(store.list()))
        controller_future = pool.submit(_controller_status, repo)
        ledger_future = pool.submit(_ledger_data, ledger_path)
        issues = issues_future.result()
        controller_state, status, controller_error = controller_future.result()
        ledger = ledger_future.result()
    queues = _count(
        name for name in (_queue_of(_labels(issue)) for issue in issues) if name
    )
    steps = _count(
        name
        for name in (_step_of(_labels(issue), _metadata(issue)) for issue in issues)
        if name
    )
    items = _item_rows(issues)
    titles = {row["id"]: row["title"] for row in items if row.get("id")}
    active_steps = _active_steps(status, repo)
    for entry in active_steps:
        entry["title"] = titles.get(entry.get("issue", ""), entry.get("issue", ""))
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
        "active_steps": active_steps,
        "ledger": figures,
        "ledger_error": ledger_error,
        "recent": [] if ledger_error else _recent_runs(ledger),
        "ledger_path": str(ledger_path),
        "logs": str(log_dir),
        "repo": str(repo) if repo is not None else "",
        "items": items,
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


TRANSCRIPT_PREFIX = "/transcript/"
TRANSCRIPT_DIR = "steps"
NOT_FOUND = b"not found\n"


def _text(value: Any) -> str:
    """Render a snapshot value as plain text, deterministically.

    Mappings and sequences flatten with sorted keys, so the page does not
    change shape when a dict's insertion order does.
    """
    if isinstance(value, Mapping):
        return ", ".join(
            f"{name}={_text(value[name])}" for name in sorted(value, key=str)
        )
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return ", ".join(_text(item) for item in value)
    if value is None:
        return ""
    return str(value)


def _esc(value: Any) -> str:
    """Escape untrusted text: the only path from a value into the page body."""
    return html.escape(str(value))


SNAPSHOT_LABELS = {
    "project": "project",
    "issues": "work items (all statuses)",
    "queues": "work items by queue",
    "steps": "work items by next step",
    "controller": "controller",
    "controller_error": "controller error",
    "active_steps": "active steps",
    "ledger": "ledger summary",
    "ledger_error": "ledger error",
    "recent": "recent runs",
    "ledger_path": "ledger path",
    "logs": "logs path",
    "repo": "repository",
}


def _rows(values: Sequence[Any]) -> list[str]:
    """Render a table body with an explicit header row; every cell is escaped."""
    items = list(values)
    if not items:
        return ["<thead><tr><th>value</th></tr></thead>"]
    if all(isinstance(value, Mapping) for value in items):
        names = sorted({str(name) for value in items for name in value})
        rows = ["<thead><tr>" + "".join(f"<th>{_esc(name)}</th>" for name in names) + "</tr></thead>"]
        for value in items:
            cells = "".join(f"<td>{_esc(_text(value.get(name, '')))}</td>" for name in names)
            rows.append(f"<tr>{cells}</tr>")
        return rows
    rows = ["<thead><tr><th>value</th></tr></thead>"]
    for value in items:
        rows.append(f"<tr><td>{_esc(_text(value))}</td></tr>")
    return rows


def _header(project: str, active: str) -> list[str]:
    """Render the common page header and URL-addressable horizontal tab list."""
    lines = [
        "<header>",
        f"<h1>Sofa dashboard: {project}</h1>",
        '<nav aria-label="Dashboard tabs">',
        '<ul class="tabs">',
    ]
    for key, label, path in TABS:
        current = ' aria-current="page"' if key == active else ""
        lines.append(f'<li><a href="{_esc(path)}"{current}>{_esc(label)}</a></li>')
    lines.extend(["</ul>", "</nav>", "</header>"])
    return lines


def _render_snapshot_section(snapshot: Mapping[str, Any]) -> list[str]:
    """Render the status snapshot fields; issue titles and errors pass through ``_esc``."""
    lines: list[str] = []
    for key in sorted(snapshot, key=str):
        if key == "items":
            continue
        value = snapshot[key]
        label = SNAPSHOT_LABELS.get(key, key)
        heading = f"<h2>{_esc(label)}</h2>"
        if key == "active_steps" and isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            lines.append(heading)
            lines.append("<table><thead><tr><th>issue title</th><th>transcript</th></tr></thead>")
            for entry in value:
                if isinstance(entry, Mapping):
                    title = entry.get("title") or entry.get("issue", "")
                    transcript = entry.get("step_log", "")
                else:
                    title, transcript = entry, ""
                lines.append(f"<tr><td>{_esc(_text(title))}</td><td>{_esc(_text(transcript))}</td></tr>")
            lines.append("</table>")
        elif isinstance(value, Mapping):
            lines.append(heading)
            lines.append("<table><thead><tr><th>field</th><th>value</th></tr></thead>")
            for name in sorted(value, key=str):
                lines.append(
                    f"<tr><td>{_esc(name)}</td>"
                    f"<td>{_esc(_text(value[name]))}</td></tr>"
                )
            lines.append("</table>")
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            lines.append(heading)
            lines.append("<table>")
            lines.extend(_rows(value))
            lines.append("</table>")
        else:
            lines.append(f"<p>{_esc(label)}: {_esc(_text(value))}</p>")
    return lines


def _render_filter_form(path: str, filters: Mapping[str, str], page_size: str) -> list[str]:
    lines = [
        f'<form class="filters" method="get" action="{_esc(path)}">',
        "<label>Queue <input name=\"queue\" value=\"" + _esc(filters.get("queue", "")) + "\"></label>",
        "<label>Status <input name=\"status\" value=\"" + _esc(filters.get("status", "")) + "\"></label>",
        "<label>Step <input name=\"step\" value=\"" + _esc(filters.get("step", "")) + "\"></label>",
        "<label>Type <input name=\"type\" value=\"" + _esc(filters.get("type", "")) + "\"></label>",
        "<label>Priority <input name=\"priority\" value=\"" + _esc(filters.get("priority", "")) + "\"></label>",
    ]
    if page_size:
        lines.append(f'<input type="hidden" name="page_size" value="{_esc(page_size)}">')
    lines.append('<button type="submit">Filter</button></form>')
    return lines


def _render_items_table(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    if not rows:
        return ["<p>No matching items.</p>"]
    lines = [
        "<table>",
        "<thead><tr><th>id</th><th>title</th><th>status</th><th>type</th>"
        "<th>priority</th><th>queue</th><th>step</th><th>waiting</th></tr></thead>",
    ]
    for row in rows:
        cells = [row.get(name, "") for name in
                 ("id", "title", "status", "type", "priority", "queue", "step", "waiting")]
        lines.append("<tr>" + "".join(f"<td>{_esc(_text(cell))}</td>" for cell in cells) + "</tr>")
    lines.append("</table>")
    return lines


def _render_list_tab(snapshot: Mapping[str, Any], tab: str, query: Mapping[str, Any]) -> list[str]:
    label = next((name for key, name, _path in TABS if key == tab), tab)
    path = next((route for key, _name, route in TABS if key == tab), "/")
    rows = snapshot.get("items")
    rows = rows if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)) else []
    matched, filters, waiting = _filter_rows(rows, query, LIST_TABS.get(tab))
    page_rows, page, _page_size, total, pages = _paginate_rows(matched, query)
    lines = [f"<h2>{_esc(label)}</h2>"]
    if waiting:
        lines.append("<p>Items waiting for human input.</p>")
    page_size = _query_value(query, "page_size")
    lines.extend(_render_filter_form(path, filters, page_size))
    lines.append(f"<p>Showing {len(page_rows)} of {total} item(s); page {page} of {pages}.</p>")
    lines.extend(_render_items_table(page_rows))
    base_params = {key: filters[key] for key in FILTER_KEYS if filters.get(key)}
    if page_size:
        base_params["page_size"] = page_size
    pager = []
    if page > 1:
        pager.append(f'<a href="{_esc(_url_for(path, {**base_params, "page": page - 1}))}">Previous</a>')
    if page < pages:
        pager.append(f'<a href="{_esc(_url_for(path, {**base_params, "page": page + 1}))}">Next</a>')
    if pager:
        lines.append('<p class="pager">' + " ".join(pager) + "</p>")
    return lines


def _render_experiments_tab() -> list[str]:
    return [
        "<h2>Experiments</h2>",
        "<p>No experiment read projection is available in this read-only slice.</p>",
    ]


def _render_settings_tab(snapshot: Mapping[str, Any]) -> list[str]:
    lines = [
        "<h2>Settings</h2>",
        "<p>Read-only settings view; changes are not available in M1.</p>",
        "<table><thead><tr><th>setting</th><th>value</th></tr></thead>",
    ]
    for key in ("project", "ledger_path", "logs", "repo"):
        if key in snapshot:
            lines.append(f"<tr><td>{_esc(key)}</td><td>{_esc(_text(snapshot[key]))}</td></tr>")
    lines.append("</table>")
    return lines


def _snapshot_for_api(snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
    """Expose snapshot scalar sections without the full item list (items are paged via /api/items)."""
    if not isinstance(snapshot, Mapping):
        return {}
    return {key: value for key, value in snapshot.items() if key != "items"}


def _items_payload(snapshot: Mapping[str, Any], query: Mapping[str, Any] | None) -> dict[str, Any]:
    rows = snapshot.get("items") if isinstance(snapshot, Mapping) else []
    rows = rows if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)) else []
    matched, filters, _waiting = _filter_rows(rows, query)
    page_rows, page, page_size, total, pages = _paginate_rows(matched, query)
    return {"items": page_rows, "page": page, "page_size": page_size,
            "total": total, "pages": pages, "filters": filters}


def _html(snapshot: Mapping[str, Any], active: str = "status",
          query: Mapping[str, Any] | None = None) -> bytes:
    """Render one self-contained HTML page for the active URL-addressable tab.

    Issue titles, park reasons and errors come from work items, so every
    value passes through ``_esc``; the body never carries raw markup.
    """
    project = _esc(_text(snapshot.get("project")) or "unknown")
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>Sofa dashboard: {project}</title>",
        "<style>"
        "body{font-family:system-ui,sans-serif;margin:1rem;max-width:1200px}"
        "header{border-bottom:1px solid #ccc;margin-bottom:1rem}"
        ".tabs{display:flex;gap:1rem;list-style:none;padding:0;flex-wrap:wrap}"
        ".tabs a[aria-current=page]{font-weight:bold;text-decoration:none}"
        "table{border-collapse:collapse;margin:0.5rem 0}td,th{border:1px solid #ccc;padding:0.2rem 0.4rem;text-align:left}"
        ".filters{display:flex;gap:0.5rem;flex-wrap:wrap;margin:0.5rem 0}"
        "</style>",
        "</head>",
        "<body>",
    ]
    lines.extend(_header(project, active))
    lines.append("<main>")
    if active == "status":
        lines.extend(_render_snapshot_section(snapshot))
    elif active in LIST_TABS:
        lines.extend(_render_list_tab(snapshot, active, query or {}))
    elif active == "experiments":
        lines.extend(_render_experiments_tab())
    elif active == "settings":
        lines.extend(_render_settings_tab(snapshot))
    lines.extend(["</main>", "</body>", "</html>", ""])
    return "\n".join(lines).encode("utf-8")


def _transcript_path(name: str, state_dir: Path | str | None) -> Path | None:
    """Return the transcript a route names, or ``None`` to answer 404.

    Only one plain file name directly inside ``<state_dir>/steps`` is served:
    ``..``, absolute paths, encoded separators, directory names and a symlink
    leaving that directory all fail the containment check, so no request can
    read outside the transcript root.
    """
    if state_dir is None or not name:
        return None
    decoded = unquote(name)
    if not decoded or "\x00" in decoded or decoded in {".", ".."}:
        return None
    if decoded != Path(decoded).name:
        return None
    try:
        root = (Path(state_dir) / TRANSCRIPT_DIR).resolve()
        candidate = (root / decoded).resolve()
        if candidate.parent != root or not candidate.is_file():
            return None
    except (OSError, ValueError):
        # An illegal or vanished name answers 404, never a traceback.
        return None
    return candidate


class SnapshotProvider:
    """Zero-argument build callable carrying cheap header/path metadata for static tabs."""

    def __init__(self, build: Callable[[], Mapping[str, Any]], meta: Mapping[str, Any]):
        self._build = build
        self.meta = dict(meta)

    def __call__(self) -> Mapping[str, Any]:
        return self._build()


def _server_snapshot(server: "_DashboardServer") -> Mapping[str, Any]:
    """Rebuild the snapshot per request when the server was given a provider callable."""
    snapshot = server.snapshot
    if callable(snapshot):
        snapshot = snapshot()
    return snapshot if isinstance(snapshot, Mapping) else {}


def _server_meta(server: "_DashboardServer") -> Mapping[str, Any] | None:
    """Return cheap metadata without building the full snapshot when available."""
    source = server.snapshot
    if isinstance(source, Mapping):
        return source
    meta = getattr(source, "meta", None)
    return meta if isinstance(meta, Mapping) else None


class _DashboardHandler(http_server.BaseHTTPRequestHandler):
    """Answer the read-only dashboard routes; anything else is 404."""

    # The base handler closes an idle connection on this timeout, so a
    # silent client cannot hold a request thread open indefinitely.
    timeout = 30

    def do_GET(self) -> None:
        server = cast(_DashboardServer, self.server)
        parsed = urlsplit(self.path)
        path, query = parsed.path, parse_qs(parsed.query, keep_blank_values=True)
        if path in ("/experiments", "/settings"):
            meta = _server_meta(server)
            if meta is not None:
                # These tabs need only header/path metadata, not the issue and ledger rebuild.
                self._reply(200, "text/html; charset=utf-8", _html(meta, TAB_PATHS[path], query))
                return
        try:
            snapshot = _server_snapshot(server)
        except Exception:
            self._reply(500, "text/plain; charset=utf-8", b"snapshot unavailable\n")
            return
        if path in TAB_PATHS:
            self._reply(200, "text/html; charset=utf-8", _html(snapshot, TAB_PATHS[path], query))
            return
        if path == "/api/snapshot":
            payload = json.dumps(_snapshot_for_api(snapshot), sort_keys=True, default=str)
            self._reply(200, "application/json; charset=utf-8", payload.encode("utf-8"))
            return
        if path == "/api/items":
            payload = json.dumps(_items_payload(snapshot, query), sort_keys=True, default=str)
            self._reply(200, "application/json; charset=utf-8", payload.encode("utf-8"))
            return
        found = (
            _transcript_path(path[len(TRANSCRIPT_PREFIX):], server.state_dir)
            if path.startswith(TRANSCRIPT_PREFIX)
            else None
        )
        if found is None:
            self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)
            return
        try:
            content = found.read_bytes()
        except (OSError, ValueError):
            # File vanished or turned unreadable after the check: 404, never a
            # dropped connection or a traceback.
            self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)
            return
        self._reply(200, "text/plain; charset=utf-8", content)

    def _reply(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: Any) -> None:
        """Stay quiet; the CLI prints the one URL a reader needs."""


class _DashboardServer(http_server.ThreadingHTTPServer):
    """Threading server carrying the snapshot provider and transcript root to the handler.

    Each connection gets its own thread, so one slow or idle viewer cannot
    block the others; the routes stay read-only either way.
    """

    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]]
    state_dir: Path | str | None

    def __init__(
        self,
        address: tuple[str, int],
        snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
        state_dir: Path | str | None,
    ) -> None:
        self.snapshot = snapshot
        self.state_dir = state_dir
        super().__init__(address, _DashboardHandler)


def make_server(
    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
    state_dir: Path | str | None = None,
) -> _DashboardServer:
    """Bind the dashboard to a free loopback port; return the idle server.

    ``snapshot`` may be a mapping or a zero-argument provider callable; a
    provider is invoked per request so the pages rebuild current state while
    the server itself remains stateless. There is no host argument on purpose:
    the dashboard exposes ledger and transcript data, so it must never listen
    on anything but the loopback address, and a caller cannot widen that.
    """
    return _DashboardServer(("127.0.0.1",0), snapshot, state_dir)


def serve(
    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
    state_dir: Path | str | None = None,
    port: int = 0,
) -> None:
    """Print the dashboard URL and serve until Ctrl-C.

    ``snapshot`` may be a mapping or a per-request provider callable. An
    explicit port chooses the port and nothing else: the bind address stays
    the loopback one make_server uses, so a chosen port cannot widen what the
    dashboard exposes. Zero keeps the ephemeral bind.
    """
    server = (
        make_server(snapshot, state_dir)
        if port == 0
        else _DashboardServer(("127.0.0.1", port), snapshot, state_dir)
    )
    address = server.server_address
    host, port = str(address[0]), int(address[1])
    print(f"Sofa dashboard: http://{host}:{port}/ (Ctrl-C stops it)", flush=True)
    with suppress(KeyboardInterrupt):
        server.serve_forever()
    server.server_close()

