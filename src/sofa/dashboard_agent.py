"""Sidebar agent bridge for the loopback dashboard.

The bridge owns one operator-facing conversation and an optional managed OpenCode CLI child.
It sits outside the read-only dashboard handler: browser context updates are allow-listed and
bounded, replies stream as Server-Sent Events, and any proposed control action executes only
through ``ControlSurface`` after an explicit confirmation request.
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from diwan import Refused

CONTEXT_KEYS = frozenset({"tab", "path", "title", "filters", "selected", "visible", "counts", "summary"})
PROPOSAL_ACTIONS = frozenset({"pause", "resume", "stop", "restart", "decide", "guidance", "retrospective"})
PROPOSE_LINE = re.compile(r"^\s*PROPOSE\s+(\{.*\})\s*$", re.MULTILINE)
MAX_TEXT = 4000
MAX_CONTEXT_ITEMS = 20


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_context(value: Any, depth: int = 0) -> Any:
    if depth > 3:
        return None
    if isinstance(value, str):
        return value[:300]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, child in list(value.items())[:MAX_CONTEXT_ITEMS]:
            if not isinstance(key, str) or key.startswith("_") or len(key) > 60:
                continue
            cleaned = _clean_context(child, depth + 1)
            if cleaned is not None:
                out[key] = cleaned
        return out
    if isinstance(value, (list, tuple)):
        return [cleaned for child in list(value)[:MAX_CONTEXT_ITEMS]
                if (cleaned := _clean_context(child, depth + 1)) is not None]
    return str(value)[:300]


class OpenCodeRunner:
    """Managed OpenCode CLI session used by the dashboard sidebar.

    Each turn starts one ``opencode run --standalone --format json`` child tracked by the
    bridge; the same OpenCode session id is reused so follow-up questions keep context.
    ``stop`` terminates an in-flight child, and any failure returns a short safe message
    to the bridge instead of raising through the HTTP handler.
    """

    def __init__(self, repo: Path | str | None = None, *, model: str | None = None,
                 session: str = "ses_dashboard", timeout: int = 120):
        self.repo = Path(repo) if repo else Path.cwd()
        self.model = model or os.environ.get("SOFA_DASHBOARD_AGENT_MODEL")
        self.session = session
        self.timeout = timeout
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()

    def start(self) -> "OpenCodeRunner":
        return self

    def stop(self) -> None:
        with self._lock:
            process = self._process
            self._process = None
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=3)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass

    def __call__(self, prompt: str, context: Mapping[str, Any]) -> Any:
        binary = shutil.which("opencode")
        if binary is None:
            raise RuntimeError("OpenCode is not installed on this host")
        command = [binary, "run", "--standalone", "--format", "json",
                   "--session", self.session, "--title", "Sofa dashboard assistant"]
        if self.model:
            command += ["--model", self.model]
        command.append(prompt)
        cwd = self.repo if self.repo.is_dir() else Path.cwd()
        env = dict(os.environ)
        env["OPENCODE_DISABLE_AUTOUPDATE"] = "1"
        env["OPENCODE_DISABLE_FILEWATCHER"] = "1"
        with self._lock:
            process = subprocess.Popen(command, cwd=str(cwd), env=env,
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL)
            self._process = process
        try:
            raw, _ = process.communicate(timeout=self.timeout)
        except subprocess.TimeoutExpired:
            self.stop()
            raise RuntimeError("OpenCode sidebar turn timed out") from None
        finally:
            with self._lock:
                if self._process is process:
                    self._process = None
        if process.returncode:
            raise RuntimeError("OpenCode exited with status " + str(process.returncode))
        fragments: list[str] = []
        for line in (raw or b"").decode("utf-8", "replace").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            part = event.get("part")
            if event.get("type") == "text" and isinstance(part, dict) and isinstance(part.get("text"), str):
                fragments.append(part["text"])
        text = "".join(fragments).strip()
        if not text:
            raise RuntimeError("OpenCode returned no assistant text")
        return text


class DashboardAgent:
    """One managed sidebar session with SSE subscribers and confirmed control proposals."""

    def __init__(self, *, control: Any = None, runner: Callable[[str, Mapping[str, Any]], Any] | None = None,
                 repo: Path | str | None = None, session: str = "ses_dashboard"):
        self.control = control
        self.repo = Path(repo) if repo else None
        self.session = session
        self.runner = runner or OpenCodeRunner(self.repo, session=session)
        self.messages: list[dict[str, Any]] = []
        self.proposals: dict[str, dict[str, Any]] = {}
        self.context: dict[str, Any] = {}
        self._subscribers: list[queue.Queue[dict[str, Any]]] = []
        self._lock = threading.RLock()
        self._closed = False
        self._busy = False
        self._counter = 0

    def start(self) -> "DashboardAgent":
        start = getattr(self.runner, "start", None)
        if callable(start):
            start()
        return self

    def stop(self) -> None:
        with self._lock:
            self._closed = True
            subscribers = list(self._subscribers)
            self._subscribers.clear()
        stop = getattr(self.runner, "stop", None)
        if callable(stop):
            stop()
        for subscriber in subscribers:
            try:
                subscriber.put_nowait({"type": "closed", "data": {"ok": False}})
            except Exception:
                pass

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        subscriber: queue.Queue[dict[str, Any]] = queue.Queue()
        with self._lock:
            self._subscribers.append(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            if subscriber in self._subscribers:
                self._subscribers.remove(subscriber)

    def _emit(self, kind: str, data: Any) -> None:
        event = {"type": kind, "data": data}
        with self._lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(event)
            except Exception:
                pass

    def _next_id(self, prefix: str) -> str:
        with self._lock:
            self._counter += 1
            return f"{prefix}-{self._counter}"

    def state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ok": True,
                "session": self.session,
                "running": not self._closed,
                "busy": self._busy,
                "messages": list(self.messages[-100:]),
                "proposals": list(self.proposals.values()),
                "context": dict(self.context),
            }

    def update_context(self, context: Any) -> dict[str, Any]:
        if not isinstance(context, Mapping):
            raise ValueError("context must be a JSON object")
        cleaned = {}
        for key in CONTEXT_KEYS:
            if key in context:
                value = _clean_context(context[key])
                if value is not None:
                    cleaned[key] = value
        with self._lock:
            self.context = cleaned
        self._emit("context", cleaned)
        return cleaned

    def _add_message(self, role: str, text: str, *, error: bool = False) -> dict[str, Any]:
        message = {"id": self._next_id("msg"), "role": role, "text": text, "error": error,
                   "at": _utcnow()}
        with self._lock:
            self.messages.append(message)
            if len(self.messages) > 200:
                self.messages = self.messages[-200:]
        self._emit("message", message)
        return message

    def _prompt(self, text: str, context: Mapping[str, Any]) -> str:
        return (
            "You are the Sofa dashboard assistant. Explain the current Sofa state to the operator, "
            "draft issues or workflow suggestions, and never claim a change was performed. "
            "A written change must wait for operator confirmation. If you want to propose one "
            "control action, include one line `PROPOSE {\"action\": ..., \"payload\": {...}, "
            "\"summary\": ...}` using only pause, resume, stop, restart, decide, guidance or "
            "retrospective; it is shown for confirmation and is not executed automatically.\n\n"
            "Current dashboard context (allow-listed):\n" + json.dumps(context, sort_keys=True,
                                                                      default=str) +
            "\n\nOperator message:\n" + text
        )

    @staticmethod
    def _proposal_from_reply(reply: Any) -> tuple[str, dict[str, Any] | None]:
        if isinstance(reply, Mapping):
            text = str(reply.get("reply") or reply.get("text") or "").strip()
            raw = reply.get("proposal")
            proposal = dict(raw) if isinstance(raw, Mapping) else None
            return text or "(no reply)", proposal
        text = str(reply or "").strip()
        proposal = None
        match = PROPOSE_LINE.search(text)
        if match:
            try:
                raw = json.loads(match.group(1))
            except ValueError:
                raw = None
            if isinstance(raw, dict):
                proposal = dict(raw)
            text = PROPOSE_LINE.sub("", text).strip()
        return text or "(no reply)", proposal

    def _register_proposal(self, raw: Mapping[str, Any]) -> dict[str, Any] | None:
        action = str(raw.get("action") or "").strip()
        payload = raw.get("payload", {})
        if action not in PROPOSAL_ACTIONS or not isinstance(payload, Mapping):
            return None
        with self._lock:
            proposal_id = self._next_id("prop")
            record = {"id": proposal_id, "action": action,
                      "payload": _clean_context(dict(payload)) or {},
                      "summary": str(raw.get("summary") or action)[:300],
                      "status": "pending", "at": _utcnow(), "result": None}
            self.proposals[proposal_id] = record
        self._emit("proposal", record)
        return record

    def send(self, text: str) -> dict[str, Any]:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("message text is required")
        if len(text) > MAX_TEXT:
            raise ValueError("message text is too long")
        with self._lock:
            if self._busy:
                raise Refused("sidebar agent is already busy")
            self._busy = True
        try:
            message = self._add_message("user", text.strip())
        except Exception:
            with self._lock:
                self._busy = False
            raise
        thread = threading.Thread(target=self._work, args=(text.strip(),), daemon=True,
                                  name="sofa-dashboard-agent")
        try:
            thread.start()
        except Exception:
            with self._lock:
                self._busy = False
            raise
        return {"ok": True, "message": message, "pending": True}

    def _work(self, text: str) -> None:
        with self._lock:
            context = dict(self.context)
        try:
            reply = self.runner(self._prompt(text, context), context)
            reply_text, raw_proposal = self._proposal_from_reply(reply)
            self._add_message("assistant", reply_text)
            if raw_proposal:
                self._register_proposal(raw_proposal)
        except Exception as exc:  # noqa: BLE001 - sidebar failures are visible text, not a handler crash
            message = str(exc) or type(exc).__name__
            self._add_message("assistant", "Agent unavailable: " + message[:400], error=True)
        finally:
            with self._lock:
                self._busy = False
            self._emit("status", {"busy": False, "running": not self._closed})

    def confirm(self, proposal_id: str, confirm: bool = True) -> dict[str, Any]:
        with self._lock:
            proposal = self.proposals.get(proposal_id)
            if proposal is None:
                raise ValueError("unknown proposal")
            if proposal["status"] != "pending":
                raise Refused("proposal already " + str(proposal["status"]))
        if not confirm:
            proposal["status"] = "rejected"
            proposal["result"] = {"ok": False, "error": "rejected by operator"}
            self._emit("proposal", proposal)
            return {"ok": True, "proposal": proposal}
        if self.control is None:
            raise Refused("control unavailable")
        action, payload = proposal["action"], dict(proposal.get("payload") or {})
        try:
            if action == "pause":
                state = self.control.pause(str(payload.get("reason") or "operator"))
            elif action == "resume":
                state = self.control.resume(str(payload.get("reason") or "operator"),
                                            str(payload.get("actor") or "operator"))
            elif action == "stop":
                state = self.control.stop(str(payload.get("reason") or "operator"))
            elif action == "restart":
                state = self.control.restart(str(payload.get("reason") or "operator"))
            elif action == "decide":
                state = self.control.decide(str(payload.get("gate") or ""),
                                            str(payload.get("decision") or ""),
                                            str(payload.get("actor") or "operator"),
                                            str(payload.get("answer") or payload.get("reason") or ""))
            elif action == "guidance":
                state = self.control.guidance(str(payload.get("item") or ""),
                                              str(payload.get("text") or payload.get("reason") or ""),
                                              str(payload.get("actor") or "operator"))
            else:
                state = self.control.retrospective(str(payload.get("item") or ""),
                                                   str(payload.get("reason") or "operator"),
                                                   str(payload.get("human") or ""),
                                                   str(payload.get("actor") or "operator"))
        except Exception as exc:  # noqa: BLE001 - delegated refusal is recorded for the operator
            proposal["status"] = "failed"
            proposal["result"] = {"ok": False, "error": str(exc) or type(exc).__name__}
            self._emit("proposal", proposal)
            return {"ok": False, "proposal": proposal, "error": proposal["result"]["error"]}
        proposal["status"] = "confirmed"
        proposal["result"] = {"ok": True, "state": state}
        self._emit("proposal", proposal)
        return {"ok": True, "proposal": proposal, "state": state}
