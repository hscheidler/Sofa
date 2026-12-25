"""Regression guards for the instance marker module and the controller lifecycle.

Protected set for sofa-66a86d81c19b04d8066428fff87c7499. Carries:
- C7  ControllerClaimRefreshReleaseTest.test_controller_claim_refresh_release
- C8  SymlinkKeyTest.test_symlinked_checkout_shares_marker_key
- promise: probe states live/stale/foreign, stale removed, foreign kept,
  marker written mode 0600 with schema version 1 (ProbeStateTest).

Red until src/sofa/instance.py exists and controller.serve() claims, refreshes
and releases the marker. The implementing agent may not edit this file.
"""

import json
import os
import shutil
import signal
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from sofa import controller, instance
from sofa.project_config import state_dir


def _absent_pid():
    """A pid that provably has no process behind it."""
    limit = int(Path("/proc/sys/kernel/pid_max").read_text())
    for pid in range(limit, max(2, limit - 8192), -1):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return pid
    raise AssertionError("no absent pid found below pid_max")


def _patch_marker(repo, **fields):
    """Rewrite marker fields the way a stale or foreign writer would have left them."""
    path = instance.marker_path(repo)
    marker = json.loads(path.read_text())
    marker.update(fields)
    path.write_text(json.dumps(marker))


class SymlinkKeyTest(unittest.TestCase):
    """C8: the state_dir canonical-path key rule projects onto the marker key."""

    def test_symlinked_checkout_shares_marker_key(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            real = root / "checkout"
            real.mkdir()
            link = root / "linked"
            link.symlink_to(real)
            self.assertEqual(state_dir(real), state_dir(link))
            self.assertEqual(instance.key(real), instance.key(link))
            self.assertEqual(instance.marker_path(real), instance.marker_path(link))


class ProbeStateTest(unittest.TestCase):
    """Promise: live needs same host+boot_id, alive pid, matching proc_start and a
    heartbeat younger than 30s; stale (same host+boot, dead pid / proc_start
    mismatch / old heartbeat) is removed by probe; foreign (host or boot_id
    differs) is never deleted; marker carries schema version 1 and mode 0600."""

    def setUp(self):
        self._previous_state = os.environ.get("XDG_STATE_HOME")
        self._state_home = tempfile.mkdtemp(prefix="sofa-guard-state-")
        os.environ["XDG_STATE_HOME"] = self._state_home
        self.root = Path(tempfile.mkdtemp(prefix="sofa-guard-repo-"))
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.socket = controller.address(self.repo)

    def tearDown(self):
        try:
            instance.release(self.repo)
        except OSError:
            pass
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self._state_home, ignore_errors=True)
        if self._previous_state is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous_state

    def test_a_fresh_claim_probes_live_with_schema_and_mode(self):
        instance.claim(self.repo, self.socket)
        state, marker = instance.probe(self.repo)
        self.assertEqual(state, "live")
        self.assertEqual(marker.get("schema_version", marker.get("version")), 1)
        self.assertEqual(marker["pid"], os.getpid())
        self.assertEqual(marker["host"], instance.host())
        self.assertEqual(os.stat(instance.marker_path(self.repo)).st_mode & 0o777, 0o600)

    def test_a_dead_pid_on_our_host_is_stale_and_removed(self):
        instance.claim(self.repo, self.socket)
        _patch_marker(self.repo, pid=_absent_pid())
        state, _ = instance.probe(self.repo)
        self.assertEqual(state, "stale")
        self.assertFalse(instance.marker_path(self.repo).exists())

    def test_a_proc_start_mismatch_is_stale_and_removed(self):
        instance.claim(self.repo, self.socket)
        _patch_marker(self.repo, proc_start=instance.proc_start(os.getpid()) + 1)
        state, _ = instance.probe(self.repo)
        self.assertEqual(state, "stale")
        self.assertFalse(instance.marker_path(self.repo).exists())

    def test_an_old_heartbeat_is_stale_and_removed(self):
        instance.claim(self.repo, self.socket)
        _patch_marker(self.repo, heartbeat=time.time() - 60)
        state, _ = instance.probe(self.repo)
        self.assertEqual(state, "stale")
        self.assertFalse(instance.marker_path(self.repo).exists())

    def test_a_foreign_host_is_kept(self):
        instance.claim(self.repo, self.socket)
        _patch_marker(self.repo, host="some-other-host")
        state, _ = instance.probe(self.repo)
        self.assertEqual(state, "foreign")
        self.assertTrue(instance.marker_path(self.repo).exists())

    def test_a_foreign_boot_id_is_kept(self):
        instance.claim(self.repo, self.socket)
        _patch_marker(self.repo, boot_id="some-other-boot")
        state, _ = instance.probe(self.repo)
        self.assertEqual(state, "foreign")
        self.assertTrue(instance.marker_path(self.repo).exists())


