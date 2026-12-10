"""The M1.0 host-side adapter to the already running Chufu devcontainer."""

import json
import os
import shlex
import socket
import subprocess
from pathlib import Path


class Sandbox:
    checkout = "/workspaces/b-tree"
    devtools_destination = "/home/vscode/devtools"
    devtools_volume = "b-tree-devtools"
    tools = None

    def __init__(self, local_checkout, layout=None):
        settings = layout or {}
        self.checkout = settings.get("checkout", type(self).checkout)
        self.devtools_destination = settings.get("devtools", {}).get(
            "destination", type(self).devtools_destination)
        self.devtools_volume = settings.get("devtools", {}).get(
            "volume", type(self).devtools_volume)
        self.tools = settings.get("tools")
        rows = subprocess.check_output([
            "docker", "ps", "--filter", "label=devcontainer.local_folder",
            "--format", '{{.ID}}\t{{.Label "devcontainer.local_folder"}}',
        ], text=True)
        local = os.path.normcase(str(Path(local_checkout).resolve()))
        matches = [row.split("\t")[0] for row in rows.splitlines()
                   if os.path.normcase(row.partition("\t")[2]) == local]
        if len(matches) != 1:
            raise ValueError(f"expected one running devcontainer for {local}, found {len(matches)}")
        self.id = matches[0]
        mounts = json.loads(subprocess.check_output([
            "docker", "inspect", "--format", "{{json .Mounts}}", self.id,
        ]))
        if not any(m["Destination"] == self.devtools_destination and
                   m.get("Name") == self.devtools_volume for m in mounts):
            raise ValueError(f"Chufu devtools volume is not mounted: {self.devtools_volume} "
                             f"at {self.devtools_destination}")

    def command(self, *args, cwd=None):
        tools = f"{self.tools}/bin" if self.tools else "$HOME/devtools/bin"
        return ["docker", "exec", "--user", "vscode", "--workdir", cwd or self.checkout,
                self.id, "bash", "-lc",
                f'export PATH="$HOME/.opencode/bin:{tools}:$PATH"; exec ' + shlex.join(args)]

    def read(self, *args, cwd=None):
        return subprocess.check_output(self.command(*args, cwd=cwd))

    def revision(self, base):
        return self.read("git", "rev-parse", "--verify", "--end-of-options",
                         base + "^{commit}").decode().strip()

    def capacity(self):
        return json.loads(self.read("python3", "-c", CAPACITY_PROBE, "/var/tmp"))


class InsideChufu(Sandbox):
    """Use the same checks and capture commands without a Docker socket inside Chufu."""

    def __init__(self, checkout, layout=None):
        configured = (layout or {}).get("checkout", type(self).checkout)
        actual = Path(checkout).resolve(strict=True)
        if not Path("/.dockerenv").is_file() or actual != Path(configured).resolve():
            raise ValueError(
                f"expected the Chufu devcontainer and {configured} checkout, found {actual}")
        self.checkout = configured
        self.id = socket.gethostname()

    def command(self, *args, cwd=None):
        return ["env", "--chdir", cwd or self.checkout, *args]


CAPACITY_PROBE = """
import json, os, shutil, sys
from pathlib import Path
cpu = len(os.sched_getaffinity(0))
cg = Path('/sys/fs/cgroup')
quota, period = (cg / 'cpu.max').read_text().split()
if quota != 'max':
    cpu = min(cpu, int(quota) / int(period))
mem = int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0]) * 1024
cap = (cg / 'memory.max').read_text().strip()
if cap != 'max':
    mem = min(mem, int(cap) - int((cg / 'memory.current').read_text()))
print(json.dumps(dict(cpu=cpu, memory=mem, disk=shutil.disk_usage(sys.argv[1]).free)))
"""
