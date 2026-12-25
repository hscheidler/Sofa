"""Guards for the LiteLLM gateway probe timeout contract in install_gateway.

The probe (`subprocess.run` importing ``litellm.proxy.proxy_server``) must carry
an explicit timeout, its failure must not escape ``install_gateway`` (fall
through to the pip repair instead), and the pip repair call keeps ``check=True``
and ``timeout=1800``. These cases are the reproduction sensors for the
probe-timeout change and belong to the protected set: they encode the
documented contract, not the current output.
"""

import contextlib
import inspect
import io
import re
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


def _load_install_module():
    """Execute current installer bytes in one fresh module namespace.

    No import cache, bytecode cache or earlier binding can supply stale
    install_gateway code when the runner reverts the implementation.
    """
    path = Path(__file__).resolve().parents[2] / "src" / "install" / "install.py"
    module = types.ModuleType("_sofa_install_under_test")
    module.__file__ = str(path)
    exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    return module


def _prefix_with_probe_target():
    root = Path(tempfile.mkdtemp())
    python = root / "lib" / "sofa" / "venvs" / "gateway" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("")
    return root


install_gateway = _load_install_module().install_gateway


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
        prefix = _prefix_with_probe_target()
        module = _load_install_module()
        probe = mock.Mock(returncode=0)
        with mock.patch.object(subprocess, "run", return_value=probe) as run:
            result = module.install_gateway(prefix)
        self.assertEqual(result, prefix / "lib/sofa/venvs/gateway")
        self.assertEqual(run.call_count, 1)
        self.assertIn("import litellm.proxy.proxy_server",
                      run.call_args.args[0])
        self.assertIs(run.call_args.kwargs.get("capture_output"), True)
        self.assertEqual(run.call_args.kwargs.get("timeout"), 60)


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
        module = _load_install_module()
        with mock.patch.object(subprocess, "run", side_effect=error):
            return module.install_gateway(prefix)

    def test_probe_timeout_and_oserror_do_not_escape_install_gateway(self):
        prefix = self._prefix_with_probe_target()
        target = prefix / "lib" / "sofa" / "venvs" / "gateway"
        expired = subprocess.TimeoutExpired("import litellm.proxy.proxy_server", 60)
        pip_success = mock.Mock(returncode=0)
        module = _load_install_module()
        with mock.patch.object(subprocess, "run",
                               side_effect=[expired, pip_success]) as run:
            try:
                result = module.install_gateway(prefix)
            except subprocess.TimeoutExpired as exc:
                self.fail(f"probe timeout escaped install_gateway: {exc}")
        self.assertEqual(
            result, target,
            "a timed-out probe must fall through to the pip repair, not raise")
        self.assertEqual(run.call_count, 2,
                         "a timed-out probe must reach the pip repair")
        self.assertIn("pip", run.call_args_list[1].args[0])
        self.assertIsNone(
            self._install_gateway_with_probe_raising(PermissionError("probe denied")),
            "an OSError from the probe must return None, not raise")


class PipRepairCallGuard(unittest.TestCase):
    """C4: the pip repair call keeps check=True and timeout=1800."""

    def test_pip_repair_call_keeps_check_and_timeout(self):
        prefix = _prefix_with_probe_target()
        target = prefix / "lib/sofa/venvs/gateway"
        expired = subprocess.TimeoutExpired("import litellm.proxy.proxy_server", 60)
        pip_success = mock.Mock(returncode=0)
        module = _load_install_module()
        try:
            with mock.patch.object(subprocess, "run",
                                   side_effect=[expired, pip_success]) as run:
                result = module.install_gateway(prefix)
        except subprocess.TimeoutExpired as exc:
            self.fail(f"probe timeout escaped before pip repair: {exc}")
        self.assertEqual(result, target)
        self.assertEqual(run.call_count, 2)
        pip_call = run.call_args_list[1]
        self.assertIn("-m", pip_call.args[0])
        self.assertIn("pip", pip_call.args[0])
        self.assertIs(pip_call.kwargs.get("check"), True)
        self.assertEqual(pip_call.kwargs.get("timeout"), 1800)


class ProbeSuccessPathGuard(unittest.TestCase):
    """C7: the success path is unchanged: returncode 0 -> return target, pip not run."""

    def _prefix_with_probe_target(self):
        root = Path(tempfile.mkdtemp())
        python = root / "lib" / "sofa" / "venvs" / "gateway" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.write_text("")
        return root

    def test_probe_success_path_returns_target_without_pip(self):
        prefix = self._prefix_with_probe_target()
        target = prefix / "lib" / "sofa" / "venvs" / "gateway"
        probe = mock.Mock(returncode=0)
        stderr = io.StringIO()
        with mock.patch.object(subprocess, "run", return_value=probe) as run:
            with contextlib.redirect_stderr(stderr):
                result = install_gateway(prefix)
        self.assertEqual(result, target)
        self.assertEqual(run.call_count, 1,
                         "a present gateway must not run the pip repair")
        self.assertEqual(run.call_args.kwargs.get("capture_output"), True)
        self.assertIsNotNone(run.call_args.kwargs.get("timeout"))
        self.assertIn("gateway present", stderr.getvalue())
        # A nonzero probe is not success either: the install falls through to the pip
        # repair instead of returning early, so this guard pins both halves.
        repair_prefix = self._prefix_with_probe_target()
        repair_target = repair_prefix / "lib" / "sofa" / "venvs" / "gateway"
        absent = mock.Mock(returncode=1)
        pip_success = mock.Mock(returncode=0)
        with mock.patch.object(subprocess, "run",
                               side_effect=[absent, pip_success]) as run:
            repaired = install_gateway(repair_prefix)
        self.assertEqual(repaired, repair_target)
        self.assertEqual(run.call_count, 2,
                         "a nonzero probe must fall through to the pip repair")
        self.assertIn("pip", run.call_args_list[1].args[0])


if __name__ == "__main__":
    unittest.main()
