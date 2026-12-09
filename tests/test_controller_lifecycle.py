"""Once a shutdown is under way, every lifecycle caller reports one phrase instead of re-driving the
drain or describing a half-shut-down (or half-started) system, which was the confusion that followed
an orphaned step."""

import importlib.util
import json
import os
import queue
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller


class BlockedStateTests(unittest.TestCase):
    def test_a_draining_or_in_progress_controller_is_blocked(self):
        self.assertEqual(controller.blocked_state({"state": "draining"}), controller.SHUTDOWN_IN_PROGRESS)
        self.assertEqual(controller.blocked_state({"state": controller.SHUTDOWN_IN_PROGRESS}),
                         controller.SHUTDOWN_IN_PROGRESS)

    def test_a_running_stopped_unhealthy_or_missing_controller_is_not_blocked(self):
        for state in ({"state": "running"}, {"state": "unhealthy"}, {"state": "stopped"}, None, {}):
            self.assertIsNone(controller.blocked_state(state))

    @unittest.skipUnless(importlib.util.find_spec("fcntl") is not None, "the launch lock is POSIX-only")
    def test_the_held_launch_lock_marks_a_launch_in_progress(self):
        import fcntl
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path("/repo")
            with patch.object(controller, "state_dir", lambda path: Path(tmp)):
                self.assertFalse(controller.launching(repo))
                (Path(tmp)/"launch.lock").touch()
                self.assertFalse(controller.launching(repo))          # present but unlocked
                with (Path(tmp)/"launch.lock").open("a") as held:
                    fcntl.flock(held, fcntl.LOCK_EX)
                    self.assertTrue(controller.launching(repo))       # held by another process
                    fcntl.flock(held, fcntl.LOCK_UN)
                self.assertFalse(controller.launching(repo))


class FakeListener:
    """Hands serve_clients one queued connection per accept(), then idles: the responder's real listener
    is a unix socket, but its request handling does not depend on the address family."""

    def __init__(self):
        self.queue = queue.Queue()

    def settimeout(self, _seconds):
        pass

    def accept(self):
        try:
            return self.queue.get(timeout=0.05), None
        except queue.Empty:
            raise TimeoutError from None


class FakeController:
    def __init__(self, listener):
        self.listener = listener
        self.draining = False
        self.force = False
        self.lock = threading.Lock()
        self.waiters = []

    def status(self):
        return {"state": "draining" if self.draining else "running", "active_steps": []}


class ResponderTests(unittest.TestCase):
    def setUp(self):
        self.c = FakeController(FakeListener())
        self.stop = threading.Event()
        self.patches = [patch.object(controller, "our_peer", lambda sock: None),
                        patch.object(controller, "activity", lambda *a, **k: None)]
        for p in self.patches:
            p.start()
        self.thread = threading.Thread(target=controller.serve_clients, args=(self.c, self.stop), daemon=True)
        self.thread.start()

    def tearDown(self):
        self.stop.set()
        self.thread.join(timeout=2)
        for peer in self.c.waiters:
            peer.close()
        for p in self.patches:
            p.stop()

    def exchange(self, action):
        server, client = socket.socketpair()
        self.c.listener.queue.put(server)
        client.sendall(json.dumps(action).encode() + b"\n")
        reply = controller.message(client.makefile("rb"))
        client.close()
        return reply

    def test_status_is_answered_while_the_main_loop_is_free(self):
        self.assertEqual(self.exchange("status"), {"state": "running", "active_steps": []})

    def test_a_second_stop_reports_the_shutdown_in_progress(self):
        first = self.exchange({"pid": os.getpid(), "stop": "shutdown", "watch": True})
        self.assertEqual(first, {"state": "draining", "active_steps": []})
        self.assertTrue(self.c.draining)
        self.assertEqual(len(self.c.waiters), 1)
        second = self.exchange({"pid": os.getpid(), "stop": "shutdown", "watch": True})
        self.assertEqual(second, {"state": controller.SHUTDOWN_IN_PROGRESS})
        self.assertEqual(len(self.c.waiters), 1)   # the second caller does not join the drain

    def test_a_force_stop_still_escalates_a_drain_in_progress(self):
        self.exchange({"pid": os.getpid(), "stop": "shutdown", "watch": True})
        server, client = socket.socketpair()
        self.c.listener.queue.put(server)
        client.sendall(json.dumps({"pid": os.getpid(), "stop": "force"}).encode() + b"\n")
        deadline = time.time() + 2
        while not self.c.force and time.time() < deadline:
            time.sleep(0.01)
        self.assertTrue(self.c.force)                 # Ctrl-C/--force still interrupts the drain
        self.assertEqual(len(self.c.waiters), 2)      # it waits for the same final reply
        client.close()

    def test_a_stop_for_another_controller_reports_it_exited(self):
        reply = self.exchange({"pid": os.getpid() + 1, "stop": "shutdown"})
        self.assertEqual(reply["state"], "stopped")
        self.assertFalse(self.c.draining)


if __name__ == "__main__":
    unittest.main()
