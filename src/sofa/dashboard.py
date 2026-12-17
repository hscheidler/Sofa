"""Read-only dashboard data for the Sofa project.

``build`` reads the issues once through ``store.list()`` and groups them:

- queue: the ``sofa:q-<name>`` label (src/sofa/storage.py:88)
- step: the ``sofa:next-<step>`` label, else ``sofa:step-pending``
  (src/sofa/storage.py:94-96), else the ``sofa.next_step`` metadata key

An issue is counted at most once per group. ``build`` and ``render`` never
write and never mutate the store; ``render`` prints the data through the
project's markdown table helper (``sofa.report._table``). ``make_server`` and
``serve`` add the two read-only HTTP routes on the loopback address only: the
listener binds ``127.0.0.1`` and nothing else
(docs/design/dashboard-design.md), so the dashboard cannot be reached from
another machine. The routes are a snapshot page and the step transcripts
under ``<state_dir>/steps``.
"""

from __future__ import annotations

import html
import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import suppress
from http import server as http_server
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote, urlsplit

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


def _rows(values: Sequence[Any]) -> list[str]:
    """Render snapshot entries as table rows; every cell is escaped."""
    rows: list[str] = []
    for value in values:
        if isinstance(value, Mapping):
            cells = "".join(
                f"<td>{_esc(_text(value[name]))}</td>"
                for name in sorted(value, key=str)
            )
        else:
            cells = f"<td>{_esc(_text(value))}</td>"
        rows.append(f"<tr>{cells}</tr>")
    return rows


def _html(snapshot: Mapping[str, Any]) -> bytes:
    """Render the snapshot as one self-contained HTML page.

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
        "</head>",
        "<body>",
        f"<h1>Sofa dashboard: {project}</h1>",
    ]
    for key in sorted(snapshot, key=str):
        value = snapshot[key]
        heading = f"<h2>{_esc(key)}</h2>"
        if isinstance(value, Mapping):
            lines.append(heading)
            lines.append("<table>")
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
            lines.append(f"<p>{_esc(key)}: {_esc(_text(value))}</p>")
    lines.extend(["</body>", "</html>", ""])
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


class _DashboardHandler(http_server.BaseHTTPRequestHandler):
    """Answer the three read-only dashboard routes; anything else is 404."""

    # The base handler closes an idle connection on this timeout, so a
    # silent client cannot hold a request thread open indefinitely.
    timeout = 30

    def do_GET(self) -> None:
        server = cast(_DashboardServer, self.server)
        path = urlsplit(self.path).path
        if path == "/":
            self._reply(200, "text/html; charset=utf-8", _html(server.snapshot))
            return
        if path == "/api/snapshot":
            payload = json.dumps(server.snapshot, sort_keys=True, default=str)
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
    """Threading server carrying the snapshot and transcript root to the handler.

    Each connection gets its own thread, so one slow or idle viewer cannot
    block the others; the routes stay read-only either way.
    """

    snapshot: Mapping[str, Any]
    state_dir: Path | str | None

    def __init__(
        self,
        address: tuple[str, int],
        snapshot: Mapping[str, Any],
        state_dir: Path | str | None,
    ) -> None:
        self.snapshot = snapshot
        self.state_dir = state_dir
        super().__init__(address, _DashboardHandler)


def make_server(
    snapshot: Mapping[str, Any], state_dir: Path | str | None = None
) -> _DashboardServer:
    """Bind the dashboard to a free loopback port; return the idle server.

    There is no host argument on purpose: the dashboard exposes ledger and
    transcript data, so it must never listen on anything but the loopback
    address, and a caller cannot widen that.
    """
    return _DashboardServer(("127.0.0.1",0), snapshot, state_dir)


def serve(
    snapshot: Mapping[str, Any],
    state_dir: Path | str | None = None,
    port: int = 0,
) -> None:
    """Print the dashboard URL and serve until Ctrl-C.

    An explicit port chooses the port and nothing else: the bind address stays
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

