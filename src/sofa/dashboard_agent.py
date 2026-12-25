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
import secrets
import shutil
import subprocess
import threading
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from diwan import Refused

CONTEXT_KEYS = frozenset({"tab", "path", "title", "filters", "selected", "visible", "counts",
                          "summary", "timezone"})
PROPOSAL_ACTIONS = frozenset({"pause", "resume", "stop", "restart", "decide", "guidance", "retrospective"})
PROPOSE_LINE = re.compile(r"^\s*PROPOSE\s+(\{.*\})\s*$", re.MULTILINE)
# Operator messages travel as one argv string to `opencode run`. Linux caps a single argv entry at
# 128 KiB, so allow 64 KiB here, leaving headroom for the runner preamble and dashboard context.
MAX_TEXT = 64_000
MAX_CONTEXT_ITEMS = 20


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_session_id() -> str:
    return "ses_" + secrets.token_hex(16)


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


def _route_model(route: Mapping[str, Any]) -> str:
    """The OpenCode ``provider/model`` string for a resolved registry route."""
    provider = str(route.get("provider") or "")
    upstream = str(route.get("upstream") or route.get("model") or "")
    if route.get("kind") == "hosted" and provider and upstream:
        return f"{provider}/{upstream}"
    return upstream or str(route.get("model") or "")


def _route_for_openrouter_model(model: str) -> dict[str, Any] | None:
    """Resolve an explicit ``openrouter/<upstream>`` override through the registry provider table."""
    provider_name, sep, upstream = model.partition("/")
    if not sep or not provider_name or not upstream:
        return None
    from . import model_pools
    from .project_config import registry_document
    provider = model_pools.providers(registry_document()).get(provider_name)
    if not isinstance(provider, Mapping):
        return None
    return {
        "model": upstream,
        "provider": provider_name,
        "kind": provider.get("kind"),
        "base": provider.get("base_url"),
        "key_ref": provider.get("key_ref"),
        "upstream": upstream,
    }


def _assistant_route() -> dict[str, Any]:
    """The configured default route from the registry's assistant pool."""
    from . import model_pools
    from .project_config import registry_document
    return model_pools.resolve(registry_document(), model_pools.ASSISTANT_POOL)


def _route_secret(route: Mapping[str, Any]) -> str:
    """Read the provider key from the environment or the operator-owned gateway env file."""
    key_ref = str(route.get("key_ref") or "env:OPENROUTER_API_KEY")
    env_name = key_ref.split(":", 1)[1] if key_ref.startswith("env:") else ""
    if not env_name:
        raise RuntimeError("assistant model route has no supported key reference")
    value = os.environ.get(env_name)
    if value:
        return value
    try:
        from . import gateway_admin
        binding = gateway_admin.load_binding()
        values = gateway_admin.read_env_file(binding.get("env_file", ""))
        value = values.get(env_name)
        if value:
            return value
    except Exception:
        pass
    raise RuntimeError(f"assistant model needs {env_name} in the dashboard environment or gateway env file")


def _opencode_config(route: Mapping[str, Any], model: str) -> dict[str, Any]:
    """OpenCode configuration for a registry model route, without relying on interactive auth."""
    provider = str(route.get("provider") or "")
    upstream = str(route.get("upstream") or route.get("model") or "")
    base = str(route.get("base") or "")
    if not provider or not upstream or not base:
        raise RuntimeError("assistant model route needs a provider endpoint")
    key = _route_secret(route)
    display = f"{provider}/{upstream}"
    return {
        "enabled_providers": [provider],
        "provider": {provider: {
            "npm": "@ai-sdk/openai-compatible",
            "name": provider,
            "options": {"baseURL": base.rstrip("/"), "apiKey": key, "includeUsage": True},
            "models": {upstream: {"name": display}},
        }},
        "model": model,
        "small_model": model,
        "snapshot": False,
        "share": "disabled",
        # Full workspace access: the assistant can read, edit, write and run shell commands,
        # tests and git in the project checkout, like an operator coding session.
        "permission": {"*": "allow"},
        "compaction": {"auto": True},
        "agent": {"title": {"disable": True}, "summary": {"disable": True}},
    }


