"""Pin the dashboard server's explicit-port binding (``serve`` in src/sofa/dashboard.py).

The ``port`` argument is the only way a caller chooses the listening port, and it
must never widen the loopback bind ``make_server`` guarantees. No existing test
reaches the ``port != 0`` branch, so this new module covers it from the outside:
a real server on a chosen port with its printed URL and snapshot route, the
``port=0`` delegation to ``make_server``, and the fail-closed ``OSError`` when
the chosen port is already taken.
"""

from __future__ import annotations

import io
import json
import socket
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from typing import cast
from unittest import mock

from sofa import dashboard

SNAPSHOT: dict[str, object] = {"project": "probe", "queues": {"ready": 1}}
DEADLINE_SECONDS = 10.0
POLL_SECONDS = 0.01


def _free_port() -> int:
    """Return a port free at this instant; the caller binds it straight after."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class _RecordingServer(dashboard._DashboardServer):
    """The real loopback server, remembered so a test can shut it down."""

    latest: _RecordingServer | None = None

    def __init__(self, address, snapshot, state_dir):
        super().__init__(address, snapshot, state_dir)
        _RecordingServer.latest = self


class _FakeServer:
    """Stand-in for ``make_server``'s return: records the call, serves nothing."""

    server_address = ("127.0.0.1", 45678)

    def __init__(self) -> None:
        self.served = False
        self.closed = False

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        self.served = True

    def server_close(self) -> None:
        self.closed = True


class ServeExplicitPortTest(unittest.TestCase):
    """Drive ``dashboard.serve`` through the port argument it now accepts."""

    def setUp(self) -> None:
        _RecordingServer.latest = None
        self.output = io.StringIO()
        redirect = redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        patcher = mock.patch.object(dashboard, "_DashboardServer", _RecordingServer)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _serve_in_thread(self, port: int) -> threading.Thread:
        thread = threading.Thread(
            target=dashboard.serve,
            args=(SNAPSHOT, None),
            kwargs={"port": port},
            name="sofa-dashboard-test",
            daemon=True,
        )
        thread.start()
        return thread

    def _wait_for(self, predicate, what: str) -> None:
        deadline = time.monotonic() + DEADLINE_SECONDS
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(POLL_SECONDS)
        self.fail(f"timed out waiting for {what}")

    def _printed_url(self) -> str:
        """The one URL line serve prints, or an empty string before it prints."""
        for line in self.output.getvalue().splitlines():
            if line.startswith("Sofa dashboard: "):
                return line
        return ""

    def _snapshot_from(self, port: int) -> object:
        """Read the snapshot route on the chosen port, retrying until it answers."""
        url = f"http://127.0.0.1:{port}/api/snapshot"
        deadline = time.monotonic() + DEADLINE_SECONDS
        while True:
            try:
                with urllib.request.urlopen(url, timeout=DEADLINE_SECONDS) as reply:
                    return json.loads(reply.read().decode("utf-8"))
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(POLL_SECONDS)

    def test_explicit_port_binds_loopback_and_serves_the_snapshot(self) -> None:
        """A chosen port binds loopback only, prints that URL and serves there."""
        port = _free_port()
        thread = self._serve_in_thread(port)
        try:
            self._wait_for(lambda: _RecordingServer.latest is not None, "the server")
            server = cast(_RecordingServer, _RecordingServer.latest)
            self._wait_for(lambda: bool(self._printed_url()), "the printed URL")
            self.assertEqual(
                self._snapshot_from(port),
                SNAPSHOT,
                "an explicit port must serve the snapshot on that loopback port",
            )
            self.assertEqual(server.server_address, ("127.0.0.1", port))
            self.assertEqual(
                self._printed_url(),
                f"Sofa dashboard: http://127.0.0.1:{port}/ (Ctrl-C stops it)",
            )
        finally:
            running = _RecordingServer.latest
            if running is not None:
                running.shutdown()
            thread.join(timeout=DEADLINE_SECONDS)
        self.assertFalse(thread.is_alive(), "serve did not return after shutdown")

    def test_zero_port_keeps_make_server_ephemeral_bind(self) -> None:
        """port=0 still delegates to make_server, so the ephemeral bind is kept."""
        fake = _FakeServer()
        with mock.patch.object(dashboard, "make_server", return_value=fake) as make:
            dashboard.serve(SNAPSHOT, None, port=0)
        make.assert_called_once_with(SNAPSHOT, None)
        self.assertTrue(fake.served)
        self.assertTrue(fake.closed)
        self.assertIsNone(_RecordingServer.latest)
        self.assertEqual(
            self.output.getvalue().splitlines(),
            ["Sofa dashboard: http://127.0.0.1:45678/ (Ctrl-C stops it)"],
        )

    def test_a_taken_port_fails_closed(self) -> None:
        """A busy chosen port raises OSError; the server never falls back elsewhere."""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as held:
            held.bind(("127.0.0.1", 0))
            held.listen(1)
            port = int(held.getsockname()[1])
            with self.assertRaises(OSError):
                dashboard.serve(SNAPSHOT, None, port=port)
        self.assertEqual(self.output.getvalue(), "")
        self.assertIsNone(_RecordingServer.latest)
