"""Guards for the failed gateway venv create: no partial venv left behind.

Added by the protect-tests step of task sofa-20974dc9b9154bd57fc1146880c24bdc.
These cases pin criteria C1, C2 and C7; do not edit, skip or delete them.
"""

import errno
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = _ROOT
for _entry in (str(_ROOT), str(_ROOT / "src"), str(_ROOT / "src" / "install")):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import install as installer  # noqa: E402


def _create_writes_python_then_fails(env_dir):
    """Mimic a midway crash: bin/python already exists, then create raises ENOSPC."""
    python = Path(env_dir) / "bin" / "python"
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_bytes(b"#!partial\n")
    raise OSError(errno.ENOSPC, "no space left on device")


class PartialVenvCreateFailure(unittest.TestCase):
    """C1/C2-no-partial-gateway-venv: failed create cleans up, retry re-enters."""

    def test_failed_venv_create_removes_partial_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            target = prefix / "lib" / "sofa" / "venvs" / "gateway"
            entered = []

            def create(self, env_dir):
                entered.append(Path(env_dir))
                _create_writes_python_then_fails(env_dir)

            with mock.patch.object(installer.venv.EnvBuilder, "create", create):
                # C1: the failed create degrades and leaves no partial venv.
                self.assertIsNone(installer.install_gateway(prefix))
                self.assertFalse(target.exists())
                # C2: with the partial target gone, the next call re-enters create.
                self.assertIsNone(installer.install_gateway(prefix))
                self.assertEqual(entered, [target, target])


class RmtreePlacementGuard(unittest.TestCase):
    """C7-diff-property: rmtree stays only inside the create-failure catch."""

    def test_rmtree_lives_only_in_the_create_failure_catch(self):
        source = (REPO_ROOT / "src" / "install" / "install.py").read_text(encoding="utf-8")
        needle = "shutil.rmtree(target, ignore_errors=True)"
        self.assertEqual(source.count(needle), 1, source)
        before, _, after = source.partition(needle)
        self.assertIn("except OSError as exc:", before[-300:])
        self.assertIn("gateway venv could not be created", before[-300:])
        self.assertNotIn("shutil.rmtree", after)
        self.assertIn("if not python.is_file():", source)
        self.assertIn("import litellm.proxy.proxy_server", source)
        self.assertIn("gateway install failed", after)


if __name__ == "__main__":
    unittest.main()