class OpenCodeRunner:
    """Managed OpenCode CLI session used by the dashboard sidebar.

    Each turn starts one ``opencode run --standalone --format json`` child tracked by the
    bridge; the same OpenCode session id is reused so follow-up questions keep context until
    the operator starts a fresh session. ``stop`` terminates an in-flight child, and any
    failure returns a short safe message to the bridge instead of raising through the HTTP
    handler.
    """

    DEFAULT_MODEL = "opencode/deepseek-v4.1-flash-free"

    def __init__(self, repo: Path | str | None = None, *, model: str | None = None,
                 session: str = "ses_dashboard", timeout: int | None = None,
                 ledger_path: Path | str | None = None):
        self.repo = Path(repo) if repo else Path.cwd()
        self.ledger_path = Path(ledger_path) if ledger_path is not None else None
        self._route: dict[str, Any] | None = None
        chosen = model or os.environ.get("SOFA_DASHBOARD_AGENT_MODEL")
        if chosen:
            self.model = chosen
            if chosen.startswith("openrouter/"):
                with suppress(Exception):
                    self._route = _route_for_openrouter_model(chosen)
        else:
            try:
                route = _assistant_route()
                self._route = route
                self.model = _route_model(route)
            except Exception:
                self.model = self.DEFAULT_MODEL
        self.session = session
        if timeout is None:
            try:
                timeout = int(os.environ.get("SOFA_DASHBOARD_AGENT_TIMEOUT", "3600"))
            except ValueError:
                timeout = 3600
            if timeout <= 0:
                timeout = 3600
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

    def reset_session(self, session: str | None = None) -> str:
        """Stop any in-flight turn and switch to a fresh OpenCode session id."""
        self.stop()
        with self._lock:
            self.session = session or new_session_id()
            return self.session

    @staticmethod
    def _usage_events(raw: bytes | str, session: str = "ses_dashboard") -> list[dict[str, Any]]:
        """Provider-reported step usage from OpenCode's JSON event stream.

        OpenCode emits one ``step_finish`` event per model request with its cost and token counts;
        those events are the only per-request usage the dashboard bridge can record in the ledger.
        """
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw or "")
        usages: list[dict[str, Any]] = []
        for line in text.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict) or event.get("type") != "step_finish":
                continue
            part = event.get("part")
            if not isinstance(part, dict) or part.get("type") != "step-finish":
                continue
            tokens = part.get("tokens")
            if not isinstance(tokens, dict):
                continue
            raw_in, raw_out = tokens.get("input"), tokens.get("output")
            if any(type(v) is not int or v < 0 for v in (raw_in, raw_out)):
                continue
            raw_cost = part.get("cost", 0)
            if isinstance(raw_cost, bool) or not isinstance(raw_cost, (int, float)) or raw_cost < 0:
                continue
            message_id = part.get("messageID") or part.get("id") or f"step-{len(usages)}"
            usages.append({
                "receipt": f"assistant:{session}:{message_id}",
                "tokens": {"input": raw_in, "output": raw_out},
                "cost_usd": float(raw_cost),
            })
        return usages

    def _ledger_route(self) -> tuple[str, str, float, float]:
        route = self._route or {}
        provider = str(route.get("provider") or "")
        model = str(route.get("upstream") or route.get("model") or "")
        if not provider or not model:
            provider, sep, rest = str(self.model).partition("/")
            if not sep or not provider or not rest:
                provider, model = "opencode", str(self.model or "assistant")
            else:
                model = rest
        rates = route.get("input_rate"), route.get("output_rate")
        input_rate = float(rates[0]) if isinstance(rates[0], (int, float)) and not isinstance(rates[0], bool) else 0.0
        output_rate = float(rates[1]) if isinstance(rates[1], (int, float)) and not isinstance(rates[1], bool) else 0.0
        return provider, model, input_rate, output_rate

    def _record_usage(self, raw: bytes | str, session: str | None = None) -> None:
        if self.ledger_path is None:
            return
        session = session or self.session
        usages = self._usage_events(raw, session)
        if not usages:
            return
        from diwan import Ledger
        provider, model, input_rate, output_rate = self._ledger_route()
        ledger = Ledger(self.ledger_path)
        try:
            ledger.record_assistant_turn(session, provider, model, usages,
                                         input_usd_per_token=input_rate,
                                         output_usd_per_token=output_rate)
        except Exception:
            # Cost recording must not discard an otherwise completed assistant reply.
            pass
        finally:
            ledger.close()

    @staticmethod
    def _decode_output(raw: bytes | str) -> str:
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw or "")
        fragments: list[str] = []
        errors: list[str] = []
        for line in text.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "error":
                error = event.get("error")
                if isinstance(error, dict):
                    raw_data = error.get("data")
                    data = raw_data if isinstance(raw_data, dict) else {}
                    message = error.get("message") or data.get("message") or error.get("type")
                    if message:
                        errors.append(" ".join(str(message).split())[:500])
                elif error:
                    errors.append(" ".join(str(error).split())[:500])
            part = event.get("part")
            if event.get("type") == "text" and isinstance(part, dict) and isinstance(part.get("text"), str):
                fragments.append(part["text"])
        if errors:
            raise RuntimeError(errors[0])
        result = "".join(fragments).strip()
        if not result:
            raise RuntimeError("OpenCode returned no assistant text")
        return result

    def __call__(self, prompt: str, context: Mapping[str, Any]) -> Any:
        binary = shutil.which("opencode")
        if binary is None:
            raise RuntimeError("OpenCode is not installed on this host")
        turn_session = self.session
        command = [binary, "run", "--standalone", "--format", "json", "--auto",
                   "--session", turn_session, "--title", "Sofa dashboard assistant"]
        if self.model:
            command += ["--model", self.model]
        command.append(prompt)
        cwd = self.repo if self.repo.is_dir() else Path.cwd()
        env = dict(os.environ)
        env["OPENCODE_DISABLE_AUTOUPDATE"] = "1"
        env["OPENCODE_DISABLE_FILEWATCHER"] = "1"
        if self._route is not None:
            env["OPENCODE_CONFIG_CONTENT"] = json.dumps(_opencode_config(self._route, self.model))
            env["OPENCODE_CONFIG_PROJECT_DISABLE"] = "1"
            env["OPENCODE_DISABLE_MODELS_FETCH"] = "1"
            env["OPENCODE_DISABLE_FREE_MODELS"] = "1"
            env["OPENCODE_DISABLE_FFF"] = "1"
            env["OPENCODE_DISABLE_CLAUDE_CODE"] = "1"
        with self._lock:
            process = subprocess.Popen(command, cwd=str(cwd), env=env,
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE)
            self._process = process
        try:
            raw, stderr = process.communicate(timeout=self.timeout)
        except subprocess.TimeoutExpired:
            self.stop()
            raise RuntimeError("OpenCode sidebar turn timed out") from None
        finally:
            with self._lock:
                if self._process is process:
                    self._process = None
        self._record_usage(raw or b"", turn_session)
        try:
            return self._decode_output(raw or b"")
        except RuntimeError as exc:
            if process.returncode:
                detail = " ".join((stderr or b"").decode("utf-8", "replace").split())[:200]
                if str(exc) == "OpenCode returned no assistant text":
                    raise RuntimeError("OpenCode exited with status " + str(process.returncode)
                                       + ("(" + detail + ")" if detail else "")) from None
            raise


