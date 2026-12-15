"""Guards for the LiteLLM gateway probe timeout contract in install_gateway.

The probe (`subprocess.run` importing ``litellm.proxy.proxy_server``) must carry
an explicit timeout, its failure must not escape ``install_gateway`` (fall
through to the pip repair instead), and the pip repair call keeps ``check=True``
and ``timeout=1800``. These cases are the reproduction sensors for the
probe-timeout change and belong to the protected set: they encode the
documented contract, not the current output.
"""

import inspect
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from install.install import install_gateway


def _gateway_source():
    """Source of install_gateway, so the guards pin the function's own text."""
    return inspect.getsource(install_gateway)


def _probe_call_source():
    """The probe subprocess.run call: the one importing litellm.proxy.proxy_server."""
    match = re.search(
        r"subprocess\.run\(\[.*?import litellm\.proxy\.proxy_server.*?\].*?\)",
        _gateway_source(), re.DOTALL)
    if match is None:
        raise AssertionError("install_gateway has no probe subprocess.run call")
    return match.group(0)


def _pip_call_source():
    """The pip repair subprocess.run call, anchored on its '-m', 'pip' arguments."""
    match = re.search(
        r"subprocess\.run\(\[.*?'-m',\s*'pip'.*?\].*?\)",
        _gateway_source(), re.DOTALL)
    if match is None:
        match = re.search(
            r"subprocess\.run\(\[.*?\"-m\",\s*\"pip\".*?\].*?\)",
            _gateway_source(), re.DOTALL)
    if match is None:
        raise AssertionError("install_gateway has no pip repair subprocess.run call")
    return match.group(0)


class ProbeTimeBoundedGuard(unittest.TestCase):
    """C1: the gateway reachability probe is time bounded."""

    def test_probe_subprocess_run_is_time_bounded(self):
        call = _probe_call_source()
        self.assertIsNotNone(
            re.search(r"timeout\s*=\s*(?!None\b)", call),
            f"probe call carries no explicit timeout: {call}")
        self.assertIn("capture_output=True", call)


class ProbeFailureContainmentGuard(unittest.TestCase):
    """C3: a failed or timed-out probe never escapes install_gateway."""

    def _prefix_with_probe_target(self):
        root = Path(tempfile.mkdtemp())
        python = root / "lib" / "sofa" / "venvs" / "gateway" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.write_text("")
        return root

    def _install_gateway_with_probe_raising(self, error):
        prefix = self._prefix_with_probe_target()
        with mock.patch.object(subprocess, "run", side_effect=error):
            return install_gateway(prefix)

    def test_probe_timeout_and_oserror_do_not_escape_install_gateway(self):
        expired = subprocess.TimeoutExpired("import litellm.proxy.proxy_server", 60)
        self.assertIsNone(
            self._install_gateway_with_probe_raising(expired),
            "a timed-out probe must fall through to the pip repair, not raise")
        self.assertIsNone(
            self._install_gateway_with_probe_raising(PermissionError("probe denied")),
            "an OSError from the probe must fall through to the pip repair, not raise")


class PipRepairCallGuard(unittest.TestCase):
    """C4: the pip repair call keeps check=True and timeout=1800."""

    def test_pip_repair_call_keeps_check_and_timeout(self):
        call = _pip_call_source()
        self.assertIn("check=True", call)
        self.assertIn("timeout=1800", call)


class ProbeSuccessPathGuard(unittest.TestCase):
    """C7: the success path is unchanged: returncode 0 -> return target, pip not run."""

    def test_probe_success_path_returns_target_without_pip(self):
        prefix = self._prefix_with_probe_target()
        target = prefix / "lib" / "sofa" / "venvs" / "gateway"
        probe = mock.Mock(returncode=0)
        with mock.patch.object(subprocess, "run", return_value=probe) as run:
            result = install_gateway(prefix)
        self.assertEqual(result, target)
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
