"""Operator dashboard for the Sofa project.

``build`` reads the issues once through ``store.list()`` and projects queue,
step and item rows:

- queue: the ``sofa:q-<name>`` label (src/sofa/storage.py:88)
- step: the ``sofa:next-<step>`` label, else ``sofa:step-pending``
  (src/sofa/storage.py:94-96), else the ``sofa.next_step`` metadata key

An issue is counted at most once per group. ``build`` and ``render`` never
write and never mutate the store; ``render`` prints the data through the
project's markdown table helper (``sofa.report._table``). ``make_server`` and
``serve`` add HTTP routes on the loopback address only: the listener binds
``127.0.0.1`` and nothing else (docs/design/dashboard-design.md), so the
dashboard cannot be reached from another machine. The routes are URL-addressable
server-rendered tab pages, the snapshot JSON, paginated/filterable item JSON,
the step transcripts under ``<state_dir>/steps``, and the M2 ``POST`` control
route. Every control action delegates to an existing entry point through the
control surface; the handler itself holds no mutable request state. A snapshot
provider callable is invoked per request so pages rebuild current state.
"""

from __future__ import annotations

import hmac
import html
import json
import math
import secrets
import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from http import server as http_server
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from diwan import Refused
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
CONTROL_PATH = "/api/control"
CONTROL_ACTIONS = ("pause", "resume", "stop", "restart", "decide", "guidance", "retrospective")
CONTROL_TOKEN_HEADER = "X-Sofa-Control-Token"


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


def _decision_rows(issues: Sequence[Any]) -> list[dict[str, Any]]:
    """Waiting operator decisions, projected for the Inbox control screen.

    The gate id is carried for the form's hidden field; tables render only the title, question,
    owner and deadline so an operator never reads task or issue ids as content.
    """
    rows: list[dict[str, Any]] = []
    for issue in issues:
        metadata = _metadata(issue)
        sofa = metadata.get("sofa")
        if not isinstance(sofa, Mapping):
            continue
        decision = sofa.get("decision")
        if not isinstance(decision, Mapping) or decision.get("state") != "waiting":
            continue
        rows.append({
            "title": str(_field(issue, "title", "") or ""),
            "gate": str(decision.get("id") or ""),
            "question": str(decision.get("question") or ""),
            "owner": str(decision.get("owner") or ""),
            "deadline": str(decision.get("deadline") or ""),
            "revisit": str(decision.get("revisit") or ""),
        })
    return sorted(rows, key=lambda row: (row["deadline"], row["gate"]))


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
    recent = [] if ledger_error else _recent_runs(ledger)
    for run in recent:
        ident = str(run.get("item") or run.get("issue") or "")
        if ident and ident in titles:
            run["title"] = titles[ident]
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
        "recent": recent,
        "ledger_path": str(ledger_path),
        "logs": str(log_dir),
        "repo": str(repo) if repo is not None else "",
        "items": items,
        "decisions": _decision_rows(issues),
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
    "decisions": "waiting decisions",
}

# Columns that carry internal task/issue identity are never rendered as table
# content; the operator sees the title instead.
HIDDEN_TABLE_FIELDS = frozenset({"id", "issue", "item", "run", "waiter", "gate"})
CURRENCY_FIELDS = frozenset({"spend", "cost", "usd"})


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _format_count(value: Any) -> str:
    """Thousands-separated integer/decimal text for displayed numbers."""
    if isinstance(value, bool) or value is None:
        return _text(value)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if not math.isfinite(value):
            return _text(value)
        if value.is_integer():
            return f"{int(value):,}"
        places = 2 if abs(value - round(value, 2)) < 1e-9 else 4
        return f"{value:,.{places}f}"
    return _text(value)


def _format_currency(value: Any) -> str:
    """Dollar-prefixed money with thousands separators and bounded fractional digits.

    Two decimals are the usual cent representation; values that carry finer token-cost
    precision keep up to four decimals instead of rounding away a material sub-cent unit.
    """
    if isinstance(value, bool) or value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _text(value)
    if not math.isfinite(number):
        return _text(value)
    places = 2 if abs(number - round(number, 2)) < 1e-9 else 4
    sign = "-" if number < 0 else ""
    return f"{sign}${abs(number):,.{places}f}"


def _field_is_currency(field: str) -> bool:
    return field in CURRENCY_FIELDS or field.endswith("_usd") or field.endswith("_cost")