class DashboardAgent:
    """One managed sidebar session with SSE subscribers and confirmed control proposals."""

    def __init__(self, *, control: Any = None, runner: Callable[[str, Mapping[str, Any]], Any] | None = None,
                 repo: Path | str | None = None, session: str = "ses_dashboard",
                 ledger_path: Path | str | None = None, state_path: Path | str | None = None):
        self.control = control
        self.repo = Path(repo) if repo else None
        self.ledger_path = Path(ledger_path) if ledger_path is not None else None
        self.state_path = Path(state_path) if state_path is not None else None
        saved = self._load_state()
        self.session = str(saved.get("session") or session)
        self.runner = runner or OpenCodeRunner(self.repo, session=self.session, ledger_path=self.ledger_path)
        if saved and hasattr(self.runner, "session"):
            try:
                setattr(self.runner, "session", self.session)
            except Exception:
                pass
        self.model = str(getattr(self.runner, "model", "") or "OpenCode default")
        self.messages: list[dict[str, Any]] = [
            dict(item) for item in saved.get("messages", [])
            if isinstance(item, Mapping) and item.get("role") in ("user", "assistant")
        ] if isinstance(saved.get("messages"), list) else []
        self.proposals: dict[str, dict[str, Any]] = {
            str(key): dict(value) for key, value in saved.get("proposals", {}).items()
            if isinstance(value, Mapping)
        } if isinstance(saved.get("proposals"), Mapping) else {}
        self.context = dict(saved.get("context", {})) if isinstance(saved.get("context"), Mapping) else {}
        self._subscribers: list[queue.Queue[dict[str, Any]]] = []
        self._lock = threading.RLock()
        self._closed = False
        self._busy = False
        self._counter = int(saved.get("counter") or 0)
        if self._counter <= 0:
            ids = [str(m.get("id") or "") for m in self.messages]
            ids += [str(p.get("id") or "") for p in self.proposals.values()]
            for ident in ids:
                _, _, suffix = ident.rpartition("-")
                if suffix.isdigit():
                    self._counter = max(self._counter, int(suffix))
        self._generation = 0

    def _load_state(self) -> dict[str, Any]:
        if self.state_path is None:
            return {}
        try:
            value = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def _save_state(self) -> None:
        if self.state_path is None:
            return
        with self._lock:
            payload = {
                "schema": 1,
                "session": self.session,
                "messages": list(self.messages[-200:]),
                "proposals": dict(self.proposals),
                "context": dict(self.context),
                "counter": self._counter,
                "saved_at": _utcnow(),
            }
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_path.with_name(self.state_path.name + ".tmp")
            tmp.write_text(json.dumps(payload, sort_keys=True, default=str), encoding="utf-8")
            tmp.replace(self.state_path)
        except OSError:
            pass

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
                "model": self.model,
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
            self._save_state()
        self._emit("context", cleaned)
        return cleaned

    def _add_message(self, role: str, text: str, *, error: bool = False,
                     generation: int | None = None) -> dict[str, Any] | None:
        with self._lock:
            if generation is not None and generation != self._generation:
                return None
            message = {"id": self._next_id("msg"), "role": role, "text": text, "error": error,
                       "at": _utcnow()}
            self.messages.append(message)
            if len(self.messages) > 200:
                self.messages = self.messages[-200:]
            self._save_state()
        self._emit("message", message)
        return message

    def _prompt(self, text: str, context: Mapping[str, Any]) -> str:
        return (
            "You are the Sofa dashboard assistant. You have full access to the Sofa project at " +
            str(self.repo if self.repo is not None else Path.cwd()) +
            ": you can read, edit, write and run shell commands, tests and git operations directly, "
            "like an operator coding session. Complete the operator's request end to end when it is a "
            "coding or investigation task, verify your work with the relevant checks, and report what "
            "you actually changed or found; never claim a change or command result that did not happen. "
            "Inspect the repository's instructions, source code, configuration and documentation before "
            "acting. "
            "For a dashboard control action, include one line `PROPOSE {\"action\": ..., \"payload\": "
            "{...}, \"summary\": ...}` using only pause, resume, stop, restart, decide, guidance or "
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
            self._save_state()
        self._emit("proposal", record)
        return record

    def reset(self) -> dict[str, Any]:
        """Clear this conversation and start a fresh OpenCode session."""
        session = new_session_id()
        with self._lock:
            self._generation += 1
            self._busy = False
            self.messages = []
            self.proposals = {}
            self.context = {}
            self.session = session
            self._save_state()
        reset = getattr(self.runner, "reset_session", None)
        if callable(reset):
            reset(session)
        else:
            stop = getattr(self.runner, "stop", None)
            if callable(stop):
                stop()
            if hasattr(self.runner, "session"):
                try:
                    setattr(self.runner, "session", session)
                except Exception:  # noqa: BLE001 - a read-only test double keeps the bridge session
                    pass
        state = self.state()
        self._emit("reset", state)
        return state

    def send(self, text: str) -> dict[str, Any]:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("message text is required")
        if len(text) > MAX_TEXT or len(text.encode("utf-8")) > MAX_TEXT:
            raise ValueError(f"message text is too long (limit {MAX_TEXT} UTF-8 bytes)")
        with self._lock:
            if self._busy:
                raise Refused("sidebar agent is already busy")
            self._busy = True
            generation = self._generation
        self._emit("status", {"busy": True, "running": not self._closed})
        try:
            message = self._add_message("user", text.strip(), generation=generation)
        except Exception:
            with self._lock:
                if generation == self._generation:
                    self._busy = False
            raise
        if message is None:
            return {"ok": True, "message": None, "pending": False}
        thread = threading.Thread(target=self._work, args=(text.strip(), generation), daemon=True,
                                  name="sofa-dashboard-agent")
        try:
            thread.start()
        except Exception:
            with self._lock:
                if generation == self._generation:
                    self._busy = False
            raise
        return {"ok": True, "message": message, "pending": True}

    def _work(self, text: str, generation: int | None = None) -> None:
        with self._lock:
            context = dict(self.context)
            if generation is None:
                generation = self._generation
        try:
            reply = self.runner(self._prompt(text, context), context)
            reply_text, raw_proposal = self._proposal_from_reply(reply)
            if self._add_message("assistant", reply_text, generation=generation) is None:
                return
            if raw_proposal:
                with self._lock:
                    if generation != self._generation:
                        return
                self._register_proposal(raw_proposal)
        except Exception as exc:  # noqa: BLE001 - sidebar failures are visible text, not a handler crash
            message = str(exc) or type(exc).__name__
            self._add_message("assistant", "Agent unavailable: " + message[:400],
                              error=True, generation=generation)
        finally:
            with self._lock:
                current = generation == self._generation
                if current:
                    self._busy = False
            if current:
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
            self._save_state()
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
            self._save_state()
            self._emit("proposal", proposal)
            return {"ok": False, "proposal": proposal, "error": proposal["result"]["error"]}
        proposal["status"] = "confirmed"
        proposal["result"] = {"ok": True, "state": state}
        self._save_state()
        self._emit("proposal", proposal)
        return {"ok": True, "proposal": proposal, "state": state}
