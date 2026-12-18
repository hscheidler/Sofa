"""Naming guards for the sandbox probe refusals (work item sofa-00628b1e).

Distinct sensor file for the c3-message-names-probe criterion: the refusal a
sandbox probe failure produces must name the failing probe/binary and its
cause, so an operator can tell which probe hung or failed to spawn. Stubbed
end to end: research.sandbox_command and research.subprocess.run are patched,
so no real Bubblewrap command runs.

Pending guards until implement lands the conversion: against the reverted
base these fail with AssertionError (raw TimeoutExpired/OSError escape
check_sandbox); at head they pass only when the message names the cause.
"""

import subprocess
import unittest
from unittest import mock

from diwan import Refused

from sofa import research

PROBE_TOKENS = ("prlimit", "/bin/sh", "sandbox probe", "bwrap probe")


class SandboxProbeNamesProbe(unittest.TestCase):
    def test_timeout_names_probe_and_seconds(self):
        boom = subprocess.TimeoutExpired(cmd=["bwrap", "probe"], timeout=5)
        with mock.patch.object(research, "sandbox_command", return_value=["stub"]), \
                mock.patch.object(research.subprocess, "run", side_effect=boom):
            try:
                research.check_sandbox()
            except Refused as exc:
                message = str(exc)
            except Exception as exc:  # noqa: BLE001 - assert the contract, not the shape
                self.fail(f"expected diwan.Refused, got {type(exc).__name__}: {exc}")
            else:
                self.fail("check_sandbox raised nothing; contract requires diwan.Refused")
        self.assertIn("5", message, "timeout seconds missing")
        self.assertTrue(any(token in message for token in PROBE_TOKENS), "probe name missing")

    def test_spawn_failure_names_binary_and_reason(self):
        boom = FileNotFoundError(2, "No such file or directory", "/usr/bin/bwrap")
        with mock.patch.object(research, "sandbox_command", return_value=["stub"]), \
                mock.patch.object(research.subprocess, "run", side_effect=boom):
            try:
                research.check_sandbox()
            except Refused as exc:
                message = str(exc)
            except Exception as exc:  # noqa: BLE001 - assert the contract, not the shape
                self.fail(f"expected diwan.Refused, got {type(exc).__name__}: {exc}")
            else:
                self.fail("check_sandbox raised nothing; contract requires diwan.Refused")
        self.assertIn("bwrap", message, "binary name missing")
        self.assertIn("No such file or directory", message, "OS error text missing")