def _table_cell(field: str, value: Any) -> str:
    """One escaped table cell with numeric right-alignment and number/currency formatting."""
    if isinstance(value, Mapping):
        return f"<td>{_esc(_text(value))}</td>"
    if _field_is_currency(field):
        return f'<td class="num">{_esc(_format_currency(value))}</td>'
    if _is_number(value):
        return f'<td class="num">{_esc(_format_count(value))}</td>'
    return f"<td>{_esc(_text(value))}</td>"


def _table_header(name: str) -> str:
    cls = ""
    if name in CURRENCY_FIELDS or name.endswith(("_usd", "_cost")):
        cls = ' class="num"'
    return f"<th{cls}>{_esc(name)}</th>"


def _rows(values: Sequence[Any]) -> list[str]:
    """Render a table body with an explicit header row; every cell is escaped."""
    items = list(values)
    if not items:
        return ["<thead><tr><th>value</th></tr></thead>"]
    if all(isinstance(value, Mapping) for value in items):
        names = sorted({
            str(name) for value in items for name in value
            if str(name) not in HIDDEN_TABLE_FIELDS
        })
        if not names:
            names = ["title"]
        rows = ["<thead><tr>" + "".join(_table_header(name) for name in names) + "</tr></thead>"]
        for value in items:
            cells = "".join(_table_cell(name, value.get(name, "")) for name in names)
            rows.append(f"<tr>{cells}</tr>")
        return rows
    rows = ["<thead><tr><th>value</th></tr></thead>"]
    for value in items:
        rows.append("<tr>" + _table_cell("", value) + "</tr>")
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


def _issue_titles(snapshot: Mapping[str, Any]) -> dict[str, str]:
    titles: dict[str, str] = {}
    items = snapshot.get("items")
    if isinstance(items, Sequence) and not isinstance(items, (str, bytes)):
        for row in items:
            if isinstance(row, Mapping) and row.get("id"):
                titles[str(row["id"])] = str(row.get("title") or "")
    return titles


def _render_snapshot_section(snapshot: Mapping[str, Any]) -> list[str]:
    """Render the status snapshot fields; issue titles and errors pass through ``_esc``."""
    lines: list[str] = []
    titles = _issue_titles(snapshot)
    for key in sorted(snapshot, key=str):
        if key in ("items", "decisions"):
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
        elif key == "recent" and isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            lines.append(heading)
            lines.append("<table><thead><tr><th>title</th><th>state</th><th>step</th>"
                         "<th>timestamp</th></tr></thead>")
            for run in value:
                if not isinstance(run, Mapping):
                    continue
                ident = str(run.get("item") or run.get("issue") or "")
                title = run.get("title") or titles.get(ident) or "(untitled)"
                cells = [title, run.get("state", ""), run.get("step", ""), run.get("timestamp", "")]
                lines.append("<tr>" + "".join(
                    f"<td>{_esc(_text(cell))}</td>" for cell in cells) + "</tr>")
            lines.append("</table>")
        elif isinstance(value, Mapping):
            lines.append(heading)
            lines.append("<table><thead><tr><th>field</th><th>value</th></tr></thead>")
            for name in sorted(value, key=str):
                lines.append(f"<tr><td>{_esc(name)}</td>{_table_cell(str(name), value[name])}</tr>")
            lines.append("</table>")
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            lines.append(heading)
            lines.append("<table>")
            lines.extend(_rows(value))
            lines.append("</table>")
        else:
            shown = _format_count(value) if _is_number(value) else _text(value)
            lines.append(f"<p>{_esc(label)}: {_esc(shown)}</p>")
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


ITEM_COLUMNS = ("title", "status", "type", "priority", "queue", "step", "waiting")


