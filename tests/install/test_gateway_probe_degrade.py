"""Guards for the install_gateway probe degrade contract (task sofa-f3deb4108756fe85e52bd371f5fb78f6).

Added by protect-tests, before the implementation exists. The degrade guards
are red at the protected head by design (they pin the contract the change
promises, not the behaviour the code produces now) and must be green after
the implement step wraps the probe subprocess.run in ``except OSError``.
Do not edit, skip or delete these guards; a preimage that no longer matches
is a correction, not a skip.

The module imports the installer exactly once as ``install`` (the real
src/install/install.py module) and patches ``install.subprocess.run`` on that
module object - never a package attribute - so tests.install.test_install
keeps the same real module object.
"""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parents[2]
for _entry in (str(_ROOT), str(_ROOT / "src"), str(_ROOT / "src" / "install")):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import install  # noqa: E402  (the real src/install/install.py module)


def _write(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


class GatewayProbeOSErrorDegrades(unittest.TestCase):
    """C1/C2: an OSError from the probe degrades to a logged None.

    Red before the change on purpose: at the protected head the probe call is
    unguarded, so both cases fail. After implement they must pass.
    """

    def test_non_executable_venv_python_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            _write(prefix / "lib" / "sofa" / "venvs" / "gateway" / "bin" / "python", b"M", 0o644)
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = install.install_gateway(prefix)
            self.assertIsNone(result)
            self.assertIn("install:", stderr.getvalue())

    def test_vanished_interpreter_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            _write(prefix / "lib" / "sofa" / "venvs" / "gateway" / "bin" / "python", b"#!x\n", 0o755)
            stderr = io.StringIO()
            with mock.patch.object(install.subprocess, "run", side_effect=FileNotFoundError(2, "No such file or directory")), \
                    contextlib.redirect_stderr(stderr):
                result = install.install_gateway(prefix)
            self.assertIsNone(result)
            self.assertIn("install:", stderr.getvalue())


class InstallSurvivesGatewayFailure(unittest.TestCase):
    """C3: gateway degrade must not abort install() or lose copied outputs."""

    def test_install_completes_and_copies_remain_when_gateway_degrades(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "source"
            _write(src / "src" / "sofa" / "__init__.py", b"MODULE\n")
            _write(src / "src" / "ottoman" / "__init__.py", b"MODULE\n")
            _write(src / "src" / "diwan" / "__init__.py", b"MODULE\n")
            for name in ("process.mvp.yaml", "process.sofa.yaml", "estimate-bands.yaml",
                         "priority.yaml", "risk.yaml", "severity.yaml"):
                _write(src / "config" / "process" / name, b"c\n")
            for group in ("process", "review", "smell"):
                _write(src / "config" / "skills" / group / "alpha" / "SKILL.md", b"s\n")
            _write(src / "config" / "blurbs" / "hand-over.md", b"h\n")
            _write(src / "config" / "blurbs" / "retrospective.md", b"r\n")
            _write(src / "config" / "workflows" / "a.json", b"{}\n")
            _write(src / "config" / "models" / "static.json", b"static\n")
            _write(src / "config" / "models" / "planner-timing.json", b"timing\n")
            _write(src / "config" / "gateway" / "strata.yaml", b"strata\n")
            prefix = root / "prefix"
            stderr = io.StringIO()
            boom = OSError(13, "Permission denied")
            with mock.patch.object(install.venv, "EnvBuilder") as env_builder, \
                    contextlib.redirect_stderr(stderr):
                env_builder.return_value.create.side_effect = boom
                install.install(src, prefix, gateway=True)
                self.assertIsNone(install.install_gateway(prefix))
            self.assertTrue((prefix / "bin" / "sofa").is_file())
            self.assertTrue((prefix / "libexec" / "sofa" / "sofa" / "__init__.py").is_file())
            self.assertTrue((prefix / "share" / "sofa" / "config" / "process" / "process.mvp.yaml").is_file())
            self.assertIn("gateway venv could not be created", stderr.getvalue())
            self.assertNotIn("pip install", stderr.getvalue())


class MissingVenvStillCreates(unittest.TestCase):
    """C4: the change must keep routing a missing venv python into the create branch."""

    def test_missing_venv_python_still_routes_to_the_venv_create_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            probe = mock.Mock(returncode=0)
            with mock.patch.object(install.venv, "EnvBuilder") as env_builder, \
                    mock.patch.object(install.subprocess, "run", return_value=probe) as run:
                result = install.install_gateway(prefix)
            self.assertEqual(result, prefix / "lib" / "sofa" / "venvs" / "gateway")
            self.assertEqual(env_builder.call_count, 1)
            self.assertEqual(run.call_count, 1)


class HealthyGatewayUnchanged(unittest.TestCase):
    """C5: probe exit 0 returns target; no venv recreation, no pip install."""

    def test_probe_exit_zero_returns_target_without_recreation(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            target = prefix / "lib" / "sofa" / "venvs" / "gateway"
            _write(target / "bin" / "python", b"#!x\n", 0o755)
            probe = mock.Mock(returncode=0)
            with mock.patch.object(install.venv, "EnvBuilder") as env_builder, \
                    mock.patch.object(install.subprocess, "run", return_value=probe) as run:
                result = install.install_gateway(prefix)
            self.assertEqual(result, target)
            self.assertEqual(env_builder.call_count, 0)
            self.assertEqual(run.call_count, 1)
            self.assertIn("import litellm.proxy.proxy_server", run.call_args.args[0][2])


if __name__ == "__main__":
    unittest.main()