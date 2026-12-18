"""Regression sensors for the check_sandbox failure contract (work item sofa-00628b1e).

Pins the documented failure contract of src/sofa/research.py::check_sandbox:

- TimeoutExpired from the sandbox probe is converted to diwan.Refused, and the
  message names the failing probe and the timeout seconds (criterion
  c3-message-names-probe and c4-timeout-converts).
- An OSError/FileNotFoundError from spawning the probe is converted to
  diwan.Refused, and the message names the failing binary and the OS error text
  (criterion c5-spawn-converts and c6-sensor-asserts-naming).
- The nonzero-returncode branch keeps its documented 'offline shell check
  failed; verify sed, awk, git and /dev/null inside Bubblewrap, prlimit,'
  prefix (criterion c2-returncode-path-unchanged).
- check_sandbox stays zero-arg: no caller-visible signature change (criterion
  c1-boundary-diff).

Every case stubs research.sandbox_command and research.subprocess.run, so no
real Bubblewrap/unshare command ever runs.

The conversion cases are pending guards until implement lands the try/except:
they fail with AssertionError against the reverted base, where the raw
subprocess.TimeoutExpired / OSError escape check_sandbox instead.
"""

import inspect
import subprocess
import unittest
from unittest import mock

from diwan import Refused

from sofa import research


class CheckSandboxFailureContract(unittest.TestCase):
    def test_check_sandbox_signature_unchanged(self):
        # c1-boundary-diff: check_sandbox() is called zero-arg by
        # project_planner.check_research and controller health; the public
        # signature must not change.
        self.assertEqual(list(inspect.signature(research.check_sandbox).parameters), [])

    def test_nonzero_returncode_keeps_documented_refused(self):
        # c2-returncode-path-unchanged: the nonzero-returncode branch stays
        # verbatim, including its documented operator prefix.
        fake = mock.Mock(returncode=1, stderr="bwrap: probe failed", stdout="")
        with mock.patch.object(research, "sandbox_command", return_value=["stub"]), \
                mock.patch.object(research.subprocess, "run", return_value=fake):
            with self.assertRaises(Refused) as caught:
                research.check_sandbox()
        message = str(caught.exception)
        self.assertIn("offline shell check failed; verify sed, awk, git and /dev/null "
                      "inside Bubblewrap, prlimit,", message)
        self.assertIn("bwrap: probe failed", message)

    def test_timeout_surfaces_as_refused(self):
        # c4-timeout-converts: TimeoutExpired is converted to Refused, and the
        # raw subprocess exception never escapes to the caller.
        boom = subprocess.TimeoutExpired(cmd=["bwrap", "probe"], timeout=5)
        with mock.patch.object(research, "sandbox_command", return_value=["stub"]), \
                mock.patch.object(research.subprocess, "run", side_effect=boom):
            try:
                research.check_sandbox()
            except Refused:
                pass
            except subprocess.TimeoutExpired as exc:
                self.fail("TimeoutExpired escaped check_sandbox; contract requires "
                          f"diwan.Refused: {exc}")
            else:
                self.fail("check_sandbox raised nothing; contract requires diwan.Refused")

    def test_spawn_failure_surfaces_as_refused(self):
        # c5-spawn-converts: OSError/FileNotFoundError is converted to Refused,
        # and the raw OS error never escapes to the caller.
        boom = FileNotFoundError(2, "No such file or directory", "/usr/bin/bwrap")
        with mock.patch.object(research, "sandbox_command", return_value=["stub"]), \
                mock.patch.object(research.subprocess, "run", side_effect=boom):
            try:
                research.check_sandbox()
            except Refused:
                pass
            except OSError as exc:
                self.fail("OSError escaped check_sandbox; contract requires "
                          f"diwan.Refused: {exc}")
            else:
                self.fail("check_sandbox raised nothing; contract requires diwan.Refused")

    def test_timeout_message_names_probe_and_seconds(self):
        # c3-message-names-probe (timeout half): the operator message must name
        # the failing probe and the timeout seconds, not a bare str(exc).
        boom = subprocess.TimeoutExpired(cmd=["bwrap", "probe"], timeout=5)
        with mock.patch.object(research, "sandbox_command", return_value=["stub"]), \
                mock.patch.object(research.subprocess, "run", side_effect=boom):
            try:
                research.check_sandbox()
            except Refused as exc:
                message = str(exc)
            except Exception as exc:  # noqa: BLE001 - assert the contract, not the shape
                self.fail(f"expected diwan.Refused naming the probe, got "
                          f"{type(exc).__name__}: {exc}")
            else:
                self.fail("check_sandbox raised nothing; contract requires diwan.Refused")
        self.assertIn("5", message, "timeout seconds missing from the refusal")
        self.assertTrue(any(token in message for token in ("prlimit", "/bin/sh", "sandbox probe")),
                        "probe name missing from the refusal")

    def test_spawn_failure_message_names_binary(self):
        # c3-message-names-probe / c6-sensor-asserts-naming (spawn half): the
        # message must name the failing binary and the OS error text.
        boom = FileNotFoundError(2, "No such file or directory", "/usr/bin/bwrap")
        with mock.patch.object(research, "sandbox_command", return_value=["stub"]), \
                mock.patch.object(research.subprocess, "run", side_effect=boom):
            try:
                research.check_sandbox()
            except Refused as exc:
                message = str(exc)
            except Exception as exc:  # noqa: BLE001 - assert the contract, not the shape
                self.fail(f"expected diwan.Refused naming the binary, got "
                          f"{type(exc).__name__}: {exc}")
            else:
                self.fail("check_sandbox raised nothing; contract requires diwan.Refused")
        self.assertIn("bwrap", message, "binary/argv name missing from the refusal")
        self.assertIn("No such file or directory", message, "OS error text missing from the refusal")
