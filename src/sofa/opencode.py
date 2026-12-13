"""One text-only OpenCode v2.4.5 turn, in a runner-owned Linux worktree.

The gateway must authorize *each* request before forwarding it (including any
CLI retry), enforce its caps, and settle usage from the provider response. The
JSON printed by OpenCode is neither a request receipt nor a billing source.
"""

import json
import os
import re
import select
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit


def _private_state(home):
    home = home.resolve()
    if home == Path.home().resolve():
        raise ValueError("supply a runner-owned home, not your user home")
    home.mkdir(mode=0o700, exist_ok=True, parents=True)
    state = home / "sofa-opencode-v2"
    try:
        state.mkdir(mode=0o700)
    except FileExistsError:
        info = state.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or not (state / ".runner-home").is_file()):
            raise ValueError("not a private OpenCode runner home")
    else:
        (state / ".runner-home").touch(mode=0o600)
    (state / "tmp").mkdir(mode=0o700, exist_ok=True)
    return state


def _assistant_text(output, session):
    fragments = []
    phase, message = "start", None
    try:
        for line in output.decode("utf-8").split("\n"):
            if not line:
                continue
            event = json.loads(line)
            part = event["part"]
            if event["sessionID"] != session or part["sessionID"] != session:
                raise ValueError
            kind = event["type"]
            if phase == "start" and kind == "step_start" and part["type"] == "step-start":
                message = part["messageID"]
                if not isinstance(message, str) or not message:
                    raise ValueError
                phase = "body"
            elif phase != "body" or part["messageID"] != message:
                raise ValueError
            elif kind == "text" and part["type"] == "text" and isinstance(part["text"], str):
                fragments.append(part["text"])
            elif kind == "reasoning" and part["type"] == "reasoning":
                continue
            elif kind == "step_finish" and part["type"] == "step-finish" and part["reason"] == "stop":
                phase = "done"
            else:
                raise ValueError
    except (ValueError, KeyError, TypeError):
        # CLI error events can contain gateway URLs, provider bodies and prompts.
        raise RuntimeError("OpenCode reported an error, tool use, or unexpected event") from None
    text = "".join(fragments)
    if phase != "done" or not text.strip():
        raise RuntimeError("OpenCode returned no complete assistant text")
    return text


def _event_stream(process, timeout, record):
    deadline = time.monotonic() + timeout
    output, start = bytearray(), 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([process.stdout], [], [], remaining)[0]:
            raise subprocess.TimeoutExpired("opencode", timeout)
        chunk = os.read(process.stdout.fileno(), 65536)
        output.extend(chunk)
        while (end := output.find(b"\n", start)) >= 0 or (not chunk and start < len(output)):
            raw = output[start:end if end >= 0 else len(output)]
            start += len(raw) + 1
            if raw:
                try:
                    value = json.loads(raw)
                except (ValueError, UnicodeDecodeError):
                    value = raw.decode(errors="backslashreplace")
                if isinstance(value, dict) and value.get("type") in ("text", "reasoning"):
                    part = value.get("part")
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        part["text_length"] = len(part.pop("text"))
                record("opencode.event", body=value)
        if not chunk:
            process.wait(timeout=max(0, deadline-time.monotonic()))
            return bytes(output)


