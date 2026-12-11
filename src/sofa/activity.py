"""Private project activity and per-attempt conversation logs."""

import hashlib
import json
import os
import platform
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path


def line(event, fields):
    return json.dumps(dict(time=datetime.now(timezone.utc).isoformat(), event=event, **fields),
                      ensure_ascii=True, separators=(",", ":"))


def activity(event, **fields):
    print(line(event, fields), file=sys.stderr, flush=True)


def log_path(value, option):
    if not value or not str(value).strip():
        raise ValueError(f"{option}: specify a nonempty path")
    path = Path(os.path.abspath(Path(value).expanduser()))
    if path.resolve() != path:
        raise ValueError(f"{option}: use a path without symbolic links: {path}")
    return path


def prepare_step_logs(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not folder.is_dir() or folder.stat().st_mode & 0o022:
        raise ValueError(f"--step-logs: choose a directory not writable by other users: {folder}")
    with tempfile.NamedTemporaryFile(dir=folder):
        pass


def controller_log(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    flags = os.O_APPEND | os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    if path.exists():
        if not path.is_file():
            raise ValueError(f"--controller-log: expected a regular file, not {path}")
        with os.fdopen(os.open(path, flags), "ab") as old:
            info = os.fstat(old.fileno())
            if not (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                    and not info.st_mode & 0o077):
                raise ValueError(f"--controller-log: use a private regular file you own (mode 600, no other links): {path}")
            dated = f"{path.name}.{datetime.now(timezone.utc).date()}"
            n = 0
            while True:
                archive = path.with_name(dated if not n else f"{dated}.{n}")
                try:
                    archive.touch(mode=0o600, exist_ok=False)
                except FileExistsError:
                    n += 1
                    continue
                try:
                    path.replace(archive)
                except OSError:
                    archive.unlink()
                    raise
                break
    fd = os.open(path, flags | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(fd, "a", encoding="utf-8", buffering=1)


def startup_banner(env, workflow_version):
    # Installed copies need not have a Git checkout, and a commit alone cannot identify a dirty build.
    build = hashlib.sha256()
    for path in [Path(sys.argv[0]), *sorted(Path(__file__).parent.glob("*.py"))]:
        build.update(path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    versions = {"sofa": "sha256:"+build.hexdigest(), "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version, "linux": platform.release(), "architecture": platform.machine()}
    try:
        versions["distribution"] = platform.freedesktop_os_release()["PRETTY_NAME"]
    except OSError as exc:
        versions["distribution"] = f"unavailable: {exc}"
    try:
        versions["pyyaml"] = metadata.version("PyYAML")
    except metadata.PackageNotFoundError:
        versions["pyyaml"] = "unavailable: no installed distribution metadata"
    for name, tool, flag in (("beads", "bd", "--version"), ("dolt", "dolt", "version"),
                             ("opencode", "opencode", "--version"), ("git", "git", "--version"),
                             ("unshare", "unshare", "--version")):
        try:
            probe = subprocess.run([tool, flag], cwd="/", env={**env, "DO_NOT_TRACK": "1",
                "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1"},
                stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=5, check=True)
            versions[name] = (probe.stdout or probe.stderr).strip()[:512] or "unavailable: empty version response"
        except (OSError, subprocess.SubprocessError) as exc:
            versions[name] = f"unavailable: {exc}"
    activity("controller.startup", versions=versions, workflow_version=workflow_version)


def new_step_log(folder, planner):
    if folder.resolve() != folder:
        raise ValueError("refusing linked step log directory")
    fd, path = tempfile.mkstemp(prefix="step-", suffix=".jsonl" if planner else ".log", dir=folder)
    os.close(fd)
    return Path(path)


def _private_fields(value):
    if isinstance(value, dict):
        return {k: ("[redacted]" if k.lower().replace("_", "").replace("-", "") in
                    {"headers", "requestheaders", "responseheaders", "authorization", "proxyauthorization",
                     "apikey", "xapikey", "accesstoken", "password", "cookie", "setcookie"} else _private_fields(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_private_fields(v) for v in value]
    return value


def record(path, event, **fields):
    data = line(event, _private_fields(fields))
    # OpenCode error events may quote the per-turn bearer capability inside a URL.
    data = re.sub(r"/[a-f0-9]{64}/v1\b", "/[redacted]/v1", data)
    with path.open("ab") as stream:
        stream.write((data+"\n").encode("ascii"))