def _render_items_table(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    if not rows:
        return ["<p>No matching items.</p>"]
    lines = [
        "<table>",
        "<thead><tr>" + "".join(f"<th>{_esc(name)}</th>" for name in ITEM_COLUMNS)
        + "</tr></thead>",
    ]
    for row in rows:
        cells = "".join(
            _table_cell(name, row.get(name, "")) for name in ITEM_COLUMNS
        )
        lines.append(f"<tr>{cells}</tr>")
    lines.append("</table>")
    return lines


def _token_input(token: str) -> str:
    return f'<input type="hidden" name="token" value="{_esc(token)}">'


def _render_item_controls(rows: Sequence[Mapping[str, Any]], token: str = "") -> list[str]:
    """Guidance and retrospective forms for the items on an In Progress page."""
    entries = [row for row in rows if isinstance(row, Mapping) and row.get("id")]
    if not entries:
        return []
    lines = ['<section class="item-controls">', "<h3>Item controls</h3>"]
    for row in entries:
        item_id = str(row.get("id") or "")
        title = str(row.get("title") or "")
        lines.append("<details>")
        lines.append(f"<summary>{_esc(title)}</summary>")
        lines.append(
            '<form method="post" action="/api/control">'
            f'<input type="hidden" name="action" value="guidance">{_token_input(token)}'
            f'<input type="hidden" name="item" value="{_esc(item_id)}">'
            '<label>Steering guidance <input name="reason" required></label>'
            '<button type="submit">Send guidance</button></form>'
        )
        lines.append(
            '<form method="post" action="/api/control">'
            f'<input type="hidden" name="action" value="retrospective">{_token_input(token)}'
            f'<input type="hidden" name="item" value="{_esc(item_id)}">'
            '<label>Retrospective request <input name="reason" required></label>'
            '<label>Human retrospective <input name="human"></label>'
            '<button type="submit">Request retrospective</button></form>'
        )
        lines.append("</details>")
    lines.append("</section>")
    return lines


def _render_inbox_tab(snapshot: Mapping[str, Any], query: Mapping[str, Any],
                      token: str = "") -> list[str]:
    lines = ["<h2>Inbox</h2>"]
    decisions = snapshot.get("decisions")
    if isinstance(decisions, Sequence) and not isinstance(decisions, (str, bytes)) and decisions:
        lines.append("<h3>Open decisions</h3>")
        lines.append(
            "<table><thead><tr><th>title</th><th>question</th><th>owner</th>"
            "<th>deadline</th><th>answer</th></tr></thead>"
        )
        for row in decisions:
            if not isinstance(row, Mapping):
                continue
            gate = str(row.get("gate") or "")
            owner = str(row.get("owner") or "")
            form = (
                '<form method="post" action="/api/control">'
                f'<input type="hidden" name="action" value="decide">{_token_input(token)}'
                f'<input type="hidden" name="gate" value="{_esc(gate)}">'
                f'<label>Actor <input name="actor" value="{_esc(owner)}" required></label>'
                '<label>Answer <input name="answer" required></label>'
                '<button type="submit" name="decision" value="approved">Approve</button>'
                '<button type="submit" name="decision" value="denied">Deny</button>'
            )
            if row.get("revisit"):
                form += '<button type="submit" name="decision" value="revise">Revise</button>'
            form += "</form>"
            cells = [row.get("title", ""), row.get("question", ""), owner, row.get("deadline", "")]
            lines.append("<tr>" + "".join(f"<td>{_esc(_text(cell))}</td>" for cell in cells)
                         + f"<td>{form}</td></tr>")
        lines.append("</table>")
    lines.extend(_render_list_tab(snapshot, "inbox", query, token=token))
    return lines


def _render_list_tab(snapshot: Mapping[str, Any], tab: str, query: Mapping[str, Any],
                     *, token: str = "") -> list[str]:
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
    lines.append(
        f"<p>Showing {len(page_rows):,} of {total:,} item(s); page {page:,} of {pages:,}.</p>"
    )
    lines.extend(_render_items_table(page_rows))
    if tab == "in-progress":
        lines.extend(_render_item_controls(page_rows, token))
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


def _render_controller_controls(token: str = "") -> list[str]:
    """Loopback control forms; each submits one delegated action through /api/control."""
    header = f'<input type="hidden" name="action" value="{{action}}">{_token_input(token)}'
    return [
        '<section class="controls">',
        "<h2>Controller controls</h2>",
        '<form method="post" action="/api/control">'
        + header.format(action="pause")
        + '<label>Pause reason <input name="reason" required></label>'
        '<button type="submit">Pause</button></form>',
        '<form method="post" action="/api/control">'
        + header.format(action="resume")
        + '<label>Resume reason <input name="reason" required></label>'
        '<button type="submit">Resume</button></form>',
        '<form method="post" action="/api/control">'
        + header.format(action="stop")
        + '<label>Stop reason <input name="reason" required></label>'
        '<button type="submit">Stop gracefully</button></form>',
        '<form method="post" action="/api/control">'
        + header.format(action="restart")
        + '<label>Restart reason <input name="reason" required></label>'
        '<button type="submit">Restart</button></form>',
        "</section>",
    ]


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
          query: Mapping[str, Any] | None = None, *,
          csrf_token: str = "") -> bytes:
    """Render one self-contained HTML page for the active URL-addressable tab.

    Issue titles, park reasons and errors come from work items, so every
    value passes through ``_esc``; the body never carries raw markup.
    """
    project = _esc(_project_name(snapshot.get("project")) or "unknown")
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f'<meta name="csrf-token" content="{_esc(csrf_token)}">',
        f"<title>Sofa dashboard: {project}</title>",
        "<style>"
        "body{font-family:system-ui,sans-serif;margin:1rem;max-width:1200px}"
        "header{border-bottom:1px solid #ccc;margin-bottom:1rem}"
        ".tabs{display:flex;gap:1rem;list-style:none;padding:0;flex-wrap:wrap}"
        ".tabs a[aria-current=page]{font-weight:bold;text-decoration:none}"
        "table{border-collapse:collapse;margin:0.5rem 0}td,th{border:1px solid #ccc;padding:0.2rem 0.4rem;text-align:left}"
        "td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}"
        ".filters{display:flex;gap:0.5rem;flex-wrap:wrap;margin:0.5rem 0}"
        ".controls form,.item-controls form{display:flex;gap:0.5rem;flex-wrap:wrap;align-items:center;margin:0.4rem 0}"
        ".control-status{display:block;margin:0.5rem 0;font-weight:bold}"
        ".pager{display:flex;gap:1rem}"
        "</style>",
        "</head>",
        "<body>",
    ]
    lines.extend(_header(project, active))
    lines.append("<main>")
    if active == "status":
        lines.extend(_render_controller_controls(csrf_token))
        lines.extend(_render_snapshot_section(snapshot))
    elif active == "inbox":
        lines.extend(_render_inbox_tab(snapshot, query or {}, csrf_token))
    elif active in LIST_TABS:
        lines.extend(_render_list_tab(snapshot, active, query or {}, token=csrf_token))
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
    """Answer dashboard routes, including the loopback control POST."""

    # The base handler closes an idle connection on this timeout, so a
    # silent client cannot hold a request thread open indefinitely.
    timeout = 30

    @staticmethod
    def _known_read(path: str) -> bool:
        return (
            path in TAB_PATHS
            or path in ("/api/snapshot", "/api/items")
            or path.startswith(TRANSCRIPT_PREFIX)
        )

    def do_GET(self) -> None:
        server = cast(_DashboardServer, self.server)
        parsed = urlsplit(self.path)
        path, query = parsed.path, parse_qs(parsed.query, keep_blank_values=True)
        if path == CONTROL_PATH:
            self._method_not_allowed("POST")
            return
        if path in ("/experiments", "/settings"):
            meta = _server_meta(server)
            if meta is not None:
                # These tabs need only header/path metadata, not the issue and ledger rebuild.
                self._reply(200, "text/html; charset=utf-8",
                            _html(meta, TAB_PATHS[path], query, csrf_token=server.csrf_token))
                return
        try:
            snapshot = _server_snapshot(server)
        except Exception:
            self._reply(500, "text/plain; charset=utf-8", b"snapshot unavailable\n")
            return
        if path in TAB_PATHS:
            self._reply(200, "text/html; charset=utf-8",
                        _html(snapshot, TAB_PATHS[path], query, csrf_token=server.csrf_token))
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

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == CONTROL_PATH:
            self._handle_control()
            return
        if self._known_read(path):
            self._method_not_allowed("GET")
            return
        self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)

    def _reject_other_method(self) -> None:
        path = urlsplit(self.path).path
        if path == CONTROL_PATH:
            self._method_not_allowed("POST")
        elif self._known_read(path):
            self._method_not_allowed("GET")
        else:
            self._reply(404, "text/plain; charset=utf-8", NOT_FOUND)

    do_PUT = _reject_other_method
    do_PATCH = _reject_other_method
    do_DELETE = _reject_other_method
    do_OPTIONS = _reject_other_method

    def _method_not_allowed(self, allow: str) -> None:
        self._reply(405, "text/plain; charset=utf-8", b"method not allowed\n",
                    headers={"Allow": allow})

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if origin:
            parsed = urlsplit(origin)
            host = (self.headers.get("Host") or "").strip().lower()
            if parsed.scheme.lower() != "http" or parsed.netloc.lower() != host:
                return False
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() in ("cross-site", "same-site"):
            return False
        return True

    def _control_token_ok(self, server: _DashboardServer, *, form_token: str | None = None) -> bool:
        given = form_token if form_token is not None else (self.headers.get(CONTROL_TOKEN_HEADER) or "")
        return hmac.compare_digest(given.encode("utf-8"), server.csrf_token.encode("utf-8"))

    def _redirect_target(self) -> str:
        referer = self.headers.get("Referer")
        if referer:
            parsed = urlsplit(referer)
            host = (self.headers.get("Host") or "").strip().lower()
            if parsed.netloc.lower() == host and parsed.path.startswith("/") and not parsed.path.startswith("//"):
                target = parsed.path
                if parsed.query:
                    target += "?" + parsed.query
                return target
        return "/"

    def _handle_control(self) -> None:
        server = cast(_DashboardServer, self.server)
        if not self._origin_allowed():
            self._json(403, {"ok": False, "error": "origin not allowed"})
            return
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type not in ("application/json", "application/x-www-form-urlencoded"):
            self._json(415, {"ok": False, "error": "Content-Type must be application/json or form-encoded"})
            return
        form_mode = content_type == "application/x-www-form-urlencoded"
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            self._json(400, {"ok": False, "error": "invalid content length"})
            return
        if not 0 < size <= 65536:
            self._json(400, {"ok": False, "error": "invalid request size"})
            return
        try:
            raw_body = self.rfile.read(size).decode("utf-8")
        except UnicodeDecodeError:
            self._json(400, {"ok": False, "error": "invalid request body"})
            return
        if form_mode:
            fields = parse_qs(raw_body, keep_blank_values=True)
            payload: Any = {key: values[0] if values else "" for key, values in fields.items()}
            if not self._control_token_ok(server, form_token=str(payload.get("token") or "")):
                self._json(403, {"ok": False, "error": "control token mismatch"})
                return
        else:
            if not self._control_token_ok(server):
                self._json(403, {"ok": False, "error": "control token mismatch"})
                return
            try:
                payload = json.loads(raw_body)
            except ValueError:
                self._json(400, {"ok": False, "error": "invalid JSON body"})
                return
        if not isinstance(payload, Mapping):
            self._json(400, {"ok": False, "error": "request body must be a JSON object"})
            return

        raw_action = payload.get("action")
        if not isinstance(raw_action, str) or not raw_action.strip():
            self._json(400, {"ok": False, "error": "missing action"})
            return
        action = raw_action.strip()
        if action not in CONTROL_ACTIONS:
            self._json(400, {"ok": False, "error": "unknown action: " + action})
            return

        reason = payload.get("reason")
        actor_raw = payload.get("actor")
        actor = actor_raw.strip() if isinstance(actor_raw, str) and actor_raw.strip() else "operator"
        gate = decision = item = guidance_text = human = ""
        answer = ""
        if action == "decide":
            raw_gate, raw_decision, raw_answer = payload.get("gate"), payload.get("decision"), payload.get("answer")
            if not isinstance(reason, str) or not reason.strip():
                if isinstance(raw_answer, str) and raw_answer.strip():
                    reason = raw_answer
            if not isinstance(reason, str) or not reason.strip():
                self._json(400, {"ok": False, "error": "missing reason"})
                return
            if not isinstance(raw_gate, str) or not raw_gate.strip():
                self._json(400, {"ok": False, "error": "missing gate"})
                return
            if not isinstance(raw_decision, str) or not raw_decision.strip():
                self._json(400, {"ok": False, "error": "missing decision"})
                return
            if not isinstance(raw_answer, str) or not raw_answer.strip():
                raw_answer = reason
            gate, decision, answer = raw_gate.strip(), raw_decision.strip(), raw_answer.strip()
        else:
            if not isinstance(reason, str) or not reason.strip():
                self._json(400, {"ok": False, "error": "missing reason"})
                return
        reason_text = reason.strip() if isinstance(reason, str) else ""

        if action in ("guidance", "retrospective"):
            raw_item = payload.get("item")
            if not isinstance(raw_item, str) or not raw_item.strip():
                self._json(400, {"ok": False, "error": "missing item"})
                return
            item = raw_item.strip()
        if action == "guidance":
            raw_text = payload.get("text")
            guidance_text = (raw_text.strip() if isinstance(raw_text, str) and raw_text.strip()
                             else reason_text)
        if action == "retrospective":
            raw_human = payload.get("human")
            human = raw_human.strip() if isinstance(raw_human, str) else ""

        control = server.control
        if control is None:
            self._json(503, {"ok": False, "error": "control unavailable"})
            return
        try:
            if action == "pause":
                state = control.pause(reason_text)
            elif action == "resume":
                state = control.resume(reason_text, actor)
            elif action == "stop":
                state = control.stop(reason_text)
            elif action == "restart":
                state = control.restart(reason_text)
            elif action == "decide":
                state = control.decide(gate, decision, actor, answer)
            elif action == "guidance":
                state = control.guidance(item, guidance_text, actor)
            else:
                state = control.retrospective(item, reason_text, human, actor)
        except (Refused, ValueError, KeyError) as exc:
            self._json(400, {"ok": False, "action": action, "error": str(exc)})
            return
        except Exception as exc:
            self._json(500, {"ok": False, "action": action, "error": str(exc) or type(exc).__name__})
            return
        if form_mode:
            self._reply(303, "text/html; charset=utf-8", b"",
                        headers={"Location": self._redirect_target()})
        else:
            self._json(200, {"ok": True, "action": action, "state": state})

    def _reply(self, status: int, content_type: str, body: bytes,
               headers: Mapping[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        self._reply(status, "application/json; charset=utf-8", body)

    def log_message(self, *args: Any) -> None:
        """Stay quiet; the CLI prints the one URL a reader needs."""


class _DashboardServer(http_server.ThreadingHTTPServer):
    """Threading server carrying the snapshot provider, control surface and transcript root.

    Each connection gets its own thread, so one slow or idle viewer cannot
    block the others. The read handler stays read-only; control calls invoke the
    injected control surface, which owns every delegated state change.
    """

    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]]
    state_dir: Path | str | None
    control: Any
    csrf_token: str

    def __init__(
        self,
        address: tuple[str, int],
        snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
        state_dir: Path | str | None,
        *,
        control: Any = None,
        csrf_token: str | None = None,
    ) -> None:
        self.snapshot = snapshot
        self.state_dir = state_dir
        self.control = control
        self.csrf_token = csrf_token or secrets.token_urlsafe(32)
        super().__init__(address, _DashboardHandler)