def run_turn(*, cwd: Path, home: Path, session: str, model: str, base_url: str,
             prompt: str, max_output_tokens: int | None, timeout: int, record=None) -> str:
    """Return only the assistant text, or raise on error/truncation/timeout.

    `home` must be runner-owned and may be reused for the same session. `cwd`
    must be a trusted worktree; this adapter is not an OS sandbox. `base_url`
    must be a numeric loopback HTTP endpoint under the runner's control.
    """
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", model):
        raise ValueError("expected a plain model alias")
    if not re.fullmatch(r"ses_[A-Za-z0-9_-]+", session):
        raise ValueError("expected an OpenCode ses_ session ID")
    if not re.fullmatch(r"http://(?:127\.0\.0\.1|\[::1\]):[0-9]+(?:/[A-Za-z0-9._~-]+)*/?", base_url):
        raise ValueError("gateway must be an explicit local loopback HTTP URL")
    url = urlsplit(base_url)
    if not url.port or any(part in {".", ".."} for part in url.path.split("/")):
        raise ValueError("invalid loopback gateway port or path")
    if ((max_output_tokens is not None and (type(max_output_tokens) is not int or max_output_tokens <= 0))
            or type(timeout) is not int or timeout <= 0 or not isinstance(prompt, str) or not prompt.strip()):
        raise ValueError("expected positive integer limits and a nonempty prompt")

    cwd = cwd.resolve(strict=True)
    # Bun can load dotenv files and OpenCode has project-level configuration,
    # plugin and instruction discovery. This smoke route needs none of them.
    startup_files = {".opencode", ".claude", ".agents", "AGENTS.md", "CLAUDE.md",
                     "opencode.json", "opencode.jsonc", "bunfig.toml"}
    if not cwd.is_dir() or any(p.name.startswith(".env") or p.name in startup_files for p in cwd.iterdir()):
        raise ValueError("expected a controlled worktree root without project configuration")
    if os.path.lexists("/etc/opencode"):
        raise ValueError("cannot isolate OpenCode from system-managed configuration")
    binary = shutil.which("opencode")
    if binary is None:
        raise RuntimeError("opencode is not installed on the runner")
    state = _private_state(home)
    full_model = "sofa/" + model
    config = {
        "enabled_providers": ["sofa"],
        "provider": {"sofa": {
            "npm": "@ai-sdk/openai-compatible",
            "name": "Sofa runner gateway",
            # Sofa enforces the step deadline itself; OpenCode's own 5 minute request and 15 minute chunk
            # defaults would abort (and then retry into a used one-turn bridge) a long local inference.
            "options": {"baseURL": base_url.rstrip("/"), "includeUsage": True,
                        "timeout": (timeout + 60) * 1000, "chunkTimeout": (timeout + 60) * 1000},
            "models": {model: {"name": model, **({"limit": {"output": max_output_tokens}}
                                                if max_output_tokens is not None else {})}},
        }},
        "model": full_model, "small_model": full_model,
        # One-prompt turn: every tool denied, compaction off. A tool round or
        # an automatic context compaction here would consume the metered turn
        # before the single JSON answer; these literals are pinned by
        # tests/sofa/test_context_management_guard.py and must not change.
        "snapshot": False, "share": "disabled", "permission": {"*": "deny"},
        "compaction": {"auto": False},
        "agent": {"title": {"disable": True}, "summary": {"disable": True}},
    }
    env = {
        "HOME": str(state), "PATH": os.defpath, "TMPDIR": str(state / "tmp"),
        "XDG_DATA_HOME": str(state / "data"), "XDG_STATE_HOME": str(state / "state"),
        "XDG_CONFIG_HOME": str(state / "config"), "XDG_CACHE_HOME": str(state / "cache"),
        "XDG_CONFIG_DIRS": str(state / "config"), "XDG_DATA_DIRS": str(state / "data"),
        "XDG_RUNTIME_DIR": str(state / "tmp"), "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0", "DO_NOT_TRACK": "1",
        "OPENCODE_CONFIG_CONTENT": json.dumps(config), "OPENCODE_DISABLE_FREE_MODELS": "1",
        "OPENCODE_CONFIG_PROJECT_DISABLE": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1",
        "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_FILEWATCHER": "1",
        "OPENCODE_DISABLE_FFF": "1", "OPENCODE_DISABLE_CLAUDE_CODE": "1",
    }
    command = [os.path.abspath(binary), "run", "--standalone", "--format", "json", "--session", session,
               "--model", full_model, "--title", "Sofa runner turn"]
    def execute(stdin):
        with subprocess.Popen(command, cwd=cwd, env=env, stdin=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, start_new_session=True, umask=0o077) as process:
            try:
                if record:
                    return _event_stream(process, timeout, record)
                out, _ = process.communicate(prompt.encode("utf-8"), timeout=timeout)
            except BaseException:
                # --standalone starts a private `opencode serve --stdio` child.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                raise
            if process.returncode:
                raise RuntimeError(f"OpenCode exited with status {process.returncode}")
            return out

    if record:
        record("opencode.started", session=session, model=full_model, cwd=str(cwd))
        with tempfile.TemporaryFile(dir=state/"tmp") as input_file:
            input_file.write(prompt.encode())
            input_file.seek(0)
            return _assistant_text(execute(input_file), session)
    return _assistant_text(execute(subprocess.PIPE), session)
