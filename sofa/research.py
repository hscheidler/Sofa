"""Offline source inspection for project classification. The shell never runs in the operator's checkout."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from .ledger import Refused


CLASSIFIERS = {"separate-defects", "classify", "classify-indirect"}
INSPECT = {"type": "function", "function": {
    "name": "inspect_source",
    "description": "Run a read-only shell command in /source at the item's Git revision. "
                   "Read files with cat or sed; search and filter with find, grep, awk, or pipelines. No network. "
                   "Set then_answer to true to answer the work item after reading the result; "
                   "otherwise you can inspect again.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"},
                   "then_answer": {"type": "boolean"}}, "required": ["command", "then_answer"],
                   "additionalProperties": False}}}


def sandbox_command(source=None):
    binary = shutil.which("bwrap") or Path.home()/".local/share/sofa/tools/bubblewrap/bin/bwrap"
    if not os.access(binary, os.X_OK):
        raise Refused("offline classification needs bubblewrap (bwrap); install it before launching")
    # The controller worker shares its parent's proc mount (needed by Beads). Bubblewrap must see its own PIDs.
    argv = ["unshare", "--user", "--map-current-user", "--pid", "--fork", "--kill-child=KILL", "--mount-proc", "--",
            str(binary), "--unshare-all", "--unshare-user", "--disable-userns", "--cap-drop", "ALL",
            "--die-with-parent", "--new-session", "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
            "--setenv", "LC_ALL", "C", "--setenv", "HOME", "/nonexistent",
            "--dir", "/dev", "--dev-bind", "/dev/null", "/dev/null"]
    for name in ("bin", "lib", "lib64"):
        if (Path("/usr")/name).is_dir():
            argv += ["--ro-bind", "/usr/"+name, "/usr/"+name, "--symlink", "usr/"+name, "/"+name]
    # Debian's /usr/bin/awk points outside /usr. Recreate just its selector, not the host's /etc.
    awk = Path("/etc/alternatives/awk")
    if awk.is_symlink():
        argv += ["--symlink", str(awk.resolve()), str(awk)]
    if source is not None:
        argv += ["--ro-bind", str(source), "/source", "--chdir", "/source"]
    return [*argv, "--remount-ro", "/"]


def check_sandbox():
    p = subprocess.run([*sandbox_command(), "/usr/bin/prlimit", "--", "/bin/sh", "-ec",
                        "test -c /dev/null; sed -n '1p' </dev/null >/dev/null; awk 'BEGIN {print 1}' >/dev/null"],
                       capture_output=True,
                       text=True, timeout=5, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise Refused("offline shell check failed; verify sed, awk and /dev/null inside Bubblewrap, prlimit, "
                      f"and unprivileged namespaces: {p.stderr.strip() or p.returncode}")


@contextmanager
def snapshot(tree, revision):
    # Use the runner's bare object store, not live files, user Git filters/hooks or a mutable Git index.
    gitdir = subprocess.check_output(["git", "-C", tree, "rev-parse", "--path-format=absolute",
                                      "--git-common-dir"], text=True).strip()
    with tempfile.TemporaryDirectory(prefix="sofa-read-", dir=Path(gitdir).parent) as directory:
        env = {"PATH": os.defpath, "HOME": directory, "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_INDEX_FILE": directory+"/index"}
        source = Path(directory)/"source"
        source.mkdir()
        git = ["git", "--git-dir", gitdir, "--work-tree", str(source), "-c", "core.hooksPath=/dev/null"]
        subprocess.run([*git, "read-tree", revision], env=env, check=True)
        subprocess.run([*git, "checkout-index", "--all"], cwd=source, env=env, check=True)
        yield source


def inspect(source, function, deadline):
    if function.get("name") != "inspect_source":
        raise Refused("unapproved classification tool")
    args = json.loads(function["arguments"])
    if (not isinstance(args, dict) or set(args) != {"command", "then_answer"} or
            type(args["then_answer"]) is not bool or not isinstance(args["command"], str)
            or not 0 < len(args["command"]) <= 8192 or "\0" in args["command"]):
        raise Refused("invalid inspect_source arguments")
    # A private regular file bounds captured output even when a command writes faster than we can read.
    cap = 16384
    argv = [*sandbox_command(source), "/usr/bin/prlimit", "--as=536870912", "--cpu=5",
            "--nofile=64", "--nproc=256", f"--fsize={cap+1}", "--", "/bin/sh", "-c", args["command"]]
    timeout = min(deadline - time.monotonic(), 10)
    if timeout <= 0:
        return {"skipped": "research deadline reached; command was not run"}, True
    with tempfile.TemporaryFile() as out:
        try:
            p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, timeout=timeout)
            status = {"exit_code": p.returncode}
        except subprocess.TimeoutExpired:
            status = {"timeout_seconds": timeout}
        out.seek(0)
        data = out.read(cap+1)
    return {**status, "output": data[:cap].decode(errors="replace"), "truncated": len(data) > cap}, args["then_answer"]
