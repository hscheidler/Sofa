"""Guards for the check_sandbox failure contract (task sofa-4c95662eac74fcd2f3d36dee71c6c54b).

The contract under protection: every way the offline sandbox check can fail - a
nonzero returncode from the probe command, a timeout of the probe, a spawn OSError
- surfaces as a diwan Refused naming the failed step, so the controller defers and
retires the attempt instead of crashing. The docstring on check_sandbox is the
recorded form of that contract; these cases fail while it is missing and pass
once implement records it (differential proof against the protection base). The
behavior cases below stub subprocess.run and drive the real check_sandbox, so the
runtime conversion is exercised rather than only the recorded text.
"""

import inspect
import re
import subprocess
import unittest
from unittest import mock

import diwan

from sofa import research


class CheckSandboxDocstringContract(unittest.TestCase):
    """The check_sandbox docstring must record the failure contract."""

    def test_docstring_records_the_failure_contract(self):
        doc = inspect.getdoc(research.check_sandbox)
        self.assertIsNotNone(doc, "check_sandbox must carry a docstring recording "
                                   "the sandbox failure contract")
        text = re.sub(r"#.*", "", doc).lower()
        for token in ("returncode", "timeout", "oserror", "refused", "step"):
            self.assertIn(token, text, msg=f"check_sandbox docstring must record the "
                                          f"failure contract: missing {token!r}")


class CheckSandboxFailureBehavior(unittest.TestCase):
    """The failure contract holds at runtime, not only in the docstring."""

    def _run(self, side_effect=None, return_value=None):
        kwargs = {"side_effect": side_effect} if side_effect is not None else {"return_value": return_value}
        with mock.patch.object(research, "sandbox_command", return_value=["/bin/true"]), \
                mock.patch.object(research.subprocess, "run", **kwargs):
            with self.assertRaises(diwan.Refused) as caught:
                research.check_sandbox()
        return str(caught.exception)

    def test_probe_timeout_raises_refused_naming_the_failed_step(self):
        message = self._run(side_effect=subprocess.TimeoutExpired(cmd="/bin/true", timeout=5))
        self.assertIn("offline shell check failed", message)
        self.assertIn("timed out", message)

    def test_spawn_oserror_raises_refused_naming_the_failed_step(self):
        message = self._run(side_effect=OSError("spawn failed"))
        self.assertIn("offline shell check failed", message)
        self.assertIn("spawn", message)

    def test_nonzero_returncode_raises_refused_naming_the_failed_step(self):
        probe = subprocess.CompletedProcess(args=["/bin/true"], returncode=1, stderr="probe boom")
        message = self._run(return_value=probe)
        self.assertIn("offline shell check failed", message)
        self.assertIn("probe boom", message)

    def test_nonzero_returncode_without_stderr_names_returncode(self):
        probe = subprocess.CompletedProcess(args=["/bin/true"], returncode=1, stderr=None)
        message = self._run(return_value=probe)
        self.assertIn("offline shell check failed", message)
        self.assertIn("1", message)


if __name__ == "__main__":
    unittest.main()
