"""Trusted side of a one-turn OpenCode bridge; agents never receive upstream credentials."""

import base64
import ipaddress
import json
import secrets
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from .beads import _NoRedirect
from .ledger import Refused


class NotDispatched(RuntimeError):
    """A trusted adapter proved no inference took place. Only this permits fallback."""


class CredentialsExpired(NotDispatched):
    """The deployment refused authentication before inference. Operator repair required."""


def local_origin(url):
    u = urlsplit(url)
    if not (u.scheme == "http" and u.hostname and ipaddress.ip_address(u.hostname).is_loopback and u.port
            and u.path in ("", "/") and not (u.username or u.password or u.query or u.fragment)):
        raise ValueError("expected a numeric loopback HTTP origin with explicit port")
    return url.rstrip("/")


def local_json(url, headers, data, timeout):
    request = Request(url, headers={"Content-Type": "application/json", **headers},
                      data=json.dumps(data).encode() if data is not None else None)
    with build_opener(ProxyHandler({}), _NoRedirect()).open(request, timeout=timeout) as response:
        return json.load(response), response.headers


class LiteLLM:
    """Operator-owned, single-deployment aliases with retries, caching and proxy fallback disabled.

    db is a read-only DB-API PostgreSQL connection to THIS proxy's spend database.
    deployments maps provider deployment IDs to (proxy alias, validated rate/identity row).
    """
    def __init__(self, origin, key, db, deployments, timeout):
        self.origin, self.auth = local_origin(origin), {"Authorization": "Bearer " + key}
        self.db, self.deployments, self.timeout = db, deployments, timeout

    def health(self, route):
        if sum(r == route for _, r in self.deployments.values()) != 1:
            raise Refused("missing or ambiguous deployment binding")
        if route["provider"] == "copilot":
            if self.db is None:
                raise Refused("missing gateway spend database")
            with self.db.cursor() as cur:
                cur.execute('SELECT request_id, model_id, prompt_tokens, completion_tokens '
                            'FROM "LiteLLM_SpendLogs" LIMIT 0')
            ready, _ = local_json(self.origin + "/health/readiness", self.auth, None, self.timeout)
            if ready.get("status") != "healthy" or ready.get("db") != "connected":
                raise Refused("gateway does not report a connected spend database")
            info, _ = local_json(self.origin + "/key/info", self.auth, None, self.timeout)
            budget = info.get("info", {}).get("max_budget")
            if type(budget) not in (int, float) or not budget > 0:
                raise Refused("gateway key has no enforceable budget")

    def reset_at(self):
        # A model-specific timestamp alone does not renew the whole shared Chufu key.
        data, _ = local_json(self.origin + "/key/info", self.auth, None, self.timeout)
        raw = data["info"].get("budget_reset_at")
        if raw is None:
            return None
        timestamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("gateway reset timestamp has no timezone")
        return int(timestamp.timestamp())

    def infer(self, request, route, messages, max_output):
        self.health(route)
        alias = next(a for a, r in self.deployments.values() if r == route)
        try:
            data, headers = local_json(self.origin + "/v1/chat/completions",
                                       {**self.auth, "x-litellm-call-id": request},
                                       {"model": alias, "messages": messages, "stream": False,
                                        "max_tokens": max_output}, self.timeout)
        except HTTPError as exc:
            with exc:
                try:
                    body = json.load(exc)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    if exc.code not in (401, 403):
                        raise
                    body = None
            error = body.get("error") if isinstance(body, dict) else None
            if isinstance(error, dict) and error.get("type") == "budget_exceeded":
                raise BudgetExceeded("gateway budget-exhausted") from exc
            if exc.code in (401, 403):
                raise CredentialsExpired("deployment authorization refused") from exc
            if exc.code == 404 and isinstance(error, dict) and error.get("code") == "model_not_found":
                raise NotDispatched("pinned model not served") from exc
            raise
        except URLError as exc:
            if isinstance(exc.reason, ConnectionRefusedError):
                raise NotDispatched("connection refused before inference") from exc
            raise
        receipt = headers.get("x-litellm-call-id")
        deployment = headers.get("x-litellm-model-id")
        if receipt != request or deployment not in self.deployments:
            raise Refused("missing authoritative gateway receipt or unknown deployment")
        actual = self.deployments[deployment][1]
        if route["provider"] == "copilot" or actual["provider"] == "copilot":
            with self.db.cursor() as cur:
                cur.execute('SELECT model_id, prompt_tokens, completion_tokens FROM "LiteLLM_SpendLogs" '
                            'WHERE request_id=%s', (receipt,))
                row = cur.fetchone()
            if row is None or row[0] != deployment:
                raise Refused("gateway receipt not yet reconciled to spend DB; do not retry inference")
            tokens = row[1:]
        else:
            tokens = data["usage"]["prompt_tokens"], data["usage"]["completion_tokens"]
        return receipt, actual, *tokens, data.get("choices")