class ControllerClaimRefreshReleaseTest(unittest.TestCase):
    """C7: serve() claims the marker before notify, refreshes it in the 0.1s tick
    loop, and releases it in the finally block after listener.close."""

    def test_controller_claim_refresh_release(self):
        root = Path(tempfile.mkdtemp(prefix="sofa-guard-ctrl-"))
        state_home = tempfile.mkdtemp(prefix="sofa-guard-state-")
        previous = {k: os.environ.get(k) for k in
                    ("XDG_STATE_HOME", "SOFA_CONTROLLER_LOG", "SOFA_STEP_LOG_DIR")}
        os.environ["XDG_STATE_HOME"] = state_home
        log = root / "controller.log"
        os.environ["SOFA_CONTROLLER_LOG"] = str(log)
        steps_dir = root / "steps"
        steps_dir.mkdir()
        os.environ["SOFA_STEP_LOG_DIR"] = str(steps_dir)
        repo = root / "repo"
        repo.mkdir()
        steps = {}
        env = {"SOFA_CONTROLLER_LOG": str(log), "SOFA_STEP_LOG_DIR": str(steps_dir),
               "SOFA_LAUNCH_VERSION": controller.version(steps), "SOFA_MAX_WORKERS": "1"}
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(controller.address(repo))
        fileno = listener.detach()
        observed = {}
        profile = str(repo / "profile.json")

        def notify(status):
            state, marker = instance.probe(repo)
            observed["state"] = state
            observed["heartbeat"] = marker["heartbeat"] if marker else None

        original_workflow = controller.workflow
        controller.workflow = lambda path, repo_: steps
        real_signal = signal.signal
        signal.signal = lambda *args, **kwargs: None  # serve() runs off the main thread
        thread = threading.Thread(target=controller.serve,
                                  args=(repo, env, profile, notify, fileno), daemon=True)
        try:
            thread.start()
            state = None
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                state, _ = instance.probe(repo)
                if state == "live":
                    break
                time.sleep(0.05)
            self.assertEqual(state, "live", "serve() never claimed the instance marker")
            # notify() runs inside serve() on its own schedule; poll instead of racing it.
            # A serve() that notifies before claiming never records "live", so the guard
            # still fails after the bounded wait.
            observed_deadline = time.monotonic() + 10
            while time.monotonic() < observed_deadline and observed.get("state") != "live":
                time.sleep(0.05)
            self.assertEqual(observed.get("state"), "live",
                             "notify() did not observe a live marker: claim ran after notify or never ran")
            advanced = False
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                _, marker = instance.probe(repo)
                if marker and marker.get("heartbeat", 0) > observed["heartbeat"]:
                    advanced = True
                    break
                time.sleep(0.05)
            self.assertTrue(advanced, "the marker heartbeat never advanced in the tick loop")
            stopper = socket.socket(socket.AF_UNIX)
            try:
                stopper.settimeout(10)
                stopper.connect(controller.address(repo))
                controller.send(stopper, {"pid": os.getpid(), "stop": "shutdown", "watch": True})
                with stopper.makefile("rb") as stream:
                    first = controller.message(stream)
                self.assertEqual(first.get("state"), "draining")
                thread.join(timeout=15)
                self.assertFalse(thread.is_alive(), "serve() did not exit on shutdown")
            finally:
                stopper.close()
            state, marker = instance.probe(repo)
            self.assertNotEqual(state, "live",
                                "the marker outlived serve(): release() missing from the finally block")
            self.assertIsNone(marker)
        finally:
            controller.workflow = original_workflow
            signal.signal = real_signal
            if thread.is_alive():
                try:
                    with socket.socket(socket.AF_UNIX) as stopper:
                        stopper.settimeout(5)
                        stopper.connect(controller.address(repo))
                        controller.send(stopper, {"pid": os.getpid(), "stop": "force"})
                except OSError:
                    pass
                thread.join(timeout=10)
            shutil.rmtree(root, ignore_errors=True)
            shutil.rmtree(state_home, ignore_errors=True)
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
