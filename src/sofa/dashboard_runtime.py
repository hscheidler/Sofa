"""Dashboard process lifecycle: stable loopback port, single-instance lock and status record.

``sofa dashboard`` uses one stable port per project by default and writes a small state file
under the project's private state directory while it serves. ``sofa status`` reads that record
and checks the process id, so an operator can see whether the dashboard is running without
opening a browser. A second launch is refused with the existing URL instead of racing the port.
"""

from __future__ import annotations

import fcntl
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

DEFAULT_PORT = 8787
DEFAULT_HOST = "127.0.0.1"


def state_path(repo: Path | str) -> Path:
    from .project_config import state_dir
    return state_dir(Path(repo)) / "dashboard.json"


def lock_path(repo: Path | str) -> Path:
    from .project_config import state_dir
    return state_dir(Path(repo)) / "dashboard.lock"


def _alive(pid: Any) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read(repo: Path | str) -> dict[str, Any]:
    try:
        return _read(state_path(repo))
    except Exception:
        return {}


def status(repo: Path | str) -> dict[str, Any]:
    """Describe the dashboard process for this project: running/stopped, pid, port and URL."""
    record = read(repo)
    pid = record.get("pid")
    if record.get("state") == "running" and _alive(pid):
        port = record.get("port")
        return {"state": "running", "pid": pid, "host": record.get("host") or DEFAULT_HOST,
                "port": port, "url": record.get("url") or
                (f"http://{record.get('host') or DEFAULT_HOST}:{port}/" if port else ""),
                "started_at": record.get("started_at")}
    port = record.get("port") if isinstance(record.get("port"), int) else DEFAULT_PORT
    return {"state": "stopped", "pid": None, "host": DEFAULT_HOST, "port": port, "url": "",
            "started_at": None}


def record_start(path: Path | str, *, pid: int, host: str, port: int, url: str) -> None:
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = {"state": "running", "pid": int(pid), "host": str(host), "port": int(port),
               "url": str(url), "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    temp = path.with_name(path.name + ".new")
    temp.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    temp.chmod(0o600)
    os.replace(temp, path)


def record_stop(path: Path | str | None, pid: int) -> None:
    if path is None:
        return
    path = Path(path)
    current = _read(path)
    if current and current.get("pid") not in (None, int(pid)):
        return
    try:
        path.unlink()
    except OSError:
        pass


@contextmanager
def claim(repo: Path | str, port: int = DEFAULT_PORT):
    """Hold the per-project dashboard lock and yield the state path for ``serve``.

    A live dashboard is reported by URL and refused with a named ValueError; a stale record from a
    dead process is ignored. The OS lock releases automatically if the dashboard process dies.
    """
    current = status(repo)
    if current.get("state") == "running":
        raise ValueError(f"dashboard already running (pid {current.get('pid')}): {current.get('url')}")
    lock = lock_path(repo)
    lock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = lock.open("a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(f"dashboard already running for {repo}") from exc
        record = read(repo)
        if record.get("state") == "running" and _alive(record.get("pid")):
            raise ValueError(f"dashboard already running (pid {record.get('pid')}): {record.get('url')}")
        record_stop(state_path(repo), int(record.get("pid") or 0))
        yield state_path(repo)
    finally:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        handle.close()
