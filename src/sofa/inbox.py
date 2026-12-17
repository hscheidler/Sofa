"""Two channels over one decision store: a CLI view and a stdlib ``http.server`` page.

Both call ``waiting_rows`` for what to show and ``decisions.answer`` for what to write, so
neither keeps channel-local state and an answer from either lands exactly what a direct
``decide`` call lands. A chat adapter may slot behind ``Channel`` later; no transport is
invented here.
"""

from __future__ import annotations

import html
import secrets
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Protocol
from urllib.parse import parse_qs

from diwan import Refused

from .decisions import answer as decide_answer
from .planning import need, rows as store_rows, text

Row = dict[str, Any]
FIELDS = ("id", "waiter", "question", "owner", "state", "deadline")


class Channel(Protocol):
    """One view of one store: render the waiting rows, answer one gate."""

    def render(self, rows: Sequence[Row]) -> list[Row]:
        """Return the rows this channel shows, unchanged in content and order."""
        ...

    def answer(self, gate: str, action: str, answer: str, actor: str) -> Row:
        """Answer the decision named by ``gate``; the stored record is the one ``decide`` writes."""
        ...


def waiting_rows(store: Any) -> list[Row]:
    """Waiting decisions as rows carrying the decisive fields, in one stable order.

    Both channels call this one read, so identical rows are not a promise each channel keeps
    separately. ``id`` is the gate and ``waiter`` the item it blocks: the operator may answer by
    either name, and ``decide`` remains the only writer of the decision record.
    """
    found: list[Row] = []
    for item in store_rows(store, "--label", "sofa:waiting"):
        sofa = (item.get("metadata") or {}).get("sofa") or {}
        need(isinstance(sofa, dict), "waiter metadata.sofa is not a mapping")
        decision = sofa.get("decision") or {}
        need(isinstance(decision, dict), "decision record is not a mapping")
        if decision.get("state") != "waiting":
            continue
        found.append({
            "id": decision.get("id"),
            "waiter": item.get("id"),
            "question": decision.get("question"),
            "owner": decision.get("owner"),
            "state": decision.get("state"),
            "deadline": decision.get("deadline"),
        })
    found.sort(key=lambda row: (str(row["deadline"]), str(row["id"])))
    return found


def _gate_id(store: Any, handle: str) -> str:
    """Resolve the operator's handle: a gate id, or the waiting item that names its gate.

    An operator answers the row they see, and a row carries both names; resolving here keeps
    ``decide`` the only place that checks owner, action, deadline and gate shape. A handle that
    resolves to neither is a named refusal, not a bare lookup error.
    """
    handle = text(handle, "inbox handle")
    item = store.issue(handle)
    if item.get("type") == "gate":
        return handle
    sofa = (item.get("metadata") or {}).get("sofa") or {}
    need(isinstance(sofa, dict), "waiter metadata.sofa is not a mapping")
    decision = sofa.get("decision") or {}
    need(isinstance(decision, dict), "decision record is not a mapping")
    return text(decision.get("id"), "decision gate")


class _StoreChannel:
    """Shared body of both channels: one store, one answer path, no local state."""

    def __init__(self, store: Any) -> None:
        self._store = store

    def render(self, rows: Sequence[Row]) -> list[Row]:
        return [dict(row) for row in rows]

    def answer(self, gate: str, action: str, answer: str, actor: str) -> Row:
        return decide_answer(self._store, _gate_id(self._store, gate), action, actor, answer)


def cli_channel(store: Any) -> Channel:
    """The command-line view of ``store``: it prints exactly the rows ``waiting_rows`` returns."""
    return _StoreChannel(store)


def web_channel(store: Any) -> Channel:
    """The HTTP view of ``store``: its page renders the same rows and posts to the same answer."""
    return _StoreChannel(store)


def page(rows: Sequence[Row], token: str = "") -> str:
    """One HTML table over the same rows; each row's form POSTs the same answer call."""
    head = "".join(f"<th>{html.escape(name)}</th>" for name in FIELDS)
    body = []
    for row in rows:
        cells = "".join(f"<td>{html.escape(str(row[name]))}</td>" for name in FIELDS)
        form = (
            '<td><form method="post" action="/answer">'
            f'<input type="hidden" name="gate" value="{html.escape(str(row["id"]))}">'
            f'<input type="hidden" name="token" value="{html.escape(token)}">'
            '<input type="hidden" name="action" value="approved">'
            '<input name="answer" required>'
            '<input name="actor" required placeholder="operator">'
            '<button type="submit">Approve</button>'
            "</form></td>"
        )
        body.append("<tr>" + cells + form + "</tr>")
    return (
        '<!doctype html><html><head><meta charset="utf-8"><title>Sofa inbox</title></head>'
        "<body><table><thead><tr>" + head + "<th>answer</th></tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table></body></html>"
    )


def handler(store: Any, channel: Channel | None = None,
            token: str | None = None) -> type[BaseHTTPRequestHandler]:
    """Build the stdlib handler: GET renders the rows, POST answers, nothing is logged."""
    view: Channel = channel or web_channel(store)
    guard = secrets.token_urlsafe(32) if token is None else token

    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def log_message(self, *args: Any) -> None:
            pass  # Gate ids and answers are operator data; never write them to a log line.

        def do_GET(self) -> None:
            if self.path != "/":
                self.send_error(404)
                return
            try:
                data = page(view.render(waiting_rows(store)), guard).encode("utf-8")
            except Refused as exc:
                self.send_error(400, str(exc))
                return
            except Exception as exc:
                self.send_error(500, str(exc))
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            if self.path != "/answer":
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                self.send_error(400)
                return
            if not 0 < size <= 65536:
                self.send_error(400)
                return
            try:
                form = parse_qs(self.rfile.read(size).decode("utf-8", errors="replace"))
                given = (form.get("token") or [""])[0]
                if not secrets.compare_digest(given.encode("utf-8"), guard.encode("utf-8")):
                    self.send_error(400, "answer token mismatch")
                    return
                view.answer((form.get("gate") or [""])[0], (form.get("action") or [""])[0],
                            (form.get("answer") or [""])[0], (form.get("actor") or [""])[0])
            except Refused as exc:
                self.send_error(400, str(exc))
                return
            except Exception as exc:
                self.send_error(500, str(exc))
                return
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

    return Handler


def serve(store: Any, host: str = "127.0.0.1", port: int = 0,
          token: str | None = None) -> ThreadingHTTPServer:
    """Bind the page on the loopback origin; the caller owns ``serve_forever`` and shutdown."""
    return ThreadingHTTPServer((host, port), handler(store, token=token))