class BudgetExceeded(NotDispatched):
    pass


@contextmanager
def bridge(ledger, run, route, model, gateway, cap):
    """Accept one POST on a per-turn loopback capability. Meter even discarded model output."""
    path = "/" + secrets.token_hex(32) + "/v1"
    state = {"used": False, "charged": False, "error": None}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log the capability or the work item.

        def do_POST(self):
            if self.path != path + "/chat/completions" or state["used"]:
                self.send_error(403)
                return
            state["used"] = True
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 4_000_000:
                    raise Refused("oversized model request")
                body = json.loads(self.rfile.read(size))
                if body["model"] != model or not isinstance(body["messages"], list):
                    raise Refused("OpenCode did not use pinned alias or valid messages")
                # Forward only text messages; a provider cannot grant itself tools.
                messages = []
                for msg in body["messages"]:
                    if msg["role"] not in ("developer", "system", "assistant", "user") or not isinstance(
                            msg["content"], str):
                        raise Refused("only plain-text, tool-free one-step messages supported")
                    messages.append({"role": msg["role"], "content": msg["content"]})
                # Conservative byte envelope for byte-fallback tokenizers, including chat framing.
                bound = sum(len(m["content"].encode()) + 64 for m in messages) + 64
                request = ledger.begin_request(run, route, bound, cap)
                try:
                    receipt, actual, tin, tout, choices = gateway.infer(request, route, messages, cap)
                except NotDispatched as exc:
                    ledger.not_sent(request)
                    if isinstance(exc, BudgetExceeded):
                        ledger.pause("gateway budget-exhausted")
                    raise
                ledger.settle(request, receipt, actual, tin, tout)
                state["charged"] = True
                if not isinstance(choices, list) or len(choices) != 1 or choices[0].get("finish_reason") != "stop":
                    raise Refused("provider did not return a single complete response")
                reply = choices[0]["message"]
                if (reply.get("role") != "assistant" or not isinstance(reply.get("content"), str)
                        or reply.get("tool_calls") or reply.get("function_call")):
                    raise Refused("unexpected tools or non-text provider output")
                envelope = {"id": "chatcmpl-" + request, "model": model, "created": 0}
                usage = dict(prompt_tokens=tin, completion_tokens=tout, total_tokens=tin+tout)
                if body.get("stream"):
                    data = b""
                    for delta, finish in ((reply, None), ({}, "stop")):
                        chunk = {**envelope, "object": "chat.completion.chunk", "choices": [
                            {"index": 0, "delta": delta, "finish_reason": finish}]}
                        data += b"data: " + json.dumps(chunk).encode() + b"\n\n"
                    usage_chunk = {**envelope, "object": "chat.completion.chunk", "choices": [], "usage": usage}
                    data += b"data: " + json.dumps(usage_chunk).encode() + b"\n\n"
                    data += b"data: [DONE]\n\n"
                    content_type = "text/event-stream"
                else:
                    data = json.dumps({**envelope, "object": "chat.completion", "usage": usage, "choices": [
                        {"index": 0, "message": reply, "finish_reason": "stop"}]}).encode()
                    content_type = "application/json"
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except Exception as exc:
                # HTTPServer runs in a different thread: propagate the original failure to dispatch.
                state["error"] = exc
                self.send_error(400, "turn refused")

    class Server(HTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(10)
            return sock, addr

    with Server(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{path}", state
        finally:
            server.shutdown()
            thread.join()
            if state["error"] is not None:
                raise state["error"]


class Langfuse:
    def __init__(self, origin, public_key, secret_key, timeout):
        self.url = local_origin(origin) + "/api/public/ingestion"
        self.auth = base64.b64encode((public_key + ":" + secret_key).encode()).decode()
        self.timeout = timeout

    def publish(self, run, usage):
        trace = run["trace"]
        event = str(uuid.UUID(hex=run["id"]))
        timestamp = datetime.fromisoformat(run["timestamp"]).replace(tzinfo=timezone.utc).isoformat()
        pin = json.loads(run["pin"])
        batch = [{"id": event, "type": "trace-create", "timestamp": timestamp, "body": {
            "id": trace, "timestamp": timestamp, "name": run["step"], "sessionId": pin["session"],
            "metadata": {"work_item": run["item"], "step_run": run["id"], "pin": pin,
                         "requests": usage}, "output": json.loads(run["output"])}}]
        ack, _ = local_json(self.url, {"Authorization": "Basic " + self.auth}, {"batch": batch}, self.timeout)
        if ack.get("errors") != [] or [s["id"] for s in ack.get("successes", [])] != [event]:
            raise Refused("Langfuse did not acknowledge the trace event")