def make_server(
    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
    state_dir: Path | str | None = None,
    *,
    control: Any = None,
    csrf_token: str | None = None,
) -> _DashboardServer:
    """Bind the dashboard to a free loopback port; return the idle server.

    ``snapshot`` may be a mapping or a zero-argument provider callable; a
    provider is invoked per request so the pages rebuild current state while
    the server itself remains stateless. ``control`` is the delegated action
    surface for ``POST /api/control``; ``csrf_token`` is the per-process token
    embedded in pages and required on control calls. There is no host
    argument on purpose: the dashboard exposes ledger and transcript data, so
    it must never listen on anything but the loopback address, and a caller
    cannot widen that.
    """
    return _DashboardServer(("127.0.0.1",0), snapshot, state_dir, control=control, csrf_token=csrf_token)


def serve(
    snapshot: Mapping[str, Any] | Callable[[], Mapping[str, Any]],
    state_dir: Path | str | None = None,
    port: int = 0,
    *,
    control: Any = None,
    csrf_token: str | None = None,
) -> None:
    """Print the dashboard URL and serve until Ctrl-C.

    ``snapshot`` may be a mapping or a per-request provider callable. An
    explicit port chooses the port and nothing else: the bind address stays
    the loopback one make_server uses, so a chosen port cannot widen what the
    dashboard exposes. Zero keeps the ephemeral bind.
    """
    if port == 0:
        server = (
            make_server(snapshot, state_dir)
            if control is None and csrf_token is None
            else make_server(snapshot, state_dir, control=control, csrf_token=csrf_token)
        )
    else:
        server = (
            _DashboardServer(("127.0.0.1", port), snapshot, state_dir)
            if control is None and csrf_token is None
            else _DashboardServer(("127.0.0.1", port), snapshot, state_dir,
                                  control=control, csrf_token=csrf_token)
        )
    address = server.server_address
    host, port = str(address[0]), int(address[1])
    print(f"Sofa dashboard: http://{host}:{port}/ (Ctrl-C stops it)", flush=True)
    with suppress(KeyboardInterrupt):
        server.serve_forever()
    server.server_close()
