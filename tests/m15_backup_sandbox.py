"""Opt-in Windows host → private Chufu instance → Windows disk → fresh Chufu instance."""

import csv
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
import zipfile
from pathlib import Path

from sofa.backup import digest, publish, receive_point, seconds
from sofa.ledger import Ledger, Refused
from sofa.sandbox import Sandbox


ROOT = Path(__file__).resolve().parents[1]
LIMITS = dict(log_bytes=4096, artifact_bytes=4096, backup_bytes=32 * 1024**2, log_retention="1d",
              artifact_retention="1d", backup_interval="1h", backup_window="2d", restore_target="90s")
BOOT = """
set -eu
umask 077
mount --make-rprivate /
mount -t tmpfs -o size=384m,mode=0700 m15 /mnt
cd /mnt
mkdir tools home scratch
mount --bind /home/vscode/.local/share/sofa/tools/beads-1.3.4-dolt-2.8.0/bin tools
mount -o remount,bind,ro tools
mount -t tmpfs hide-home /home/vscode
mount -t tmpfs hide-checkout /workspaces
exec python3 -c "$1" "$2"
"""
STAGE = """
import fcntl, io, os, socket, struct, subprocess, sys, tempfile, zipfile
if socket.if_nameindex() != [(1, 'lo')]:
    raise RuntimeError('requires loopback only')
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    fcntl.ioctl(sock, 0x8914, struct.pack('16sh', b'lo', 0x49))
with tempfile.TemporaryDirectory(prefix='fixture-', dir='.') as code:
    size = int.from_bytes(sys.stdin.buffer.read(8), 'big')
    zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read(size))).extractall(code)
    os.environ['PYTHONPATH'] = os.path.abspath(code)
    subprocess.run([sys.executable, 'tests/m15_backup_fixture.py', sys.argv[1]], cwd=code, check=True)
"""


def instance(box, phase, media):
    packet = io.BytesIO()
    with zipfile.ZipFile(packet, "w") as z:
        for name in ("backup", "ledger", "beads", "preview", "intake"):
            z.write(ROOT / "sofa" / (name + ".py"), f"sofa/{name}.py")
        for name in ("beads_conformance", "m15_backup_fixture"):
            z.write(ROOT / "tests" / (name + ".py"), f"tests/{name}.py")
        z.write(ROOT / "Project Configuration" / "process.mvp.yaml", "profile.yaml")
        z.writestr("policy.json", json.dumps(LIMITS))
        if phase != "source":
            for name in ("point.zip", "receipt.json", "source.json", "later.json"):
                z.write(media / name, name)
    command = box.command("unshare", "-Urnmpf", "--mount-proc", "--kill-child", "env", "-i",
                          "PATH=/mnt/tools:/usr/bin:/bin", "HOME=/mnt/home", "XDG_CONFIG_HOME=/mnt/home/.config",
                          "TMPDIR=/mnt/scratch", "GIT_CONFIG_NOSYSTEM=1", "GIT_OPTIONAL_LOCKS=0",
                          "DO_NOT_TRACK=1", "BD_NON_INTERACTIVE=1", "PYTHONDONTWRITEBYTECODE=1",
                          "bash", "-c", BOOT, "m15", STAGE, phase, cwd="/")
    command.insert(2, "-i")
    data = packet.tell().to_bytes(8, "big") + packet.getvalue()
    if phase != "source":
        return subprocess.run(command, input=data, stdout=subprocess.PIPE, check=True, timeout=240).stdout
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        timer = threading.Timer(240, proc.kill)
        timer.start()
        try:
            proc.stdin.write(data)
            proc.stdin.flush()
            header = json.loads(proc.stdout.readline(4096))
            sha = receive_point(proc.stdout, media, header, LIMITS, occupied_bytes=0)
            out, _ = proc.communicate(sha.encode() + b"\n", timeout=120)
            if proc.returncode:
                raise RuntimeError(f"source instance failed ({proc.returncode})")
            return out
        finally:
            timer.cancel()
            proc.stdin.close()


def persist(path, data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


class BackupRoundTrip(unittest.TestCase):
    def test_no_receipt_for_over_cap_or_incomplete_media(self):
        root = ROOT / ".sofa-runs"
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="m15-receive-", dir=root) as fresh:
            path = Path(fresh)
            header = dict(point="a" * 32, sha256="0" * 64, bytes=100)
            with self.assertRaisesRegex(Refused, "cap"):
                receive_point(io.BytesIO(), path, header, {"backup_bytes": 199}, occupied_bytes=100)
            self.assertEqual(list(path.iterdir()), [])
            with self.assertRaisesRegex(Refused, "incomplete"):
                receive_point(io.BytesIO(b"short"), path, header, {"backup_bytes": 200}, occupied_bytes=100)
            self.assertFalse((path / "receipt.json").exists())
            ledger = Ledger.create(path / "ledger.db", 1, 2)
            ledger.hold("maintenance", "independent")
            with self.assertRaisesRegex(Refused, "acknowledgment"):
                publish(ledger, path / "point.zip", dict(id=header["point"], timestamp=1), lambda *args: None)
            self.assertEqual(set(Ledger(path / "ledger.db").holds()),
                             {"maintenance", "backup-publication:" + header["point"]})

    def test_windows_off_instance_round_trip(self):
        self.assertEqual(os.name, "nt", "run with the Windows host interpreter, not inside Docker")
        box = Sandbox(ROOT.parent / "b-tree")
        media = ROOT / ".sofa-runs" / ("m15-backup-" + uuid.uuid4().hex)
        media.mkdir(mode=0o700, parents=True)
        _, sid = next(csv.reader(subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], text=True)
                                 .splitlines()))
        subprocess.run(["icacls", str(media), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
                       stdout=subprocess.DEVNULL, check=True)
        received = json.loads(instance(box, "source", media))
        for name in ("source", "later"):
            persist(media / (name + ".json"), json.dumps(received[name]).encode())
        src = json.loads((media / "source.json").read_bytes())
        receipt = json.loads((media / "receipt.json").read_bytes())
        start = time.monotonic()
        self.assertEqual(digest(media / "point.zip"), receipt["sha256"])
        size = (media / "point.zip").stat().st_size
        self.assertLessEqual(size, LIMITS["backup_bytes"])
        result = json.loads(instance(box, "restore", media))
        elapsed = time.monotonic() - start
        # Kernel namespace inode numbers can be recycled after the source PID namespace exits.
        self.assertTrue(result["different_credential"] and result["fresh_instance"])
        self.assertEqual(result["point"], src["point"])
        result.update(host_seconds=elapsed, sha256=receipt["sha256"], policy=LIMITS,
                      host_target_met=elapsed <= seconds(LIMITS, "restore_target"))
        result["missed_target_drill"] = json.loads(instance(box, "late", media))
        persist(media / "proof.json", json.dumps(result, indent=2).encode())
        self.assertTrue(result["target_met"] and result["host_target_met"])
        print(f"Verified {size} bytes from {media}; host {elapsed:.2f}s/{result['target_seconds']}s; "
              f"{result['dolt_commits']} native commits, spend {result['restored_spent']} pico-USD "
              f"(later {result['later_spent']}); restore and retention holds retained.")
