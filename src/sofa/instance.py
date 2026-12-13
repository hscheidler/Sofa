"""Per-checkout instance marker: which live controller owns a project.

The marker is advisory. It lets a mutating command refuse a checkout that is not the
running instance; controller ownership still comes from launch.lock and the socket
request path. A marker write must never gate the controller or the step store, so a
caller records OSError and keeps running.
"""

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from socket import gethostname

from .project_config import state_dir


SCHEMA_VERSION = 1
# The controller refreshes on every 0.1 s tick; older than this is presumed dead.
HEARTBEAT_SECONDS = 30
MARKER = "instance.json"
# A stand-in for our own start time on a host that hides or truncates /proc/<pid>/stat, so the
# marker still carries a per-process identity instead of None.
_SELF_START = time.time_ns()


def key(repo):
    """The state_dir key: the canonical absolute path, so a symlink shares one marker."""
    return hashlib.sha256(os.fsencode(Path(repo).resolve())).hexdigest()


def marker_path(repo):
    return state_dir(repo)/MARKER


def host():
    return gethostname()


def boot_id():
    """This boot's kernel identifier, or "" on a host that does not expose one."""
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def proc_start(pid):
    """Field 22 of /proc/<pid>/stat (starttime), or None when the process is gone.

    comm may contain spaces and parentheses, so the fields are split after the last ")".
    """
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    try:
        # Read bytes: comm may hold bytes that are not valid text, and read_text would raise a
        # UnicodeDecodeError (a ValueError) for a process whose name does not decode.
        stat = Path(f"/proc/{pid}/stat").read_bytes().decode("utf-8", "replace")
    except OSError:
        return _SELF_START if pid == os.getpid() else None
    fields = stat.rsplit(")", 1)[-1].split() if ")" in stat else []
    if len(fields) > 19:
        try:
            return int(fields[19])
        except ValueError:
            pass
    # A host that hides or truncates /proc must still give our own pid an integer identity; the
    # start time of any other pid is unknown here, so that marker cannot be judged live.
    return _SELF_START if pid == os.getpid() else None


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        # PermissionError means the process exists under another user.
        return True
    return True


def _read(repo):
    try:
        marker = json.loads(marker_path(repo).read_text())
    except (OSError, ValueError):
        return None
    return marker if isinstance(marker, dict) else None


def _write(repo, marker):
    path = marker_path(repo)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".instance-")
    try:
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, (json.dumps(marker) + "\n").encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, path)
    except OSError:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _own(marker):
    return (marker.get("host") == host() and marker.get("boot_id") == boot_id()
            and type(marker.get("pid")) is int and marker["pid"] == os.getpid()
            and marker.get("proc_start") == proc_start(os.getpid()))


def claim(repo, socket):
    """Write this process's marker. Raises OSError; a caller may record it and continue."""
    now = time.time()
    marker = dict(schema_version=SCHEMA_VERSION, version=SCHEMA_VERSION,
                  repo=str(Path(repo).resolve()), host=host(), boot_id=boot_id(),
                  pid=os.getpid(), proc_start=proc_start(os.getpid()),
                  socket=socket if isinstance(socket, str) else repr(socket),
                  started_at=now, heartbeat=now)
    _write(repo, marker)
    return marker


def refresh(repo, socket=None):
    """Advance our own heartbeat; a missing marker is claimed, a foreign one is left alone."""
    marker = _read(repo)
    if marker is None:
        return claim(repo, socket)
    if not _own(marker):
        return False
    marker["heartbeat"] = time.time()
    if socket is not None:
        marker["socket"] = socket if isinstance(socket, str) else repr(socket)
    _write(repo, marker)
    return True


def release(repo):
    """Remove our own marker; a stale or foreign marker belongs to probe() or its owner."""
    marker = _read(repo)
    if marker is None or not _own(marker):
        return False
    marker_path(repo).unlink(missing_ok=True)
    return True


def probe(repo):
    """(state, marker): live, stale (removed here), foreign (never removed), or (None, None)."""
    marker = _read(repo)
    if marker is None:
        return None, None
    if marker.get("host") != host() or marker.get("boot_id") != boot_id():
        return "foreign", marker
    pid = marker.get("pid")
    heartbeat = marker.get("heartbeat")
    live = (type(pid) is int and _alive(pid) and marker.get("proc_start") == proc_start(pid)
            and type(heartbeat) in (int, float) and time.time() - heartbeat < HEARTBEAT_SECONDS)
    if live:
        return "live", marker
    marker_path(repo).unlink(missing_ok=True)
    return "stale", marker
