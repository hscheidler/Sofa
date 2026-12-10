"""Route-record guards for the sofa-78w.12 C8 route and the recovery init argv.

Pins the recorded controller-local route (sofa/project.py:23-31): project_store's
init argv stays exactly as recorded and never carries --proxied-server-idle-timeout;
the recovery init_store (sofa/backup.py:99) keeps it. Constants and a patched
subprocess.run only; no bd or git call is made.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa import backup, project

RECORDED_ROUTE_ARGV = ("bd", "--sandbox", "init", "--stealth", "--non-interactive",
                       "--skip-hooks", "--skip-agents",
                       "--proxied-server", "-p", "sofa")


class RouteRecordTests(unittest.TestCase):
    def test_store_init_is_exactly_the_recorded_route_argv(self):
        self.assertEqual(project.STORE_INIT, RECORDED_ROUTE_ARGV)

    def test_store_init_never_carries_the_idle_timeout_flag(self):
        self.assertNotIn("--proxied-server-idle-timeout", project.STORE_INIT)


class BackupInitStoreGuardTests(unittest.TestCase):
    def test_recovery_init_store_keeps_the_proxied_idle_timeout_flag(self):
        seen = []
        real_run = backup.subprocess.run

        def record(command, **kwargs):
            seen.append(list(command))
            return subprocess.CompletedProcess(command, 0)

        backup.subprocess.run = record
        try:
            with tempfile.TemporaryDirectory() as temp:
                backup.init_store(Path(temp) / "repo", "sofa")
        finally:
            backup.subprocess.run = real_run
        init = [entry for entry in seen if entry[:2] == ["bd", "--sandbox"]]
        self.assertEqual(len(init), 1, init)
        self.assertIn("--proxied-server-idle-timeout", init[0])
        flag = init[0].index("--proxied-server-idle-timeout")
        self.assertEqual(init[0][flag + 1], "0")


if __name__ == "__main__":
    unittest.main()
