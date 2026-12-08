"""Regression guards for sofa-78w.12: route decision and existing-store coverage.

The idle-timeout route may add flags or restructure the controller, but these
contracts must survive any route chosen on sofa-78w.12: an existing store is
opened as-is, never re-initialized or rewritten; a missing store is refused
with the documented guidance instead of being initialized implicitly; and the
controller keeps the managed Dolt proxy warm while a worker is active, for
every supervised store, not only stores initialized after the change (C9).
"""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import sofa.controller as controller
import sofa.project as project


def forbid(what):
    def refusal(*args, **kwargs):
        raise AssertionError(what)
    return refusal


def existing_store(repo):
    store = repo/".beads"
    (store/"dolt").mkdir(parents=True)
    (store/"metadata.json").write_text("{}", encoding="utf-8")
    return store


def fake_bd(store, calls):
    def command(_repo, _env, *args):
        calls.append(args)
        joined = " ".join(args)
        if "dolt status" in joined:
            return json.dumps({"backend_managed": True, "root": str(store/"dolt"),
                               "running": True, "backend_port": 4551})
        if "context" in joined:
            return json.dumps({"beads_dir": str(store), "repo_root": str(_repo),
                               "is_redirected": False, "backend": "dolt",
                               "dolt_mode": "proxied-server",
                               "proxied_dir": str(store/"dolt")})
        if "dolt show" in joined:
            return json.dumps({"connection_ok": True, "host": "127.0.0.1",
                               "shared_server": False, "port": 4551})
        raise AssertionError("unexpected bd call: " + joined)
    return command


class RouteProtection(unittest.TestCase):
    def test_existing_store_is_never_reinitialized(self):
        """C9: an existing store is opened as-is; no route may re-run bd init on it."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            store = existing_store(repo)
            metadata_before = (store/"metadata.json").read_bytes()
            dolt_before = sorted(p.name for p in (store/"dolt").iterdir())
            calls = []
            with mock.patch.object(project, "command", fake_bd(store, calls)), \
                    mock.patch.object(project.subprocess, "run",
                                      forbid("bd init re-run on an existing store")):
                for initialize in (False, True):
                    with self.subTest(initialize=initialize):
                        self.assertFalse(project.project_store(repo, {}, initialize=initialize))
                        # A direct rewrite of the store is forbidden too, not only a bd init re-run.
                        self.assertEqual((store/"metadata.json").read_bytes(), metadata_before)
                        self.assertEqual(sorted(p.name for p in (store/"dolt").iterdir()), dolt_before)
            self.assertNotIn("init", [a for call in calls for a in call])
            self.assertEqual((store/"metadata.json").read_bytes(), metadata_before)
            self.assertEqual(sorted(p.name for p in (store/"dolt").iterdir()), dolt_before)

    def test_missing_store_is_refused_not_initialized_silently(self):
        """C9: the controller call sites rely on initialize=False refusing a missing store."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            with mock.patch.object(project, "command",
                                   forbid("initialize=False must not call bd")), \
                    mock.patch.object(project.subprocess, "run",
                                      forbid("initialize=False must not initialize")):
                with self.assertRaises(ValueError) as caught:
                    project.project_store(repo, {}, initialize=False)
        self.assertIn("sofa init", str(caught.exception))

    def test_active_worker_keeps_the_beads_proxy_warm(self):
        """C9: an active worker keeps the proxy warm for every supervised store."""
        class Running:
            def poll(self):
                return None

        supervisor = controller.Controller(Path("/tmp/sofa-guard-unused"), {}, {})
        supervisor.workers["I-1"] = controller.Worker(
            {"step": "s", "issue": "I-1"}, time.monotonic() + 3600, [], process=Running())
        supervisor.awake_at = 0
        with mock.patch.object(controller.subprocess, "Popen") as popen:
            supervisor.advance()
        popen.assert_called_once()
        argv = popen.call_args[0][0]
        self.assertEqual(argv[0], "bd")
        self.assertIn("sql", argv)
        self.assertIn("SELECT SLEEP(25)", argv)
